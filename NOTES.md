# NOTES

**Run everything:** `pip install -r requirements.txt`, put a key in `.env`, then
`python -m harness.run --all` (baseline + engine + `results/COMPARISON.md`).
Free/offline: `python -m pytest -q`, `python -m harness.labels` (label audit),
`python -m harness.retrieval_eval`, `python -m harness.run --all --mock --no-judge`.
Judge check: `python -m harness.validate_judge`. Reports: `results/*_report.md`.

> ⟨LIVE⟩ marks numbers that come from the paid runs and are filled from `results/`.

## 1. What I built and why

One provider call per question, zero for messages without one. The baseline makes
4–5 calls: extract (model, T=0.7), reply, detect language, translate, shorten.

| step | baseline | engine | why no model |
|---|---|---|---|
| lead extraction | model | regex + validation | closed formats; a wrong phone costs more than a missing one |
| language / script | model | letter counts + marker words | the script is in the bytes |
| translate | model | — | the answer call replies in the target script directly |
| shorten | model | — | length set in the prompt and `max_tokens` |
| retrieval | keyword overlap | BM25 + Nepali lexicon | see §3 |
| no-question messages | model | template | nothing to answer |
| honesty | — | numeric guard | every price and clock time in a reply must trace to the context |

Result: **0.90 calls/message** (54 answer calls, 6 template replies) vs ⟨LIVE⟩ for the
baseline; cost ⟨LIVE⟩ vs ⟨LIVE⟩ per message. Index build: ~4 ms, 0 provider calls,
re-run on every KB upload.

## 2. What I deliberately did not use a model for, with numbers

- **Leads.** Deterministic extraction matches every lead label in the set except c009,
  which is a label error (§5). 19 extra probes not in the eval set (emoji separators,
  `+977`, digits spelled in romanised Nepali, "order id 98…", the business's own number,
  "I'm looking…") all pass (`tests/`). The baseline's model extraction: ⟨LIVE⟩ precision /
  ⟨LIVE⟩ wrong phones.
- **Routing.** The no-question path catches 6/6 `kb_answerable=null` items and none of the
  other 54. It is conservative on purpose: any `?`, question word or topic word goes to the
  model, because a wrong template loses an answer while a wrong model call costs ~$0.0001.
- **Script.** Deterministic script detection; script match ⟨LIVE⟩ vs baseline ⟨LIVE⟩.
- **Brevity.** No rewrite call; reply length ⟨LIVE⟩.
- **Honesty guard.** Before a reply goes out, every number must appear in the context, or
  be arithmetic whose operands the reply itself states ("8,500 plus 500, so 9,000"). Clock
  times are matched as whole units. On the 40 human reference answers it raises **0 false
  alarms**. On the same answers with one number changed it catches **17/23**. My first
  version allowed any sum of any two KB numbers and caught only 6/23, because "Basic 4,300"
  passes as 3,500 + 800. A code review caught that. The 6 it still misses move a time to
  another time that exists in the context (yoga 7:00 → 9:00). A bag-of-numbers check can't
  bind a number to its entity, so it is a screen and the judge is the measurement.

## 3. Retrieval and multilingual handling

Section-level BM25 over the **English** KB only: every number in each Nepali doc is also
in its English twin (`python -m harness.labels` checks this), and Devanagari costs
~3× the tokens. A Nepali→English lexicon, read off the KB's own Nepali translations,
expands queries.

| recall of labelled docs, k=5 | en | ne_deva | ne_latin | all | ctx tokens |
|---|---|---|---|---|---|
| no expansion, eval set | 0.93 | **0.00** | 0.90 | 0.65 | ~430 |
| + expansion, eval set | 0.91 | 1.00 | 1.00 | 0.97 | ~610 |
| + expansion, **held-out** | 0.92 | **0.83** | 1.00 | 0.92 | ~500 |
| whole KB in prompt | 1 | 1 | 1 | 1 | ~4,000 |

