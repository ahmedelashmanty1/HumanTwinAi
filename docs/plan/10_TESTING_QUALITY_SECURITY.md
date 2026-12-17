# 10 Testing, quality and security

## Test layers
| Layer | Tools | Minimum |
|---|---|---|
| Unit | pytest, hypothesis | Calculators, unit conversion, rules mapping, verdicts, simulation models |
| Integration | pytest + real PostgreSQL/Redis/MinIO via Docker Compose (test profile) | Every API endpoint: happy path, validation error, auth failure, ownership violation, idempotent retry |
| Safety suite | pytest, table-driven | Each rule R1–R12 and each check status, with expected outcome; KG invariants (see `06_...`) |
| Simulation | pytest | Fixtures vs R `bw`, hand calculations, population gate, reproducibility |
| App | Jest + React Native Testing Library | Components with state variants; API mocked with MSW |
| End to end | Maestro (mobile flows) | Onboarding → meal photo → confirm → suggest → simulate → feedback |
| Evaluation (Increment 8) | scripts + report | Photo model accuracy, response times p95 (NFR01), safety suite results, usability tasks (NFR10) |

CI (GitHub Actions) runs lint, type checks and all non-E2E tests on every push and pull request.

## Quality gates per increment
- All acceptance criteria met; tests green; `ruff`, `mypy`, ESLint, TypeScript clean.
- New endpoints documented in OpenAPI with examples; API client regenerated.
- No TODO left without an issue in the handoff "Known issues" list.

## Security and privacy (NFR07–NFR09, CI01–CI04)
- Argon2 password hashing; JWT access tokens (short-lived) and refresh tokens (rotated, revocable); tokens in SecureStore.
- Every protected read/write checks identity and ownership, or an active sharing permission for dietitians.
- Rate limiting on auth endpoints. Input validation with Pydantic; size limits on photos (e.g. 8 MB) and text.
- Photos in a private bucket; access by short-lived signed URLs; neutral object names; deleted with the account.
- Logs: request ID, endpoint, status, duration only. Never log tokens, passwords, health data or photo content.
- External calls (photo model, LLM) receive only the image or the minimum text needed; no names or records. Note in the
  privacy notice that a cloud photo model processes images outside Egypt (Egypt's PDPL) and get the team's decision.
- Account deletion removes personal records, photos, derived state, and revokes dietitian access (NFR09).
