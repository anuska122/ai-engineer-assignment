# NOTES

## Summary

- **One model call at most** per message (0.90 on average), versus 4–5 in the baseline.
- **Plain code** handles leads, language detection, routing and a numeric honesty check.
- **6.7× cheaper** per message (3.4× from the architecture alone) and **about 10× faster**.
- **Fully grounded replies** rise from 57% to 93%, and wrong answers fall from 11 to 1 of 40.
- **Phone precision** rises from 0.88 to 1.00.
- **The judge was validated** before I trusted it, and I found **four problems** in the
  labelled data.

## Where to look

| path | what's there |
|---|---|
| `results/COMPARISON.md` | start here: baseline vs engine from the same harness |
| `pulse/` | the engine |
| `harness/` | the eval |
| `label_corrections.json` | each label fix, with its reason |
| `tests/` | 47 free tests, run in CI |

## How to run

Full eval (the committed numbers come from Groq; put `GROQ_API_KEY` in `.env`):

```bash
pip install -r requirements.txt
python -m harness.run --all
```

Free checks, no key needed:

```bash
python -m pytest -q
python -m harness.labels
python -m harness.guard_eval
python -m harness.retrieval_eval
python -m harness.run --all --mock --no-judge
```

## 1. Results (60 messages, corrected labels)

