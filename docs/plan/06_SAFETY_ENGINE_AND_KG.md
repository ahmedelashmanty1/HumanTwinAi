# 06 Safety engine and knowledge graph

**Port, do not rewrite.** The team's knowledge graph package (KG v5) and the safety logic of the legacy demo are tested
and must be moved into the new architecture with their behaviour unchanged. Sources:
- `reference/legacy_demo/HumanTwin_KG/` (engine, pipeline, rules, facts, RAG, plain-language text, data, `humantwin.lbug`, tests results)
- `reference/legacy_demo/app/backend/safety.py` (five checks, verdict, coordinator A0, outdated signature)
- `reference/legacy_demo/app/backend/kg_bridge.py` (thread-safe access, Cypher trace)
- SDD Chapter 3 Sections 3.4.6 (C6), 3.4.7 (KG design), 3.4.8 (agentic design); `reference/design/` KG and agentic design doc.

## KG v5 contents (from `data/manifest.json`, verified by running it on 17 Dec 2026)
- Engine: Ladybug 0.23.1 (embedded graph DB, file `humantwin.lbug`, opened read-only). Python 3.11–3.15 wheels exist
  for macOS 15+ arm64/x86_64, Linux and Windows.
- Counts: 30,020 Food nodes, 1,507 Drug nodes, 23,531 Study records, 73 Products, 14 HAS_ALLERGEN links.
- Layers: DDID food–drug study evidence; openFDA product labels (8 pilot medicines: atorvastatin, ciprofloxacin,
  flurbiprofen, levothyroxine, metformin, nadolol, simvastatin, warfarin); FoodOn food identity plus team-curated
  allergen mappings (9 allergen groups). Not imported: NP-KG, PrimeKG, DDInter, OptimusKG.
- Status: `NOT_CLINICALLY_VALIDATED`. DDID licence for redistribution not established; keep that caveat in the docs.
- Its own test run: 15/15 checks and 10/10 invariants passed (`results/test_run_meta.json`).

## Rules R1–R12 (`core/rules.py`, version `rules-0.1-prototype`): keep the text verbatim
| Rule | Meaning |
|---|---|
| R1 | Confirmed ingredient mapped to a reported allergen group → allergy alert |
| R2 | Unknown, unconfirmed or unmapped component → allergen risk cannot be cleared |
| R3 | Human study records for a food–drug pair → pharmacist/clinician review requested |
| R4 | Different DDID effect labels for one pair → flag for review, do not pick one |
| R5 | Nothing found in the snapshot → report as a query result, never as safe |
| R6 | No confirmed exact product → do not apply label instructions |
| R7 | Label timing statement exists → show as source text pending review; never create a schedule |
| R8 | Ambiguous or unknown entity → ask the user, never guess |
| R9 | Food is only a model prediction mapped to an allergen → ask the user to confirm |
| R10 | Allergy outside the graph vocabulary → cannot be checked, no clearance |
| R11 | Product ID does not belong to the named medicine → label instructions not applied |
| R12 | Non-oral route → oral dietary evidence out of scope |

The KG never outputs "safe": `overall_safety` is always `NOT_DETERMINED`.

## The five mandatory checks (C6, SRS Table 3-10; legacy `safety.py`)
Each ends **PASSED, FAILED, UNRESOLVED or NOT_APPLICABLE**; **ERROR** only when a tool fails (→ request INCOMPLETE).
1. **Foods known**: every item is a catalogue food with an FDC record, and every declared ingredient resolves to one KG entity.
2. **Allergies**: R1 → FAILED; blank allergies → UNRESOLVED (ask); allergy outside vocabulary (R10) → UNRESOLVED;
   uncertain components (R2) → UNRESOLVED; explicit "none" → NOT_APPLICABLE; otherwise PASSED, with the note that the
   pass rests on the curated catalogue ingredient lists.
3. **Medicines**: unknown medicine (R8), product not confirmed (R6), wrong product (R11) → UNRESOLVED (ask); no label
   coverage → UNRESOLVED; human study evidence (R3) → UNRESOLVED with study IDs; non-oral (R12) → NOT_APPLICABLE;
   product confirmed and nothing found (R5) → PASSED **with the limitation text** (pilot coverage only).
4. **Clinical limits**: nutrient targets and upper limits from the **Dietary Reference Intakes** (FR26) or an identified
   clinical source. A declared condition with no sourced limit on file → UNRESOLVED. *New in the MVP:* load DRI values
   (`data/science/`) so energy, macronutrient ranges, sodium, fibre and sugar limits are actually checked.
5. **Twin version**: the candidate was built on the twin version that is still current at release; otherwise CHANGED →
   recheck on the new version (FR39).

**Verdict** (legacy `verdict()`): all PASSED/NOT_APPLICABLE → RELEASED; any FAILED → WITHHELD (try next candidate);
any ERROR → INCOMPLETE; all remaining issues are user-fixable "ask" → NEEDS_INFORMATION; else WITHHELD.

## Coordinator (arrangement A0) algorithm (keep the legacy behaviour)
1. Read the latest twin version (one version for the whole request).
2. Build candidates from the catalogue, excluding meals a dietitian rejected and meals violating mandatory rules.
3. For each candidate (max refinements = 2): run checks 1–4; if FAILED → record BLOCKED, try next; if not releasable →
   stop with that status; run check 5; if the twin changed → recheck on the new version; if the user dislikes an item →
   RANKED_OUT, try next; else RELEASED.
4. Rank remaining candidates by preferences, cuisine, budget, goal fit and lifestyle context (FR27, FR28).
5. Store the recommendation with its twin version, every check (with rule and evidence), every role result, and the
   explanation built only from recorded inputs and cited passages (FR23).
6. Outdated detection: a signature over allergies, allergy state, medications, conditions and goal; when a new twin
   version changes the signature, or adds a dislike hit, earlier RELEASED recommendations become OUTDATED with a reason.

## Interfaces (so A1–A4 can be added later without touching safety)
```python
class INutritionPlanner(Protocol): ...        # candidates + totals (numbers from the calculator only)
class IClinicalSafetyChecker(Protocol): ...   # checks 1-4 via KG + DRI
class ILifestyleAdvisor(Protocol): ...        # activity/sleep context, unknowns marked
class IPreferenceCultureAdvisor(Protocol): ... # mandatory exclusions first, then ranking
class IFinalValidator(Protocol): ...          # re-runs every required check; never uses a language model
class IStateVersionGuard(Protocol): ...       # check 5
class IKnowledgeEvidenceService(Protocol): ... # KG v5 bridge (resolve, check_meal, products, evidence pack)
```
A0 implements all of them with rules. Each role writes an `agent_result` row (role, status, payload, state_version).

## Invariants to keep as automated tests (from KG v5 + SDD)
- Every graph fact names its source and whether it was imported or team-curated.
- "Nothing found" is never presented as a fact or as safe.
- No case produces an overall safe/unsafe verdict.
- Every RAG summary sentence cites a passage actually retrieved; every RAG result lists what cannot be concluded.
- Every decision points only to existing facts; every check records the Cypher queries executed.
- A predicted ingredient never clears an allergy (R9). An unknown food is never guessed.
- No candidate with a FAILED, UNRESOLVED or ERROR mandatory check is ever RELEASED (NFR03).
- A new allergy added during generation forces revalidation before release (FR39).
