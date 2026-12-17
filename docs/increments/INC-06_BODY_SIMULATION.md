# INC-06 Body simulation ("Twin Lab")

**Goal:** the core "what if" experience: compare meals or habits and see the effect today, over weeks, and on
blood-sugar load, from validated science, with assumptions and uncertainty, in a beautiful, clear UI.
**Requirements:** FR18, FR19 (enabled with validated models), UC20, UI04; NFR11, NFR12. Full spec:
`docs/plan/07_BODY_SIMULATION_SPEC.md` (read it completely before starting).
**Git:** `RAWAN` fork only; pull request at the end.

## Prerequisites
- R (only to generate validation fixtures): prefer the Docker image `rocker/r-ver` with `install.packages("bw")`; do not
  install R on the Mac unless the user asks.
- Science data in `data/science/`: DRI values (from INC-04), EER equations (DRI for Energy, 2023), GI values extracted
  from Atkinson et al. 2021 for catalogue foods, each with source and licence note. Verify every value against its source.

## Tasks
1. `simulation/day_effect.py` (Level 1): day totals with meal A vs B against DRI ranges; unknowns flagged.
2. `simulation/hall_adult.py` (Level 2): port the adult dynamic model from R `bw::adult_weight`; generate fixtures for
   ≥ 10 persons × 365 days in Docker R; Python must match within 0.1 kg per day. Baseline intake from recorded meals
   (7–14 days) or EER at stability, with the choice shown; PAL from activity records (default 1.6 as a labelled assumption).
   Uncertainty band from documented input ranges. Population gate.
3. `simulation/glycemic.py` (Level 3): GL = GI × available carbs ÷ 100 per food, summed per meal; unknown GI stays unknown.
4. Scenario API: create a scenario (replace meal X with Y, N times per week, for H weeks; or a single-day swap); runs in
   the worker; stores `simulation_run` (model ID/version, inputs, twin version, outputs); identical inputs reproduce outputs.
5. Safety inside simulation: alternatives pass the safety checks first; FAILED alternatives are shown blocked, not simulated.
6. Calibration: when weights are logged, show observations on the predicted band and the mean absolute error (FR19).
   Optional stretch: energy-intake offset estimate (Hall & Chow 2011), clearly labelled.
7. **Twin Lab UI** (spend real design effort here): compare screen, tabs Today / Weeks / Blood sugar load, animated
   transitions between A and B, weight band chart with 4/8/12-week toggle and "times per week" slider, GL gauge,
   assumptions drawer with sources, population-gate banner, save comparison. Accessible text equivalents for charts.
8. Documentation note for the team: Chapter 1 (1.8.6) and FR19 must be updated to describe the enabled simulation;
   put the exact suggested wording in the handoff.

## Acceptance criteria
- [ ] All tests in the "Acceptance tests" list of `07_BODY_SIMULATION_SPEC.md` pass.
- [ ] Every simulation screen shows model, reference, population, assumptions and uncertainty, and never says "you will".
- [ ] A 16-year-old profile, a pregnancy flag and a missing height each block Level 2 with a clear message.
- [ ] Saving a comparison never changes the meal record (FR18).
- [ ] The UI reviewed on a real phone at normal and large text; screenshots in the handoff.

## Handoff
`docs/handoff/INC-06_HANDOFF.md` (with screenshots and the validation table vs R `bw`), update `LATEST.md`,
push to `RAWAN`, open the pull request, **stop**.
