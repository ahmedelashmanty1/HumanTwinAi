# INC-08 Quality, evaluation and UI/UX polish

**Goal:** a product the team can demonstrate to doctors and the dean with confidence, and the evidence for the report's
testing and evaluation chapter.
**Requirements:** NFR01–NFR13 acceptance methods; FR19 evaluation; UI01–UI05.
**Git:** `RAWAN` fork only; pull request at the end.

## Tasks
1. **Safety test set**: documented cases for every rule and status with the applicable rule and expected outcome
   (SRS "safety test set"); all pass; report published in `docs/evaluation/`.
2. **Performance**: measure p95 for record save and food analysis on the documented hardware/network (NFR01); timeouts
   and retries forced (NFR02); report.
3. **Photo model evaluation** final run (NFR12) and **simulation validation** report (fixtures vs R `bw`, calibration MAE
   on test users).
4. **Usability tasks** (NFR10): meal entry, correction, recommendation review, simulation, sharing; record completion,
   errors and understanding of estimates with at least 5 participants (team can recruit friends); summarise.
5. **Privacy**: privacy notice screen; account and data deletion covering photos, derived state and dietitian access (NFR09).
6. **UI/UX polish**: consistency pass over every screen against `08_UX_UI_GUIDELINES.md`; empty states; skeleton loaders;
   haptics; accessibility (screen reader labels, contrast, font scaling); Android and iOS checks.
7. **End-to-end tests** with Maestro for the main journey.
8. **Demo kit**: seed script with a fictional user and realistic history; a 10-minute demo script; screenshots and a short
   screen recording for the presentation.

## Acceptance criteria
- [ ] All evaluation reports in `docs/evaluation/` with full denominators and limitations.
- [ ] No open critical or high issues; known issues listed.
- [ ] The main journey passes on a real Android phone and on iOS.

## Handoff
`docs/handoff/INC-08_HANDOFF.md`, update `LATEST.md`, push to `RAWAN`, open the pull request, **stop**.
