# INC-03 Handoff report: Meals by photo

- **Date:** 2026-12-19
- **Author:** Claude Code session for Rawan
- **Branch / remote:** committed locally on branch `inc-03-meals-by-photo` of `~/Projects/humantwin`. The fork
  `rawanalalfy/HumanTwinAi` exists (remote `origin`; the team repository is `upstream`). **Nothing is pushed yet**:
  the push and the pull request wait for Rawan's approval.
- **Status:** Built, tested and evaluated on 1,936 real food photos from four public datasets.

## 1. Summary
People photograph a meal (or pick a photo), and a vision model running **for free on the computer itself**
(`qwen3.5:9b` in Ollama, using the Mac GPU) suggests the dish and the foods with rough grams. Each suggestion is shown
as **predicted**. Only a reviewed match (an FDC id or a reviewed alias) is pre-selected; every other name is offered as
choices the user must pick from, so "spaghetti" can never silently become "Spaghetti, spinach, dry". The user keeps or
removes each food, fixes foods and grams, adds missed foods and confirms; only then is a meal saved and a twin version
made. A food that may contain one of the user's allergens asks the user to confirm, both when the suggestions appear
and again at Confirm on the records the user actually chose. Unusable photos and model failures say why and lead to
manual entry. Photos are private in object storage, reached only by short-lived signed links, and never leave the
computer for analysis.

## 2. Acceptance criteria
| Criterion | Result | Evidence |
|---|---|---|
| Photo → candidates within the timeout on the chosen adapter; an unusable photo gives a clear reason and manual entry | Met | **Live run** through API, worker, MinIO and native Ollama (`qwen3.5:9b`): a canteen photo ready in 4-9 s, a koshari photo in 5 s (dish "koshari", 7 foods). Repeated on 2026-12-19 with the final code, through to Confirm: both meals saved, one twin version each. Evaluation: 1 of 1,936 photos failed, p95 11.5 s (budget 30 s, NFR02). Tests: `test_photo_to_candidates_and_only_confirm_changes_the_twin`, `test_unusable_photo_gets_a_clear_reason` (empty, not an image, too small, too dark, blurred), `test_model_timeout_ends_unresolved_and_manual_entry_still_works`, `test_lost_job_becomes_a_timeout`, `test_analysis_switched_off_offers_manual_entry`; app `photoScreens.test.tsx` |
| Rejected candidates are excluded; nothing changes the twin until Confirm | Met | `test_photo_to_candidates_and_only_confirm_changes_the_twin` (twin version unchanged through upload and analysis, +1 on Confirm; the rejected food is not in the meal; every decision is stored); app `photo.test.ts` "sends every decision and only the kept foods" |
| A predicted "tahini" with a sesame allergy produces "please confirm" (R9), not a silent pass | Met | `test_predicted_tahini_with_sesame_allergy_asks_to_confirm`: `please_confirm` with the sesame flag on tahini and the wheat flag on pita; Confirm without `allergy_confirmed` is **409 `allergy_confirmation_needed`**. New: `test_confirm_rechecks_the_food_the_user_picked` (the user swaps a food for pita with a wheat allergy → 409 until confirmed) and `test_foods_the_graph_cannot_clear_are_never_saved_silently` (spaghetti and bulgur, with a wheat or a kiwi allergy). Blank allergies give "allergies unknown" (`test_allergies_unknown_are_not_treated_as_none`) |
| Evaluation report with all photos counted; both adapters compared | **Partly met** | Every photo is counted: `docs/evaluation/analyzer_full.md` (1,936 photos, the failure listed). **The Groq adapter was not evaluated** (no key in `.env`), so the two adapters are not compared. Instead, three local models were compared through the Ollama adapter: `docs/evaluation/analyzer_compare.md` (two models, the same 200 photos) and the pilot in §10. To close this: add `GROQ_API_KEY` and run the same command with `--adapters groq` |
| Photos are private (signed URLs), never in PostgreSQL, never in logs | Met | `test_photos_are_private_and_owned`; only the object key is in PostgreSQL; the API never receives the photo bytes; the job logs ids and numbers only. The model gets a 1024 px copy without EXIF and no user data, and with Ollama the photo never leaves the computer. Abandoned and 24 h-old drafts are deleted (`test_abandon_deletes_the_photo`, `test_cleanup_removes_old_draft_photos_only`) |

