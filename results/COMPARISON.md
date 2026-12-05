# Before / after (same harness, corrected labels)

| metric | baseline | engine |
|---|---|---|
| model | openai/gpt-oss-120b | openai/gpt-oss-20b |
| provider calls / message | 4.583 | 0.9 |
| cost / message (USD) | 0.002231 | 0.000332 |
| cost / 1,000 messages (USD) | 2.23 | 0.33 |
| tokens / message | 4200.1 | 1869.5 |
| latency mean (s) | 6.83 | 0.63 |
| latency p95 (s) | 10.835 | 0.893 |
| replies fully grounded | n/a | 92.9% (52/56) |
| answers fully grounded (excl. refusals) | n/a | 95.1% (39/41) |
| claims supported | n/a | 94.7% (126/133) |
| claims contradicted | n/a | 1 |
| answerable: correct | n/a | 0.125 |
| answerable: correct or partial | n/a | 0.975 |
| correct-refusal rate | n/a | 85.7% (12/14) |
| false-refusal rate | n/a | 2.5% (1/40) |
| numeric grounding | 67.4% (29/43) | 100.0% (34/34) |
| script match | 66.7% (40/60) | 98.3% (59/60) |
| retrieval recall | 0.729 | 0.979 |
| name P / R / wrong | 1.0 / 1.0 / 0 | 1.0 / 1.0 / 0 |
| phone P / R / wrong | 0.875 / 1.0 / 0 | 1.0 / 1.0 / 0 |
| preferred_branch P / R / wrong | 1.0 / 1.0 / 0 | 1.0 / 1.0 / 0 |

n/a: baseline not judged in this run (judge metrics need `python -m harness.run --rescore <tag>`; see NOTES.md §4). Numeric grounding is the deterministic check and needs no judge.
