# Retrieval evaluation (no model calls)

## eval set (40 queries)

| config | en | ne_deva | ne_latin | mixed | all | ctx tokens/msg |
|---|---|---|---|---|---|---|
| BM25 k=3 no expansion | 0.84 | 0.00 | 0.60 | 1.00 | 0.54 | 294 |
| BM25 k=5 no expansion | 0.93 | 0.00 | 0.90 | 1.00 | 0.65 | 434 |
| BM25 k=3 + expansion | 0.84 | 1.00 | 1.00 | 1.00 | 0.94 | 409 |
| BM25 k=5 + expansion | 0.91 | 1.00 | 1.00 | 1.00 | 0.97 | 606 |
| **whole docs, top 3 (engine)** + expansion | 0.88 | 1.00 | 1.00 | 1.00 | 0.95 | 943 |
| **whole docs, top 4 (engine)** + expansion | 0.94 | 1.00 | 1.00 | 1.00 | 0.98 | 1197 |
| whole English KB in prompt | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 4014 |

Engine config (top 4 docs): no gold doc retrieved for none

## held-out (36 queries)

| config | en | ne_deva | ne_latin | mixed | all | ctx tokens/msg |
|---|---|---|---|---|---|---|
| BM25 k=3 no expansion | 0.83 | 0.00 | 0.92 | - | 0.58 | 223 |
| BM25 k=5 no expansion | 0.92 | 0.00 | 0.92 | - | 0.61 | 328 |
| BM25 k=3 + expansion | 0.83 | 0.83 | 0.92 | - | 0.86 | 335 |
| BM25 k=5 + expansion | 0.92 | 0.83 | 1.00 | - | 0.92 | 504 |
| **whole docs, top 3 (engine)** + expansion | 0.83 | 0.83 | 1.00 | - | 0.89 | 784 |
| **whole docs, top 4 (engine)** + expansion | 0.92 | 0.83 | 1.00 | - | 0.92 | 1020 |
| whole English KB in prompt | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 4014 |

Engine config (top 4 docs): no gold doc retrieved for ['Can my 13 year old come with me to work out?', 'पर्सनल ट्रेनरको १० सत्रको प्याकेज कति हो?', 'साथीलाई ल्याएँ भने के पाइन्छ?']

Token counts are estimates (1 token ~ 4 Latin chars / 1.5 Devanagari chars); the live runs report the provider's own counts.
