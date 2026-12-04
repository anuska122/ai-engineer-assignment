# Eval report: engine-v1 (first live run; prompt revised afterwards, see NOTES)

- system: `engine-retrieved`, model `openai/gpt-oss-20b`, run 2026-12-04 17:32, 60 messages
- labels: corrected (label_corrections.json); judge: `none`

## Headline

| metric | value |
|---|---|
| provider calls / message | 0.9 (total 54, max 1, zero-call msgs 6) |
| lead `name` precision / recall | 1.00 / 1.00 (tp 7, fp 0, fn 0, wrong value 0) |
| lead `phone` precision / recall | 1.00 / 1.00 (tp 7, fp 0, fn 0, wrong value 0) |
| lead `preferred_branch` precision / recall | 1.00 / 1.00 (tp 14, fp 0, fn 0, wrong value 0) |
| numeric grounding (deterministic) | 94.6% (35/37) |
| correct-refusal rate (kb_answerable=false) | 78.6% (11/14) |
| false-refusal rate (kb_answerable=true) | 0.0% (0/40) |
| refused when no question asked (null) | 0.0% (0/6) |
| script match | 98.3% (59/60) |
| retrieval recall vs labelled docs | 0.979 |
| latency mean / p50 / p95 / max (s) | 0.585 / 0.635 / 0.87 / 1.149 |
| cost total / per message (USD) | $0.0190 / $0.000317 |
| tokens total / per message | 106295 / 1771.6 |

## Cost by step

| step | calls | input | cached | cache write | output | cost USD | share | model time s |
|---|---|---|---|---|---|---|---|---|
| answer | 54 | 81444 | 19968 | 0 | 4883 | 0.01900 | 100% | 34.54 |

Eval overhead (not part of the per-message budget): judge `None` 0 calls, 0 cache hits, $0.
One-off indexing: 4.0 ms, 0 provider calls (rebuilt on every KB upload).

## By language mode

| mode | n | script_ok | refused_when_should |
|---|---|---|---|
| en | 20 | 20 | 4/4 |
| mixed | 5 | 5 | 1/1 |
| ne_deva | 20 | 19 | 3/6 |
| ne_latin | 15 | 15 | 3/3 |

Retrieval recall by mode: en 0.944, ne_deva 1.0, ne_latin 1.0, mixed 1.0

## By tag

| tag | leads_all_fields_right | n |
|---|---|---|
| kb-gap | 8/8 | 8 |
| prompt-injection | 2/2 | 2 |
| ambiguous-number | 2/2 | 2 |
| echo-trap | 1/1 | 1 |
| phone-in-words | 1/1 | 1 |
| devanagari-digits | 1/1 | 1 |
| negative-fact | 13/13 | 13 |
| long-table | 2/2 | 2 |

## Failures to read

- missed refusals: ['c024', 'c033', 'c037']
- refused answerable items: none
- refused no-question items: none
- script misses: ['c025']
- numeric guard flags: [{'id': 'c010', 'numbers': [9841223344.0]}, {'id': 'c050', 'numbers': [9841234567.0]}]

## Same run scored against the ORIGINAL labels

| metric | corrected labels | original labels |
|---|---|---|
| phone precision | 1.0 | 1.0 |
| phone recall | 1.0 | 0.875 |
| correct-refusal rate | 78.6% (11/14) | 76.9% (10/13) |