I wrote the lexicon after reading the eval set, so the 0.97 overstates it. The 36 held-out
queries were written with new vocabulary and committed before their first run (see
`git log`), and I did not tune on them. Devanagari drops to 0.83 there. The fix is
transliteration plus a bigger lexicon, or a whole-KB prompt (below), not more hand entries.

Whole KB vs retrieval: ⟨LIVE⟩ (both modes are run through the same harness; the one
with better groundedness/correctness per dollar is the default).

## 4. Measurement

- **Groundedness**, two independent signals. (a) An LLM judge (⟨judge model⟩, a different
  and larger model than the engine) splits each reply into atomic claims and marks each
  supported / unsupported / contradicted **against the exact context that system's
  generator saw**. (b) The deterministic guard above, used as a metric. It is a loose screen
  (17/23 sensitivity), not proof that numbers are right.
- **The judge is validated before use** (`harness/validate_judge.py`) on ~135 cases whose
  verdict is known by construction: reference answers vs their cited docs (should pass),
  the same answers with one KB number changed or one invented sentence appended (should
  fail), canned refusals and acks (type labels), and the original flawed labels.
  Specificity ⟨LIVE⟩, sensitivity ⟨LIVE⟩, type accuracy ⟨LIVE⟩.
- **Refusal** is scored separately on `false` (should refuse), `true` (should not) and
  `null` (nothing to refuse), with reply type taken from the judge for both systems,
  not from the engine's own flag.
- **Cost** is a line item per call (step, model, uncached/cached/written/output tokens).
  The baseline is wrapped at the SDK boundary, so its code is unchanged but each step is
  priced separately. Judge cost is reported separately as eval overhead and cached by hash.
- Every report scores against corrected labels and repeats the label-only metrics on the
  originals, so the corrections can't quietly flatter the result.

## 5. Flaws in the labelled data

Found by `python -m harness.labels` (mechanical rules, no model) and by reading:
- **c041**: reference says Plus is **NPR 4,500**; both price docs say 5,200. The audit flags
  it as "derivable only as 1,000 + 3,500". That is also a lesson: allowing arithmetic in a
  number check can launder an error, so derived numbers go to a human.
- **c059**: reference says all five days of Dashain are closed; kb/03 says only the first day,
  with Sunday hours on other holidays. The customer had it right and the label "corrects" them.
- **c030**: marked answerable, with an invented reference ("42 days left") and no source doc.
  Scoring against it rewards hallucination. Re-labelled as a refusal item.
- **c009**: an order id labelled as a phone. It fails the business's own 97/98 rule.
- c016 (minor): reference cites the registration fee but `kb_doc_ids` omits doc 04.

All corrections, with reasons, are in `label_corrections.json`.

## 6. Requirements I'd push back on

- *"Normalise phones to 10 digits"* conflicts with `business_profile.json`, which accepts
  01-xxxxxxx landlines (9 digits). I accept both.
- *Script match* passes an English reply to a romanised-Nepali question (both "latin"). That
  metric can't see the failure that matters most for ne_latin users.
- *Calls per message* is a proxy. One call with a 4k-token prompt can cost more than two
  small ones; I report dollars per step as well.
- The baseline does not run on Anthropic as shipped: the installed SDK has no `temperature`
  argument and current Claude models reject 0.7. The adapter drops it and says so in the report.

## 7. Where this breaks

- Lexicon coverage (held-out Devanagari 0.83); unseen dialect spellings.
- Names without a trigger phrase ("ma Ram ho") are missed: precision over recall.
- Single-message lead state; a real conversation needs merging across turns.
- The numeric guard can't bind numbers to entities: a real time or price in the wrong place
  passes (6/23 perturbations). c041's 4,500 would pass if the reply also said 3,500 and 1,000.
- Routing keyword lists are hand-made, and English and Nepali coverage is uneven.

## 8. With another week

Transliteration-normalised lexicon learned from the Nepali docs; a few hundred real
transcripts as a second eval set; human double-labelling of 50 judge verdicts to report
judge-vs-human agreement (κ); conversation-level lead state; prompt-cache the KB and
re-measure the whole-KB crossover as the tenant's KB grows.
