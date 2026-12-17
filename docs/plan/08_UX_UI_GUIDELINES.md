# 08 UX and UI guidelines

Goal: a calm, premium, clinically trustworthy app that makes a complex system feel simple. **Light mode.**
Brand reference: `reference/brand/HumanTwin_Brand_Board_v2.png` (palette "Clinical Teal"). The logo is **not final**:
use the text wordmark "HumanTwin AI" until the team approves a logo.

## Palette (Clinical Teal)
| Token | Hex | Use |
|---|---|---|
| `bg` Mist | `#F4F8FA` | App background |
| `surface` | `#FFFFFF` | Cards |
| `surfaceAlt` Ice | `#E2F0F3` | Secondary surfaces, chips |
| `ink` Deep Ocean | `#0B3A47` | Headlines, primary text, "the human" |
| `inkSoft` | `#5E7F89` | Secondary text |
| `twin` Twin Teal | `#14A3A0` | The twin, AI, primary actions, highlights |
| `food` Fresh Green | `#7DC57A` | Food and nutrition accents |
| `safety` Apricot | `#E9805C` | Safety only: blocked, warnings, needs attention |
| `safetySoft` Peach | `#FCE6D8` | Background of warnings |
Status colours: PASSED → twin teal; FAILED → apricot; UNRESOLVED / NEEDS_INFORMATION → amber outline on peach;
NOT_APPLICABLE → grey; INCOMPLETE → grey with retry; OUTDATED → grey with "check again". Never rely on colour alone:
every status also has an icon and a word.

## Type
Headlines **Sora** (600/700), body **Inter** (400/500/600), numbers in Sora. Load with `expo-font` (Google Fonts packages).
Scale: 32 / 24 / 20 / 17 (body) / 15 / 13 (caption). Minimum body 15 on phones; support Dynamic Type / font scaling.

## Visual language
- The **twin motif**: the user's twin appears as a dotted teal figure; confirmed data is solid, the twin is dotted.
- Floating cards with soft shadows; rounded corners 16; generous spacing (8-pt grid).
- Motion with purpose (Reanimated): twin version bump animates; switching meal A/B morphs bars; never decorative loops.
- Icons: one line-icon family (e.g. Lucide), 2 px stroke.

## Navigation (bottom tabs)
1. **Today**: twin summary (version, last update), today's totals, next suggested meal, quick add (photo / manual / activity / sleep / weight / medicine).
2. **Log**: meals and daily records timeline with edit history.
3. **Suggest**: "What should I eat?", the recommendation with checks, reasons, sources, timing, alternatives, feedback.
4. **Twin Lab**: simulation (Today / Weeks / Blood sugar load), saved comparisons.
5. **Me**: profile, allergies, conditions, medications, goals, preferences, twin history (versions and sources), sharing, privacy.

## Key screens and their states (UI01–UI05)
- **Onboarding**: short, skippable; explain the twin and the five checks; collect name, birth date, sex, height, weight,
  allergies (explicit "none" button; blank stays unknown), conditions, medications (with exact product picker), goal.
- **Meal capture**: camera → "analysing" (with timeout and retry) → candidate foods with uncertainty → edit names and
  grams (gram stepper + presets) → nutrient preview → **Confirm** (only now the twin updates; show "Twin v8 saved").
- **Recommendation**: meal card with portions and nutrients; **five check chips** (Foods known, Allergies, Medicines,
  Clinical limits, Twin version) each tappable for rule, evidence and source; reasons list; limitations; timing text from
  labels; actions: Simulate, Alternative, I'll eat this / Not today (feedback).
- **Every state visible**: loading, saved, withheld (reason), needs information (what to add, with a button to add it),
  incomplete (retry, input kept), outdated (why, check again). A failed save keeps the user's input (UI05).
- **Twin history**: timeline of versions with "what changed" and links to the source records (FR35).

## Writing style
Plain, short, warm. Second person. Never "safe"; say which checks passed on which twin version. Label estimates
"estimate". Show units always. Errors say what happened and what to do next.

## Quality bar
Each screen is reviewed on a real Android phone and an iPhone simulator/device at small and large text sizes. Contrast
WCAG AA. Every interactive element ≥ 44 pt. Screen-reader labels on icons and charts.
