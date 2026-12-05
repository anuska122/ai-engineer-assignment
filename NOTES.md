# NOTES

**At a glance.** One model call per question instead of 4–5. Lead capture, language
detection, routing and an honesty check are plain code. The result is 6.7× cheaper, 10×
faster, and 1.00 phone precision, with a validated judge measuring groundedness. Four flaws
in the labels were found and corrected openly.

| where | what |
|---|---|
| `pulse/` | the engine: `engine.py` (the one call, prompt, guard), `leads.py`, `text.py` (script), `retrieval.py`, `lexicon.py`, `llm.py` (per-call cost records) |
| `harness/` | the eval: `run.py` (one command), `metrics.py`, `judge.py` + `validate_judge.py`, `labels.py` (label audit), `retrieval_eval.py`, held-out query sets |
| `results/` | `COMPARISON.md` (start here), `*_report.md` per system, raw `*_outputs.jsonl`, `judge_validation.md`, `retrieval_eval.md` |
| `label_corrections.json` | each label fix, with its reason |
| `tests/` | 45 tests: every step that replaced a model call, retrieval, judge output checks |

**Run the eval:** `pip install -r requirements.txt`, put a key in `.env`, then
`python -m harness.run --all`. That runs the baseline and the engine through one harness and
writes `results/COMPARISON.md`. Free, offline, and in CI: `python -m pytest -q`,
`python -m harness.labels`, `python -m harness.retrieval_eval`, `python -m harness.run --all --mock --no-judge`.
Judge check: `python -m harness.validate_judge`.

## 1. Results (same harness, same 60 messages, corrected labels)

| | baseline | engine |
|---|---|---|
| provider calls / message | 4.58 | **0.90** (max 1; 6 messages use 0) |
| cost / 1,000 messages | $2.23 | **$0.33** (6.7× less) |
| latency mean / p95 (s, rate-limit queueing excluded) | 6.83 / 10.84 | **0.63 / 0.89** |
| phone precision / recall | 0.88 / 1.00 (accepted `1234567890`) | **1.00 / 1.00** |
| numeric grounding (deterministic) | 29/43 | **34/34** |
| script match | 40/60 | **59/60** |
| retrieval recall | 0.73 | **0.98** |
| replies fully grounded (judge) | not judged (see §4) | 52/56; 1 contradicted claim in 133 |
| correct-refusal / false-refusal | not judged | 12/14 / 1/40 |

Free Groq tier: the engine runs `gpt-oss-20b`; the **unmodified** baseline runs `gpt-oss-120b`
via `OPENAI_BASE_URL`, standing in for its gpt-4o; the judge is `qwen3.8-27b`, a different
family. Name and branch are 1.00/1.00 for both.

## 2. What I deliberately did not use a model for

I measured before I optimized: the baseline's per-step cost, the label audit and retrieval
recall all came before any engine code. The baseline spends 57% of its cost on two steps that
exist only because the reply arrives in the wrong form: `shorten` (37%) and `translate` (20%).

| step | baseline | engine | evidence |
|---|---|---|---|
| lead extraction | model, T=0.7 | regex + `business_profile.json` rules | P/R 1.00 on all fields. 19 unseen probes pass: emoji separators, `+977`, spelled-out romanized digits, order ids, the business's own number, the bot's number echoed back |
| language / script | model | letter counts + marker words | 59/60 vs 40/60 |
| translate, shorten | 2 calls | none | one call answers in the target script, with length set in the prompt |
| no-question messages | model | template | routes 6/6 `kb_answerable=null`, 0 of the other 54 |
| honesty | — | numeric guard | 0 false alarms on 40 references; catches 17/23 one-number perturbations |

**The guard.** Every price and clock time must appear in the context, or be arithmetic whose
operands the reply states. A first version allowing any sum of two KB numbers caught only
6/23: "Basic 4,300" passed as 3,500 + 800. It can't bind a number to its entity, so it is a
screen. The judge is the measurement.

**Why 1 call when 2 are allowed.** The budget is a ceiling, not a target. A second call
would pay off only in rewriting paraphrased queries before retrieval (§3). That is the
first thing I'd test, firing it only when retrieval is unsure.

## 3. Retrieval and multilingual handling

Every number in a Nepali doc is also in its English twin (`harness.labels` checks this), and
Devanagari costs about 3× the tokens. So only the English KB is indexed, and the model
answers in Nepali itself. Context is whole documents, top 4: section chunks split the price
tables in `kb/04`, and the bot refused a Premium price it had. BM25 plus a Nepali→English
lexicon, read off the KB's own Nepali docs, took eval-set Devanagari recall from 0.00 to 1.00.