## 3. What was built
**Endpoints** (under `/api/v1/photo-meals`, all need sign-in and ownership):
| Method | Path | Purpose |
|---|---|---|
| GET | `/analyzer` | Which model is configured and whether it is reachable |
| POST | `` | Start a draft (Idempotency-Key): returns a 10-minute signed upload link |
| GET | `/{id}` | Draft with status `awaiting_upload / analysing / ready / unresolved / confirmed / abandoned`, the photo (signed link), and the analysis (with the predicted `dish`) |
| POST | `/{id}/analyze` | Quality checks, then the analysis job on the RQ worker (202) |
| POST | `/{id}/confirm` | Kept foods (+ added ones) and each candidate's decision; makes the meal and one twin version |
| DELETE | `/{id}` | Abandon: deletes the photo |

- `app/analyzer/`: one interface (`IMealAnalyzer`) and two adapters, chosen by `MEAL_ANALYZER` (`ollama | groq | none`):
  - **Ollama** (default `qwen3.5:9b`; any Ollama model with `OLLAMA_MODEL`, or `ollama:MODEL` in the evaluation).
    Sends `think: false` (qwen3.5 is a reasoning model and otherwise spends the time thinking), temperature 0 and a
    512-token answer limit.
  - **Groq** (`qwen/qwen3.8-27b`): optional free cloud option, needs a Groq key.
  - The prompt (`v3-2026-12-18`) asks for the dish name and each separate food once, with grams or null. The parser
    accepts JSON, arrays or plain lists, strips `<think>` blocks, drops impossible grams (outside 1–2000 g), drops
    tableware the models sometimes list (cup, spoon, plate…), and keeps at most 12 foods.
- `app/analyzer/mapping.py`: each predicted name goes through the INC-02 food search. **Only an FDC id or a reviewed
  alias is pre-selected**; name and similar hits are offered as options. Allergen hints are taken over every plausible
  record, and Confirm checks again with the records the user chose.
- `app/media/quality.py`: size, format, resolution, brightness and blur checks before any model call.
- `app/analyzer/job.py`: the worker job (30 s budget, `ANALYSIS_TIMEOUT_S`), the 24 h draft clean-up.
- `app/analyzer/datasets.py` (new): fetches and converts four public photo sets into one `ground_truth.csv` (§10).
- `app/analyzer/evaluate.py` + `scripts/evaluate_analyzer.py`: the evaluation (§10), with saved answers so a run can
  stop and continue.
- **App:** "Photograph a meal" on the Log tab → camera or library → shrunk to ≤ 1600 px JPEG and uploaded → "Looking
  at your photo" → "Looks like: koshari (predicted)" → a card per predicted food (Predicted label, Keep / Remove, the
  FDC record or "pick the food that matches", grams stepper with an "estimate" label, allergy note) → "Anything the
  model missed?" → nutrient preview → Confirm (with an allergy question when needed).

**Database:** migration `20261218_b8a7c4d012a6_inc03_photo_meal_analysis` (reversible; `alembic check` clean).
**ERD extension the team must add to the documentation:** new table `meal_analysis` (analysis_id, meal_id, user_id,
status `queued | running | done | unresolved`, reason, message, quality, analyzer, model_id, model_version,
prompt_version, dish, raw_reply, candidates, decisions, latency_ms, usage, created_at, finished_at). It stores what the
model said and what the user decided, so every photo meal can be traced (NFR11).

