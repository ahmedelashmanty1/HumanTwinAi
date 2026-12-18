# INC-03 Handoff report: Meals by photo

- **Date:** 2026-12-18
- **Author:** Claude Code session for Rawan
- **Branch / remote:** committed locally on `main` of `~/Projects/humantwin` (not pushed). Per the project rules it goes
  to the `RAWAN` fork with a pull request to the team repository, once Rawan approves and the fork is set up.
- **Status:** Built and tested. The photo-model **evaluation is not run yet**: it needs the Groq key in `.env` and the
  team's agreement on the photo set (section 10).

## 1. Summary
People can photograph a meal (or pick a photo), and a vision model suggests the foods and rough grams. Each suggestion
is shown as **predicted**, mapped to a FoodData Central record when the name is known (never guessed when it is only
similar), with grams labelled "estimate". The user keeps or removes each one, fixes foods and grams, adds missed foods,
and confirms; only then is a meal saved and a twin version made. A predicted food that may contain one of the user's
allergens (tahini → sesame, pita → wheat via the catalogue) asks the user to confirm instead of passing silently.
Unusable photos (dark, blurred, too small, not an image) and model failures (time-out, unavailable, off) say why and
lead to manual entry. Photos are private in object storage, reached only by short-lived signed links.

## 2. Acceptance criteria
| Criterion | Result | Evidence |
|---|---|---|
| Photo → candidates within the timeout on the chosen adapter; an unusable photo gives a clear reason and manual entry | Met (Groq live run pending the key) | `test_photo_to_candidates_and_only_confirm_changes_the_twin`; `test_unusable_photo_gets_a_clear_reason` (empty, not an image, too small, too dark, blurred); `test_model_timeout_ends_unresolved_and_manual_entry_still_works`; `test_lost_job_becomes_a_timeout` (worker died: the draft is closed as `timeout` after the 30 s budget + 20 s grace); `test_analysis_switched_off_offers_manual_entry`; app `photoScreens.test.tsx`. **Live run** through API, worker, MinIO and Ollama: upload 200, analyse 202, result after 31 s (`qwen2.5vl:3b`, 29.5 s model time) |
| Rejected candidates are excluded; nothing changes the twin until Confirm | Met | `test_photo_to_candidates_and_only_confirm_changes_the_twin` (twin version unchanged through upload and analysis, +1 on Confirm; the rejected food is not in the meal; every decision is stored); drafts are invisible in `/meals`, day totals and the twin; app `photo.test.ts` "sends every decision and only the kept foods" |
| A predicted "tahini" with a sesame allergy produces "please confirm" (R9), not a silent pass | Met | `test_predicted_tahini_with_sesame_allergy_asks_to_confirm`: the analysis shows `please_confirm` with the sesame flag on tahini and the wheat flag on pita (through the catalogue's `contains`); Confirm without `allergy_confirmed` is **409 `allergy_confirmation_needed`**; with it, the meal is saved. Blank allergies give "allergies unknown" (`test_allergies_unknown_are_not_treated_as_none`), never "no match" |
| Evaluation report with all photos counted; both adapters compared | **Not yet** | The tool is ready (`scripts/evaluate_analyzer.py`, tested). Needs the Groq key and the photo set; see §10 and §12 |
| Photos are private (signed URLs), never in PostgreSQL, never in logs | Met | `test_photos_are_private_and_owned`: another user gets 404 on reading, analysing or deleting the draft; the bucket refuses unsigned reads; only the object key is in PostgreSQL; the API never receives the photo bytes (the phone uploads to the signed link); the job logs ids and numbers only. The model gets a 1024 px copy without EXIF and no user data (`test_groq_request_carries_only_the_photo_and_prompt`). Abandoned and 24 h-old drafts are deleted from storage (`test_abandon_deletes_the_photo`, `test_cleanup_removes_old_draft_photos_only`) |

## 3. What was built
**Endpoints** (under `/api/v1/photo-meals`, all need sign-in and ownership):
| Method | Path | Purpose |
|---|---|---|
| GET | `/analyzer` | Which model is configured and whether it is reachable |
| POST | `` | Start a draft (Idempotency-Key): returns a 10-minute signed upload link |
| GET | `/{id}` | Draft with status `awaiting_upload / analysing / ready / unresolved / confirmed / abandoned`, the photo (signed link), and the analysis |
| POST | `/{id}/analyze` | Quality checks, then the analysis job on the RQ worker (202) |
| POST | `/{id}/confirm` | Kept foods (+ added ones) and each candidate's decision; makes the meal and one twin version |
| DELETE | `/{id}` | Abandon: deletes the photo |

- `app/analyzer/`: one interface (`IMealAnalyzer`) and three adapters: **Groq** (`qwen/qwen3.8-27b`), **Ollama**
  (`qwen2.5vl:3b`, local, in Docker), and **remote** (any `/recognize` endpoint, e.g. Colab). Choice by `MEAL_ANALYZER`
  (`groq | ollama | remote | none`). The prompt is versioned (`v2-2026-12-18`); the reply parser accepts JSON, arrays or
  plain lists, strips `<think>` blocks, drops impossible grams (outside 1–2000 g) and keeps at most 12 foods.
- `app/analyzer/mapping.py`: each predicted name goes through the INC-02 food search; only an id, alias or name match is
  pre-selected; "similar" names are offered as options the user must pick. The KG resolves the name, and
  `kg.check_meal` checks predicted foods and their catalogue ingredients against the user's allergen groups.
- `app/media/quality.py`: size, format, resolution, brightness and blur checks before any model call.
- `app/analyzer/job.py`: the worker job (30 s budget, `ANALYSIS_TIMEOUT_S`), the 24 h draft clean-up, and the CLI
  `python -m app.analyzer.job cleanup`.
- `app/analyzer/evaluate.py` + `scripts/evaluate_analyzer.py`: the evaluation (§10).
- **App:** "Photograph a meal" on the Log tab → camera or library → the photo is shrunk to ≤ 1600 px JPEG and uploaded
  → "Looking at your photo" → a card per predicted food (Predicted label, Keep / Remove, FDC record, grams stepper
  with an "estimate" label, apricot allergy note, pick-a-food for unmatched names) → "Anything the model missed?" →
  nutrient preview → Confirm (with an allergy question when needed). Unusable photo → reason, retake or manual entry.
  The meal screen shows the photo.

**Database:** migration `20261218_b8a7c4d012a6_inc03_photo_meal_analysis` (reversible: upgrade → downgrade → upgrade
done; `alembic check` clean). **ERD extension the team must add to the documentation:** new table `meal_analysis`
(analysis_id, meal_id, user_id, status `queued | running | done | unresolved`, reason, message, quality, analyzer,
model_id, model_version, prompt_version, raw_reply, candidates, decisions, latency_ms, usage, created_at,
finished_at). It stores what the model said and what the user decided, so every photo meal can be traced (NFR11).
Draft meals use the existing `meal.confirmation_status = 'draft'` and `meal.photo_key`.

## 4. How to run and test it
```bash
docker compose up -d                                # API, worker, PostgreSQL, Redis, MinIO
docker compose --profile local-vlm up -d ollama     # only for MEAL_ANALYZER=ollama
cd services/api && uv run pytest                    # backend
cd apps/mobile && npx jest                          # app
python3 scripts/evaluate_analyzer.py --photos DIR --adapters groq,ollama
```
Set in `.env`: `MEAL_ANALYZER=groq` with `GROQ_API_KEY=…`, or `MEAL_ANALYZER=ollama`. **On a real phone**,
`S3_PUBLIC_ENDPOINT` must be the computer's LAN address (e.g. `http://192.168.1.20:9000`), not `localhost`, or the
upload link will not work.

## 5. Tools installed in this increment
- Ollama model `qwen2.5vl:3b` (3.2 GB), stored in `~/Downloads/digital twin environment/ollama/` (set by
  `OLLAMA_MODELS_DIR` in `.env`), logged in that folder's `INSTALL_LOG.md`.

## 6. Dependencies added
| Package | Where | Why |
|---|---|---|
| `pillow` 13 | API | Photo quality checks (brightness, blur, size) and the smaller, EXIF-free copy sent to the model |
| `httpx` 0.29 (moved from dev to main) | API | HTTP calls to Groq, Ollama and the remote adapter, with a hard timeout |
| `expo-image-picker` | App | Camera and photo library |
| `expo-image-manipulator` | App | Shrinks the photo to ≤ 1600 px JPEG on the phone (faster upload, no location metadata) |

## 7. Decisions made (and why)
- **The phone uploads straight to storage** through a signed link, so the API and its logs never see photo bytes.
- **Analysis is a worker job** with a 30 s budget (NFR02); a lost job is closed as `timeout` when the draft is read.
- **Only exact matches are pre-selected.** A "similar" name (e.g. "baladi bread" → pita) is offered, not chosen:
  unknown names are never guessed (INC-02 rule).
- **Predicted allergens need an explicit yes.** The server refuses to save (409) until the user confirms, so the app
  cannot skip the question by mistake. A predicted food never clears an allergy check (rule 6).
- **Model grams are kept as `estimated_grams`** next to the confirmed grams for later accuracy study.
- **Groq model `qwen/qwen3.8-27b`** is the only generally available vision model there; it is marked **Preview** by
  Groq and may be withdrawn at short notice. The adapter only needs the model name changed (`GROQ_MODEL`).

## 8. Differences from the documentation
- New table `meal_analysis` (ERD extension, §3).
- `/meals` lists only confirmed meals; photo drafts live under `/photo-meals` until confirmed.

## 9. Known issues and limitations
- Ollama in Docker on a Mac runs on the CPU (no Metal GPU); see §10 for its measured speed. Native Ollama (outside
  Docker) would use the GPU.
- The blur check is a simple edge measure, tuned on synthetic images; real photos may need the threshold adjusted
  (`MIN_SHARPNESS` in `app/media/quality.py`).
- Food names the search does not know (many Egyptian dishes under English model names) come back as "similar" or "no
  match" and need the user to pick; adding aliases (INC-02 `aliases`) improves this.

## 10. Metrics
- Tests: backend **143 passed** (30 new: 16 API, 14 unit); app **40 passed** (6 new). ruff, mypy strict, tsc,
  ESLint, Prettier clean.
- **Local model speed (measured 2026-12-18, Docker on this Mac, CPU only, 10 cores):** first call 36 s (loading the
  model), then **30–32 s per new photo** (about 1,160 image tokens; a smaller photo does not help because Ollama
  resizes it itself). That is at the edge of the 30 s budget (NFR02): with `ANALYSIS_TIMEOUT_S=30` some photos will
  end as `timeout`. Options: native Ollama with the Mac GPU, Groq, or a longer limit for the local model only.
- Groq speed and cost: not measured yet (no key in `.env`).
- Evaluation (precision, recall, failures, p50/p95, cost per photo): pending the photo set (§12).

## 11. Next increment: what the next person needs to know
Photo meals are ordinary confirmed meals (`source = photo`) once confirmed; the recommendation and safety gate (INC-04)
should treat them exactly like manual meals and read `meal_analysis` only for traceability.

## 12. Questions for the team
1. **Photo set for the evaluation:** about 20 Nutrition5k photos (CC BY 4.0, US cafeteria food, with ingredient lists
   and grams) plus at least 10 team phone photos of Egyptian meals with their food lists. Agreed?
2. Groq's vision model is a Preview model; keep Groq as the main adapter or prefer the local one?
