# Legacy demo (reference only)

The team's earlier demo, copied from `~/Downloads/HumanTwin_Demo` on 17 Dec 2026.
**Port** these parts (tested, keep behaviour): `HumanTwin_KG/` (KG v5: engine, rules R1–R12, facts, RAG, data,
`humantwin.lbug`), and the logic in `app/backend/safety.py`, `kg_bridge.py`, `catalogue.py` (10 foods, 4 meals),
`vlm.py` (prompt and parsing), `chat.py` (rule-based assistant, English and Egyptian Arabic).
**Do not copy** the structure, the SQLite store, the HTML front ends or the stage/QR demo features.
The Windows `HumanTwin_KG/wheels/` folder was left out: install `ladybug==0.23.1` from PyPI instead.

Verified behaviour (end-to-end run on Linux, 17 Dec 2026): KG counts 30,020 foods / 1,507 drugs / 23,531 studies /
73 products / 14 allergen links; peanut meal BLOCKED (R1); metformin without product → NEEDS_INFORMATION (R6);
with product → RELEASED "Chicken, lentils, vegetables" with the label text "take metformin with meals" (DailyMed);
KG off → INCOMPLETE; "Can I eat tahini?" with a sesame allergy → refused (R1).
Known gaps found: no dietitian sharing/review endpoints; sleep not parsed by the assistant ("I slept 6 hours");
the assistant says "find you a safe meal" (contradicts the no-"safe" rule); 4-meal catalogue; Windows-only launcher.
