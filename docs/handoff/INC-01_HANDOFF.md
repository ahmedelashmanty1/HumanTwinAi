# INC-01 Handoff report: Accounts, profile and the versioned twin

- **Date:** 2026-12-17
- **Author:** Claude Code session for Rawan
- **Branch / remote:** local `main` in `~/Projects/humantwin`, tag `inc-01-done` (local). **Not pushed yet**: waiting
  for Rawan's review. CI will run on the first push.
- **Status:** Done locally. Every criterion met on this machine; the "CI green" part is confirmed only after the push.

## 1. Summary
People can create an account, sign in and out, and set up their twin in a five-step onboarding: about you, allergies,
conditions and a goal, then medicines. Each confirmed change makes exactly one new twin version, with a "what changed"
list and links back to the records. Blank stays unknown, "none" must be said explicitly, and allergies are matched to
the KG's 9 allergen groups. Medicines are matched to the KG: an exact product is required before a medicine counts as
confirmed, and the label's timing text is shown only as quoted source text with its DailyMed link.

## 2. Acceptance criteria
| Criterion (from the increment spec) | Result | Evidence |
|---|---|---|
| Invalid credentials and requests after sign-out are rejected; another user's data cannot be read (two-account test) | Met | `test_register_login_me_and_bad_credentials`, `test_sign_out_rejects_later_requests`, `test_refresh_rotates_and_reuse_signs_out_everywhere`, `test_another_users_records_cannot_be_read_or_changed` (404 for profile goals, labs, medicines, jobs), `test_protected_endpoints_need_a_valid_token`; app: sign-out returns to Sign in (browser walkthrough) |
| Blank allergies show "unknown"; "none" shows "none"; "sesame, peanut" map to KG groups; an unsupported allergy is flagged | Met | `test_new_profile_is_unknown_not_zero`, `test_allergies_none_vs_unknown_and_kg_matching`, `test_declared_list_rules`, `test_allergen_table_uses_the_kg_alias_list`; app `allergens.test.ts`; walkthrough: "sesame → Sesame", "Peanuts → Peanut", "kiwi: Cannot be checked (outside the 9 groups)" |
| "metformin" without a product is UNRESOLVED (needs product); with a product it is confirmed and label timing text is shown with its DailyMed source | Met | `test_metformin_without_product_is_unresolved`, `test_metformin_with_product_is_confirmed_with_label_source`, `test_choose_product_later_keeps_history`, `test_medication_edge_cases` (wrong product 422, non-oral route NOT_APPLICABLE, unknown name UNRESOLVED); walkthrough: product list, "Exact product confirmed", quoted label text, "Source: DailyMed label (8/21/2024)" |
| Each confirmed change creates exactly one new twin version; replaying the same request creates none (FR17) | Met | `test_one_save_one_version_and_replay_makes_none`, `test_goal_idempotency_revision_and_end`, `test_concurrent_saves_get_distinct_versions` (parallel saves get versions 1..n, no gaps or duplicates); walkthrough: saving unchanged allergies says "Nothing changed, so no new twin version" |
| The app shows twin history with what changed and links to the records | Met | `twin/history.tsx`; app test `screens.test.tsx` (`describeChange`, version card links); walkthrough: versions 3/2/1 with "+ metformin → Medicine", "+ Lose weight → Goal", "Weight (kg): unknown → 61.5" |
| Tests for all endpoints (happy, validation, auth, ownership, idempotency) and app screens; CI green | Met locally, CI pending push | Backend 87 passed (26 new); app 23 passed (15 new); ruff, ruff format, mypy strict, tsc, ESLint, Prettier all clean |

