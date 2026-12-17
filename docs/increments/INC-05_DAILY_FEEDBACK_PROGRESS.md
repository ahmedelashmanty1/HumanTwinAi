# INC-05 Daily records, feedback and progress

**Goal:** the twin reflects activity, sleep, weight and other outcomes; feedback updates the twin and the next
recommendation; the user sees progress honestly.
**Requirements:** FR11, FR12, FR14, FR15, FR27, FR33, FR34, FR35, UC11, UC14, UC21, UI03, UI04.
**Git:** `RAWAN` fork only; pull request at the end.

## Prerequisites
None new.

## Tasks
1. Daily records: activity level and steps (manual), exercise type and duration, energy-expenditure estimate labelled with
   its method and kept separate from observed data (FR12); sleep intervals across midnight (FR14); routines and optional
   stress (blank stays unknown); weight and other dated outcomes with units/scales (FR15).
2. Feedback on a recommendation: followed / partly followed / declined, optional reasons, rating and comment (FR33);
   "add to dislikes" option; creates a new twin version; no model retraining (FR34).
3. Lifestyle context in recommendations: show which lifestyle records were used and which were unavailable (FR27).
4. Progress: daily/weekly totals with incomplete markers; weight chart from observations; recommendation status counts;
   adherence; twin version timeline. **No invented targets:** targets come only from DRI/EER or the user's goal.
5. Assistant groundwork (no LLM yet): quick-add parser for "my weight is 69", "I slept 6 hours", "walked 30 minutes"
   in English and Egyptian Arabic, saving through the same services (port and extend `legacy_demo/app/backend/chat.py`;
   fix the gap that sleep was not parsed).
6. Mobile: quick-add sheet, daily record forms, timeline, progress screens, feedback flow.

## Acceptance criteria
- [ ] An overnight sleep (23:00–07:00) is stored once and counted on the right day; missing stress stays unknown.
- [ ] Feedback is stored against the right recommendation and time, creates a new twin version, and influences the next request (e.g. a new dislike ranks a meal out) while the historical recommendation is unchanged.
- [ ] Estimated energy expenditure is visibly labelled as an estimate with its method.
- [ ] Progress never shows a target without a source.

## Handoff
`docs/handoff/INC-05_HANDOFF.md`, update `LATEST.md`, push to `RAWAN`, open the pull request, **stop**.
