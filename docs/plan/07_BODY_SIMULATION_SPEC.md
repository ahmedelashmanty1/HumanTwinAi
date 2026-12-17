# 07 Body simulation ("Twin Lab") specification

The simulation is a **core feature**: the user asks "what if?" and the twin shows the effect on their body, grounded in
published science. It implements **FR18** (meal/plan comparison on the same state, sources and constraints) and
**FR19** (prediction enabled only with an evaluated model, showing model identity, supported population, input state,
horizon, assumptions, uncertainty, and later comparison with observations).

## Principles (non-negotiable)
1. **Only validated or official models.** Every output names its model and reference. No invented formulas, no LLM numbers.
2. **Population gate.** Each model has a validated population. Outside it (age < 18, pregnancy or breastfeeding, missing
   height/weight/age/sex, conditions the model excludes), the simulation is **not run**; the app explains why.
3. **Uncertainty always shown.** Ranges, not single lines. Assumptions listed in plain words.
4. **Never prescriptive or diagnostic.** "If you keep this pattern, the model estimates..." Never "you will".
5. **Separate from records.** A simulation never changes meals or the twin; runs are stored in `simulation_run` with
   inputs, twin version, model ID and version (NFR11). Saving a comparison stores a `meal_comparison`.
6. **Safety still applies.** An alternative meal in a what-if passes the same safety checks (FR32); a FAILED alternative
   is shown as blocked, with its reason, never simulated as if it were acceptable.

## Level 1: Today's effect (exact calculation, MVP)
**Question:** "If I eat meal B instead of meal A today, how do my day's nutrients compare with my reference values?"
- Inputs: confirmed meals already eaten today, candidate meal(s) with grams, the twin's profile (age, sex, height,
  weight, activity level, goal, conditions), medications.
- Calculation: FoodData Central nutrients × grams (missing stays unknown and is flagged); day totals with A and with B.
- References (load into `data/science/` with source and edition):
  - **Dietary Reference Intakes** (U.S. National Academies of Sciences, Engineering, and Medicine): Acceptable
    Macronutrient Distribution Ranges for adults (carbohydrate 45–65 %, fat 20–35 %, protein 10–35 % of energy);
    sodium Chronic Disease Risk Reduction intake (2,300 mg/day for adults); fibre Adequate Intake (14 g per 1,000 kcal);
    energy requirement from the official **Estimated Energy Requirement** equations (DRI for Energy, 2023).
    Verify each value against the National Academies source before use and record the exact table in `data/science/`.
  - Added/free sugars: below 10 % of energy (WHO guideline on sugars intake; Dietary Guidelines for Americans), shown
    only when the food record separates sugars.
- Output: per nutrient, today's total with A and with B, the reference range, and a status (below / within / above /
  unknown). Medication label timing (KG rule R7) shown as source text if relevant.

## Level 2: Weight over weeks (validated dynamic model, MVP)
**Question:** "If I keep this change (e.g. lentils instead of rice at lunch, 5 days a week), what happens to my weight
over 4, 8, 12 weeks?"
- **Model:** the NIH **dynamic adult body-weight model** (Hall et al.), as used in the NIH Body Weight Planner.
  - Chow CC, Hall KD. The dynamics of human body weight change. *PLoS Comput Biol* 2008;4(3):e1000045.
  - Hall KD. Predicting metabolic adaptation, body weight change, and energy intake in humans. *Am J Physiol Endocrinol
    Metab* 2010;298(3):E449–E466.
  - Hall KD, Sacks G, Chandramohan D, et al. Quantification of the effect of energy imbalance on bodyweight.
    *Lancet* 2011;378(9793):826–837 (adult implementation validated with real data).
  - **Reference implementation for porting and testing:** the R package **`bw`** (CRAN, version 1.0.0, MIT licence;
    function `adult_weight(bw, ht, age, sex, EIchange, NAchange, PAL, ...)`). Port the adult model to Python
    (`simulation/hall_adult.py`), then **validate**: run the same inputs in R `bw` and in Python; daily body weight must
    match within 0.1 kg over 365 days for at least 10 test persons. Keep the comparison as a test fixture.
    If R is not available, generate the fixtures once with Docker (`rocker/r-ver` image) and commit them.
