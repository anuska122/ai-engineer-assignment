"""Numeric guard evaluation. No model calls, runs in under a second.

    python -m harness.guard_eval

Uses the judge-validation cases built by harness/validate_judge.py (no judge is
called): the human reference answers against their cited docs ("clean": the guard
should stay silent) and the same answers with one KB number changed
("num_perturb": the guard should fire). Writes results/guard_eval.md.
"""

from __future__ import annotations

from pathlib import Path

from pulse.engine import unsupported_numbers

from .validate_judge import build_cases

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    cases = build_cases()
    clean = [c for c in cases if c["kind"] == "clean"]
    pert = [c for c in cases if c["kind"] == "num_perturb"]
    fa = [c["id"] for c in clean if unsupported_numbers(c["reply"], c["context"] + "\n" + c["message"])]
    missed = [c for c in pert if not unsupported_numbers(c["reply"], c["context"] + "\n" + c["message"])]
    lines = [
        "# Numeric guard evaluation (no model calls)\n",
        "| | result |", "|---|---|",
        f"| false alarms on clean reference answers | {len(fa)}/{len(clean)} {fa or ''} |",
        f"| one-number perturbations caught | {len(pert) - len(missed)}/{len(pert)} |",
        "\nMissed perturbations (the changed number exists elsewhere in the context, so a",
        "bag-of-numbers check cannot see that it is attached to the wrong thing):\n",
    ]
    lines += [f"- {c['id']}: {c['reply'][:160]}" for c in missed]
    text = "\n".join(lines) + "\n"
    (ROOT / "results" / "guard_eval.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
