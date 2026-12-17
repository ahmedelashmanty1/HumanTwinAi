# 01 Product and core idea

## The problem (Chapter 1, Section 1.4)
A person managing their nutrition combines several disconnected tools: a meal app, an activity or sleep tracker, a diet
plan in a PDF or message, a general chatbot without their data, and a medication schedule that is never checked against
meals. A dietitian sees only what the person remembers to report. Seven specific problems are listed in Chapter 1:
slow and uncertain meal recording, scattered records, medications/allergies/conditions not checked with the meal,
missing values treated as zero, confident but unsupported AI advice, recommendations that hide their inputs, and errors
passing between AI components.

## The idea
**HumanTwin keeps a living digital twin of each person**, and uses it to organise their records, recommend meals that are
checked against them, and simulate the effect of choices before they are made.

### The twin
- Built only from **confirmed** records: profile, allergies, conditions, lab results, goals, preferences, meals and their
  nutrients, activity, sleep, weight and other outcomes, medications (exact product), feedback.
- **Versioned**: every confirmed change creates a new version (v1, v2, ...). Each version links to the records it was built from.
- **Traceable**: any value shown can be traced to its event or calculation (FR35).

### The core loop (Chapter 1, Section 1.8.1)
1. **Record**: meals (photo or manual), activity, sleep, weight, medications, health, habits, preferences.
2. **Analyse**: validate, calculate nutrients from confirmed quantities, update the twin (new version).
3. **Recommend and simulate**: agents (MVP: rule-based arrangement A0) build candidate meals from a curated catalogue;
   the safety gate checks each one; released meals come with reasons and sources. The user can run a what-if simulation
   on any meal or plan.
4. **Review**: the user reports what they did (followed / partly / declined), optionally shares with a dietitian.
   The new information starts the next cycle.

## Users
| Actor | Needs |
|---|---|
| User (primary) | Record quickly, see their twin, get meals that fit them, understand why, simulate choices, track progress |
| Dietitian | See only what the user shared, approve/revise/reject a recommendation with a reason (never delays release) |

## What makes it different (keep these visible in the product)
1. **A twin, not a profile**: versioned, confirmed, unknown stays unknown.
2. **A safety gate with fixed rules**: allergies, food–drug interactions, nutrient limits and the twin version are checked
   by rules; AI never decides safety.
3. **Evidence you can trace**: knowledge graph (FoodOn, DDID, openFDA labels, curated allergen links) and cited sources.
4. **Honest simulation**: validated models with assumptions and uncertainty, never invented forecasts.

## Product principles for every screen
- Fast to record (photo first, grams confirmed in one step).
- Calm and clinical-trustworthy look (light mode, teal palette, see `08_UX_UI_GUIDELINES.md`).
- Every decision explains itself in plain words, with "why" and "source" one tap away.
- Errors and unknowns are shown, never hidden.
