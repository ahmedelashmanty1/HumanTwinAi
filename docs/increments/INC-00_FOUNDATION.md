# INC-00 Foundation

**Goal:** a working skeleton that every team member can run with one command, on which every later increment builds.
**Git:** push to `main` of the main repository (see `docs/plan/09_GIT_WORKFLOW.md`).

## Prerequisites (check first; install only what is missing, after telling the user)
| Tool | Check | Install on macOS (Apple Silicon) |
|---|---|---|
| Homebrew | `brew --version` | official install script from brew.sh (ask the user to run it if it needs their password) |
| Git + Git LFS | `git --version`, `git lfs version` | `brew install git git-lfs && git lfs install` |
| GitHub CLI | `gh --version` | `brew install gh`, then the user runs `gh auth login` |
| Docker Desktop | `docker --version`, `docker compose version` | `brew install --cask docker`, then the user opens Docker once to accept terms and grant permissions |
| Python 3.12 | `python3.12 --version` | `brew install python@3.12` (or `uv python install 3.12`) |
| uv (Python packaging) | `uv --version` | `brew install uv` |
| Node.js LTS + npm | `node -v` | `brew install node@22` (current LTS) |
| Expo tooling | `npx expo --version` | via npm in the project |
| Android Studio (emulator) / a real Android phone with Expo dev build | | Ask the user which they prefer; Android Studio via `brew install --cask android-studio` only if wanted |
For team members on Windows: document the equivalents (Docker Desktop with WSL2, Python 3.12, Node LTS) in the README.

## Tasks
1. Create the monorepo layout in `docs/plan/04_ARCHITECTURE_AND_REPO.md`. Copy the package docs into `docs/`
   (`plan/`, `increments/`, `handoff/`, `reference/`) and `CLAUDE.md` to the root.
2. **Backend skeleton** (`services/api`): FastAPI app with `/api/v1/health` (DB, Redis, MinIO, KG status), settings via
   Pydantic Settings, structured logging without personal data, error format, request IDs, idempotency middleware stub.
3. **Database**: SQLAlchemy models for **all ERD-1 tables** plus the MVP extensions in `05_DATA_MODEL.md`;
   first Alembic migration; `pgvector` extension enabled.
4. **KG**: copy `docs/reference/legacy_demo/HumanTwin_KG` to `services/kg/` (track `humantwin.lbug` with Git LFS; skip the
   Windows `wheels/` folder); `ladybug==0.23.1` in the API dependencies; a read-only bridge that opens the graph at start-up
   and reports counts in `/health` (expected: 30,020 foods, 1,507 drugs, 23,531 studies, 73 products, 14 allergen links).
   The legacy package has no test code, only its results (`results/test_run_meta.json`, 15 checks and 10 invariants)
   and `core/demo_cases.py`: recreate those checks and invariants as pytest tests and make them pass in CI.
5. **Worker**: RQ worker service with a sample `ping` job and job status endpoint.
6. **Object storage**: MinIO + init job creating a private bucket; a storage service with signed URLs.
7. **Docker Compose**: `postgres`, `redis`, `minio`, `minio-init`, `api`, `worker` (+ optional `ollama` profile);
   healthchecks; named volumes; `docker compose up --build` brings everything up and runs migrations.
8. **Mobile skeleton** (`apps/mobile`): Expo + TypeScript + Expo Router; tabs (Today, Log, Suggest, Twin Lab, Me) with
   placeholders in the brand palette and fonts; an API status screen calling `/health` from a real phone over the LAN.
9. **API client**: generate `packages/api-client` from OpenAPI with a script; the app uses it.
10. **CI**: GitHub Actions for backend (ruff, mypy, pytest with services) and app (tsc, eslint, jest).
11. **README**: how to install, run, test, and connect a phone; troubleshooting.

## Acceptance criteria
- [ ] Fresh clone → `docker compose up --build` → `/api/v1/health` reports all services up and the KG counts above.
- [ ] Alembic creates every ERD-1 table; `alembic downgrade base` and `upgrade head` both work.
- [ ] The Expo app on a real phone shows "API connected" with the health data.
- [ ] A job enqueued through the API completes in the worker.
- [ ] Recreated KG checks and invariants pass in CI; CI green for backend and app.
- [ ] No secrets committed; `.env.example` complete.

## Handoff
Write `docs/handoff/INC-00_HANDOFF.md` (template), update `LATEST.md`, tag `inc-00-done`, push to `main`, **stop**.