| recall of labelled docs, top 4 | eval (40) | held-out 1 (36) | held-out 2, paraphrases (24) |
|---|---|---|---|
| **BM25 + lexicon (engine default)** | 0.98 | 0.92 | 0.71 |
| hybrid, `RETRIEVAL_DENSE=1` | 0.98 | **1.00** | **0.83** |
| whole KB in prompt (~4k tokens vs ~1.1k) | 1.00 | 1.00 | 1.00 |

The lexicon was written after reading the eval set, so 0.98 flatters it. Both held-out sets
were committed **before** the change they test (see `git log`). Held-out 2 exposed a
paraphrase gap ("hand my membership over" vs "transfer"). The hybrid mode answers it: one of
four slots is filled by a local static embedding model (`potion-multilingual-128M`, CPU,
0.1 ms per query, no API call) at the same context size. I chose it on the first two columns
only, though four candidates were also scored on held-out 2, so that set is untuned, not
unseen. It is opt-in because its end-to-end run didn't fit the free quota before the deadline.

## 4. Measurement: can you trust these numbers?

- **Groundedness.** The judge splits each reply into atomic claims and marks each supported,
  unsupported or contradicted against **the exact context that system's generator saw**.
  The numeric guard is a second, deterministic signal that needs no judge.
- **The judge was validated before use** (`results/judge_validation.md`). I ran 48 cases,
  stratified from 135, whose verdict is known by construction:
  - clean references: 12/12 judged grounded
  - one number changed or one sentence invented: 20/20 caught
  - reply type: 48/48; correctness: 26/26
  - the 3 bad labels: all flagged

  20/20 only bounds sensitivity at about ≥0.83 (95%). Malformed judge output (a repetition
  loop seen once in 169 verdicts) is now rejected and retried, not scored as "ungrounded".
- **The baseline is not judged.** The free tier gives the judge about 115 verdicts a day,
  and they went to validation and the engine. `python -m harness.run --rescore baseline`
  completes it from the committed outputs. Its deterministic grounding (29/43 numbers traced)
  already shows the gap.
- **Refusal** is scored separately on `false`, `true` and `null`. Reply type comes from the
  judge, so the engine doesn't grade its own "I don't know".
- **Cost and latency.** One line item per call (step, model, tokens, USD). The baseline is
  wrapped at the SDK boundary, so its code is unchanged. Free-tier waits count as queue
  time, not latency.
- **One experiment reverted.** A prompt asking for "complete" replies (fees, conditions)
  raised strict correctness slightly but dropped fully-grounded replies from 93% to 84%
  (contradicted claims 1 → 6). The shorter prompt stays.

## 5. Flaws in the labelled data, and requirements I'd push back on

Found by `python -m harness.labels` (mechanical, no model) and by reading. The judge later
flagged the same items independently.
- **c041 (I believe the deliberate one):** the reference says Plus is NPR 4,500; both price
  docs say 5,200. The audit flags it as derivable only as 3,500 + 1,000. That is exactly how
  "allow arithmetic" launders an error.
- **c059:** the reference says all five days of Dashain are closed; `kb/03` says the first day.
- **c030:** marked answerable, with an invented reference ("42 days left") and no source.
- **c009:** an order id labelled as a phone. It fails the 97/98 rule.

Corrections and reasons are in `label_corrections.json`. Every report re-scores against the
original labels too.

Requirements I'd push back on:
- "10-digit phones" contradicts the profile's 9-digit landlines.
- Script match passes an English reply to a romanized-Nepali question, since both are Latin.
- Calls/message is only a proxy for cost.

## 6. Where this breaks

- Paraphrases with BM25 (held-out 2: 0.71).
- The small model misreads some Nepali: c044 refused "aaitabar" (Sunday) with the right doc
  in context.
- Invented negatives remain: c024 says there is no diet programme, which the KB doesn't
  mention, despite the prompt rule.
- Per-message lead state; names without a trigger ("ma Ram ho") are missed.
- The guard can't bind numbers to entities.

## 7. With another week

- Run the hybrid end-to-end and make it the default if grounding holds.
- Add a gated query-rewrite call and measure it on held-out 2.
- Use real transcripts as a second eval set, and have humans double-label 50 judge verdicts
  to report agreement (κ).
- Track leads across turns.
- Prompt-cache the KB and re-measure where whole-KB context beats retrieval.
