"""Exercise the non-mock provider code with fake SDK clients.

Mock mode never touches LLM.complete's provider branches or the baseline's SDK
wrapper, so a typo there would only surface on a paid run. These fakes mirror
the real SDK signatures (keyword-only, and no `temperature` on Anthropic's
messages.create in the installed SDK), so argument mistakes fail here.
"""

import json
from types import SimpleNamespace as NS

import pytest

import harness.judge as judge_mod
from harness.judge import Judge
from harness.systems import BaselineSystem, EngineSystem


def _reply_for(text: str) -> str:
    if '"phone"' in text:
        return '{"name": null, "phone": null, "preferred_branch": null}'
    if "Reply with only the language name" in text:
        return "english"
    if "You audit replies" in text:
        return json.dumps({"reply_type": "answer", "claims": [{"claim": "x", "verdict": "supported"}], "correctness": "correct"})
    return json.dumps({"answerable": "yes", "reply": "Premium is NPR 8,500 per month."})


class FakeAnthropicMessages:
    def create(self, *, model, max_tokens, messages, system=None, thinking=None, output_config=None,
               cache_control=None, metadata=None):
        sys_text = system[0]["text"] if isinstance(system, list) else (system or "")
        text = _reply_for(sys_text + messages[-1]["content"])
        usage = NS(input_tokens=120, output_tokens=30, cache_read_input_tokens=400, cache_creation_input_tokens=0)
        return NS(content=[NS(type="text", text=text)], usage=usage)


class FakeAnthropic:
    def __init__(self, *a, **k):
        self.messages = FakeAnthropicMessages()


class FakeOpenAICompletions:
    def __init__(self):
        self.with_raw_response = NS(create=self._raw)

    def create(self, *, model, messages, max_tokens=None, temperature=None, response_format=None,
               reasoning_effort=None):
        text = _reply_for(" ".join(m["content"] for m in messages))
        usage = NS(prompt_tokens=500, completion_tokens=30, total_tokens=530, prompt_tokens_details=NS(cached_tokens=400))
        return NS(choices=[NS(message=NS(content=text))], usage=usage)

    def _raw(self, **kw):
        # like the real SDK: the raw wrapper is bound to the ORIGINAL create
        resp = FakeOpenAICompletions.create(self, **kw)
        headers = {"x-ratelimit-remaining-tokens": "7000", "x-ratelimit-reset-tokens": "1.5s"}
        return NS(headers=headers, parse=lambda: resp)


class FakeOpenAI:
    def __init__(self, *a, **k):
        self.chat = NS(completions=FakeOpenAICompletions())

    def with_options(self, **k):
        return self


@pytest.fixture
def fake_env(monkeypatch, tmp_path, request):
    import anthropic
    import openai

    provider = request.param
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    for var in ("PROVIDER", "OPENAI_BASE_URL", "OPENAI_MODEL", "ENGINE_MODEL", "JUDGE_MODEL", "GROQ_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr("pulse.llm.RateGate.min_interval", 0.0)
    # never read the developer's real .env in tests
    monkeypatch.setattr("pulse.llm.load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr("harness.systems.load_dotenv", lambda *a, **k: None)
    if provider == "groq":
        monkeypatch.setenv("OPENAI_API_KEY", "gsk_fake")       # how the user's .env is set up
    else:
        monkeypatch.setenv("PROVIDER", provider)
        monkeypatch.setenv("ANTHROPIC_API_KEY" if provider == "anthropic" else "OPENAI_API_KEY", "fake")
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic)
    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(judge_mod, "CACHE", tmp_path / "judge_cache.jsonl")
    return provider


REC = {"id": "t1", "message": "I want Premium at Jhamsikhel, how much per month?", "history": []}


@pytest.mark.parametrize("fake_env", ["anthropic", "openai", "groq"], indirect=True)
def test_engine_live_path(fake_env):
    o = EngineSystem(mock=False).run(REC)
    assert o["provider_calls"] == 1
    c = o["calls"][0]
    assert c["step"] == "answer" and c["output_tokens"] == 30 and c["cached_tokens"] == 400
    assert c["cost_usd"] > 0
    assert o["reply"].startswith("Premium")


@pytest.mark.parametrize("fake_env", ["anthropic", "openai", "groq"], indirect=True)
def test_baseline_live_path_attributes_every_step(fake_env):
    sysm = BaselineSystem(mock=False)
    o = sysm.run(REC)
    steps = [c["step"] for c in o["calls"]]
    assert steps[:3] == ["extract", "reply", "detect_language"]
    assert all(c["input_tokens"] > 0 and c["output_tokens"] > 0 for c in o["calls"])
    if fake_env == "anthropic":
        assert any("temperature" in n for n in sysm.notes)  # the SDK has no temperature arg


@pytest.mark.parametrize("fake_env", ["anthropic", "openai", "groq"], indirect=True)
def test_judge_live_path_and_cache(fake_env):
    j = Judge(mock=False)
    v1 = j.judge("ctx", "msg", "reply", "ref")
    v2 = Judge(mock=False).judge("ctx", "msg", "reply", "ref")  # fresh instance reads the disk cache
    assert v1 == v2 and v1["reply_type"] == "answer"
    assert len(j.calls) == 1


def test_errored_message_is_not_a_refusal_and_has_no_latency():
    from harness.metrics import score
    import harness.labels as L
    recs = [r for r in L.load() if r["kb_answerable"] is False][:2]
    outs = [{"id": r["id"], "reply": "", "status": "error", "path": "error", "lead_fields": {}, "retrieved": [],
             "context": "", "guard_flags": [], "calls": [], "provider_calls": 0, "latency_s": None} for r in recs]
    outs[1].update(status="refused", reply="I don't know", latency_s=1.0)
    m = score(outs, recs, {recs[0]["id"]: {"reply_type": "refusal", "claims": []}})
    assert m["errors"] == [recs[0]["id"]]
    rr = m["refusal"]["correct_refusal_rate (kb_answerable=false)"]
    assert rr["num"] == 1 and rr["den"] == 2          # the errored one counts as a miss
    assert m["latency_s"]["mean"] == 1.0              # and does not pull latency down


@pytest.mark.parametrize("fake_env", ["anthropic"], indirect=True)
def test_unparseable_judge_output_is_not_cached(fake_env, monkeypatch):
    j = Judge(mock=False)
    monkeypatch.setattr(j.llm, "complete", lambda *a, **k: ("not json", __import__("pulse.llm", fromlist=["x"]).CallRecord("judge", "m")))
    assert j.judge("c", "m", "r")["reply_type"] == "unparseable"
    assert not judge_mod.CACHE.exists() or "unparseable" not in judge_mod.CACHE.read_text()


@pytest.mark.parametrize("fake_env", ["groq"], indirect=True)
def test_groq_models_and_baseline_stand_in(fake_env):
    eng = EngineSystem(mock=False)
    assert eng.model == "openai/gpt-oss-20b"
    assert Judge(mock=False).model == "qwen/qwen3.8-27b"
    base = BaselineSystem(mock=False)
    assert base.model == "openai/gpt-oss-120b"
    o = base.run(REC)
    assert o["calls"][0]["cost_usd"] > 0 and "queue_s" in o