## 3. What was built
**Backend endpoints (all under `/api/v1`; every one except register, login, refresh, health and allergens needs a bearer token)**
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Create account + empty health profile + twin (version 0). 409 `email_taken` |
| POST | `/auth/login` | Access token (15 min) + refresh token (30 days). Same 401 message for an unknown email or a wrong password |
| POST | `/auth/refresh` | Rotates the refresh token. Reusing an old one signs that user out everywhere |
| POST | `/auth/logout` | Ends the session at once (every request checks the session row) |
| GET | `/auth/me` | The signed-in user |
| GET | `/profile/allergens` | The 9 allergen groups the KG can check, with their aliases |
| GET / PUT | `/profile` | Read / partial save of about-you, allergies, conditions, preferences. One save → at most one twin version |
| POST, PUT, DELETE | `/profile/goals`, `/profile/goals/{id}` | Add (idempotent), revise (ends the old goal, adds a new one), end |
| POST, PUT | `/profile/labs`, `/profile/labs/{id}` | Add (idempotent), correct (new row, old one `replaced_by`) |
| GET | `/medications/lookup?name=&route=` | KG match + exact product options. 503 `kg_unavailable` if the KG is down |
| GET / POST | `/medications` | List current medicines / add (idempotent) |
| GET / PUT | `/medications/{id}` | Detail with label timing text when confirmed / correction (409 `already_replaced`) |
| GET | `/twin`, `/twin/versions`, `/twin/versions/{n}` | Current twin, history (newest first, with changes and sources), one version with its snapshot |
| POST / GET | `/jobs/ping`, `/jobs/{id}` | From INC-00, **now require sign-in**; another user's job is 404 |

- `app/auth/`: Argon2id passwords, JWT HS256 access tokens, hashed refresh tokens, Redis rate limits, audit events
  (register, login, logout, refresh reuse; IDs only, no personal data).
- `app/twin/service.py`: `record_change` locks the twin row, rebuilds the snapshot (schema 1), and creates version n+1
  only if the snapshot changed, with a reason, source links (`twin_state_source`) and a diff.
- `app/common/idempotency.py`: `run_once` stores the first response with the request in one transaction; a replay
  returns it; the same key with a different body is 409 `idempotency_key_reused`.
- `app/common/errors.py`: friendlier wording for email and password validation errors (still never echoes the value).

**Database:** migration `20261217_d5026130ed42_inc01_accounts_profile_medications` (reversible; `alembic check` clean).
- New table `session` (session_id, user_id, refresh_hash unique, created_at, expires_at, revoked_at, replaced_by).
- **ERD extensions the team must add to the documentation:**
  `user.role`; `health_profile.allergies_declared, conditions_declared` (`unknown | none | listed`);
  `allergy.kg_group, match_status (MATCHED | UNSUPPORTED), valid_to`; `health_condition.valid_to`;
  `preference.valid_to`; `goal.target_unit, target_date, valid_to`; `lab_result.replaced_by`; `medication.route`;
  table `session`.
- CHECK constraints for role, gender, declared status, allergy match, preference type, medication route and
  medication matching status (8 constraints, named `ck_{table}_{column}_allowed`).

**Mobile app (`apps/mobile`)**
- Sign in, Create account (signed-out screens only; everything else is behind `Stack.Protected`).
- Onboarding: Welcome (what the twin is, the five meal checks, "unknown is never none"), About you, Allergies,
  Conditions, Goal → one save → "Your twin is ready, version n" → Add a medicine / Go to Today.
- Me tab: a summary row per section (e.g. "3 listed · 1 cannot be checked", "Unknown: not answered yet") opening an
  editor for each: about you, allergies, conditions, preferences, goals, labs, medicines.
- Medicines: list, add (name + route → KG lookup → pick the exact product), detail with label source, correction.
- Twin history: one card per version with what changed and links to the records. Today shows the twin version and
  what is still unknown.
- Tokens: SecureStore on the phone, memory only in the web preview. One shared refresh on 401, then retry.

**Data:** no new data files. The allergen groups and medicine products come from the KG package already in
`services/kg/` (`data/allergens.json`, `data/products.json`), read only.

## 4. How to run and test it
```bash
docker compose up -d --build --wait            # API now at migration d5026130ed42
cd services/api && set -a && . ../../.env && set +a && uv run pytest -q
cd apps/mobile && npx jest && npx expo start   # then Expo Go, or press w for the browser
```
No seeded accounts: create one in the app (any email address on a real domain; the email validator refuses reserved
ones such as `example.test`). Passwords need at least 10 characters.

## 5. Tools installed in this increment
None.

## 6. Dependencies added
| Package | Version | Why |
|---|---|---|
| pyjwt | 2.15.1 | Signs and checks the short-lived access tokens (HS256) |
| argon2-cffi | 25.1.0 | Argon2id password hashing (current OWASP recommendation) |
| email-validator | 2.4.0 | Needed by Pydantic's `EmailStr` to validate email addresses |
| expo-secure-store | ~58.0.4 | Keeps tokens in the phone's keychain/keystore instead of plain storage |

