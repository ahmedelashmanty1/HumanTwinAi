# INC-05 Handoff report: Daily records, feedback and progress

- **Date:** 2026-12-19
- **Author:** Claude Code session for Rawan
- **Branch / remote:** `inc-05`, built on `inc-04` (pull request 2), which is built on INC-03 (pull request 1). Committed
  on this Mac only; not pushed.
- **Status:** Built and tested; checked live through the API, the worker and the app in a browser. Not seen on a phone.

## 1. Summary
The twin now takes daily records (sleep, exercise, steps, activity level, stress, energy, symptoms, routines, weight),
answers to suggestions, and one-sentence notes in English or Egyptian Arabic. Answers shape the next suggestion and never
change an old one. A Progress screen shows what was recorded, with gaps left as gaps. No language model is used.

## 2. Acceptance criteria
| Criterion | Result | Evidence |
|---|---|---|
| Sleep 23:00 to 07:00 stored once, on the right day | Met | `test_overnight_sleep_is_stored_once_on_the_wake_up_day_and_stress_stays_unknown`; live, typed in Arabic |
| Missing stress stays unknown | Met | Same test; an entered 0 is kept as 0 |
| Feedback stored with its recommendation and time, new twin version | Met | `test_feedback_changes_the_next_request_and_not_the_old_suggestion`; live (version 7 to 8) |
| Feedback influences the next request, the old one is unchanged | Met | Same test. Live: disliking eggplant left Mesaqa'a out, with "You do not like Eggplant" as the reason |
| Estimated energy labelled as an estimate, with its method | Met | `test_estimated_energy_is_separate_labelled_and_recalculated`; shown on the record's screen with its source |
| No target without a source | Met | `test_every_target_has_a_source_and_none_is_invented`; app test |

Checks run: 470 backend tests, 62 app tests, ruff, mypy, `alembic check`, TypeScript, ESLint and Prettier all pass. The
migration was run down and up on a copy of the development database and kept every row.

## 3. What was built
- **Daily records** (`/api/v1/daily-records`): add up to 10 at once as one twin version, list, correct, delete, history.
- **Feedback** (`POST /api/v1/recommendations/{id}/feedback`): ate it / part of it / not today, reasons, rating, comment,
  dislikes. "I ate this" can add the meal to the log, once.
- **Progress** (`GET /api/v1/progress`): days, averages, weights, references with sources, suggestion counts, adherence.
- **Quick add** (`POST /api/v1/assistant/quick-add`): fixed rules that propose records. Includes the sleep duration the
  old parser missed.
- **App:** quick add and today's records on Today; records beside meals in the Log; record forms, detail and history; the
  Progress screen; the answer form on Suggest; "Your recent records" on each suggestion.

## 4. Choices to know about
- **Quick add asks before saving.** It shows what it understood and the user taps Save. Questions, plans, negations and
  unclear sentences save nothing. Meals, allergies and medicines are sent to their own screens.
- **A night counts on the day the person woke up.** Overlapping sleep or exercise is refused, not added twice.
- **Steps and activity level are one value per day.** A new value corrects the earlier one.
- **Stress, energy and symptoms use 0 to 10**, as the person feels it. It is not a clinical scale.
- **Only activity level changes a check.** It narrows the estimated energy need, which has a source. Sleep, stress, steps
  and exercise are shown as "recorded, not used", because no source on file makes them a meal rule.
- **Ranking is now `ranking-2`.** Rating 4 or 5 raises a meal; 1 or 2, or a decline in the last 30 days, lowers it. "Not
  hungry", "no time" and "ate something else" do not count against a meal. The points are a product choice.
- **The written comment stays out of the twin snapshot.**
- **An answered suggestion is not marked outdated by its own meal or dislike.** A new allergy or medicine still marks it.

## 5. The energy estimate
MET x weight x hours, from the **2024 Adult Compendium of Physical Activities** (doi:10.1016/j.jshs.2023.10.010). The 16
values are in `data/science/activity_met.csv`, each with its code and page. The source covers ages **19 to 59** and says it
was not made for one person's exact energy use. Outside that age, or without weight or date of birth, the app gives no
number and says why. The estimate includes resting energy and is never subtracted from food.

## 6. Changes from the planned ERD
- `daily_record`: `label`, `end_time`, `local_date`, `parent_id`, `detail`, `deleted_at`. An estimate is its own row,
  linked to the exercise by `parent_id`.
- `feedback`: `replaced_by` (a changed answer keeps the old one) and `meal_id`.
- `meal.source` also accepts `recommendation`.
- The twin snapshot has two new sections, `lifestyle` and `feedback`. Older versions were not rewritten.

Migration: `20261219_dbe0a3b2886f`. **Dependencies:** none added. **Tools installed:** none.

## 7. Found and fixed on the way
- The same moment was written with two time zones in the twin, which showed a false change in the history. Times in the
  twin are now always UTC. This was found in the live check and has a test.

## 8. Known issues and limitations
- **An exercise saved before weight and date of birth are known keeps "no estimate"** until it is corrected.
- **Quick add knows common wording only.** Distances ("5 km"), dates other than today and yesterday, and mixed sentences
  it cannot fully read are refused.
- **Watches and phone health data are not connected.** All records are typed.
- **Progress charts** show at most the last 30 days. The server accepts up to 92.
- On web, reloading the page signs the user out, as designed in INC-01.
- Still open: salt is missing from catalogue recipes, 39 meals are not reviewed, the DRI values need comparing with the
  National Academies tables, Groq was never evaluated, and CI on pull requests 1 and 2 waits for the team account.

## 9. How to run and test it
```bash
docker compose up -d --build
cd services/api && uv run alembic upgrade head && uv run pytest
cd apps/mobile && npx jest
```

## 10. For the next increment (INC-06, simulation)
- Weight history, activity level and exercise are ready as inputs; estimated values carry `is_estimated`.
- The Twin Lab tab is still a placeholder.
