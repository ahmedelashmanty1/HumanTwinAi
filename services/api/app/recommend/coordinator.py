"""C5 coordinator, arrangement A0 (fixed rules, no language model).

1. Read one twin version and use it for the whole request.
2. Build candidates from the catalogue; take out mandatory exclusions (dietary rules, dietitian rejections, recorded
   allergies) and disliked meals; rank the rest.
3. Check the meals in that order and stop at the first that passes. A meal that is blocked or not cleared is never
   shown; the next one is tried (SRS Table 3-21: withheld only when no other catalogue meal passes). When the obstacle
   is the person's own record, every meal would end the same way, so the search stops and says what is missing.
4. The final validator runs every check again with the twin row locked. If the twin changed meanwhile, everything runs
   again on the new version (FR39).

The legacy limit of two refinements is not used (user decision, 19 Dec 2026): the job's 60 s budget bounds the search.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.recommend.interfaces import (
    Candidate,
    CheckRun,
    Context,
    Excluded,
    IClinicalSafetyChecker,
    ILifestyleAdvisor,
    IPreferenceCultureAdvisor,
    Reason,
)
from app.safety.checks import OK, Check, try_next, verdict

NEXT_STEP = {"NEEDS_INFORMATION": "Add it, then ask again.", "INCOMPLETE": "Try again in a moment."}


@dataclass
class Considered:
    """A meal that was looked at but not chosen, with the reason."""

    excluded: Excluded
    checks: list[Check] = field(default_factory=list)


@dataclass
class Outcome:
    status: str
    message: str = ""
    pick: Candidate | None = None
    reasons: tuple[Reason, ...] = ()
    run: CheckRun | None = None
    checked: Candidate | None = None  # the meal `run` belongs to, also when it was not released
    considered: list[Considered] = field(default_factory=list)
    fix: str | None = None
    roles: list[tuple[str, str, dict[str, Any]]] = field(default_factory=list)  # role, status, payload


class Coordinator:
    def __init__(
        self,
        checker: IClinicalSafetyChecker,
        preferences: IPreferenceCultureAdvisor,
        lifestyle: ILifestyleAdvisor,
    ) -> None:
        self.checker = checker
        self.preferences = preferences
        self.lifestyle = lifestyle

    def select(self, candidates: Sequence[Candidate], ctx: Context) -> Outcome:
        """Steps 2 and 3. Pure: the same twin version and catalogue always give the same answer."""
        out = Outcome("WITHHELD")
        pool = [c for c in candidates if ctx.meal_type is None or ctx.meal_type in c.meal_types]
        out.roles.append(
            ("nutrition_planner", "done", {"catalogue_meals": len(candidates), "fit_meal_type": len(pool)})
        )
        out.roles.append(("lifestyle_advisor", "done", self.lifestyle.context(ctx)))

        unusable = self.preferences.unusable_rules(ctx, candidates)
        if unusable:
            out.status, out.fix = "NEEDS_INFORMATION", "preferences"
            out.message = (
                f'The app cannot apply your rule "{", ".join(unusable)}", and a mandatory rule is never ignored. '
                'Reword it (for example "vegetarian", "halal" or "no beef"), then ask again.'
            )
            out.roles.append(("preference_culture_advisor", "needs_information", {"unusable_rules": unusable}))
            return out

        kept, excluded = self.preferences.exclude(pool, ctx)
        out.considered += [Considered(e) for e in excluded]
        allowed = []
        for c in kept:
            conflict = self.checker.allergy_conflict(c, ctx) if ctx.snapshot["allergies"]["items"] else None
            if conflict is None:
                allowed.append(c)
            else:
                out.considered.append(Considered(Excluded(c, "BLOCKED", conflict.text), [conflict]))
        fresh = [c for c in allowed if c.meal_id not in ctx.offered]
        ranked = self.preferences.rank(fresh, ctx)
        out.roles.append(
            (
                "preference_culture_advisor",
                "done",
                {
                    "excluded": [
                        {"meal": e.candidate.slug, "outcome": e.outcome, "reason": e.reason} for e in excluded
                    ],
                    "ranking": [{"meal": r.candidate.slug, "score": r.score} for r in ranked],
                },
            )
        )

        for r in ranked:
            c = r.candidate
            run = self.checker.check(c, ctx)
            result = verdict(run.checks)
            if result == "RELEASED":
                out.status, out.pick, out.checked, out.run, out.reasons = result, c, c, run, r.reasons
                break
            bad = [x for x in run.checks if x.result not in OK]
            if not try_next(run.checks):
                out.status, out.checked, out.run = result, c, run
                out.fix = next((x.fix for x in bad if x.fix), None)
                step = NEXT_STEP.get(result, "This is not something another meal can solve.")
                out.message = f"{' '.join(x.text for x in bad)} {step}"
                break
            kind = "BLOCKED" if any(x.result == "FAILED" for x in bad) else "NOT_CLEARED"
            out.considered.append(Considered(Excluded(c, kind, " ".join(x.text for x in bad)), run.checks))
        else:
            out.message = self._nothing_left(out, pool, kept, allowed, fresh, ctx)
        out.roles.append(
            (
                "clinical_safety_checker",
                out.status.lower(),
                {
                    "checked": sum(1 for x in out.considered if len(x.checks) > 1) + (out.run is not None),
                    "blocked_by_allergy": len(kept) - len(allowed),
                    "chosen": out.pick.slug if out.pick else None,
                },
            )
        )
        return out

    def _nothing_left(
        self,
        out: Outcome,
        pool: Sequence[Candidate],
        kept: Sequence[Candidate],
        allowed: Sequence[Candidate],
        fresh: Sequence[Candidate],
        ctx: Context,
    ) -> str:
        if not pool:
            return "The catalogue has no meal of this type yet."
        if kept and not allowed:
            return "Every meal left conflicts with a recorded allergy. The allergy rule is never relaxed."
        if not kept:
            return "Your dietary rules and dislikes leave no meal of this type in the catalogue."
        if not fresh:
            return "There is no other meal to show: you have seen every one that fits your rules."
        over = [
            c.text for x in out.considered for c in x.checks if c.numbers and any(
                n.get("already_over") for n in c.numbers.values() if isinstance(n, dict))
        ]  # fmt: skip
        if over:
            return f"{over[0]} No meal can be suggested for the rest of today."
        other = " other" if ctx.offered else ""
        return f"No{other} catalogue meal passed every check. {len(fresh)} were checked; the reasons are listed below."
