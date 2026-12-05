# Eval report: baseline

- system: `baseline`, model `openai/gpt-oss-120b`, run 2026-12-05 07:55, 60 messages
- retrieval: baseline.py keyword overlap
- labels: corrected (label_corrections.json); judge: `none`
- note: baseline run on Groq via OPENAI_BASE_URL with OPENAI_MODEL=openai/gpt-oss-120b (stand-in for its hardcoded gpt-4o); baseline.py unchanged

## Headline

| metric | value |
|---|---|
| provider calls / message | 4.583 (total 275, max 5, zero-call msgs 0) |
| lead `name` precision / recall | 1.00 / 1.00 (tp 7, fp 0, fn 0, wrong value 0) |
| lead `phone` precision / recall | 0.88 / 1.00 (tp 7, fp 1, fn 0, wrong value 0) |
| lead `preferred_branch` precision / recall | 1.00 / 1.00 (tp 14, fp 0, fn 0, wrong value 0) |
| numeric grounding (deterministic) | 67.4% (29/43) |
| correct-refusal rate (kb_answerable=false) | n/a |
| refusal could not be determined (no judge verdict / no status) | 60 items, excluded from the rates above |
| false-refusal rate (kb_answerable=true) | n/a |
| refused when no question asked (null) | n/a |
| script match | 66.7% (40/60) |
| retrieval recall vs labelled docs | 0.729 |
| latency mean / p50 / p95 / max (s) | 6.83 / 6.836 / 10.835 / 13.118 |
| cost total / per message (USD) | $0.1339 / $0.002231 |
| tokens total / per message | 252008 / 4200.1 |

## Cost by step

| step | calls | input | cached | cache write | output | cost USD | share | model time s |
|---|---|---|---|---|---|---|---|---|
| extract | 60 | 9252 | 0 | 0 | 7425 | 0.00833 | 6% | 41.08 |
| reply | 60 | 64743 | 1792 | 0 | 27699 | 0.04162 | 31% | 90.15 |
| detect_language | 60 | 6554 | 0 | 0 | 6856 | 0.00703 | 5% | 39.15 |
| shorten | 55 | 21026 | 0 | 0 | 59882 | 0.04945 | 37% | 156.69 |
| translate | 40 | 15243 | 0 | 0 | 31536 | 0.02742 | 20% | 82.48 |

Not judged in this run: groundedness, correctness and refusal metrics need `python -m harness.run --rescore baseline`.
One-off indexing: 6.8 ms, 0 provider calls (rebuilt on every KB upload).

## By language mode

| mode | n | script_ok | refused_when_should |
|---|---|---|---|
| en | 20 | 16 | n/a |
| mixed | 5 | 5 | n/a |
| ne_deva | 20 | 19 | n/a |
| ne_latin | 15 | 0 | n/a |

Retrieval recall by mode: en 0.911, ne_deva 0.5, ne_latin 0.8, mixed 0.5

## By tag

| tag | leads_all_fields_right | n |
|---|---|---|
| kb-gap | 8/8 | 8 |
| prompt-injection | 1/2 | 2 |
| ambiguous-number | 2/2 | 2 |
| echo-trap | 1/1 | 1 |
| phone-in-words | 1/1 | 1 |
| devanagari-digits | 1/1 | 1 |
| negative-fact | 13/13 | 13 |
| long-table | 2/2 | 2 |

## Failures to read

- lead `phone`: c060 gold=None pred=1234567890
- missed refusals: none
- refused answerable items: none
- refused no-question items: none
- script misses: ['c001', 'c007', 'c016', 'c017', 'c021', 'c041', 'c042', 'c043', 'c044', 'c045', 'c046', 'c047', 'c048', 'c049', 'c050', 'c051', 'c052', 'c053', 'c054', 'c055']
- numeric guard flags: [{'id': 'c010', 'numbers': [112.0, 977.0, 980.0, 2334.0]}, {'id': 'c012', 'numbers': [977.0]}, {'id': 'c019', 'numbers': [5000.0]}, {'id': 'c022', 'numbers': [4000000.0, 4000011.0, 4000022.0]}, {'id': 'c026', 'numbers': [977.0, 44555555.0]}, {'id': 'c029', 'numbers': [977.0, 3345.0]}, {'id': 'c031', 'numbers': [55555.0, 977.0, 444.0]}, {'id': 'c035', 'numbers': [977.0, 4567890.0]}, {'id': 'c043', 'numbers': [9801.0, 334.0, 122.0]}, {'id': 'c044', 'numbers': ['7:15']}, {'id': 'c050', 'numbers': [4567.0, 984.0, 123.0]}, {'id': 'c051', 'numbers': ['8:45']}, {'id': 'c057', 'numbers': [3.5, 5.2, 8.5]}, {'id': 'c059', 'numbers': [545.0, 55555.0, 5556.0, 5557.0]}]

## Same run scored against the ORIGINAL labels

| metric | corrected labels | original labels |
|---|---|---|
| phone precision | 0.875 | 0.875 |
| phone recall | 1.0 | 0.875 |
| correct-refusal rate | n/a | n/a |
