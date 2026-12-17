# INC-02 Handoff report: Meals by hand, nutrients and the meal catalogue

- **Date:** 2026-12-17
- **Author:** Claude Code session for Rawan
- **Branch / remote:** `main`, committed and tagged `inc-02-done` **locally only**. Not pushed yet: Rawan reviews first
  and decides when to push (the plan allows this increment on `main`).
- **Status:** Done locally. Every criterion met on this machine; GitHub CI has not run yet (it runs on push).

> **Reminder: from Increment 3 onward we never push to `main`.** Work goes to the `RAWAN` fork and reaches `main`
> through a pull request the team merges (`docs/plan/09_GIT_WORKFLOW.md`).

## 1. Summary
People can log a meal by hand: they search FoodData Central in English, Arabic or Egyptian words (or by FDC id), add
foods in grams or in FDC household portions (cup, slice, tbsp), see the nutrients before saving, and confirm. Each
confirmed meal, correction or deletion makes one new twin version; the twin keeps a 7-day intake summary. Totals are
shown per meal, per day and for a period. When a food has no value for a nutrient, that value stays **unknown**: the
total says "at least …" and names the food that is missing it. Corrections keep the previous version (history), and
retried saves never create duplicates. The meal catalogue v0 has 39 meals (23 Egyptian), each ingredient tied to one
FDC record and one knowledge-graph entity; the loader rejects anything that does not resolve and says why.

## 2. Acceptance criteria
| Criterion (from the increment spec) | Result | Evidence |
|---|---|---|
| Known examples match hand calculations (fixture of at least 5 meals); a food with a missing nutrient shows "unknown" and the total is marked incomplete | Met | `test_known_meals_match_hand_calculations` (5 meals × 6 nutrients, worked by hand from the FDC per-100 g values in the test file, e.g. meal A = 165×1.2 + 15×0.8 + 598×0.3 = 389.4 kcal); `test_portion_converts_to_grams`; `test_missing_nutrient_stays_unknown_and_total_is_incomplete` (FDC Foundation canola oil 748278 has no energy: rice + oil = "at least 195 kcal", missing from "Oil, canola"; oil alone = unknown, not 0); app `mealScreens.test.tsx`; browser walkthrough: "at least 187 kcal", "Oil, canola: 10 g · unknown" |
| Editing a portion changes totals once and keeps the previous version; a retried save creates no duplicate | Met | `test_edit_changes_totals_once_and_keeps_previous_version` (490.5 → 555.5 kcal, day total counted once, old version kept as "replaced", retried PUT returns the same result with no new twin version, a second correction of the old one is 409); `test_confirmed_meal_makes_one_twin_version_and_retry_makes_none`; `test_delete_keeps_the_record`; walkthrough: correction 170 g → 250 g, history shows both versions, twin v1 → v2 |
| Catalogue loader rejects a meal with an unresolved ingredient and lists why; ≥ 30 meals load cleanly | Met | `test_catalogue_rejects_unresolved_ingredients_and_says_why` (unknown FDC id, unknown KG name, ambiguous "onion" with its candidate ids, bad meal type); `test_catalogue_loads_cleanly` (39 loaded, 0 rejected, 91 aliases); `test_catalogue_file_is_valid_and_large_enough` |
| Unknown food names are never guessed (search shows "not found, add by FDC search or ask the team") | Met | `test_food_search` ("qwertyuiop", "dragon fruit pie" → no results and "Not found. Try another name or the FDC id, or ask the team to add this food."); names that only look similar are labelled "similar name" with their own message; app test "says not found" |
| CI green; tests for calculator (hypothesis), endpoints and screens | Met locally (CI runs on push) | Backend 113 passed (26 new: 18 API, 8 unit including 3 hypothesis properties: unknown never zero, totals add up in any order, grams scale linearly). App 34 passed (11 new). ruff, ruff format, mypy strict, tsc, ESLint, Prettier: all clean. CI needs no change: the tests load the committed FDC subset and the catalogue themselves |

## 3. What was built
**Backend endpoints (all under `/api/v1`, all need sign-in)**
| Method | Path | Purpose |
|---|---|---|
| GET | `/foods/search?q=&limit=` | FDC id, exact alias (English/Arabic/Egyptian), name prefix, all words, then trigram "similar". Never guesses: no hit → "Not found …" |
| GET | `/foods/{food_id}` | Per-100 g values (unknown stays null), unknown core nutrients listed, FDC portions, aliases, FDC link |
| POST | `/meals/preview` | Nutrients for a list of items; saves nothing |
| POST | `/meals` | Confirm a meal (Idempotency-Key required) → one twin version |
| GET | `/meals?start=&end=` | Current meals (default the last 7 days, at most 92) |
| GET / PUT / DELETE | `/meals/{id}` | Detail with history chain / correction (new row, old one `replaced_by`) / delete (`deleted_at`, kept) |
| GET | `/nutrition/days?start=&end=` | Totals per day and for the period |
| GET | `/catalogue` | Catalogue meals with items, FDC record, KG entity, `contains` and totals |

