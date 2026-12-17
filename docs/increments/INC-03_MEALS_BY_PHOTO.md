# INC-03 Meals by photo

**Goal:** the user photographs a meal, gets candidate foods (with uncertainty), corrects foods and grams, confirms, and
the twin updates. The photo model is chosen by measurement, not opinion.
**Requirements:** FR07, FR08, FR09, UC04, UC06, UC07, UI02, SI01, NFR01, NFR02, NFR11, NFR12, CI04.
**Git:** **switch to the `RAWAN` fork now** (see `docs/plan/09_GIT_WORKFLOW.md`). Ask the user to create/confirm the fork,
set remotes, and never push to `main` again.

## Prerequisites
- Ask the user for a **Groq API key** to be put in `.env` by the user (`GROQ_API_KEY`); never ask them to paste it in chat.
- Optional local model: Ollama via the `local-vlm` Compose profile and `ollama pull qwen2.5vl:3b` (about 3 GB; ask first).
- The Colab notebook in `docs/reference/legacy_demo/Qwen_on_Colab.ipynb` remains an option (`MEAL_ANALYZER=remote`).

## Tasks
1. Upload: app compresses (e.g. ≤ 1600 px, JPEG) → presigned upload to MinIO → create a `meal` draft with `photo_key`.
2. Quality checks without a model (size, readable image, minimum resolution, too dark/blurred) → clear message.
3. `IMealAnalyzer` interface returning candidate labels, uncertainty info, model identity, optional portion estimates, and
   an explicit failure status (SI01). Adapters: **Groq** (vision model `qwen/qwen3.8-27b`; verify the current model ID in
   Groq's docs), **Ollama** (`qwen2.5vl:3b`), **remote Colab**. Port the prompt and parsing from `legacy_demo/app/backend/vlm.py`.
4. Worker job with 30-second timeout (NFR02); job status polling; failures end UNRESOLVED with manual entry offered.
5. Map each predicted name to the catalogue/FDC (alias table, then search) and to the KG (`resolve`); show candidates.
   Predicted ingredients are **predictions** (R9): they never clear an allergy; if one maps to a user allergen, ask to confirm.
6. Confirm screen: accept/reject each food, edit names, gram stepper with estimate labelled "estimate", nutrient preview,
   **Confirm** → only then the meal is committed and the twin version created (FR08).
7. **Model evaluation** (`scripts/evaluate_analyzer.py`): the team provides **at least 20 real meal photos** (including
   Egyptian dishes) with a ground-truth list of foods. Run each adapter; report precision/recall per food, failures,
   latency p50/p95, cost, with the full denominator (NFR12). Recommend a default in the handoff; the user decides.
8. Record model identity and version on every analysis (NFR11). Delete orphan photos of abandoned drafts after 24 h.

## Acceptance criteria
- [ ] Photo → candidates within the timeout on the chosen adapter; an unusable photo gives a clear reason and manual entry.
- [ ] Rejected candidates are excluded; nothing changes the twin until Confirm.
- [ ] A predicted "tahini" with a sesame allergy produces "please confirm" (R9), not a silent pass.
- [ ] Evaluation report with all photos counted; both adapters compared.
- [ ] Photos are private (signed URLs), never in PostgreSQL, never in logs.

## Handoff
`docs/handoff/INC-03_HANDOFF.md` (include the evaluation table), update `LATEST.md`, push to the `RAWAN` fork, open a
pull request to the main repository (do not merge), **stop**.