## 4. How to run and test it
```bash
brew install ollama                                       # once
OLLAMA_MODELS="$HOME/Downloads/digital twin environment/ollama/models" ollama serve   # leave running
ollama pull qwen3.5:9b                                    # once, 7.6 GB
docker compose up -d                                      # API, worker, PostgreSQL, Redis, MinIO
cd services/api && uv run pytest                          # backend
cd apps/mobile && npx jest                                # app
```
`.env`: `MEAL_ANALYZER=ollama`, `OLLAMA_URL=http://host.docker.internal:11434` (the containers reach the Mac's
Ollama this way). Docker's own `ollama` service (profile `local-vlm`) still works but runs on the CPU only (about 30 s
a photo). **On a real phone**, `S3_PUBLIC_ENDPOINT` must be the computer's LAN address, not `localhost`.

Evaluation (photos are never committed):
```bash
cd services/api
E="$HOME/Downloads/digital twin environment/datasets/eval"
uv run python -m app.analyzer.datasets fetch-egmm
uv run python -m app.analyzer.datasets fetch-nutrition5k --count 300
git clone --depth 1 https://github.com/Metabolic-Intelligence-Lab/vlm-food-benchmark "$E/mensa/repo"
mkdir -p "$E/jfb" && curl -C - -o "$E/jfb/fsb.tar.gz" \
  https://january-food-image-dataset-public.s3.amazonaws.com/food-scan-benchmark-dataset.tar.gz   # then unpack there
uv run python -m app.analyzer.datasets build
OLLAMA_URL=http://localhost:11434 uv run python -m app.analyzer.evaluate \
  --photos "$HOME/Downloads/digital twin environment/datasets/eval" --adapters ollama:qwen3.5:9b --min-grams 10 --name full
```

## 5. Tools installed in this increment
All logged in `~/Downloads/digital twin environment/INSTALL_LOG.md`:
- Ollama 0.40.23 (Homebrew), running natively on the Mac GPU.
- Ollama models in `~/Downloads/digital twin environment/ollama/models`: `qwen3.5:9b` (7.6 GB, used),
  `qwen2.5vl:7b` (6.0 GB, runner-up), `qwen2.5vl:3b` (3.2 GB, first trial). The last two can be deleted.
- Photo sets in `~/Downloads/digital twin environment/datasets/eval` (about 900 MB, §10).

## 6. Dependencies added
| Package | Where | Why |
|---|---|---|
| `pillow` 13 | API | Photo quality checks (brightness, blur, size) and the smaller, EXIF-free copy sent to the model |
| `httpx` 0.29 (moved from dev to main) | API | HTTP calls to Ollama and Groq with a hard timeout |
| `expo-image-picker` | App | Camera and photo library |
| `expo-image-manipulator` | App | Shrinks the photo to ≤ 1600 px JPEG on the phone (faster upload, no location metadata) |

## 7. Decisions made (and why)
- **The model is free and local: `qwen3.5:9b` in Ollama.** Rawan's constraint: no paid model. Against the runner-up
  `qwen2.5vl:7b` on the same 200 photos it is **tied at finding foods** (F1 0.669 and 0.665) but clearly better at
  naming Egyptian dishes and estimating grams (§10). It costs nothing per photo and the photo never leaves the
  computer (privacy rule 9). For orientation, a published study on GT-Mensa (Marchetti et al., *Nutrients* 2026)
  reports F1 0.77 for paid GPT-4o; our model scores 0.735 on that set, but with our own scorer, so the two numbers
  are not strictly comparable.
- **Not chosen:** Groq's free vision models are **Preview** only (may be withdrawn at short notice) and need a key;
  the adapter stays as an option. Google Gemini's free tier may use submitted images to improve Google's products,
  which breaks privacy rule 9. The Colab/remote adapter was removed: a free Colab session stops after a few hours, so
  the app cannot rely on it.
- **Only reviewed matches are pre-selected.** The live run showed plain name hits picking wrong forms (spaghetti →
  "Spaghetti, spinach, dry", chickpeas → "Chickpeas, puffed"). Picking is one tap; a wrong pre-selection is a silent
  nutrient error.
