# INC-07 Dietitian sharing, review portal and assistant

**Goal:** the user can share selected records with a named dietitian and revoke access; the dietitian reviews shared
recommendations in a web portal; the in-app assistant records data and answers from the KG, with a language model only
for wording (optional).
**Requirements:** FR36, FR37, UC22, UC23, NFR07, NFR09, CI04.
**Git:** `RAWAN` fork only; pull request at the end.

## Prerequisites
- Vite + React + TypeScript for `apps/portal` (installed through npm in the repo).
- Optional LLM key in `.env` (provider chosen by the team); `LLM_ENABLED=false` by default.

## Tasks
1. Dietitian accounts (role `dietitian`, licence number), invitation by email address (no email sending needed in the
   MVP: show an invite code).
2. Sharing: the user chooses scopes (profile, meals, daily records, medications, recommendations) and a dietitian;
   grant/revoke; every dietitian request checks an active permission (revoked → rejected on the next request).
3. Review: approve / revise / reject with a reason, reviewer identity and time; at most one review per recommendation;
   a revision is a new candidate that goes through the full safety gate; review never delays release (FR37);
   rejected meals are excluded from the user's future candidates.
4. Portal (`apps/portal`): sign-in, list of patients who shared, shared records view (read-only), review queue,
   review form; same brand; generated API client.
5. Assistant: port and extend the legacy rule-based assistant (English + Egyptian Arabic): collects data into the same
   services, answers food/medicine questions from the KG and the safety engine ("Can I eat tahini?" → sesame R1),
   "What should I eat?" → recommendation. If `LLM_ENABLED`, only general questions go to the LLM through
   `ILanguageModelGateway`, sending only the question text; nothing it says is saved or used in decisions.

## Acceptance criteria
- [ ] Unshared records are inaccessible to the dietitian; revocation takes effect on the next request (two-account test).
- [ ] A revised meal that contains the user's allergen is blocked by the safety gate.
- [ ] The original recommendation and the professional decision both stay visible to authorised users.
- [ ] The assistant never says a meal is "safe" (fix the legacy wording "find you a safe meal").
- [ ] Assistant quick-add saves weight, sleep, activity and meals in English and Arabic test phrases.

## Handoff
`docs/handoff/INC-07_HANDOFF.md`, update `LATEST.md`, push to `RAWAN`, open the pull request, **stop**.
