# Photo-model evaluation (2026-12-19T06:37:04+00:00)

Photo set `eval`: **200 photos**, every one counted for every model (a failure counts as all its foods missed). Prompt v3-2026-12-18; time limit 30 s per photo; ingredients under 10 g left out of the truth.
Sources: EgMM-Corpus (Egyptian dishes) (MIT); GT-Mensa 2025 (CC BY 4.0); January Food Benchmark (CC BY 4.0); Nutrition5k (CC BY 4.0).

**F1, precision, recall:** foods named, on photos labelled with a food list. **Dish accuracy:** photos labelled only with a dish name, counted right when the model's dish or one of its foods matches it. **Grams error:** mean absolute error over matched foods that have weighed grams.

| Model | Photos | Failures | F1 | Precision | Recall | Dish accuracy | Grams error | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `qwen3.5:9b` (ollama) | 200 | 0 | 0.669 | 0.687 | 0.652 | 0.3 (50) | 39.5 g (246) | 6.1 s | 11.8 s |
| `qwen2.5vl:7b` (ollama) | 200 | 0 | 0.665 | 0.677 | 0.652 | 0.16 (50) | 56.9 g (178) | 7.8 s | 10.0 s |

## By source

| Model | Photos | Failures | F1 | Precision | Recall | Dish accuracy | Grams error | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `qwen3.5:9b` · EgMM-Corpus (Egyptian dishes) | 50 | 0 | n/a | n/a | n/a | 0.3 (50) | n/a (0) | 5.3 s | 14.2 s |
| `qwen3.5:9b` · GT-Mensa 2025 | 50 | 0 | 0.734 | 0.696 | 0.777 | n/a (0) | 43.3 g (160) | 6.3 s | 7.3 s |
| `qwen3.5:9b` · January Food Benchmark | 50 | 0 | 0.685 | 0.769 | 0.617 | n/a (0) | n/a (0) | 7.6 s | 10.2 s |
| `qwen3.5:9b` · Nutrition5k | 50 | 0 | 0.555 | 0.562 | 0.548 | n/a (0) | 32.6 g (86) | 2.2 s | 5.5 s |
| `qwen2.5vl:7b` · EgMM-Corpus (Egyptian dishes) | 50 | 0 | n/a | n/a | n/a | 0.16 (50) | n/a (0) | 6.2 s | 10.7 s |
| `qwen2.5vl:7b` · GT-Mensa 2025 | 50 | 0 | 0.693 | 0.657 | 0.733 | n/a (0) | 66.3 g (117) | 8.4 s | 10.1 s |
| `qwen2.5vl:7b` · January Food Benchmark | 50 | 0 | 0.716 | 0.784 | 0.659 | n/a (0) | n/a (0) | 8.4 s | 10.3 s |
| `qwen2.5vl:7b` · Nutrition5k | 50 | 0 | 0.544 | 0.553 | 0.535 | n/a (0) | 38.8 g (61) | 7.2 s | 9.2 s |

## Most common foods: qwen3.5:9b

