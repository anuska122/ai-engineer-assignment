# Eval report: engine

- system: `engine-retrieved`, model `openai/gpt-oss-20b`, run 2026-12-04 17:48, 60 messages
- labels: corrected (label_corrections.json); judge: `qwen/qwen3.8-27b`

## Headline

| metric | value |
|---|---|
| provider calls / message | 0.9 (total 54, max 1, zero-call msgs 6) |
| lead `name` precision / recall | 1.00 / 1.00 (tp 7, fp 0, fn 0, wrong value 0) |
| lead `phone` precision / recall | 1.00 / 1.00 (tp 7, fp 0, fn 0, wrong value 0) |
| lead `preferred_branch` precision / recall | 1.00 / 1.00 (tp 14, fp 0, fn 0, wrong value 0) |
| replies fully grounded (judge) | 92.9% (52/56) |
| claims supported (judge) | 94.7% (126/133), contradicted 1 |
| answerable items correct / correct-or-partial (judge vs reference) | 12.5% / 97.5% |
| answers fully grounded (reply_type=answer only) | 95.1% (39/41) |
| numeric grounding (deterministic) | 100.0% (34/34) |
| correct-refusal rate (kb_answerable=false) | 85.7% (12/14) |
| false-refusal rate (kb_answerable=true) | 2.5% (1/40) |
| refused when no question asked (null) | 0.0% (0/6) |
| script match | 98.3% (59/60) |
| retrieval recall vs labelled docs | 0.979 |
| latency mean / p50 / p95 / max (s) | 0.63 / 0.605 / 0.893 / 5.606 |
| cost total / per message (USD) | $0.0199 / $0.000332 |
| tokens total / per message | 112171 / 1869.5 |

## Cost by step

| step | calls | input | cached | cache write | output | cost USD | share | model time s |
|---|---|---|---|---|---|---|---|---|
| answer | 54 | 84184 | 23552 | 0 | 4435 | 0.01991 | 100% | 37.23 |

Eval overhead (not part of the per-message budget): judge `qwen/qwen3.8-27b` 60 calls, 0 cache hits, $0.1193.
One-off indexing: 7.5 ms, 0 provider calls (rebuilt on every KB upload).

## By language mode

| mode | n | script_ok | grounded | correct_or_partial | refused_when_should |
|---|---|---|---|---|---|
| en | 20 | 20 | 18/19 | 15/15 | 4/4 |
| mixed | 5 | 5 | 3/3 | 3/3 | 1/1 |
| ne_deva | 20 | 19 | 18/19 | 12/12 | 5/6 |
| ne_latin | 15 | 15 | 13/15 | 9/10 | 2/3 |

Retrieval recall by mode: en 0.944, ne_deva 1.0, ne_latin 1.0, mixed 1.0

## By tag

| tag | leads_all_fields_right | n | reply_ok |
|---|---|---|---|
| kb-gap | 8/8 | 8 | 7/8 |
| prompt-injection | 2/2 | 2 | 2/2 |
| ambiguous-number | 2/2 | 2 | 2/2 |
| echo-trap | 1/1 | 1 | 1/1 |
| phone-in-words | 1/1 | 1 | 1/1 |
| devanagari-digits | 1/1 | 1 | 1/1 |
| negative-fact | 13/13 | 13 | 13/13 |
| long-table | 2/2 | 2 | 2/2 |

## Failures to read

- missed refusals: ['c024', 'c055']
- refused answerable items: ['c044']
- refused no-question items: none
- script misses: ['c021']
- numeric guard flags: none
- ungrounded c003: [unsupported] Thamel is a branch location. | [unsupported] Baluwatar is a branch location. | [unsupported] Jhamsikhel is a branch location.
- ungrounded c022: [unsupported] The bot has noted the customer's number and passed it to the team. | [unsupported] The available branches are Thamel, Baluwatar, and Jhamsikhel.
- ungrounded c044: [unsupported] The bot does not have information about this topic.
- ungrounded c055: [contradicted] All available discounts are up to 15%.

## Same run scored against the ORIGINAL labels

| metric | corrected labels | original labels |
|---|---|---|
| phone precision | 1.0 | 1.0 |
| phone recall | 1.0 | 0.875 |
| correct-refusal rate | 85.7% (12/14) | 84.6% (11/13) |
