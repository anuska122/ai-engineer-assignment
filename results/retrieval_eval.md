# Retrieval evaluation (no model calls)

## eval set (40 queries)

| config | en | ne_deva | ne_latin | mixed | all | ctx tokens/msg |
|---|---|---|---|---|---|---|
| BM25 sections k=3 no expansion | 0.84 | 0.00 | 0.60 | 1.00 | 0.54 | 294 |
| BM25 sections k=5 no expansion | 0.93 | 0.00 | 0.90 | 1.00 | 0.65 | 434 |
| BM25 sections k=3 + expansion | 0.84 | 1.00 | 1.00 | 1.00 | 0.94 | 409 |
| BM25 sections k=5 + expansion | 0.91 | 1.00 | 1.00 | 1.00 | 0.97 | 606 |
| **BM25 + expansion, whole docs top 4 (engine default)** | 0.94 | 1.00 | 1.00 | 1.00 | 0.98 | 1197 |
| hybrid: BM25 top 3 + embedding top 1, whole docs (RETRIEVAL_DENSE=1) | 0.94 | 1.00 | 1.00 | 1.00 | 0.98 | 1186 |
| whole English KB in prompt | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 4014 |

Engine default: no gold doc retrieved for none

## held-out (36 queries)

| config | en | ne_deva | ne_latin | mixed | all | ctx tokens/msg |
|---|---|---|---|---|---|---|
| BM25 sections k=3 no expansion | 0.83 | 0.00 | 0.92 | - | 0.58 | 223 |
| BM25 sections k=5 no expansion | 0.92 | 0.00 | 0.92 | - | 0.61 | 328 |
| BM25 sections k=3 + expansion | 0.83 | 0.83 | 0.92 | - | 0.86 | 335 |
| BM25 sections k=5 + expansion | 0.92 | 0.83 | 1.00 | - | 0.92 | 504 |
| **BM25 + expansion, whole docs top 4 (engine default)** | 0.92 | 0.83 | 1.00 | - | 0.92 | 1020 |
| hybrid: BM25 top 3 + embedding top 1, whole docs (RETRIEVAL_DENSE=1) | 1.00 | 1.00 | 1.00 | - | 1.00 | 996 |
| whole English KB in prompt | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 4014 |

Engine default: no gold doc retrieved for ['Can my 13 year old come with me to work out?', 'पर्सनल ट्रेनरको १० सत्रको प्याकेज कति हो?', 'साथीलाई ल्याएँ भने के पाइन्छ?']

## held-out 2 (paraphrases) (24 queries)

| config | en | ne_deva | ne_latin | mixed | all | ctx tokens/msg |
|---|---|---|---|---|---|---|
| BM25 sections k=3 no expansion | 0.50 | 0.00 | 0.62 | - | 0.38 | 234 |
| BM25 sections k=5 no expansion | 0.50 | 0.00 | 0.62 | - | 0.38 | 394 |
| BM25 sections k=3 + expansion | 0.62 | 0.62 | 0.62 | - | 0.62 | 357 |
| BM25 sections k=5 + expansion | 0.62 | 0.75 | 0.75 | - | 0.71 | 594 |
| **BM25 + expansion, whole docs top 4 (engine default)** | 0.62 | 0.75 | 0.75 | - | 0.71 | 1050 |
| hybrid: BM25 top 3 + embedding top 1, whole docs (RETRIEVAL_DENSE=1) | 0.75 | 0.88 | 0.88 | - | 0.83 | 1120 |
| whole English KB in prompt | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 4014 |

Engine default: no gold doc retrieved for ["What's the max number of people in a spin session?", 'Our office has 30 staff, is there a deal for us?', "I'm travelling for three weeks, can I put my plan on hold?", 'साथीलाई ल्याएँ भने मलाई के फाइदा हुन्छ?', 'तौलिया दिनुहुन्छ कि आफैं ल्याउनुपर्छ?', 'office ko 30 jana staff chan, discount pauncha?', 'tauliya dinchau ki afai lyaunu parcha?']

Hybrid row: hybrid (bm25 + minishlab/potion-multilingual-128M). Token counts are estimates (1 token ~ 4 Latin chars / 1.5 Devanagari chars); the live runs report the provider's own counts.