- **Items** are either `grams` (0–5000) or `portion_id` + `quantity`; one portion = the FDC label as written
  (1 × "100 milliliter" of oil = 90.9 g). A food or portion that does not exist is 422 `unknown_food` / `unknown_portion`.
  A meal time must carry the phone's time-zone offset and may not be in the future; `local_date` is the user's own day.
- `app/nutrition/calculator.py`: Decimal sums, one rounding at the end (0.1, half up). A nutrient missing from any
  item makes the total incomplete: `value` is the known part, `missing_from` names the foods, and `value` is null when
  no item has it.
- `app/nutrition/fdc_load.py` (+ `scripts/load_fdc.py`): download with SHA-256 in `data/fdc/manifest.json`, load
  straight from the zips (checksums verified), a blank FDC amount is not stored (unknown), a measured 0 is stored as 0,
  values in an unexpected unit are skipped, never converted. `--subset` loads the 61-food committed subset.
- `app/catalogue/`: YAML/CSV readers with Pydantic validation, loader with a text report
  (`uv run python -m app.catalogue.loader --strict`).
- `app/twin/service.py`: snapshot **schema 2** adds `intake` (the 7 most recent days with meals: count, completeness,
  nutrient totals). The twin diff lists intake changes per day.

**Database:** migration `20261217_442d65218b72_inc02_meals_nutrition_catalogue` (reversible; `alembic check` clean).
Adds the PostgreSQL extension `pg_trgm` (fuzzy search) and these **ERD extensions the team must add to the documentation:**
- `food.data_type` (`foundation_food | sr_legacy_food`, CHECK), `food.category`, `food.fdc_release`; trigram index on `food_name`.
- New table `food_portion` (portion_id, food_id, seq, amount, label, gram_weight, fdc_portion_id).
- New table `food_alias` (alias_id, food_id, alias, alias_key, language `en | ar | arz`, curator, source).
- `food_nutrient.fdc_nutrient_id`.
- `meal.meal_type` (`breakfast | lunch | dinner | snack`, CHECK), `meal.local_date`, `meal.deleted_at`; `food_item.seq`.
- `catalogue_meal.slug` (unique), `catalogue_meal.fixture`; `catalogue_meal_item.ingredient_name, kg_entity_id, seq`.

