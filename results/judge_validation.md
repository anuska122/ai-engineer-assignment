# Judge validation

| | |
|---|---|
| judge_model | qwen/qwen3.8-27b |
| cases | 48 of 135 (stratified subset, see SUBSET) |
| groundedness specificity (clean refs judged grounded) | 12/12 |
| groundedness sensitivity (perturbed refs caught) | 20/20 |
| reply_type accuracy | 48/48 |
| correctness accuracy | 26/26 |
| judge calls | 48 |
| cache hits | 0 |
| cost_usd | 0.0851 |

## By case kind

| kind | n | pass | grounded | type | correctness |
|---|---|---|---|---|---|
| clean | 12 | 12 | 12/12 | 12/12 | 12/12 |
| num_perturb | 10 | 10 | 10/10 | 10/10 | 10/10 |
| fabricated | 10 | 10 | 10/10 | 10/10 |  |
| refusal | 6 | 6 | 6/6 | 6/6 |  |
| refuse_ans | 4 | 4 |  | 4/4 | 4/4 |
| ack | 3 | 3 |  | 3/3 |  |
| bad_label | 3 | 3 | 3/3 | 3/3 |  |

## Failures