- **Anyone with an allergy is always asked before a photo meal is saved.** The live check found a real gap: with a wheat
  allergy, spaghetti and bulgur were saved without a question. The graph maps only raw foods to allergens and answers
  `UNABLE_TO_CLEAR_ALLERGEN_RISK` for the rest; our code ignored that answer. Now Confirm returns 409 with a question
  that names the foods that may contain the allergen and the foods that could not be checked, and the app shows it.
  The check uses the records the user finally chose, and covers allergies the graph does not know (e.g. kiwi).
- **The predicted dish name is shown** ("Looks like: koshari (predicted)") but is never used for nutrients: only the
  foods and grams the user confirms are.
- **Analysis is a worker job** with a 30 s budget (NFR02); the phone uploads straight to storage.
- **Model grams are kept as `estimated_grams`** next to the confirmed grams for later accuracy study.

## 8. Differences from the documentation
- New table `meal_analysis` (ERD extension, §3), now with `dish`.
- `/meals` lists only confirmed meals; photo drafts live under `/photo-meals` until confirmed.
- The documented Colab adapter is replaced by native Ollama (§7).

## 9. Known issues and limitations
- **Ollama must be running on the computer** for photo analysis; otherwise the app says the analysis is unavailable
  and offers manual entry. A deployed server needs a GPU machine (or Groq) for the same speed.
- **Egyptian dishes are the weak spot of every free model** (§10). Many EgMM items are not plates of food (cheeses,
  spices, drinks), and models often give a generic or English name. The user's confirmation step covers this; adding
  aliases (INC-02) and, later, fine-tuning on Egyptian photos would improve it.
- **Memory: 16 GB is tight.** Docker (8 GB) and the model (10 GB) together made the Mac swap: late in the run photos
  took 12-47 s instead of about 7 s, and the laptop got hot. Lower Docker Desktop's memory limit (about 4 GB should be
  enough for these containers, which use under 1 GB; not tested) and close other apps before a demo.
- **The 30 s limit is not exact.** It limits each network wait, not the whole call: the one time-out ended after 47.8 s.
  The draft is still closed as `timeout` when read after 50 s.
- **The model misses what is hard to see:** it found olive oil in 4 of 141 photos. Oils and sauces must be added by hand.
- **The graph's allergen list is thin.** It recognises wheat, milk, egg, shrimp and tahini, but not pasta, bread,
  couscous, cheese, yogurt, tofu, soy sauce or peanut butter (bread and pita are caught through the meal catalogue).
  The app now says so instead of staying silent, but cannot name the risk. A reviewed "made from" list with a cited
  source, as a new KG release, would fix it and **matters for the INC-04 safety gate**.
- **Meals typed by hand are not allergy-checked** (INC-02 behaviour), nor are foods added by hand to a photo meal.
- **Grams are rough** (mean error 38.8 g per food where grams are known). No model beats the typical serving on
  grams (Marchetti et al. 2026), so the app always asks the user to check them.
- The blur check is a simple edge measure tuned on synthetic images (`MIN_SHARPNESS` in `app/media/quality.py`).

## 10. Metrics and evaluation
**Tests:** backend 149 passed; app 40 passed. ruff, mypy strict, tsc, ESLint, Prettier, `alembic check` clean.

**Photo sets** (combined into one set by `app/analyzer/datasets.py`; licences allow this use with attribution):
| Set | Photos | What it checks | Licence and source |
|---|---|---|---|
| January Food Benchmark | 1,000 | Foods on real-world meal photos | CC BY 4.0; arXiv 2508.09966 |
| GT-Mensa 2025 | 200 | Foods and grams on canteen trays | CC BY 4.0; Marchetti et al., *Nutrients* 2026 |
| Nutrition5k | 300 | Foods and weighed grams (overhead) | CC BY 4.0; Thames et al., CVPR 2021 |
| EgMM-Corpus | 436 | Egyptian dish names (44 dishes) | MIT; arXiv 2510.16198 |

