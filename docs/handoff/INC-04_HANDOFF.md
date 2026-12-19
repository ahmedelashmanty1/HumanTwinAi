# INC-04 Handoff report: Recommendations and the safety gate

- **Date:** 2026-12-19
- **Author:** Claude Code session for Rawan
- **Branch / remote:** `inc-04` on the fork `rawanalalfy/HumanTwinAi`, with
  [pull request 2](https://github.com/gradproject183-svg/HumanTwinAi/pull/2) to the team's `main`. It is built on INC-03
  (pull request 1), so that one merges first. The team merges both.
- **Status:** Built and tested; checked live through the API, the worker and the app in a browser. Not seen on a phone.

## 1. Summary
"What should I eat?" now works. The app reads one version of the twin, takes out meals the person cannot have, ranks the
rest and shows the first meal that passes five fixed checks. Each check opens to its reason, rule and source. If no meal
passes, the app says why, or what to add. If the record changes later, the suggestion is marked outdated and kept.
No language model takes part in any step.

## 2. Acceptance criteria
| Criterion | Result | Evidence |
|---|---|---|
| Peanut meal BLOCKED (R1) | Met | `test_the_peanut_meal_is_blocked_by_rule_r1`; live run |
| Metformin without product → NEEDS_INFORMATION (R6); with product → RELEASED with label timing and DailyMed source | Met | `test_metformin_needs_its_product_then_shows_the_label_timing`; live run |
| Knowledge graph off → INCOMPLETE, never PASSED | Met | `test_knowledge_graph_off_is_incomplete_never_passed` (test only; the live graph was not switched off) |
| Safety suite: every rule R1–R12 and every status | Met | `tests/test_inc04_unit.py`. R4 and R9 cannot come from catalogue meals today and are tested with constructed input |
| No response or screen says "safe" | Met for our own text | Tests scan messages, checks, rule texts, reasons and the app screen. R5's original wording contains the word, so the app shows it reworded. Label and study titles are shown as their sources wrote them and are not scanned |
| Each explanation sentence maps to a recorded input or source | Met | Every sentence carries a `basis`; `test_every_explanation_sentence_has_a_basis` |
| A new allergy after release → OUTDATED with reason and original context | Met | `test_a_new_allergy_after_release_marks_it_outdated_and_keeps_it`; seen in the app |
| A new allergy during generation forces a recheck | Met | `test_a_change_during_the_check_runs_everything_again` |
| p95 response time | **p95 0.87 s** (budget 60 s) | 60 live requests with two medicines: p50 0.69 s, max 0.90 s. 40 requests with an allergy: p95 0.56 s. One user at a time, on this Mac |

Checks run: 394 backend tests, 46 app tests, ruff, mypy, `alembic check`, TypeScript, ESLint and Prettier all pass.

## 3. The port from the legacy code
The original `safety.py` was run unchanged on the graph for 190 cases and its decisions were saved in
`tests/data/legacy_safety_golden.json`. The new code gives the same result for checks 1–3 and the same verdict in all 190.
**Intended differences:**
- **Check 4** now compares real numbers, so "not applicable" became PASSED, FAILED or UNRESOLVED.
- **Try the next meal** (Rawan's decision, 2026-12-19). The legacy code stopped at the first meal it could not clear. The
  SRS (Table 3-21) withholds only when no other meal passes. The limit of 2 refinements is gone. A gap in the person's own
  record still stops the search, because every meal would end the same way.
- **Version check:** any newer twin version triggers a full recheck, not only one that changes the signature.
- **Outdated detection** also covers dietary rules, date of birth, and meals logged later that push the day over a limit.

## 4. Check 4: what blocks a meal
Reference values are daily. Today's logged meals plus the suggested meal are compared with them (Rawan's decision). No
share of a day per meal is invented.
| Value | Effect |
|---|---|
| Sodium above 2,300 mg (CDRR) | Blocks |
| Energy above the person's highest estimated need (very active) | Blocks, only for a weight-loss or maintenance goal |
| Carbohydrate, fat, protein, fibre | Information and ranking only |
| Added sugars | Not checked: FoodData Central rarely reports them |
| A recorded condition | UNRESOLVED, so nothing is suggested: no sourced limit is on file |
| No date of birth; or no height/weight with a weight goal | Asks for it |

**The source still needs one check by the team.** The values in `data/science/dri_*.csv` were read from **Health
Canada's** official DRI tables on 2026-12-19. The National Academies pages could not be opened from here (blocked). The
brief asks for that source, so someone should compare the two files with it. Also, Health Canada's energy page prints no
unit and names no report; "kcal/day" and "2023 edition" are our reading.

## 5. What was built
- `app/safety/`: checks and verdict, reference values, graph access, twin signature.
- `app/recommend/`: role interfaces, rule-based roles (A0), dietary rules, ranking, coordinator, explanation, worker job
  (60 s), API.
- **API** (`/api/v1/recommendations`): `POST` ask, `GET /{id}`, `POST /{id}/alternative`, `GET` history.
- **App:** the Suggest tab with every state. "I'll eat this" and "Not today" are visible but disabled until INC-05.
- **Stored per request:** every role's result, every check with rule, evidence and graph queries, evidence links, twin
  version and engine versions (about 15 kB each on average).
- **Database:** no migration. **Dependencies:** none added. **Tools installed:** none.
- **Settings:** `RECOMMENDATION_TIMEOUT_S` (60) and `SCIENCE_DATA_DIR`; compose mounts `data/science` read-only.

## 6. Found and fixed on the way
- **Hidden medicine studies.** Asked by a food's graph id, the graph misses studies filed under its plain name: orange +
  ciprofloxacin has 4 human studies and returned none. The app now also searches by exact name. The graph is unchanged.

## 7. Known issues and limitations
- **Sodium is understated.** Catalogue recipes list no salt and most of their FoodData Central records are "without salt"
  (Koshari shows 18 mg). The app says so on every suggestion. Fix: add salt grams to the recipes when they are reviewed.
- **39 catalogue meals** (target 100+), and **none is reviewed** yet. The app shows this on each suggestion.
- **Hand-typed meals are not checked for allergies** when logged (INC-02). Photo meals ask (INC-03).
- **Medicines:** the graph covers 8. Any other medicine taken by mouth means nothing can be suggested.
- **Dietary rules:** vegetarian, vegan, pescatarian, halal, "no pork" and "no <food in the catalogue>" work. Others, such as
  "no gluten" or "kosher", are refused with a request to reword. Halal cannot confirm how meat was slaughtered.
- **Activity and sleep** are reported as not recorded; they do not affect ranking. **Budget** works only as low, medium or
  high, because there are no prices.
- Ranking points are a product choice, not a health claim (`PreferenceRules`, version `ranking-1`).

## 8. How to run and test it
```bash
docker compose up -d --build
cd services/api && uv run pytest
cd apps/mobile && npx jest
```
Then open the Suggest tab. Ollama is not needed.

## 9. For the next increment (INC-05)
- Feedback has its table; the two buttons are in place. Meals a dietitian rejects are already left out.
- Open from INC-03: Groq was never evaluated (needs a key); CI on pull requests 1 and 2 waits for the team account's approval.
