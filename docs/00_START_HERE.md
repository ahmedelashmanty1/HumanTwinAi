# HumanTwin AI MVP: start here (brief for Claude Code)

You are the lead engineer building the **HumanTwin AI MVP**: a mobile app (Android first, then iOS) with a Python backend.
This file is your entry point. Read it fully, then read the files it points to **before writing any code**.

## 1. What HumanTwin is (one paragraph)

HumanTwin AI keeps a **living digital twin of a person**. The twin is built only from records the user has confirmed:
meals (photo or manual), physical activity, sleep, weight, medications and supplements, health conditions, allergies,
goals and food preferences. Every confirmed change creates a **new twin version**; nothing is overwritten. The twin is
used for three things:

1. **Recommend meals** that pass a **safety gate of fixed rules** (allergies, food–drug interactions, nutrient limits,
   current twin version) before they ever reach the user, each with its reasons and sources.
2. **Simulate the body**: "what if I eat this instead of that?" The app shows today's effect, the weight trend over
   weeks and the blood-sugar load, each from a **published, validated scientific model**, with its assumptions and
   uncertainty shown. This is a core feature, not an extra.
3. **Learn from feedback**: what the user followed or declined updates the twin (not a model).

The product is the team's graduation project at AASTMT (College of Computing and IT) and is intended to become a real
product. The full approved documentation (SRS and SDD, Chapters 1 to 3) is in `reference/report/`.

## 2. Read these, in this order

| # | File | Why |
|---|---|---|
| 1 | `CLAUDE.md` | Non-negotiable rules. Copy it to the repository root in Increment 0. |
| 2 | `plan/01_PRODUCT_AND_CORE_IDEA.md` | The idea, users and the core loop |
| 3 | `plan/02_MVP_SCOPE_AND_TRACEABILITY.md` | What is in and out, mapped to FR/UC/NFR IDs |
| 4 | `plan/03_TECH_STACK.md` | Fixed technology choices |
| 5 | `plan/04_ARCHITECTURE_AND_REPO.md` | Services, folders, Docker Compose |
| 6 | `plan/05_DATA_MODEL.md` | Database tables (from the approved ERD) |
| 7 | `plan/06_SAFETY_ENGINE_AND_KG.md` | The safety gate and the knowledge graph (port, do not rewrite) |
| 8 | `plan/07_BODY_SIMULATION_SPEC.md` | The simulation: models, formulas, limits, UX |
| 9 | `plan/08_UX_UI_GUIDELINES.md` | Brand, colours, fonts, screens |
| 10 | `plan/09_GIT_WORKFLOW.md` | Where to push in each increment (main first, then the RAWAN fork) |
| 11 | `plan/10_TESTING_QUALITY_SECURITY.md` | Tests, quality gates, privacy |
| 12 | `increments/INC-00 ... INC-09` | One spec per increment |
| 13 | `handoff/HANDOFF_TEMPLATE.md` | The report you write at the end of every increment |

Reference material (read when a spec points to it):
- `reference/report/HumanTwin_Final_Report_v2.pdf` (+ `.docx`, + `.txt` for grep): Chapters 1–3. **Chapter 3 is the SRS/SDD.**
- `reference/design/`: ERDs, system components, KG and agentic AI design, tech stack recommendation, draw.io diagrams.
- `reference/legacy_demo/`: the team's earlier demo. **Its `HumanTwin_KG/` (knowledge graph v5) and `app/backend/safety.py`
  logic are tested and must be ported, not rewritten.** Everything else in it is a throwaway prototype: do not copy its
  structure, SQLite store or UI.
- `reference/brand/`: brand board (palette and type for the UI).

## 3. How you work (every increment)

1. **Before starting an increment:** read its spec in `increments/`, read the previous handoff report in `docs/handoff/`
   of the repository, and list what you will build. Ask the user only if something is genuinely ambiguous.
2. **Install only what this increment needs.** Each spec has a *Prerequisites* section. Check if a tool exists first
   (`which`, `--version`); if not, tell the user what you will install and why, then install it. Never install
   ahead of time.
3. **Build in small, tested steps.** Run the tests and the app after each step. Never leave the build broken.
4. **Meet every acceptance criterion** in the spec. If one cannot be met, say why in the handoff; never fake it.
5. **Write the handoff report** `docs/handoff/INC-XX_HANDOFF.md` from `handoff/HANDOFF_TEMPLATE.md`, and update
   `docs/handoff/LATEST.md` to point to it. Other team members continue from this file, so it must be complete.
6. **Commit and push** according to `plan/09_GIT_WORKFLOW.md` (main for Increments 0–2, the `RAWAN` fork from
   Increment 3 on; never push to `main` from Increment 3 on).
7. **Stop.** Show the user a short summary and wait for approval before the next increment.

## 4. Increments

| # | Name | Outcome |
|---|---|---|
| 0 | Foundation | Monorepo, Docker Compose (API, PostgreSQL, Redis, MinIO, worker), DB schema, Expo app shell talking to the API, CI |
| 1 | Accounts, profile and twin v1 | Sign-up/in, health profile, allergies matched to the KG, medications with exact product, first twin version |
| 2 | Meals by hand and nutrients | FoodData Central loaded, meal catalogue started (incl. Egyptian dishes), manual meals, totals, twin versions, history |
| 3 | Meals by photo | Photo upload, background analysis, confirm/correct screen, model comparison (3B local vs 27B Groq) |
| 4 | Recommendations and safety gate | Ported KG + safety engine, "What should I eat?", reasons and sources, outdated detection |
| 5 | Daily records, feedback, progress | Activity, sleep, weight, feedback loop, progress screens |
| 6 | Body simulation | Today's effect, weight trajectory (validated model), glycemic load, what-if comparison UX |
| 7 | Dietitian sharing, review portal, assistant | Share/revoke, web review portal, chat assistant (LLM only for wording) |
| 8 | Quality, evaluation, UI polish | Safety test suite, evaluation report for the documentation, accessibility, UX polish |
| 9 | Deployment (last, only when the team approves a domain) | Server, HTTPS, domain, store builds |

## 5. Ground rules you must never break (summary; full list in CLAUDE.md)

- The safety gate decides. No language model ever decides safety, and nothing says a meal is "safe".
- Missing values stay **unknown**, never zero.
- Every number shown comes from a calculation or a cited source, never from generated text.
- Every simulation shows its model, assumptions, valid population and uncertainty. No unsupported health predictions.
- Do not state anything the documentation does not support; if code and documentation disagree, report it in the handoff.