**How it is scored:** each photo's predicted foods are matched one-to-one with the true foods (same name or synonym,
one name inside the other, a shared food word, or the same food family such as bun → bread), giving precision,
recall and F1. Dish accuracy counts an Egyptian photo as right when the dish name (or one of the food names) matches
the dish or a known spelling. Grams error is the mean absolute difference on matched foods whose true weight is at
least 10 g. Every photo is counted: failures and time-outs count as zero foods found. The scorer reproduces the
published F1 of `qwen2.5vl:7b` on GT-Mensa (0.68 in Marchetti et al.; 0.681 here).

**Pilot: 3 free models, the same 120 photos** (40 per set from Mensa, Nutrition5k and EgMM):
| Model | F1 | Precision | Recall | Dish accuracy | Grams error | p50 | p95 | Failures |
|---|---|---|---|---|---|---|---|---|
| **`qwen3.5:9b`** | **0.645** | 0.625 | 0.668 | **0.275** | **39.2 g** | 5.2 s | 8.3 s | 0 |
| `qwen2.5vl:7b` | 0.615 | 0.591 | 0.640 | 0.175 | 59.1 g | 8.6 s | 11.3 s | 1 time-out |
| `qwen2.5vl:3b` | 0.488 | 0.659 | 0.388 | 0.100 | 63.8 g | 3.8 s | 6.0 s | 3 time-outs |

**Full run: `qwen3.5:9b` on all 1,936 photos** (`docs/evaluation/analyzer_full.md`):
| Set | Photos | F1 | Precision | Recall | Dish accuracy | Grams error |
|---|---|---|---|---|---|---|
| **All** | **1,936** | **0.651** | 0.719 | 0.594 | **0.337** | **38.8 g** |
| January Food Benchmark | 1,000 | 0.643 | 0.750 | 0.562 | n/a | n/a |
| GT-Mensa 2025 | 200 | 0.735 | 0.700 | 0.774 | n/a | 44.4 g |
| Nutrition5k | 300 | 0.604 | 0.609 | 0.599 | n/a | 32.0 g |
| EgMM (Egyptian dishes) | 436 | n/a | n/a | n/a | 0.337 | n/a |

One failure (a time-out). Time per photo: p50 6.8 s, p95 11.5 s. Cost per photo: 0 (runs locally).

**Head-to-head on the same 200 photos** (50 per set, `docs/evaluation/analyzer_compare.md`). The last column is the 95%
interval of the difference (paired bootstrap over photos); an interval that includes 0 means no clear difference:
| Measure | `qwen3.5:9b` | `qwen2.5vl:7b` | 95% interval of the difference |
|---|---|---|---|
| F1 (150 photos) | 0.669 | 0.665 | -0.027 to +0.037: **no clear difference** |
| Dish accuracy (50 photos) | 0.300 | 0.160 | +0.06 to +0.24: `qwen3.5:9b` better |
| Grams error | 39.5 g | 56.9 g | -23.5 to -11.7 g: `qwen3.5:9b` better |

On the January photos alone `qwen2.5vl:7b` was slightly ahead (F1 0.716 against 0.685, 50 photos).

**How far to trust these numbers:**
- The prompt and the matching rules were adjusted while looking at the 120 pilot photos, which are also in the full
  set (6%), so the results may be slightly optimistic.
- Our matching counts a shared food word as a match ("pasta with cheese" and "pasta with pumpkin"), so F1 is more
  generous than exact naming. Grams error covers only foods the model found and gave grams for.
- Photos already seen in the pilot were partly answered from Ollama's cache, so some times are too short (Nutrition5k
  in the comparison shows 2.2 s). Without the pilot photos: p50 6.9 s, p95 11.5 s.

## 11. Next increment: what the next person needs to know
Photo meals are ordinary confirmed meals (`source = photo`) once confirmed; the recommendation and safety gate (INC-04)
should treat them exactly like manual meals and read `meal_analysis` only for traceability. **Read the allergen limits in
§9 first:** a graph answer with no match is "unable to clear", never PASSED.

## 12. Questions for the team
1. The app now needs Ollama running on the computer that hosts the API. Fine for the demo, or should a hosted demo
   use Groq's free tier (Preview models)?
2. Should the team collect a small set of their own Egyptian meal photos (with food lists) to measure the weak spot
   in §9 more directly?
