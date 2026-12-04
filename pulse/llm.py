"""Provider wrapper that records every billed call as its own line item.

Each call returns a CallRecord: step name, model, input / cached / cache-write /
output tokens, latency and USD cost. Nothing is summed until the report.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# USD per 1M tokens: (input, cached input read, cache write, output).
# Anthropic: published list prices (cache read 0.1x, 5-minute cache write 1.25x).
# OpenAI: list prices; cached input billed at the provider's cached rate, no write premium.
# Check these against the provider's pricing page before quoting the dollar figures.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.01, 0.125, 0.50),
    "claude-sonnet-5-5": (2.00, 0.10, 2.50, 10.00),
    "claude-opus-5-5": (4.00, 0.20, 5.00, 20.00),
    "gpt-4o": (2.50, 1.25, 2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.075, 0.15, 0.60),
    "gpt-4.1": (2.00, 0.50, 2.00, 8.00),
    "gpt-4.1-mini": (0.40, 0.10, 0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.025, 0.10, 0.40),
    # Groq list prices, console.groq.com/docs/models (no cached-input price listed).
    "openai/gpt-oss-120b": (0.33, 0.33, 0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.17, 0.17, 0.36),
    "qwen/qwen3.8-27b": (0.80, 0.80, 0.80, 4.00),
    "mock": (0.0, 0.0, 0.0, 0.0),
}

GROQ_BASE_URL = "https://api.groq.com/openai/v1"

DEFAULT_MODELS = {
    # engine model, judge model
    "anthropic": ("claude-haiku-5-5", "claude-sonnet-5-5"),
    "openai": ("gpt-4.1-mini", "gpt-4.1"),
    # engine: small, cheap; judge: a different model family from both the engine
    # and the baseline, so nobody grades their own output
    "groq": ("openai/gpt-oss-20b", "qwen/qwen3.8-27b"),
}
# The baseline hardcodes a large model (gpt-4o / Sonnet). Its stand-in per provider:
BASELINE_MODELS = {"groq": "openai/gpt-oss-120b"}


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Tiny .env reader so we do not add a dependency for it."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v and k.strip() not in os.environ:
            os.environ[k.strip()] = v


def _is_groq() -> bool:
    return bool(os.environ.get("GROQ_API_KEY")) or os.environ.get("OPENAI_API_KEY", "").startswith("gsk_")


def configure_groq() -> None:
    """Groq speaks the OpenAI API. Point the OpenAI SDK at it (this also makes the
    unmodified baseline.py, which only knows OpenAI/Anthropic, run on Groq)."""
    if os.environ.get("GROQ_API_KEY") and not os.environ.get("OPENAI_API_KEY"):
        os.environ["OPENAI_API_KEY"] = os.environ["GROQ_API_KEY"]
    os.environ.setdefault("OPENAI_BASE_URL", GROQ_BASE_URL)


def pick_provider() -> str:
    requested = os.environ.get("PROVIDER", "").strip().lower()
    if requested in ("openai", "anthropic", "groq"):
        if requested == "groq":
            configure_groq()
        return requested
    if _is_groq():
        configure_groq()
        return "groq"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    sys.exit("No provider key. Put ANTHROPIC_API_KEY or OPENAI_API_KEY in .env, or use --mock.")


@dataclass
class CallRecord:
    step: str
    model: str
    input_tokens: int = 0          # uncached input
    cached_tokens: int = 0         # input served from cache
    cache_write_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0         # the successful request only
    queue_s: float = 0.0           # time spent waiting on provider rate limits (excluded from latency)
    cost_usd: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def price(model: str, inp: int, cached: int, write: int, out: int) -> float:
    # exact match, else the LONGEST matching prefix ("gpt-4o-mini" must not price as "gpt-4o")
    key = model if model in PRICES else max((k for k in PRICES if model.startswith(k)), key=len, default=None)
    if key is None:
        return float("nan")
    pi, pc, pw, po = PRICES[key]
    return (inp * pi + cached * pc + write * pw + out * po) / 1_000_000


def approx_tokens(text: str) -> int:
    # Devanagari tokenises at roughly 1 token per 1.5 chars, Latin at ~1 per 4.
    deva = len(re.findall(r"[ऀ-ॿ]", text))
    return max(1, int(deva / 1.5 + (len(text) - deva) / 4))


def _dur(v: str | None) -> float:
    """Groq reset headers look like '2.145s', '1m26.4s', '7.66ms'."""
    if not v:
        return 0.0
    total = 0.0
    for num, unit in re.findall(r"([\d.]+)(ms|h|m|s)", v):
        total += float(num) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return total


class RateGate:
    """Per-model pacing for rate-limited (free-tier) keys.

    Waits BEFORE a request when the last response said the token budget for
    this minute is too low, or when the requests-per-minute spacing is not yet
    up. The wait is returned so callers can report it as queue time, not
    latency: a rate-limit pause says nothing about how fast the system is.
    """
    state: dict[str, dict] = {}
    min_interval = float(os.environ.get("RATE_MIN_INTERVAL_S", "2.1"))  # 30 RPM

    @classmethod
    def wait(cls, model: str, need_tokens: int) -> float:
        s = cls.state.get(model)
        if not s:
            return 0.0
        now = time.time()
        until = s["last"] + cls.min_interval
        if s["tokens_left"] is not None and s["tokens_left"] < need_tokens:
            until = max(until, s["tokens_reset_at"] + 0.25)
        pause = max(0.0, until - now)
        if pause:
            time.sleep(pause)
        return pause

    @classmethod
    def update(cls, model: str, headers) -> None:
        left = headers.get("x-ratelimit-remaining-tokens")
        cls.state[model] = {
            "last": time.time(),
            "tokens_left": int(left) if left and left.isdigit() else None,
            "tokens_reset_at": time.time() + _dur(headers.get("x-ratelimit-reset-tokens")),
        }


class LLM:
    def __init__(self, model: str | None = None, mock: bool = False, role: str = "engine") -> None:
        self.mock = mock
        if mock:
            self.provider, self.model = "mock", "mock"
            return
        load_dotenv()
        self.provider = pick_provider()
        engine_default, judge_default = DEFAULT_MODELS[self.provider]
        env_key = f"{'JUDGE' if role == 'judge' else 'ENGINE'}_MODEL"
        self.model = model or os.environ.get(env_key) or (judge_default if role == "judge" else engine_default)
        if self.provider == "anthropic":
            import anthropic
            self._client = anthropic.Anthropic()
        else:
            from openai import OpenAI
            # retries are done below so rate-limit waits are counted as queue time
            self._client = OpenAI(max_retries=0 if self.provider == "groq" else 2)

    def complete(self, step: str, system: str, user: str, max_tokens: int = 400,
                 json_mode: bool = True, mock_reply: str | None = None) -> tuple[str, CallRecord]:
        t0 = time.perf_counter()
        if self.mock:
            text = mock_reply if mock_reply is not None else json.dumps({"answerable": "yes", "reply": "[mock]"})
            rec = CallRecord(step, "mock", approx_tokens(system + user), 0, 0, approx_tokens(text))
            rec.latency_s = time.perf_counter() - t0
            return text, rec

        if self.provider == "anthropic":
            kwargs = dict(
                model=self.model,
                max_tokens=max_tokens,
                # The system prompt is identical on every call, so it is the cache prefix.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "low"},
            )
            if self.model.startswith("claude-haiku"):
                kwargs["thinking"] = {"type": "disabled"}  # short grounded replies; thinking adds latency
            resp = self._client.messages.create(**kwargs)
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            u = resp.usage
            rec = CallRecord(step, self.model, u.input_tokens, u.cache_read_input_tokens or 0,
                             u.cache_creation_input_tokens or 0, u.output_tokens)
        else:
            kwargs = dict(
                model=self.model,
                max_tokens=max_tokens,
                temperature=0,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            )
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            if "gpt-oss" in self.model:
                kwargs["reasoning_effort"] = "low"   # short grounded answers do not need long reasoning
            elif self.model.startswith("qwen/"):
                kwargs["reasoning_effort"] = "none"
            queue = 0.0
            if self.provider == "groq":
                import openai
                need = approx_tokens(system + user) + max_tokens
                for attempt in range(10):
                    queue += RateGate.wait(self.model, need)
                    t0 = time.perf_counter()
                    try:
                        raw = self._client.chat.completions.with_raw_response.create(**kwargs)
                    except openai.RateLimitError as e:
                        if "per day" in str(e) or "TPD" in str(e) or attempt == 9:
                            raise  # daily quota: waiting a few seconds will not help
                        pause = float(e.response.headers.get("retry-after") or 5)
                        time.sleep(pause)
                        queue += pause
                        continue
                    RateGate.update(self.model, raw.headers)
                    resp = raw.parse()
                    break
            else:
                resp = self._client.chat.completions.create(**kwargs)
            text = (resp.choices[0].message.content or "").strip()
            u = resp.usage
            cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
            rec = CallRecord(step, self.model, u.prompt_tokens - cached, cached, 0, u.completion_tokens)
            rec.queue_s = round(queue, 3)

        rec.latency_s = round(time.perf_counter() - t0, 3)
        rec.cost_usd = price(rec.model, rec.input_tokens, rec.cached_tokens, rec.cache_write_tokens, rec.output_tokens)
        return text, rec


def parse_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group())
    except json.JSONDecodeError:
        return None