| Food (truth) | In photos | Found | Recall | Predicted | Precision |
|---|---|---|---|---|---|
| bread | 32 | 32 | 1.0 | 7 | 0.71 |
| carrot | 14 | 13 | 0.93 | 18 | 0.61 |
| water | 13 | 2 | 0.15 | 2 | 1.0 |
| chicken | 10 | 6 | 0.6 | 11 | 0.91 |
| sweet potato | 10 | 8 | 0.8 | 5 | 1.0 |
| broccoli | 9 | 7 | 0.78 | 9 | 0.89 |
| lettuce | 9 | 6 | 0.67 | 14 | 0.57 |
| plum | 9 | 8 | 0.89 | 8 | 1.0 |
| avocado | 8 | 8 | 1.0 | 8 | 1.0 |
| bacon | 8 | 8 | 1.0 | 8 | 1.0 |
| cherry tomatoe | 8 | 2 | 0.25 | 1 | 1.0 |
| mixed green | 8 | 4 | 0.5 | 6 | 0.67 |
| scrambled egg | 8 | 8 | 1.0 | 8 | 1.0 |
| onion | 7 | 3 | 0.43 | 3 | 1.0 |
| roasted potatoe | 7 | 5 | 0.71 | 0 | None |
| tomato | 7 | 5 | 0.71 | 14 | 0.43 |
| berrie | 6 | 0 | 0.0 | 0 | None |
| brussel sprout | 6 | 6 | 1.0 | 8 | 0.88 |
| cauliflower | 6 | 5 | 0.83 | 6 | 1.0 |
| egg white | 6 | 1 | 0.17 | 0 | None |
| parmesan cheese | 6 | 1 | 0.17 | 11 | 0.18 |
| pear | 6 | 3 | 0.5 | 3 | 1.0 |
| spinach | 6 | 4 | 0.67 | 11 | 0.55 |
| apple | 5 | 5 | 1.0 | 9 | 0.56 |
| cantaloupe | 5 | 0 | 0.0 | 0 | None |
| cheese | 5 | 1 | 0.2 | 5 | 0.6 |
| cheese pizza | 5 | 4 | 0.8 | 0 | None |
| fruit yogurt | 5 | 5 | 1.0 | 0 | None |
| green bean | 5 | 5 | 1.0 | 9 | 1.0 |
| olive oil | 5 | 0 | 0.0 | 0 | None |

## Most common foods: qwen2.5vl:7b

| Food (truth) | In photos | Found | Recall | Predicted | Precision |
|---|---|---|---|---|---|
| bread | 32 | 28 | 0.88 | 20 | 0.85 |
| carrot | 14 | 11 | 0.79 | 21 | 0.57 |
| water | 13 | 8 | 0.62 | 8 | 1.0 |
| chicken | 10 | 7 | 0.7 | 20 | 0.7 |
| sweet potato | 10 | 6 | 0.6 | 0 | None |
| broccoli | 9 | 7 | 0.78 | 7 | 0.86 |
| lettuce | 9 | 8 | 0.89 | 22 | 0.45 |
| plum | 9 | 9 | 1.0 | 9 | 1.0 |
| avocado | 8 | 8 | 1.0 | 8 | 1.0 |
| bacon | 8 | 7 | 0.88 | 7 | 1.0 |
| cherry tomatoe | 8 | 7 | 0.88 | 3 | 1.0 |
| mixed green | 8 | 1 | 0.12 | 2 | 0.5 |
| scrambled egg | 8 | 8 | 1.0 | 9 | 1.0 |
| onion | 7 | 4 | 0.57 | 5 | 0.6 |
| roasted potatoe | 7 | 6 | 0.86 | 2 | 1.0 |
| tomato | 7 | 5 | 0.71 | 5 | 0.8 |
| berrie | 6 | 0 | 0.0 | 0 | None |
| brussel sprout | 6 | 5 | 0.83 | 5 | 1.0 |
| cauliflower | 6 | 3 | 0.5 | 5 | 1.0 |
| egg white | 6 | 0 | 0.0 | 0 | None |
| parmesan cheese | 6 | 4 | 0.67 | 13 | 0.31 |
| pear | 6 | 3 | 0.5 | 3 | 1.0 |
| spinach | 6 | 3 | 0.5 | 9 | 0.44 |
| apple | 5 | 5 | 1.0 | 6 | 0.83 |
| cantaloupe | 5 | 0 | 0.0 | 0 | None |
| cheese | 5 | 0 | 0.0 | 10 | 0.4 |
| cheese pizza | 5 | 4 | 0.8 | 2 | 0.5 |
| fruit yogurt | 5 | 4 | 0.8 | 0 | None |
| green bean | 5 | 5 | 1.0 | 12 | 0.75 |
| olive oil | 5 | 1 | 0.2 | 0 | None |

## Failed photos (0)

| Model | Photo | Outcome | Time |
|---|---|---|---|

Every photo's result (foods found, missed, extra; dish) is in the JSON report kept with the photo sets (`datasets/eval/runs/reports/`, not in git).
