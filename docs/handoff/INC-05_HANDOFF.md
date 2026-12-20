# INC-05 Handoff report: Daily records, feedback and progress

- **Date:** 2026-12-19
- **Author:** Claude Code session for Rawan
- **Branch / remote:** `inc-05` on the `rawanalalfy` fork, with a pull request to the team's `main`. Built on `inc-04`
  (pull request 2), which is built on INC-03 (pull request 1): merge in that order.
- **Status:** Built and tested; checked live through the API, the worker and the app in a browser. Not seen on a phone.

## 1. Summary
The twin now takes daily records (sleep, exercise, steps, activity level, stress, energy, symptoms, routines, weight),
answers to suggestions, and one-sentence notes in English or Egyptian Arabic. Answers shape the next suggestion and never
change an old one. A Progress screen shows what was recorded, with gaps left as gaps.

**Second round, same day**, at Rawan's request: quick add now reads free wording (section 11), and the phone's health app
can fill in records by itself (section 12). **The phone part has never run on a real phone.**

## 2. Acceptance criteria
| Criterion | Result | Evidence |
|---|---|---|
| Sleep 23:00 to 07:00 stored once, on the right day | Met | `test_overnight_sleep_is_stored_once_on_the_wake_up_day_and_stress_stays_unknown`; live, typed in Arabic |
| Missing stress stays unknown | Met | Same test; an entered 0 is kept as 0 |
| Feedback stored with its recommendation and time, new twin version | Met | `test_feedback_changes_the_next_request_and_not_the_old_suggestion`; live (version 7 to 8) |
| Feedback influences the next request, the old one is unchanged | Met | Same test. Live: disliking eggplant left Mesaqa'a out, with "You do not like Eggplant" as the reason |
| Estimated energy labelled as an estimate, with its method | Met | `test_estimated_energy_is_separate_labelled_and_recalculated`; shown on the record's screen with its source |
| No target without a source | Met | `test_every_target_has_a_source_and_none_is_invented`; app test |

Checks run: 512 backend tests, 76 app tests, ruff, mypy, `alembic check`, TypeScript, ESLint and Prettier all pass. The
migration was run down and up on a copy of the development database and kept every row (both migrations).

## 3. What was built
- **Daily records** (`/api/v1/daily-records`): add up to 10 at once as one twin version, list, correct, delete, history.
- **Feedback** (`POST /api/v1/recommendations/{id}/feedback`): ate it / part of it / not today, reasons, rating, comment,
  dislikes. "I ate this" can add the meal to the log, once.
- **Progress** (`GET /api/v1/progress`): days, averages, weights, references with sources, suggestion counts, adherence.
- **Quick add** (`POST /api/v1/assistant/quick-add`): reads one sentence and proposes records (section 11).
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

- `daily_record.external_id`: the phone's own ID of an imported record.

Migrations: `20261219_dbe0a3b2886f`, then `20261219_5a9bc751e96e`. **Dependencies:** see section 12. **Tools installed:**
none.

## 7. Found and fixed on the way
- The same moment was written with two time zones in the twin, which showed a false change in the history. Times in the
  twin are now always UTC. This was found in the live check and has a test.

## 8. Known issues and limitations
- **An exercise saved before weight and date of birth are known keeps "no estimate"** until it is corrected.
- **Quick add can still fail to read a sentence.** It then asks again or offers the form; see section 11.
- **The health import is untested on a phone**; see section 12. Watches have no connection of their own.
- **A distance without a time gets no energy estimate.** The app asks for the minutes, and they are optional.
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

## 11. Quick add in free wording
**How it reads.** Fixed rules go first and answer at once. If they cannot account for every number in the sentence, a free
language model fills in a small form. Fixed code then checks that each number, clock time and name is in the person's own
sentence, and refuses anything that is not. The person still sees the result and taps Save. If something is missing, the
app asks for it. This changes the plan, which had fixed rules only; no safety check uses the model.

**Scores** on `data/eval/quick_add_sentences.csv` (175 sentences, 93 English and 82 Egyptian Arabic, all written by Claude,
not by real users):

| | Right | Wrong | Not read, asks again |
|---|---|---|---|
| Old reader (first 115 sentences) | 60 | 5 | 50 |
| New reader, first time it saw the last 60 sentences | 54 | 1 | 5 |
| New reader now, all 175 | 171 | 0 | 4 |
| New reader now, fixed rules only | 118 | 0 | 57 |

