# 03 Tech stack (fixed)

Agreed by the team (December 2026), consistent with `reference/design/HumanTwin_AI_Technology_Stack_Recommendation.docx`.
Use the **current stable versions** at the time of each increment and record the exact versions in the handoff report.

| Layer | Choice | Notes |
|---|---|---|
| Mobile app | **React Native + Expo**, TypeScript (strict), Expo Router, TanStack Query, Zustand (small client state), React Hook Form + Zod | Android first, then iOS. Use a **development build** (not Expo Go) once native modules are needed. |
| Charts and animation (app) | `react-native-svg` + `victory-native` (or Skia-based charts), `react-native-reanimated` | Needed for the twin and simulation screens. Choose one chart library and keep it. |
| Camera and images | `expo-camera`, `expo-image-picker`, `expo-image-manipulator` (resize/compress before upload) | |
| Dietitian web portal (Increment 7) | React + Vite + TypeScript | Shares the generated API client and types |
| Shared client code | `packages/api-client` generated from FastAPI OpenAPI (e.g. `openapi-typescript` + `openapi-fetch`), shared Zod schemas | One source of truth for types |
| Backend API | **Python 3.12, FastAPI, Pydantic v2**, Uvicorn | Modular monolith (one API, clear modules) |
| Database | **PostgreSQL 18**, SQLAlchemy 2 (async, `asyncpg`), **Alembic** migrations | JSONB for evidence/contributions; `pgvector` extension enabled for later retrieval work |
| Background jobs | **Redis + RQ** worker | Photo analysis, recommendation runs, simulation batch runs; timeouts per NFR02 |
| Object storage | **MinIO** (S3-compatible) in Docker for development; an S3-compatible bucket in production | Meal photos only; private; neutral file names |
| Knowledge graph | **Ladybug 0.23.1**, the team's KG v5 package, read-only inside the API/worker image | Port from `reference/legacy_demo/HumanTwin_KG/` |
| Nutrient data | **USDA FoodData Central** (Foundation Foods + SR Legacy CSV download) loaded into PostgreSQL | Public domain (CC0) |
| Drug identity | KG v5 drug nodes (DDID + openFDA products, 8 pilot medicines). Later: RxNorm prescribable subset | Full RxNorm needs a UMLS licence; record the decision |
| Food-photo model | Behind interface `IMealAnalyzer`; adapters: **Groq `qwen/qwen3.8-27b`** (vision), **local Qwen2.5-VL-3B via Ollama**, Colab remote | Chosen by measurement in Increment 3 |
| Language model (assistant wording only) | Behind `ILanguageModelGateway`; provider configurable (Groq / Anthropic / OpenAI) | Off by default; never used for safety or numbers |
| Simulation | Pure Python (NumPy / SciPy) module `simulation/` | Models and sources in `07_BODY_SIMULATION_SPEC.md` |
| Auth | JWT access + refresh tokens, Argon2 password hashing (`argon2-cffi`), Expo SecureStore on the phone | |
| Packaging | **Docker + Docker Compose** | Every service except the mobile app runs in Compose |
| Quality | `ruff`, `mypy`, `pytest`, `pytest-asyncio`, `httpx` test client, `hypothesis` for calculations; ESLint, Prettier, Jest, React Native Testing Library | |
| CI | GitHub Actions: lint + type check + tests for backend and app on every push and pull request | |
| Hosting (Increment 9 only) | One cloud VM with Docker Compose, HTTPS via a reverse proxy (Caddy), managed backups | Only after the team chooses a domain |

## Why these choices (short)
- The KG, safety rules and models are Python, so the backend is Python with no translation layer.
- The team knows React, so React Native + Expo gives one codebase for Android and iOS. Native Swift + Kotlin would mean
  two apps in two languages; Flutter would mean learning Dart for no feature gain.
- PostgreSQL, not SQLite: concurrent writers (API + worker), JSONB, pgvector, and the approved ERD target PostgreSQL.
- Docker Compose gives every team member and the server the same versions with one command.

## Environment variables (put placeholders in `.env.example`)
`DATABASE_URL`, `REDIS_URL`, `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `JWT_SECRET`,
`KG_PATH`, `FDC_DATA_DIR`, `MEAL_ANALYZER` (`groq` | `ollama` | `remote` | `none`), `GROQ_API_KEY`, `OLLAMA_URL`,
`VLM_REMOTE_URL`, `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_ENABLED` (default `false`), `SIMULATION_ENABLED` (default `true`).
Never commit real keys. When a key is needed, ask the user to put it in `.env` themselves.
