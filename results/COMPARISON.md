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
| replies fully grounded | 56.9% (29/51) | 92.9% (52/56) |
| answers fully grounded (excl. refusals) | 57.1% (24/42) | 95.1% (39/41) |
| claims supported | 83.1% (295/355) | 94.7% (126/133) |
| claims contradicted | 13 | 1 |
| answerable: correct | 0.325 | 0.125 |
| answerable: correct or partial | 0.7 | 0.975 |
| correct-refusal rate | 50.0% (7/14) | 85.7% (12/14) |
| false-refusal rate | 15.0% (6/40) | 2.5% (1/40) |
| numeric grounding | 74.4% (32/43) | 100.0% (34/34) |
| script match | 66.7% (40/60) | 98.3% (59/60) |
| retrieval recall | 0.729 | 0.979 |
| name P / R / wrong | 1.0 / 1.0 / 0 | 1.0 / 1.0 / 0 |
| phone P / R / wrong | 0.875 / 1.0 / 0 | 1.0 / 1.0 / 0 |
| preferred_branch P / R / wrong | 1.0 / 1.0 / 0 | 1.0 / 1.0 / 0 |
