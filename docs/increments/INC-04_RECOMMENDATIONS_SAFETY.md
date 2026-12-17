# INC-04 Recommendations and the safety gate

**Goal:** "What should I eat?" returns a meal from the catalogue that passed every mandatory check on the current twin
version, with reasons, sources, timing text and limitations, or an honest Withheld / Needs information / Incomplete.
**Requirements:** FR20–FR26, FR28–FR32, FR39, UC15–UC18, UI04, UI05, NFR02, NFR03, NFR04, NFR06, SI03, SI04.
**Git:** `RAWAN` fork only; pull request at the end.

## Prerequisites
- DRI reference values in `data/science/dri_*.csv` with source, edition and table (needed for check 4). Verify against
  the National Academies source; if a value cannot be verified, leave it out and report it.
- Catalogue grown towards 100+ meals (team task); report the count.

## Tasks
1. Port the five checks, verdict and coordinator A0 from `legacy_demo/app/backend/safety.py` into the role interfaces in
   `docs/plan/06_SAFETY_ENGINE_AND_KG.md`. Behaviour must stay identical on the legacy cases (write those as tests first).
2. Check 4 now uses DRI values and goal consistency: energy and macronutrient ranges, sodium, fibre, sugars where available;
   a declared condition with no sourced limit stays UNRESOLVED.
3. Mandatory exclusions (allergies, mandatory dietary rules, dietitian-rejected meals) before ranking; ranking by
   preferences, cuisine, budget, goal fit, recent intake balance and lifestyle context when available (FR27 partial).
4. Run in the worker with a 60-second timeout; statuses per SRS Table 3-21; store every role result, check (rule, evidence,
   Cypher trace), evidence links and the explanation built only from recorded inputs and cited passages.
5. Alternatives: "Show another option" goes through the same workflow (FR32).
6. Outdated detection when a relevant input changes (signature + dislikes), with the reason shown (FR39); a new allergy
   during generation forces a recheck (CHANGED → recheck).
7. Mobile: Suggest tab with the recommendation card, five check chips with details and sources, reasons, limitations,
   label timing text, alternative, feedback buttons (stored in INC-05), and every state screen (UI05).

## Acceptance criteria
- [ ] Legacy end-to-end case reproduces: peanut meal BLOCKED (R1); metformin without product → NEEDS_INFORMATION (R6);
      with product → RELEASED with label timing text and DailyMed source; KG switched off → INCOMPLETE, never PASSED.
- [ ] Safety suite: every rule R1–R12 and every status has at least one test with the expected outcome (NFR03).
- [ ] No response or screen ever says "safe"; explanation sentences each map to a recorded input or a source passage.
- [ ] Adding an allergy after a release marks the affected recommendation OUTDATED with its reason and original context.
- [ ] p95 response time measured and reported (target from NFR01/NFR02).

## Handoff
`docs/handoff/INC-04_HANDOFF.md`, update `LATEST.md`, push to `RAWAN`, open the pull request, **stop**.