## 7. Decisions made (and why)
- **Auth endpoints do not take `Idempotency-Key`.** Register is naturally idempotent by email (409 the second time);
  login/refresh/logout create no records the user owns. All other create endpoints require the key (CI02, NFR05).
- **Access token + session check.** Every request checks that the session is not revoked, so sign-out works at once
  (criterion 1). Refresh tokens are random, stored only as a SHA-256 hash, rotated on each use; a reused one revokes
  all the user's sessions (token theft signal).
- **Rate limits fail open.** If Redis is down, sign-in still works (logged as a warning). 20 requests per minute per IP
  per auth route; 10 failed logins per email in 15 minutes. Values are in `.env`.
- **"needs product" status.** A medicine found in the KG without an exact product is stored as `NEEDS_PRODUCT`; its
  interaction check readiness is UNRESOLVED (rule R6). A product that does not belong to the medicine is refused
  with 422 `product_not_for_medicine` and not stored (R11). Non-oral routes are `ROUTE_OUT_OF_SCOPE` → NOT_APPLICABLE
  (R12). An unknown name is UNRESOLVED (R8). If the KG is down, the medicine is saved as UNRESOLVED with a message.
- **Only label timing statements are shown**, quoted, with the DailyMed link and the note "not a schedule or advice …
  keep taking your medicine as prescribed" (NFR04). The label's dosage context is not shown.
- **Medicines are added after the first twin save** in onboarding, so the product picker never blocks setting up the twin.
- **No delete for labs and medicines.** A correction makes a new row that replaces the old one; goals and list items
  get an end date (`valid_to`). Nothing is overwritten silently (rule 5).
- **Weight** is stored as a measurement only when it differs from the last one.
- **Jobs endpoints now require sign-in** and check ownership (NFR07).
- **`idempotency_key.response_hash`** holds the request fingerprint (used to detect a reused key with a different body).
- **Registering as a dietitian** is not offered yet: every account gets role `user`. Dietitian accounts come with the
  portal in INC-07.

## 8. Differences from the documentation
- The ERD has no session table and no declared-status columns; see the extensions list in section 3.
- The spec's "unsupported allergy is flagged" is stored as `allergy.match_status = UNSUPPORTED` and shown as
  "Cannot be checked (outside the 9 groups)".

## 9. Known issues and limitations
| Issue | Impact | Suggested fix | Severity |
|---|---|---|---|
| CI has not run on this increment | Unknown until push | Push, then check the Actions run | Medium |
| Web preview keeps tokens in memory, so a page reload signs you out | Browser preview only; the phone keeps the session | Fine for development; the web portal (INC-07) will use its own cookies | Low |
| Starlette warns that `TestClient` with `httpx` is deprecated | Warning only | Revisit when FastAPI ships the replacement | Low |
| No password reset or email verification | Not in INC-01 scope | Team decision whether the MVP needs it | Low |
| Free-text conditions are stored as typed, not coded | Clinical-limit checks (INC-04) cannot use them yet | Map to a code list in INC-04 | Medium |

## 10. Metrics
- Backend: 87 tests pass (test_app 11, test_inc01_api 20, test_inc01_unit 6, test_integration 5, test_kg 45); 8 s.
- App: 23 tests pass in 6 suites.
- 24 API operations in the OpenAPI schema (19 new).
- Lint/type: ruff, ruff format (58 files), mypy strict (49 files), tsc, ESLint (0 problems), Prettier: all clean.

## 11. Next increment: what the next person needs to know
- INC-02 (meals and nutrition) uses `Me`/`DB` from `app/auth/deps.py`, `run_once` for creates, and
  `record_change` whenever a meal changes the twin.
- The twin snapshot (schema 1) is built in `app/twin/service.py::build_snapshot`. Adding a section means bumping the
  schema number and adding it there and in `diff`.
- Mobile: queries and mutations live in `src/lib/queries.ts`; form pieces in `src/components/form.tsx`.

## 12. Questions for the team
1. Do we need password reset / email verification for the demo, or is it out of scope?
2. Please add the ERD extensions in section 3 to the documentation.
3. Should conditions be picked from a fixed list (so INC-04 limits can use them) instead of free text?
