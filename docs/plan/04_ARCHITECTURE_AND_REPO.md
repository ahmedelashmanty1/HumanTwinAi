# 04 Architecture and repository

## Runtime view
```
 Phone (Expo app) ─┐                       ┌─> PostgreSQL 18  (all personal records, FDC, catalogue)
                   ├─ HTTPS/JSON ─> API ───┼─> MinIO          (meal photos)
 Web portal ───────┘   (FastAPI)           ├─> Redis ─> Worker (RQ): photo analysis, recommendation, simulation runs
                                           └─> KG v5 (Ladybug, read-only, inside API and worker images)
 Worker ─> Meal analyzer adapter (Groq / Ollama / Colab)     API ─> LLM gateway (assistant wording only, off by default)
```

## Backend modules (map to the SDD components C1–C6, Chapter 3 Section 3.4.6)
| Module (`services/api/app/...`) | SDD component | Responsibility |
|---|---|---|
| `auth/` | C2 Accounts and Access | Users, sessions, roles (user, dietitian), ownership and sharing checks |
| `profile/`, `records/`, `meals/`, `nutrition/`, `media/` | C3 Records and Nutrition | Profile, allergies, conditions, labs, goals, preferences, medications, daily records, meals, FDC calculator, photo upload |
| `twin/` | C4 Digital Twin | Twin versions, sources, recalculation, outdated detection, history |
| `recommend/` | C5 Recommendations and Review | Coordinator (A0), planner, preference ranking, explanation, feedback, sharing, review |
| `safety/`, `kg/` | C6 Safety Engine | Ported KG v5 bridge and rules, final validator, state-version guard |
| `simulation/` | (new, FR18/FR19) | Day effect, weight trajectory, glycemic load, scenario runs |
| `analyzer/` | C3.1 Food recognition | `IMealAnalyzer` + adapters |
| `assistant/` | P9 conversation | Rule-based parsing, KG answers, optional LLM wording |
| `common/` | | Errors, idempotency, request IDs, logging without personal data |

Rules: API routers are thin; logic lives in services; services depend on interfaces (`Protocol` classes) so adapters
can be swapped (NFR13). The KG and FDC data are reference data and are never written by users.

## Repository layout (monorepo)
```
humantwin/
├── CLAUDE.md
├── README.md                      # how to run everything
├── docker-compose.yml             # api, worker, postgres, redis, minio (+ minio-init), optional ollama profile
├── .env.example
├── .github/workflows/ci.yml
├── services/
│   ├── api/                       # FastAPI app, Alembic, tests
│   │   ├── app/  (modules above)
│   │   ├── alembic/
│   │   ├── tests/
│   │   ├── pyproject.toml
│   │   └── Dockerfile
│   └── kg/                        # ported HumanTwin_KG v5 package (core/, data/, humantwin.lbug, queries.cypher, results/)
├── apps/
│   ├── mobile/                    # Expo app (TypeScript)
│   └── portal/                    # Vite React web portal (Increment 7)
├── packages/
│   └── api-client/                # generated TS client + shared types
├── data/
│   ├── fdc/                       # download script + checksums (raw files git-ignored)
│   ├── catalogue/                 # curated meals (YAML/CSV) + mapping to FDC and KG, with curator and source
│   └── science/                   # DRI tables, GI table extracts, model parameters, each with source + licence note
├── scripts/                       # seed, load_fdc, load_catalogue, generate_api_client, evaluate_analyzer
└── docs/
    ├── plan/  increments/  reference/
    └── handoff/  (INC-XX_HANDOFF.md, LATEST.md)
```

## Docker Compose services
| Service | Image | Ports (dev) | Notes |
|---|---|---|---|
| `postgres` | `postgres:18` (with pgvector, e.g. `pgvector/pgvector:pg18` if available, otherwise install extension) | 5432 | Named volume; healthcheck |
| `redis` | `redis:7` | 6379 | |
| `minio` | `minio/minio` | 9000 (API), 9001 (console) | `minio-init` job creates the private bucket |
| `api` | built from `services/api` | 8000 | Runs Alembic migrations on start; mounts `services/kg` read-only |
| `worker` | same image as `api`, command `rq worker` | | Same KG mount |
| `ollama` (profile `local-vlm`) | `ollama/ollama` | 11434 | Optional, only for the local 3B model |

The Expo app runs outside Docker (`npx expo start`) and calls the API at the Mac's LAN IP so a real phone can reach it.
One command must start the backend: `docker compose up --build`.

## API conventions
- REST, JSON, `/api/v1/...`; OpenAPI at `/docs`; errors as `{code, message, field?}`.
- Every POST that creates something accepts an `Idempotency-Key` header (CI02).
- Long operations return `202` with a job ID; the app polls `/api/v1/jobs/{id}` (or uses server-sent events later).
- Timeouts: image analysis 30 s, recommendation 60 s (NFR02). A timeout ends as INCOMPLETE with retry, never as a result.