| | baseline | engine |
|---|---|---|
| model calls per message | 4.58 | **0.90** |
| cost per 1,000 messages | $2.23 ($1.14 at the engine's model price) | **$0.33** |
| latency mean / p95 (s, rate-limit waits excluded) | 6.83 / 10.84 | **0.63 / 0.89** |
| phone precision / recall | 0.88 / 1.00 (accepted `1234567890`) | **1.00 / 1.00** |
| numbers traced to sources | 32/43 | 34/34 (the guard enforces this) |
| reply in the customer's script | 40/60 (5 empty replies) | **59/60** |
| retrieval recall | 0.73 | **0.98** |
| replies fully grounded (judge) | 29/51; 13 contradicted claims in 355 | **52/56; 1 contradicted claim in 133** |
| refusals correct / false | 7/14 / 6/40 | **12/14 / 1/40** |
| answers correct / partial / incorrect | 13 / 15 / 11 of 40 (+1 empty) | 5 / 34 / **1** of 40 |

**How to read these numbers:**
- **The saving is mostly architecture, not model choice.** The baseline runs unmodified on
  `gpt-oss-120b` (standing in for its gpt-4o); the engine uses `gpt-oss-20b`. Repriced at
  the same 20b price, the baseline still costs 3.4× more.
- **The baseline's extra steps also cost it quality.** Five of its replies came back empty,
  because its `shorten` step spent the whole output budget on reasoning. That one step is
  37% of its cost.
- **Answers are short on purpose.** 39 of 40 are correct or partially complete, with 1
  wrong. A 60-word cap leaves out secondary facts like the registration fee. A longer-answer
  prompt added contradictions, so I chose grounded over exhaustive.
- **Answer quality is in-sample; retrieval is not.** I tuned the prompt once on these 60
  messages (it was turning "the KB doesn't say" into "we don't have that"), and the routing
  keyword list includes words from them. Retrieval, where most of the tuning happened, is
  also scored on two held-out sets written before each change (§3).
- **The baseline invents details.** Its unsupported claims include phone numbers and emails
  that appear nowhere in the KB (c012, c029, c035, c059) and a wrong Premium price (c002,
  c019). Its `translate` and `shorten` steps rewrite text without seeing the sources.
- **It is fully correct more often (13 vs 5) because its replies are about twice as long**
  (37 words vs 17). It is also wrong 11 times to my 1. For a support bot, a short right answer beats a complete wrong one.

## 2. What I chose not to use a model for

The baseline uses a model for five jobs. I kept the model for one, writing the answer, and
replaced the other four with plain code. Here is how I know each replacement works.

| job | baseline | mine | how I know it works |
|---|---|---|---|
| find name, phone, branch | model call | pattern rules from `business_profile.json` | Every lead in the eval set is right (precision and recall 1.00). It also passes 19 tricky cases the eval set doesn't have, like emoji between digits and an order id that looks like a phone (`tests/`). |
| detect the language | model call | count Nepali vs English letters | Right script on 59/60 replies, against 40/60 for the baseline. |
| translate and shorten | 2 model calls (57% of its cost) | removed | The one call writes the answer in the right language and at the right length to begin with. |
| reply to "thanks" or "here's my number" | model call | ready-made reply | Used on all 6 such messages and on none of the other 54. |
| stop invented prices or times | nothing | number check before sending | It never blocked a correct reference answer (0/40). It caught 17 of 23 answers where I changed one number (`results/guard_eval.md`). |

Two of these needed extra care. For phones, a wrong number is worse than none, so the rules
ignore numbers after words like "order" or "receipt", the gym's own numbers, and numbers the
bot itself said earlier. For the number check, a calculated number is allowed only if the
reply shows its working ("8,500 plus 500, so 9,000"). It can't tell which item a number
belongs to, so it is a safety net. The judge is the real measurement.

**Why one call when two are allowed?** Two is a ceiling, not a target. The only place a
second call would earn its cost is rewriting awkward questions before retrieval. That's the
first thing I'd test next.

## 3. Retrieval and the three languages

The Nepali documents translate English ones, and `harness.labels` checks every number
matches. Devanagari also costs about 3× the tokens. So I index only English, and the model
writes the Nepali reply. The bot gets the top 4 whole documents. Section chunks split the
price tables in `kb/04`, and the bot refused a price it had. A Nepali→English word list built
from the KB's own Nepali documents took Devanagari recall from 0.00 to 1.00.

| recall, top 4 documents | eval set (40) | held-out 1 (36) | held-out 2, paraphrases (24) |
|---|---|---|---|
| **keywords + word list (default)** | 0.98 | 0.92 | 0.71 |
| hybrid, `RETRIEVAL_DENSE=1` | 0.98 | **1.00** | **0.83** |

I wrote the word list after reading the eval set, so 0.98 flatters it. That's why I wrote
two held-out sets, each committed before the change it tests (see `git log`). The second
showed keyword search missing paraphrases: "hand my membership over" vs "transfer". Hybrid
mode fills one slot from a small local embedding model (`potion-multilingual-128M`, CPU, no
API). I chose it on the first two columns; I also compared four options on held-out 2, so
that set is untuned rather than unseen. It is off by default only because its full run
didn't fit the free quota before the deadline.

## 4. Can you trust these numbers?

- **Judge.** `qwen3.8-27b`, a different family from both bots, checks each claim against the
  documents that bot retrieved. I first tested it on 48 cases with known answers
  (`results/judge_validation.md`). It passed 12/12 correct answers and caught 20/20 answers
  with a changed number or invented sentence. Reply type was 48/48, and it flagged all three
  bad labels. 48 is small: 20/20 only shows sensitivity is above about 0.83. On real replies
  it is strict. It never sees the branch list in the system prompt, so it marked c003 and
  the template c022 as unsupported. Malformed judge output is retried, not scored.
- **Number tracing** uses identical sources for both systems, including the gym's published
  numbers, and reads "+977 980 112 2334" as one phone. It still flags some correct
  calculated times, so the baseline's 32/43 is a lower bound.
- **Refusals** are scored separately for unanswerable, answerable and no-question messages.
  The judge decides what counts as a refusal, not the engine.
- **Cost** is recorded per call. I wrapped the baseline at the SDK level, so its code is
  untouched but each step is priced. Rate-limit waits are excluded from latency.

## 5. Problems in the data, and requirements I'd question

Found by `python -m harness.labels` and by reading. The judge independently flagged the
three wrong reference answers (c041, c059, c030).
- **c041 (likely the deliberate one).** The reference says Plus costs NPR 4,500; both price
  documents say 5,200. My audit could only explain 4,500 as 3,500 + 1,000, a reminder that a
  check allowing arithmetic can hide an error.
- **c059.** The reference says all of Dashain is closed; `kb/03` says only the first day.
- **c030.** Marked answerable, with an invented reference ("42 days left") and no source.
- **c009.** An order id labelled as a phone; it fails the 97/98 rule.
- **Data conflict.** `business_profile.json` says landline hours are "Sun-Fri"; `kb/25`
  says "Monday to Friday". The bot follows the KB.

Each report also scores against the original labels. Requirements I'd question:
- "10-digit phones" contradicts the profile's 9-digit landlines.
- Script match can't tell English from romanized Nepali. My engine answered c041 and c047
  in English, so the true figure is 13/15.
- Calls per message is only a rough proxy for cost.

## 6. Limits and next steps

**Where it breaks.** Keyword retrieval misses paraphrases (0.71 on held-out 2); hybrid
retrieval already lifts that to 0.83. The 20b model occasionally misreads an uncommon Nepali
word ("aaitabar", c044) and once turned a knowledge gap into a "no" (c024). Leads are read
per message and names need a trigger phrase. That is precision over recall, by design.

**With another week.** Make hybrid the default after an end-to-end run. Add a
question-rewrite call that fires only when retrieval is unsure, and keep it only if it beats
0.83. Re-run the baseline on the 20b model for a pure architecture comparison. Validate the
judge against human labels on real replies.
