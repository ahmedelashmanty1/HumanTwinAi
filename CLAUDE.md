# CLAUDE.md: HumanTwin AI project rules

Copy this file to the repository root in Increment 0. It applies to every session.

## Project
HumanTwin AI: a mobile app (React Native + Expo) and a Python FastAPI backend that keep a versioned digital twin of a
person, recommend meals through a fixed-rule safety gate, and simulate the effect of food choices with validated models.
Specs live in `docs/plan/` and `docs/increments/`; handoff reports in `docs/handoff/`.

## Non-negotiable product rules
1. **Safety is decided by fixed rules only.** The final validator and safety checks never call a language model.
   Statuses are exactly: PASSED, FAILED, UNRESOLVED, NOT_APPLICABLE (and ERROR only for tool failure).
   Recommendation lifecycle: Requested, Candidate, Released, Withheld, Needs information, Incomplete, Outdated (SRS Table 3-21).
2. **Never say "safe".** Show which checks passed, on which twin version, with sources. No overall safe/unsafe verdict.
3. **Unknown is not zero.** A missing nutrient, blank allergy field or missing measurement stays unknown and is shown as such.
   Blank allergies means "unknown", not "none"; only an explicit "none" means none.
4. **Numbers come from tools.** Nutrients from FoodData Central records; limits from Dietary Reference Intakes or a cited
   clinical source; simulations from the models in `docs/plan/07_BODY_SIMULATION_SPEC.md`. Generated text never invents numbers.
5. **Everything is versioned and traceable.** Records are never overwritten silently; a correction creates history.
   Every confirmed change creates a new twin version. Every recommendation and simulation stores the twin version,
   model version and inputs it used (NFR11).
6. **Predicted is not confirmed.** Photo-model output is a suggestion until the user confirms foods and grams. A predicted
   ingredient never clears an allergy check.
7. **Simulations are honest.** Show model name, reference, valid population, assumptions and an uncertainty range. Refuse
   (with a clear message) when the person is outside the model's validated population (e.g. under 18, pregnancy).
8. **No medical actions.** No diagnosis, no dose changes, no telling anyone to stop a medicine (NFR04).
9. **Privacy.** Personal data never in logs. External model calls receive only the minimum fields (CI04). Photos go to
   object storage, never into PostgreSQL. Every protected request checks identity and ownership (NFR07).

## Engineering rules
- Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic. Type hints everywhere; `ruff` + `mypy` clean.
- TypeScript strict in the mobile and web apps; ESLint + Prettier clean. API client generated from the OpenAPI schema.
- Every feature ships with tests (pytest for backend, Jest/React Native Testing Library for the app). CI must be green.
- Idempotency: every create request carries a client request ID; retries never create duplicates (CI02, NFR05).
- Long work (photo analysis, recommendation, simulation runs) goes to the RQ worker with timeouts (NFR02).
- Secrets only in `.env` (git-ignored); commit `.env.example` with placeholders.
- Keep the legacy KG package (`services/kg/`) read-only at runtime; a KG change is a new KG release.
- Do not add a dependency without saying why in the handoff report.

## Working rules
- Work one increment at a time, from `docs/increments/`. Install a tool only when its increment needs it.
- Before coding, read the latest handoff (`docs/handoff/LATEST.md`).
- At the end of every increment: all acceptance criteria checked, tests green, handoff written, then commit and push as
  `docs/plan/09_GIT_WORKFLOW.md` says, then **stop and wait for approval**.
- From Increment 3 onward **never push to `main`**. Push to the `RAWAN` fork and open a pull request; the team merges.
- If the documentation (`docs/reference/`) and a requirement disagree, or a scientific source cannot be verified,
  stop and report it instead of guessing.
