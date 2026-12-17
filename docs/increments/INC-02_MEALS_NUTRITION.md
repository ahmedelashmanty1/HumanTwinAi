# INC-02 Meals by hand, nutrients and the meal catalogue

**Goal:** the user logs meals manually, sees correct nutrient totals (unknown stays unknown), corrects them with history,
and every confirmed meal updates the twin. The team's meal catalogue is started.
**Requirements:** FR05, FR06, FR10, FR11, FR17, UC05, UC08, UC13, UC21, NFR05, NFR06, SI02.
**Git:** push to `main`. **This is the last increment that pushes to `main`.**

## Prerequisites
- Download **USDA FoodData Central** CSV releases (Foundation Foods and SR Legacy) with a script (`scripts/load_fdc.py`)
  that records the release date and checksums. Do not commit the raw files.

## Tasks
1. Load FDC into `food` / `food_nutrient` (energy, protein, carbohydrate, fat, fibre, sugars, sodium, potassium,
   saturated fat, and others available); a missing nutrient is **absent**, never zero.
2. Food search API (name, FDC id) with ranking; Arabic/Egyptian names via an alias table curated by the team.
3. Manual meal entry: time, foods, quantities and units (grams, pieces, cups with conversions from FDC portions where
   available; otherwise ask for grams); confirmation; edit and delete keep history and recalculate (FR17, NFR06).
4. Totals per meal, day and selected period; incomplete totals clearly marked (FR11).
5. **Meal catalogue v0**: data format in `data/catalogue/` (YAML or CSV): name, cuisine, meal type, tags, cost level,
   ingredients with grams, each ingredient → FDC id and KG ingredient name, curator, source, reviewed flag. Loader with
   validation: every ingredient must resolve in FDC and the KG, otherwise the meal is rejected with a report.
   Seed at least **30 meals** now (including Egyptian dishes); the team grows it to 100–200 by Increment 4.
   Port the legacy demo's 10 foods and 4 meals as the first entries (meal A is a test fixture with peanut).
6. Mobile: meal log screen (manual), food search with grams stepper, nutrient preview, day totals, meal history with edits.
7. Each confirmed meal creates a new twin version; the twin snapshot holds recent intake summaries.

## Acceptance criteria
- [ ] Known examples match hand calculations (fixture of at least 5 meals); a food with a missing nutrient shows "unknown" and the total is marked incomplete.
- [ ] Editing a portion changes totals once and keeps the previous version; a retried save creates no duplicate.
- [ ] Catalogue loader rejects a meal with an unresolved ingredient and lists why; ≥ 30 meals load cleanly.
- [ ] Unknown food names are never guessed (search shows "not found, add by FDC search or ask the team").
- [ ] CI green; tests for calculator (hypothesis), endpoints and screens.

## Handoff
`docs/handoff/INC-02_HANDOFF.md`, update `LATEST.md`, tag `inc-02-done`, push to `main`, **stop**.
In the handoff, remind the user: the next increment works on the `RAWAN` fork.
