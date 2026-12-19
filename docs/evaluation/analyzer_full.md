# Photo-model evaluation (2026-12-19T06:11:13+00:00)

Photo set `eval`: **1936 photos**, every one counted for every model (a failure counts as all its foods missed). Prompt v3-2026-12-18; time limit 30 s per photo; ingredients under 10 g left out of the truth.
Sources: EgMM-Corpus (Egyptian dishes) (MIT); GT-Mensa 2025 (CC BY 4.0); January Food Benchmark (CC BY 4.0); Nutrition5k (CC BY 4.0).

**F1, precision, recall:** foods named, on photos labelled with a food list. **Dish accuracy:** photos labelled only with a dish name, counted right when the model's dish or one of its foods matches it. **Grams error:** mean absolute error over matched foods that have weighed grams.

| Model | Photos | Failures | F1 | Precision | Recall | Dish accuracy | Grams error | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `qwen3.5:9b` (ollama) | 1936 | 1 (1 timeout) | 0.651 | 0.719 | 0.594 | 0.337 (436) | 38.8 g (1225) | 6.8 s | 11.5 s |

## By source

| Model | Photos | Failures | F1 | Precision | Recall | Dish accuracy | Grams error | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| `qwen3.5:9b` · EgMM-Corpus (Egyptian dishes) | 436 | 1 (1 timeout) | n/a | n/a | n/a | 0.337 (436) | n/a (0) | 5.7 s | 16.0 s |
| `qwen3.5:9b` · GT-Mensa 2025 | 200 | 0 | 0.735 | 0.7 | 0.774 | n/a (0) | 44.4 g (673) | 6.2 s | 7.5 s |
| `qwen3.5:9b` · January Food Benchmark | 1000 | 0 | 0.643 | 0.75 | 0.562 | n/a (0) | n/a (0) | 7.5 s | 9.7 s |
| `qwen3.5:9b` · Nutrition5k | 300 | 0 | 0.604 | 0.609 | 0.599 | n/a (0) | 32.0 g (552) | 4.9 s | 5.9 s |

## Most common foods: qwen3.5:9b

| Food (truth) | In photos | Found | Recall | Predicted | Precision |
|---|---|---|---|---|---|
| bread | 187 | 180 | 0.96 | 112 | 0.83 |
| olive oil | 141 | 4 | 0.03 | 5 | 0.8 |
| carrot | 140 | 115 | 0.82 | 157 | 0.69 |
| lettuce | 129 | 96 | 0.74 | 156 | 0.71 |
| cheese | 114 | 49 | 0.43 | 95 | 0.79 |
| tomato | 109 | 75 | 0.69 | 143 | 0.55 |
| onion | 101 | 42 | 0.42 | 54 | 0.69 |
| chicken | 95 | 58 | 0.61 | 109 | 0.84 |
| avocado | 90 | 75 | 0.83 | 72 | 0.93 |
| cherry tomatoe | 85 | 38 | 0.45 | 24 | 0.88 |
| broccoli | 84 | 77 | 0.92 | 94 | 0.9 |
| cucumber | 78 | 50 | 0.64 | 54 | 0.8 |
| egg | 77 | 54 | 0.7 | 53 | 0.92 |
| bacon | 67 | 56 | 0.84 | 65 | 0.92 |
| mushroom | 67 | 44 | 0.66 | 53 | 0.79 |
| scrambled egg | 64 | 60 | 0.94 | 75 | 0.93 |
| water | 61 | 12 | 0.2 | 17 | 0.71 |
| white rice | 61 | 58 | 0.95 | 55 | 0.87 |
| butter | 60 | 6 | 0.1 | 13 | 0.46 |
| apple | 58 | 48 | 0.83 | 46 | 0.72 |
| mixed green | 58 | 26 | 0.45 | 33 | 0.79 |
| spinach | 58 | 33 | 0.57 | 66 | 0.79 |
| chicken breast | 57 | 48 | 0.84 | 19 | 0.68 |
| sweet potato | 57 | 43 | 0.75 | 32 | 0.78 |
| ham | 53 | 40 | 0.75 | 46 | 0.83 |
| mayonnaise | 49 | 5 | 0.1 | 8 | 0.5 |
| bell pepper | 48 | 23 | 0.48 | 3 | 1.0 |
| grilled chicken | 48 | 39 | 0.81 | 49 | 0.76 |
| blueberrie | 46 | 25 | 0.54 | 30 | 0.83 |
| cheddar cheese | 46 | 30 | 0.65 | 5 | 1.0 |

## Failed photos (1)

| Model | Photo | Outcome | Time |
|---|---|---|---|
| ollama:qwen3.5:9b | egmm/320/0.png | timeout | 47.8 s |

Every photo's result (foods found, missed, extra; dish) is in the JSON report kept with the photo sets (`datasets/eval/runs/reports/`, not in git).
