# 02 MVP scope and traceability

The MVP must prove the core idea end to end on a real phone: **a living, versioned digital twin, built from confirmed
records, that recommends meals checked against the person, explains them, and simulates the effect of choices.**

IDs refer to the approved SRS (Chapter 3 of `reference/report/HumanTwin_Final_Report_v2.pdf`):
FR = functional requirement (Tables 3-13 to 3-16), UC = use case (Table 3-19), UI = interface requirement (Table 3-17),
NFR = nonfunctional requirement (Tables 3-22, 3-23).

## In the MVP
| Feature | Requirements | Increment |
|---|---|---|
| Sign-up, sign-in, sign-out, session security | FR01, UC01, NFR07, NFR08, CI01 | 1 |
| Health profile: birth date, gender, height, conditions, allergies, labs with dates and units | FR02, UC02, UI01 | 1 |
| Preferences, dislikes, mandatory dietary rules, budget, location, availability | FR03, UC02 | 1 |
| Goals with dates and targets | FR04 | 1 |
| Medications and supplements with exact product, schedule, food instructions, dates | FR13, UC09, UC10, NFR04 | 1 |
| Versioned twin, linked to source records; history view | FR16, FR17, FR35, UC12, UC21 | 1–2 |
| Manual meal entry, nutrient calculation from FoodData Central, missing ≠ zero, totals per period | FR05, FR06, FR10, FR11, UC05, UC08 | 2 |
| Edit/delete with history and recalculation, no duplicates on retry | FR17, UC13, NFR05, NFR06, CI02 | 2 |
| Meal photo → candidate foods with uncertainty → confirm/correct foods and grams | FR07, FR08, FR09, UC04, UC06, UC07, UI02, SI01 | 3 |
| Recommendations from the meal catalogue through the safety gate, with reasons, sources, timing | FR20–FR23, FR25, FR26, FR28, FR29, FR31, FR32, UC15–UC18, UI04 | 4 |
| Outdated detection when inputs change | FR39 | 4 |
| Visible states: loading, saved, withheld, needs information, incomplete, outdated | UI05, FR30, NFR02, NFR03 | 4 |
| Activity, sleep (overnight intervals), routines, weight and other outcomes | FR12, FR14, FR15, UC11, UI03 | 5 |
| Feedback (followed / partly / declined) updates the twin | FR33, FR34, UC14 | 5 |
| Lifestyle records used in recommendations | FR27 | 5 |
| **Body simulation and what-if comparison** | FR18, FR19 (enabled with validated models), UC20 | 6 |
| Share selected records with a dietitian, grant/revoke | FR36, UC22, NFR07 | 7 |
| Dietitian review (approve / revise / reject with reason, never delays release) | FR37, UC23 | 7 |
| Assistant chat (records data, answers from KG/safety engine; LLM only for wording) | supports UC02, UC11, UC15 | 7 |
| Privacy notice, account and data deletion | NFR09 | 8 |
| Evaluation, safety test set, accessibility | NFR03, NFR10, NFR11, NFR12, NFR13 | 8 |

## Decisions already taken
- **Agent arrangement A0** (rule-based planner, deterministic checks and validator) is the MVP baseline (SDD Table 3-36).
  A1–A4 (language-model roles) are compared later; the interfaces must allow it (see `06_SAFETY_ENGINE_AND_KG.md`).
- **FR19 is enabled** in the MVP only through the validated models in `07_BODY_SIMULATION_SPEC.md`, each with model identity,
  supported population, assumptions and error/uncertainty, exactly as FR19 requires. The documentation (Chapter 1,
  Section 1.8.6, and FR19's "conditional" wording) must be updated by the team to say this; record it in the handoff.
- Recommendations come from a **curated meal catalogue** (SDD design rule), never from free generation.

## Not in the MVP (Project 2)
- Wearable import from Health Connect / HealthKit (FR38): design the data model for it, do not build the import.
- Personal glucose prediction or disease-risk prediction (needs CGM data and clinical validation).
- Agent arrangements A1–A4 with language models, and their comparison experiment.
- Meal plans over several days (single-meal recommendations first).
- Payments, store publication, multi-language UI beyond English (Arabic chat input is welcome; UI in English first).
- Production server, domain and HTTPS (Increment 9, only after the team approves).

## The data risk (read this)
Recommendations are only as good as the meal catalogue. Increment 2 starts a catalogue of **100–200 meals**,
including common Egyptian dishes (for example koshari, ful medames, molokhia, ta'meya, mahshi, fatta), each with an
ingredient list in grams, each ingredient mapped to a FoodData Central record and resolved in the knowledge graph, with
the curator and the source recorded. This is a team task that continues through Increment 4.
