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
    "mock": (0.0, 0.0, 0.0, 0.0),
}

DEFAULT_MODELS = {
    # engine model, judge model
    "anthropic": ("claude-haiku-5-5", "claude-sonnet-5-5"),
    "openai": ("gpt-4.1-mini", "gpt-4.1"),
}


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


def pick_provider() -> str:
    requested = os.environ.get("PROVIDER", "").strip().lower()
    if requested in ("openai", "anthropic"):
        return requested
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
    latency_s: float = 0.0
    cost_usd: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def price(model: str, inp: int, cached: int, write: int, out: int) -> float:
    key = next((k for k in PRICES if model.startswith(k)), None)
    if key is None:
        return float("nan")
    pi, pc, pw, po = PRICES[key]
    return (inp * pi + cached * pc + write * pw + out * po) / 1_000_000


def approx_tokens(text: str) -> int:
    # Devanagari tokenises at roughly 1 token per 1.5 chars, Latin at ~1 per 4.
    deva = len(re.findall(r"[ऀ-ॿ]", text))
    return max(1, int(deva / 1.5 + (len(text) - deva) / 4))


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
            self._client = OpenAI()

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
            resp = self._client.chat.completions.create(**kwargs)
            text = (resp.choices[0].message.content or "").strip()
            u = resp.usage
            cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
            rec = CallRecord(step, self.model, u.prompt_tokens - cached, cached, 0, u.completion_tokens)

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
