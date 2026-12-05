"""Adapters that put the baseline and the engine behind one interface.

Both return, per message: reply, lead_fields, retrieved doc ids, the context the
generator saw (for the groundedness judge), per-call records and latency.

The baseline is NOT modified. Its Provider's SDK client is wrapped so every
billed request is logged with its own step name, input and output tokens; the
step name comes from which of baseline.py's prompt templates was sent.
"""

from __future__ import annotations

import json
import time

from pulse.engine import Engine
import os

from pulse.llm import BASELINE_MODELS, CallRecord, RateGate, _is_groq, approx_tokens, configure_groq, load_dotenv, price


class EngineSystem:
    def __init__(self, mock: bool, context_mode: str = "retrieved", k: int = 5, model: str | None = None):
        self.engine = Engine(mock=mock, context_mode=context_mode, k=k, model=model)
        self.name = f"engine-{context_mode}"
        self.model = self.engine.model
        self.index_build_s = self.engine.index_build_s
        self.retrieval = self.engine.retriever.mode

    def run(self, rec: dict) -> dict:
        return self.engine.handle(rec["message"], list(rec.get("history") or []))


def _baseline_step(prompt: str) -> str:
    if prompt.startswith("You are a data extraction assistant"):
        return "extract"
    if "Reply with only the language name" in prompt:
        return "detect_language"
    if prompt.startswith("Translate the reply"):
        return "translate"
    if prompt.startswith("Rewrite the reply"):
        return "shorten"
    return "reply"


class BaselineSystem:
    name = "baseline"
    retrieval = "baseline.py keyword overlap, its own top 5 chunks"

    def __init__(self, mock: bool):
        load_dotenv()  # baseline.py reads os.environ only; README tells you to fill .env
        self.notes: list[str] = []
        if not mock and _is_groq() and os.environ.get("PROVIDER", "").lower() in ("", "groq"):
            # baseline.py knows OpenAI and Anthropic. Groq is OpenAI-compatible, so it
            # runs unmodified via OPENAI_BASE_URL, with OPENAI_MODEL (which baseline.py
            # already reads) set to the large model standing in for its hardcoded gpt-4o.
            configure_groq()
            os.environ.setdefault("OPENAI_MODEL", BASELINE_MODELS["groq"])
            os.environ["PROVIDER"] = "openai"
            self.notes.append(f"baseline run on Groq via OPENAI_BASE_URL with OPENAI_MODEL={os.environ['OPENAI_MODEL']} "
                              "(stand-in for its hardcoded gpt-4o); baseline.py unchanged")
        import baseline as B

        self.B = B
        self.provider = B.Provider(mock=mock)
        self.model = self.provider.model
        t0 = time.perf_counter()
        self.kb = B.load_kb()
        self.index_build_s = time.perf_counter() - t0
        self._calls: list[CallRecord] = []
        self._contexts: list[list[str]] = []

        # 1. capture the retrieved context the reply prompt is built from
        orig_retrieve = B.retrieve

        def retrieve(query, kb, top_k=5):
            ctx = orig_retrieve(query, kb, top_k)
            self._contexts.append(ctx)
            return ctx

        B.retrieve = retrieve

        # 2. wrap Provider.complete to name the step and time it
        orig_complete = self.provider.complete

        def complete(prompt, usage, temperature=0.7):
            self._step = _baseline_step(prompt)
            self._last_usage = None
            self._queue = 0.0
            t = time.perf_counter()
            out = orig_complete(prompt, usage, temperature)
            rec = CallRecord(self._step, self.model, latency_s=round(time.perf_counter() - t - self._queue, 3),
                             queue_s=round(self._queue, 3))
            if self._last_usage:
                rec.input_tokens, rec.cached_tokens, rec.output_tokens = self._last_usage
            else:  # mock: same approximation baseline.py itself uses
                rec.input_tokens, rec.output_tokens = approx_tokens(prompt), approx_tokens(out)
            rec.cost_usd = price(rec.model, rec.input_tokens, rec.cached_tokens, 0, rec.output_tokens)
            self._calls.append(rec)
            return out

        self.provider.complete = complete

        # 3. wrap the SDK call to read real input/output tokens
        if not mock:
            if self.provider.name == "openai":
                import openai

                # retries handled here, so rate-limit waits are queue time, not latency
                self.provider._client = self.provider._client.with_options(max_retries=0)
                api = self.provider._client.chat.completions
                orig_raw = api.with_raw_response.create

                def create(**kw):
                    need = approx_tokens(json.dumps(kw.get("messages", ""), ensure_ascii=False)) + 1500
                    for attempt in range(10):
                        self._queue += RateGate.wait(kw["model"], need)
                        try:
                            raw = orig_raw(**kw)
                            break
                        except openai.RateLimitError as e:
                            if "per day" in str(e) or attempt == 9:
                                raise
                            pause = float(e.response.headers.get("retry-after") or 5)
                            time.sleep(pause)
                            self._queue += pause
                    RateGate.update(kw["model"], raw.headers)
                    resp = raw.parse()
                    u = resp.usage
                    cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
                    self._last_usage = (u.prompt_tokens - cached, cached, u.completion_tokens)
                    return resp
            else:
                import anthropic

                api = self.provider._client.messages
                orig = api.create

                def create(**kw):
                    # baseline.py hardcodes temperature=0.7. The current anthropic SDK has
                    # no such argument (TypeError before any request is sent) and current
                    # Claude models reject non-default values with a 400. Either way the
                    # unmodified baseline cannot run on Anthropic; drop the argument, say so.
                    try:
                        resp = orig(**kw)
                    except (TypeError, anthropic.BadRequestError) as e:
                        if "temperature" not in str(e) or "temperature" not in kw:
                            raise
                        kw.pop("temperature")
                        note = (f"baseline.py passes temperature=0.7, which this anthropic SDK/model rejects "
                                f"({type(e).__name__}); the adapter re-sends without it")
                        if note not in self.notes:
                            self.notes.append(note)
                        resp = orig(**kw)
                    u = resp.usage
                    self._last_usage = (u.input_tokens, u.cache_read_input_tokens or 0, u.output_tokens)
                    return resp

            api.create = create

    def run(self, rec: dict) -> dict:
        self._calls, self._contexts = [], []
        conv = self.B.Conversation(history=list(rec.get("history") or []))
        t0 = time.perf_counter()
        out = self.B.handle_message(self.provider, self.kb, conv, rec["message"])
        latency = time.perf_counter() - t0
        ctx = self._contexts[-1] if self._contexts else []
        return {
            "reply": out["reply"],
            "status": None,  # the baseline has no notion of "I don't know"
            "path": "answer",
            "lead_fields": out["lead_fields"],
            "reply_language": out["detected_language"],
            "retrieved": [c.split("\n", 1)[0].strip("[]") for c in ctx],
            "context": "\n\n".join(ctx) or "(no documents matched)",
            "guard_flags": [],
            "calls": [c.to_dict() for c in self._calls],
            "provider_calls": len(self._calls),
            "timings_s": {},
            "queue_s": round(sum(c.queue_s for c in self._calls), 3),
            "latency_s": round(latency - sum(c.queue_s for c in self._calls), 4),
            "baseline_reported_tokens": out["total_tokens"],
        }