**Use 54 of 60 (90%) as the honest figure.** The 171 comes after fixing mistakes found in these same sentences. Full
output: `docs/evaluation/quick_add_reader.txt`. A further 50 tricky sentences exposed errors the set had missed, now fixed
and tested: a dropped "ونص", "١٢ بليل" read as noon, the wrong night for "yesterday from 11", and "500 m" read as minutes.
Collecting real sentences from the team is the best next test.

**Running it.** `.env`: `LLM_ENABLED=true`, `LLM_PROVIDER=ollama` (free, on this Mac, `qwen3.5:9b`, about 3 s a sentence;
Ollama must be running) or `groq` (free tier, needs the team's key, **not tested**). Without a model the rules work alone.
Only the sentence is sent, with no name, ID or profile, and it is never logged. 20 sentences a minute for each person.

```bash
cd services/api && uv run python -m app.assistant.evaluate auto all
```

## 12. Phone health apps
**What it does.** Me > Phone health data reads steps, sleep, exercise and weight from **Health Connect** (Android) or
**Apple Health** (iPhone), up to 30 days back. Read only. It runs when the app opens, at most once an hour, and only after
the person connects it and allows it on the phone's own screen. They can stop it at any time.

**Rules** (`POST /api/v1/health-import`, FR38):
- The same event counts once. A value that changed on the phone is a correction, with its history.
- What the person typed, corrected or deleted wins over the phone.
- Each record shows its source, for example "From Health Connect (Samsung Health)". Calories are not imported.
- One import creates one twin version, and none when nothing changed.

**What was checked:** the server, live, with made-up phone data; the reading code, with a simulated phone library; the
generated Android and iPhone projects, which ask only for the four read permissions; and the app bundle for both.
**What was not checked:** the permission screen and real data on any phone, and the native build itself. This Mac has
neither Xcode nor the Android tools.

**To try it on a phone:** it cannot run in Expo Go. It needs our own installed build, made with the Android tools or Expo's
cloud build (an Expo account). Publishing on Google Play also needs Google's health data declaration and a privacy policy.
An iPhone build needs Apple signing; check Apple's current terms first.

**Known gaps:** steps of 0 are left out, because the phone gives 0 both for "none" and for "not recorded". On iPhone, if a
watch sends an earlier part of a night later, the first import of that night stays. Two apps that record the same workout
count once, whichever comes first.

**New app dependencies:**
| Package | Why |
|---|---|
| `react-native-health-connect` 5.2 | Reads Health Connect. Version 6 needs a newer React Native |
| `@kingstinct/react-native-healthkit` 16.2 | Reads Apple Health |
| `react-native-nitro-modules` 0.37 | Required by the package above |
| `expo-build-properties` 58.0 | Sets Android 8 as the oldest version, which Health Connect needs |

## 13. Recheck of INC-03, INC-04 and INC-05 before merging (2026-12-19)

**Method:** each branch checked on its own from a fresh GitHub clone and an empty database; a merge rehearsal; all 39
catalogue meals read against nine allergies and eight diet rules; a live run with throwaway accounts.

**Fixed (in this branch):**
| Requirement | What was wrong | Now |
|---|---|---|
| Table 3-20, Detect Duplicate Meal | The same meal could be logged twice without a question | Same foods within 30 minutes: asked first, by hand, by photo and from a suggestion |
| Table 3-20, Resolve Profile Conflict | A food both liked and an allergen was not pointed out | Both are shown; the allergy applies until the user changes one |
| FR04, FR23 | A blood-sugar goal was ignored silently | The suggestion says it was not used, because no sourced limit is on file |
| FR34 | "I ate this" changed to "Not today" left the meal in the log without saying so | The app says it still counts and where to delete it |
| FR02 | "shellfish" is not a name the graph knows, so it blocked every meal without help | The app offers "Crustacean shellfish"; it is never applied by itself |

**Still open:**
- NFR01: photo analysis p95 was 11.5 s, over the 10 s target (within the 30 s limit). Record the reason or change the target.
- INC-03: the two photo models were not compared, because there is no Groq key.
- FR38 (phone import) is outside the MVP in the plan, and quick add uses a model although INC-05 said not yet. Both were
  asked for. The plan and report need updating.
- Any recorded condition, most medicines, and people whose age has no sourced sodium level get no suggestion.
- Pregnancy is only known if typed as a condition. The app does not ask. INC-06 must ask before a simulation.
- Table 3-20, Clarify Ingredients: the app says oil cannot be seen, but does not ask how much was used.

**Merging:** use "Create a merge commit", in the order PR 1, 2, 3 (rehearsed, no conflicts). "Squash and merge" gave 8
conflicting files at PR 2.
