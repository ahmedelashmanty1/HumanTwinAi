# INC-01 Accounts, profile, medications and twin v1

**Goal:** a user can sign up, build their health profile and medications, and see their first twin version.
**Requirements:** FR01–FR05, FR13, FR16, UC01–UC03, UC09, UC10, UC12, UI01, NFR07, NFR08, CI01, CI02.
**Git:** push to `main`.

## Prerequisites
None new (check that Docker, Node and Python still work).

## Tasks
1. **Auth**: register, sign in, refresh, sign out; Argon2; JWT; rate limiting; roles `user` and `dietitian` (dietitian
   used in INC-07). Sign-out revokes the refresh token.
2. **Profile**: date of birth, gender/sex (for models), height, weight (initial), conditions, allergies (with explicit
   "none" vs blank = unknown), lab results with value, unit and date, goals with dates and targets, preferences and
   **mandatory dietary rules** (e.g. halal, vegetarian) separated from likes/dislikes, budget, location, availability.
3. **Allergy matching**: map each allergy to the KG's 9 allergen groups using the KG alias table; unmatched allergies are
   stored and flagged (R10: cannot be checked).
4. **Medications**: name → KG drug resolution; product picker from KG openFDA products (exact product required, R6);
   formulation, strength, schedule, food instructions, start/end dates; unknown medicine stays unresolved (R8);
   show label timing text as source text only (R7).
5. **Twin**: `digital_twin` per user; every confirmed change creates a new `twin_state` with a JSONB snapshot, reason
   and `twin_state_source` links. Endpoint for current twin and version list.
6. **Mobile**: onboarding flow; profile screens; medication add flow with product picker; "Me → Twin history" timeline.
7. **Idempotency**: create requests carry an `Idempotency-Key`; retries return the first response.

## Acceptance criteria
- [ ] Invalid credentials and requests after sign-out are rejected; another user's data cannot be read (two-account test).
- [ ] Blank allergies show "unknown"; "none" shows "none"; "sesame, peanut" map to KG groups; an unsupported allergy is flagged.
- [ ] "metformin" without a product is UNRESOLVED (needs product); with a product it is confirmed and label timing text is shown with its DailyMed source.
- [ ] Each confirmed change creates exactly one new twin version; replaying the same request creates none (FR17).
- [ ] The app shows twin history with what changed and links to the records.
- [ ] Tests for all endpoints (happy, validation, auth, ownership, idempotency) and app screens; CI green.

## Handoff
`docs/handoff/INC-01_HANDOFF.md`, update `LATEST.md`, tag `inc-01-done`, push to `main`, **stop**.
