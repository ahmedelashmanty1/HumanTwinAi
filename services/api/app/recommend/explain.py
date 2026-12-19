"""The explanation of a released meal: recorded inputs, calculated numbers and cited sources only (FR23).

Every sentence names its basis. Nothing is generated, so nothing can be invented.
"""

from typing import Any

from app.recommend.interfaces import Candidate, CheckRun, Context, Reason
from app.recommend.roles import budget_level

_CHECK_BASIS = {
    "allergies": "check:allergies;twin:allergies",
    "medicines": "check:medicines;twin:medications",
    "clinical_limits": "check:clinical_limits;calculation:day",
}


def reasons(run: CheckRun, ranked: tuple[Reason, ...]) -> list[Reason]:
    out = list(ranked)
    for c in run.checks:
        if c.check_type == "clinical_limits" and c.result == "PASSED":
            out.append(Reason(c.text, _CHECK_BASIS[c.check_type]))
        elif c.check_type == "allergies" and c.result == "PASSED":
            out.append(Reason(c.text, _CHECK_BASIS[c.check_type]))
    return out


def limitations(c: Candidate, run: CheckRun, ctx: Context, lifestyle: dict[str, Any]) -> list[Reason]:
    out = []
    if not c.reviewed:
        out.append(
            Reason("This recipe and its portions have not been reviewed by a dietitian yet.", "catalogue:reviewed")
        )
    for check in run.checks:
        out += [Reason(n, _CHECK_BASIS.get(check.check_type, f"check:{check.check_type}")) for n in check.notes]
        if check.limited:
            out.append(Reason(check.text, _CHECK_BASIS.get(check.check_type, f"check:{check.check_type}")))
    missing = sorted({k for k, t in c.totals.items() if not t.complete})
    if missing:
        names = ", ".join(m.replace("_", " ") for m in missing)
        out.append(
            Reason(f"Not every ingredient has a value for: {names}. Those totals are a minimum.", "calculation:totals")
        )
    if ctx.today_meals == 0:
        out.append(Reason("No meal is logged for today, so the day's totals count this meal only.", "twin:intake"))
    out.append(
        Reason("Prices and availability in shops are not verified; the cost level is an estimate.", "catalogue:cost")
    )
    budget = ctx.snapshot.get("context", {}).get("budget")
    if budget and budget_level(budget) is None:
        out.append(
            Reason(f'Your budget "{budget}" could not be compared. Use low, medium or high.', "twin:context.budget")
        )
    if any(g["goal_type"] == "glucose_control" for g in ctx.snapshot.get("goals", [])):
        out.append(
            Reason("Your goal to control blood sugar was not used: no sourced meal limit for it is on file.",
                   "twin:goals")
        )  # fmt: skip
    if any(r.casefold() == "halal" for r in ctx.snapshot.get("preferences", {}).get("dietary_rule", [])):
        out.append(
            Reason("Halal excludes pork and alcohol here. How the meat was slaughtered cannot be confirmed.",
                   "twin:preferences.dietary_rule")
        )  # fmt: skip
    if lifestyle["recorded_not_used"]:
        kinds = ", ".join(r["kind"] for r in lifestyle["recorded_not_used"])
        out.append(
            Reason(f"Recorded, but not used to choose the meal: {kinds}. No source on file makes them a meal rule.",
                   "twin:lifestyle")
        )  # fmt: skip
    if lifestyle["unavailable"]:
        out.append(
            Reason(
                f"Not recorded in the last 7 days, so not considered: {', '.join(lifestyle['unavailable'])}.",
                "twin:lifestyle",
            )
        )
    return out


def sources(c: Candidate, run: CheckRun, refs: list[dict[str, Any]]) -> list[dict[str, str]]:
    from app.nutrition.service import fdc_url

    found = [s for check in run.checks for s in check.sources] + [r["source"] for r in refs]
    found += [{"name": f"USDA FoodData Central: {i.fdc_name}", "url": fdc_url(i.fdc_id)} for i in c.items]
    return list({(s["name"], s["url"]): s for s in found}.values())


def totals_out(c: Candidate) -> dict[str, Any]:
    return {
        "complete": all(t.complete for t in c.totals.values()),
        "nutrients": [t.as_dict() for t in c.totals.values()],
    }