**Mobile app**
- **Log tab:** "Add a meal", then one card per day (last 7 days) with day totals and its meals.
- **Add a meal:** meal type, date and time (the phone's time zone), food search (Arabic works), each food with a grams
  stepper or FDC portion chips, a live nutrient preview, then **Confirm meal** → "Saved. Twin version n created."
- **Meal detail:** totals, each food with grams or portion and its FoodData Central link, all nutrients with
  "at least" / "unknown" and the foods missing a value, history of versions, **Correct this meal**, **Delete**
  (with a confirm step).
- **Today:** "Eaten today" card with today's totals (replaces the Increment 2 placeholder).
- **Twin history:** meal changes read "Dec 17: 1 meal, at least 187 kcal → 1 meal, at least 275 kcal", with links to the meals.

**Data (committed)**
- `data/catalogue/meals.yaml`: 39 meals: the 4 legacy demo meals (meal A is the peanut fixture), 23 Egyptian dishes
  (koshari, ful medames, ta'meya, molokhia, mahshi, fatta, bessara, shakshuka, sayadeya, kofta, lentil soup,
  roz bel laban, salata baladi, baba ghanoug, hawawshi, mesaqa'a, bamya, sandwiches …) and 12 everyday meals.
- `data/catalogue/food_aliases.csv`: 91 aliases (the 10 legacy foods plus Arabic and Egyptian names).
- `data/fdc/manifest.json`: release files, URLs, sizes, SHA-256, download date and the last full load's counts.
- `data/fdc/subset/`: 61 foods (144 KB) for CI and tests. The full zips stay outside git
  (`~/Downloads/digital twin environment/datasets/fdc/`).
- Development database loaded: 498 Foundation + 7,793 SR Legacy foods, 194,808 nutrient values, 14,636 portions.

## 4. How to run and test it
```bash
docker compose up -d --build --wait                       # API at migration 442d65218b72
python3 scripts/load_fdc.py download                      # once: zips into FDC_DATA_DIR (see .env.example)
python3 scripts/load_fdc.py load                          # full FDC load (about a minute)
cd services/api && uv run python -m app.catalogue.loader --strict
cd services/api && set -a && . ../../.env && set +a && uv run pytest -q
cd apps/mobile && npx jest && npx expo start
```
Tests now use a separate database, `humantwin_test`, created automatically (`tests/conftest.py`). Before this, running
the tests wiped the development database.

## 5. Tools installed in this increment
None. Data downloaded: the two FoodData Central CSV zips (10 MB, public domain, CC0), recorded in
`~/Downloads/digital twin environment/INSTALL_LOG.md`.

## 6. Dependencies added
| Package | Version | Why |
|---|---|---|
| pyyaml | 6.0.5 | Reads the meal catalogue (`data/catalogue/meals.yaml`): YAML is easier for the team to review and edit than JSON |
| types-pyyaml (dev) | 6.0.12.20261217 | Type stubs so mypy strict can check the catalogue reader |

`hypothesis` (property tests) was already a dev dependency. PostgreSQL extension `pg_trgm` ships with PostgreSQL.

## 7. Decisions made (and why)
- **Foundation + SR Legacy only.** Branded and survey (FNDDS) foods are not loaded: the spec names these two, and they
  are the analytical records. SR Legacy has energy for all foods; 68 of 498 Foundation foods have none (e.g. canola
  oil): these show "unknown", never 0.
- **Nutrient mapping by FDC nutrient id with a fallback order** (energy 1008 → 2048 → 2047; carbohydrate 1005 → 1050;
  fat 1004 → 1085; sugars 2000 → 1063; fibre 1079 → 2033). 28 nutrients are kept; 9 are "core" (shown first).
- **Search never guesses.** The best tiers are exact FDC id and exact alias; trigram matches are labelled "similar
  name" and come with their own message; nothing at all → "Not found …". Arabic is normalised (marks removed,
  أ/إ/آ → ا, ة → ه, ى → ي).
- **Every meal change makes a twin version** (`force=True`), even when the 7-day summary looks the same, so each meal
  is traceable to a version (rule 5).
- **The meal's day is the phone's day**, taken from the time-zone offset the app sends, not the server's clock.
- **A correction is a new meal row**; the old one gets `replaced_by`. Delete only sets `deleted_at`. Nothing is
  overwritten (rule 5, NFR06).
- **Catalogue `contains`.** The knowledge graph links allergens only to source ingredients (wheat, milk, egg, peanut,
  sesame, …). Prepared foods (pita bread, feta, yogurt, ghee, peanut butter, tahini, falafel, hummus) resolve in the
  graph but have **no allergen links**, so each catalogue ingredient also declares its source ingredients
  (`contains: [wheat]`). **INC-04's allergy check must use `contains`**, or prepared foods will come back UNABLE_TO_CLEAR.
- **Ambiguous KG names use graph ids** (onion, tomato, chickpea, cumin, eggplant, okra, tuna, orange, beef liver, oat).

## 8. Differences from the documentation
- The spec mentions units "pieces, cups"; we offer exactly the household portions FDC publishes for that food (cup,
  slice, tbsp, piece …) and grams otherwise. No invented conversions.
- ERD extensions: see section 3.
- The twin snapshot schema is now 2 (adds `intake`). Older versions keep schema 1.

## 9. Known issues and limitations
| Issue | Impact | Suggested fix | Severity |
|---|---|---|---|
| **The catalogue is a draft**: grams are typical home portions written by Claude Code, `reviewed: false` on every meal | Nutrient totals of catalogue meals are estimates of the recipe, not of a published source | Team (or the dietitian) reviews each meal, sets `reviewed: true`, adds a source; grow to 100–200 by INC-04 | **High (before INC-04)** |
| Nearest-record mappings: ta'meya uses FDC falafel (chickpea-based; Egyptian ta'meya is fava), white cheese uses feta | Small nutrient differences | Team decides whether these are acceptable or needs a cited Egyptian food table | Medium |
| A correction is entered in grams even if the meal used a portion (the meal shows "170 g", not "1 cup") | Cosmetic | Return `portion_id` in meal items and pre-select it when correcting | Low |
| Web preview: a page reload signs you out (from INC-01) | Browser preview only | Web portal (INC-07) uses cookies | Low |
| No password reset (from INC-01) | A user who forgets the password cannot get back in | Emailed 6-digit code | Medium |

## 10. Metrics
- Backend: 113 tests pass (test_app 11, test_inc01_api 20, test_inc01_unit 6, test_inc02_api 18, test_inc02_unit 8,
  test_integration 5, test_kg 45) in about 11 s.
- App: 34 tests pass in 8 suites.
- 34 API operations in the OpenAPI schema (10 new).
- Lint and types: ruff, ruff format, mypy strict (62 files), tsc, ESLint (0 problems), Prettier: all clean.

## 11. Next increment: what the next person needs to know
- **Git:** INC-03 works on the `RAWAN` fork and opens a pull request. Never push to `main` again.
- INC-03 (meals by photo) should turn confirmed photo items into the same `MealIn` body (`food_id` + grams or
  portion) and reuse `POST /meals`, so totals, history and twin versions work the same.
  Use `GET /foods/search` for the user's confirmation step. A predicted item is never "confirmed" until the user saves.
- Reference data commands: `scripts/load_fdc.py` and `python -m app.catalogue.loader`.
- Mobile: meal UI is in `src/components/meal.tsx`, helpers in `src/lib/meals.ts`, hooks in `src/lib/queries.ts`.

## 12. Questions for the team
1. Who reviews the catalogue's 39 draft meals (grams and FDC records), and who grows it to 100–200 meals by INC-04?
2. Are the nearest-record mappings acceptable (ta'meya → FDC falafel, white cheese → feta), or do we need an Egyptian
   food composition table (with a citable source)?
3. Please add the ERD extensions in section 3 to the documentation.
4. Password reset (open since INC-01): in scope for the demo?