- Inputs: baseline weight, height, age, sex, physical activity level (from activity records; default 1.6 labelled as an
  assumption if unknown), baseline energy intake (estimated from recorded meals over the last 7–14 days **or** from the
  Estimated Energy Requirement at weight stability; the app shows which one and why), the daily energy change caused by
  the scenario × frequency per week, optional sodium change.
- Output: daily weight trajectory for each scenario (current vs change), at 4/8/12 weeks.
- **Uncertainty:** run the model across a documented range (e.g. ±10 % of baseline intake for under-reporting,
  PAL ±0.1) and show the band; state that individual responses vary.
- **Population gate:** adults (18+), not pregnant or breastfeeding; flag BMI extremes and conditions affecting weight
  regulation as "model may not apply"; never run for minors.
- **Calibration with real observations (FR19, "compare with later observations"):** when the user logs weights, plot
  them on the predicted band and compute the mean absolute error; show "model vs your measurements" honestly.
  Optional (stretch): estimate the energy-intake offset from observed weight change (Hall & Chow, *Am J Clin Nutr* 2011,
  "Estimating changes in free-living energy intake and its confidence interval") and label it as an estimate.

## Level 3: Blood-sugar load of a meal (population estimate, MVP)
**Question:** "Which meal gives a bigger blood-sugar load?"
- Source: **Atkinson FS, Brand-Miller JC, Foster-Powell K, Buyken AE, Goletzke J. International tables of glycemic index
  and glycemic load values 2021: a systematic review. *Am J Clin Nutr* 2021;114(5):1625–1632. doi:10.1093/ajcn/nqab233.**
  Extract only the GI values needed for catalogue foods into `data/science/gi_values.csv` with the table row reference.
  Check the licence/permitted use of the tables and record it.
- Calculation: glycemic load = GI × available carbohydrate (g) ÷ 100, per food, summed per meal; categories per meal
  per the source's convention. Foods without a GI value → GL unknown (never assumed).
- Label clearly: "population average from GI tables; your personal response can differ". No personal glucose curve.

## Not simulated in the MVP (explain in the app if asked)
- Personal blood-glucose curves (needs continuous glucose monitor data, e.g. Zeevi et al. 2015 in Chapter 2).
- Disease risk, lab values, sleep or stress effects (no validated model wired in yet); sleep and activity are used as
  context (activity sets PAL in Level 2).

## "Twin Lab" UX (must feel premium and clear; see `08_UX_UI_GUIDELINES.md`)
- **Entry points:** from a recommendation ("Simulate"), from any logged meal ("What if I had eaten..."), and a Twin Lab tab.
- **Compare screen:** meal A vs meal B side by side (swap with a gesture); each shows its safety status chips first.
- **Three tabs:** *Today* (nutrient bars against reference ranges, animated when switching A/B),
  *Weeks* (weight band chart, 4/8/12-week toggle, "times per week" slider, current vs change), *Blood sugar load*
  (GL gauge per meal with category).
- **Assumptions drawer** on every tab: model name, reference, population, inputs used (with twin version), unknowns,
  uncertainty method. One tap to see the source.
- **Population gate banner** when the model does not apply, with the reason.
- **Save comparison** creates a `meal_comparison`; never changes the meal record (FR18).
- Accessibility: charts have text equivalents; colour is never the only signal.

## Acceptance tests (minimum)
- Hand-calculated nutrient totals match Level 1 outputs; missing nutrients appear as unknown.
- Python Hall model matches R `bw` fixtures within 0.1 kg/day over 365 days for ≥ 10 persons.
- Population gate blocks age 16, pregnancy, and missing height; message shown.
- GL equals GI × available carbs / 100 on fixtures; unknown GI stays unknown.
- A what-if alternative containing a user allergen shows FAILED and is not simulated as acceptable.
- Every `simulation_run` stores model ID/version, inputs, twin version, outputs; a re-run reproduces the same numbers.
