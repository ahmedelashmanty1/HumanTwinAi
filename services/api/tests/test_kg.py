"""KG v5 checks and invariants, recreated as pytest from the legacy package.

The legacy package ships only its results (results/test_run_meta.json: 15 checks, 10 invariants) and
core/demo_cases.py, not the test code. These tests rebuild:
  * the 12 documented example queries (queries.cypher, each with its expected outcome),
  * the 4 demo cases with the rules they trigger,
  * one case per safety rule R1-R12,
  * the 10 invariants, word for word from test_run_meta.json, over every case.
"""

import json
import re
from collections.abc import Iterator
from typing import Any

import pytest

from app.core.config import get_settings
from app.kg.bridge import KnowledgeGraph, kg_files_present

pytestmark = pytest.mark.kg

KG_ROOT = get_settings().kg_path
if not kg_files_present(KG_ROOT):
    pytest.skip("KG files not present (run `git lfs pull`)", allow_module_level=True)


@pytest.fixture(scope="module")
def kg() -> Iterator[KnowledgeGraph]:
    g = KnowledgeGraph(KG_ROOT).open()
    assert g.ok, g.error
    yield g
    g.close()


def _product(ingredient: str) -> dict[str, Any]:
    products = json.loads((KG_ROOT / "data" / "products.json").read_text(encoding="utf-8"))
    return next(p for p in products if p["ingredient"] == ingredient)


def _case(allergies: list[str] | None, meds: list[dict[str, Any]], items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "person": {"id": "test", "synthetic": True, "allergies": allergies, "medications": meds},
        "meal": {"cross_contact": "unknown", "items": items},
    }


def _food(name: str, status: str = "confirmed", complete: bool = True) -> dict[str, Any]:
    return {"name": name, "status": status, "ingredients_complete": complete}


def _rules(result: dict[str, Any]) -> set[str]:
    return {d["rule_id"] for d in result["safety_decisions"]["decisions"]}


# --------------------------------------------------------------------------- health counts
def test_counts_match_manifest(kg: KnowledgeGraph) -> None:
    assert kg.counts() == {
        "foods": 30020,
        "drugs": 1507,
        "studies": 23531,
        "products": 73,
        "allergen_links": 14,
    }


def test_graph_is_opened_read_only(kg: KnowledgeGraph) -> None:
    with pytest.raises(RuntimeError):
        kg.query("CREATE (n:Allergen {id:'x', name:'x'})")


# --------------------------------------------------------------------------- queries.cypher Q01-Q12
def _queries() -> dict[str, tuple[str, str]]:
    text = (KG_ROOT / "queries.cypher").read_text(encoding="utf-8")
    out: dict[str, tuple[str, str]] = {}
    for block in re.split(r"\n(?=// Q\d\d \|)", text):
        m = re.match(r"// (Q\d\d) \|[^|]*\| (.*)\n", block)
        if m:
            body = "\n".join(line for line in block.splitlines() if not line.startswith("//")).strip().rstrip(";")
            out[m.group(1)] = (m.group(2).strip(), body)
    return out


QUERIES = _queries()


def test_all_twelve_queries_are_documented() -> None:
    assert sorted(QUERIES) == [f"Q{i:02d}" for i in range(1, 13)]


@pytest.mark.parametrize("qid", sorted(QUERIES))
def test_documented_query_outcome(kg: KnowledgeGraph, qid: str) -> None:
    expected, cypher = QUERIES[qid]
    rows = kg.query(cypher)
    if m := re.fullmatch(r"(\d+) rows?.*", expected):
        assert len(rows) == int(m.group(1)), (qid, expected, len(rows))
    elif expected.startswith("at least 2 distinct labels"):
        labels = {json.loads(r["s.properties"])["record"]["Effect"] for r in rows}
        assert len(labels) >= 2
    elif m := re.fullmatch(r"at least (\d+) rows?", expected):
        assert len(rows) >= int(m.group(1))
    else:
        pytest.fail(f"unparsed expectation for {qid}: {expected}")
    if qid == "Q11":
        assert {r["r.review_status"] for r in rows} != set() and all("review" in str(r).lower() for r in rows)


# --------------------------------------------------------------------------- demo cases
def _demo_cases(kg: KnowledgeGraph) -> dict[str, dict[str, Any]]:
    from demo_cases import cases  # type: ignore[import-not-found]  # KG core is on sys.path after open()

    return dict(cases())


DEMO_EXPECTED_RULES = {
    "confirmed_tahini": {"R1", "R2", "R5", "R7"},
    "unknown_sauce": {"R2", "R5", "R7"},
    "grapefruit_statin": {"R3", "R4", "R7"},
    "milk_ciprofloxacin": {"R5", "R7"},
}


@pytest.mark.parametrize("name", sorted(DEMO_EXPECTED_RULES))
def test_demo_case_rules(kg: KnowledgeGraph, name: str) -> None:
    result = kg.check_meal(_demo_cases(kg)[name])
    assert _rules(result) == DEMO_EXPECTED_RULES[name]


def test_tahini_with_sesame_allergy_is_alert(kg: KnowledgeGraph) -> None:
    r = kg.check_meal(_demo_cases(kg)["confirmed_tahini"])
    assert r["allergy"]["status"] == "CONFIRMED_INGREDIENT_ALLERGEN_MATCH"
    assert r["safety_decisions"]["decisions"][0]["level"] == "ALERT"


# --------------------------------------------------------------------------- one case per rule R1-R12
def _rule_cases() -> dict[str, tuple[dict[str, Any], str]]:
    metformin = _product("metformin")
    simva = _product("simvastatin")
    oral = {"name": "metformin", "route": "oral", "set_id": metformin["set_id"]}
    return {
        "R1": (_case(["sesame"], [], [_food("tahini")]), "R1"),
        "R2": (_case(["sesame"], [], [_food("sauce", "unknown", False)]), "R2"),
        "R3": (_case([], [{"name": "simvastatin", "route": "oral", "set_id": simva["set_id"]}],
                     [_food("grapefruit juice")]), "R3"),
        "R4": (_case([], [{"name": "simvastatin", "route": "oral", "set_id": simva["set_id"]}],
                     [_food("grapefruit juice")]), "R4"),
        "R5": (_case([], [oral], [_food("rice")]), "R5"),
        "R6": (_case([], [{"name": "metformin", "route": "oral"}], [_food("rice")]), "R6"),
        "R7": (_case([], [oral], [_food("rice")]), "R7"),
        "R8": (_case([], [{"name": "notarealmedicinexyz", "route": "oral"}], [_food("rice")]), "R8"),
        "R9": (_case(["sesame"], [], [_food("tahini", "predicted", False)]), "R9"),
        "R10": (_case(["kiwi"], [], [_food("rice")]), "R10"),
        "R11": (_case([], [{"name": "metformin", "route": "oral", "set_id": simva["set_id"]}], [_food("rice")]),
                "R11"),
        "R12": (_case([], [{"name": "metformin", "route": "topical"}], [_food("rice")]), "R12"),
    }  # fmt: skip


RULE_CASES = _rule_cases()


@pytest.mark.parametrize("rule", sorted(RULE_CASES, key=lambda r: int(r[1:])))
def test_each_rule_fires(kg: KnowledgeGraph, rule: str) -> None:
    payload, expected = RULE_CASES[rule]
    assert expected in _rules(kg.check_meal(payload))


def test_prediction_never_raises_confirmed_alert(kg: KnowledgeGraph) -> None:
    r = kg.check_meal(RULE_CASES["R9"][0])
    assert "R1" not in _rules(r)
    assert r["allergy"]["confirmed_matches"] == []


def test_blank_allergies_are_not_none(kg: KnowledgeGraph) -> None:
    r = kg.check_meal(_case(None, [], [_food("rice")]))
    assert r["allergy"]["status"] == "PROFILE_ALLERGIES_NOT_PROVIDED"


# --------------------------------------------------------------------------- invariants (test_run_meta.json)
ALL_CASES = {**{f"demo:{k}": None for k in DEMO_EXPECTED_RULES}, **{f"rule:{k}": v[0] for k, v in RULE_CASES.items()}}


@pytest.fixture(scope="module")
def results(kg: KnowledgeGraph) -> dict[str, dict[str, Any]]:
    demos = _demo_cases(kg)
    return {
        name: kg.check_meal(payload if payload is not None else demos[name.split(":", 1)[1]])
        for name, payload in ALL_CASES.items()
    }


def test_invariant_names_match_legacy_results(kg: KnowledgeGraph) -> None:
    meta = kg.test_meta()
    assert meta is not None and meta["invariants_passed"] == 10
    assert len(meta["invariants"]) == len(INVARIANTS)


def _inv_fact_sources(r: dict[str, Any]) -> bool:
    return all(f["source"].get("kind") in ("imported", "added_by_team", "query_absence") and f.get("fact_class")
               for f in r["graph_facts"])  # fmt: skip


def _inv_absence_not_fact(r: dict[str, Any]) -> bool:
    return all(f["fact_class"] == "query_derived_absence" for f in r["graph_facts"] if f["kind"] == "no_evidence")


def _inv_source_links(r: dict[str, Any]) -> bool:
    return all(f["source"].get("url") for f in r["graph_facts"]
               if f["kind"] in ("study", "allergen_mapping", "label_rule"))  # fmt: skip


def _inv_no_verdict(r: dict[str, Any]) -> bool:
    text = json.dumps({k: v for k, v in r.items() if k not in ("rag",)}).lower()
    return (r["overall_safety"] == "NOT_DETERMINED"
            and r["safety_decisions"]["overall_safety"] == "NOT_DETERMINED"
            and '"safe"' not in text and '"unsafe"' not in text)  # fmt: skip


def _inv_levels(r: dict[str, Any]) -> bool:
    allowed = {"ALERT", "REVIEW", "CANNOT_CLEAR", "ASK_USER", "OUT_OF_SCOPE", "NO_EVIDENCE"}
    return all(d["level"] in allowed for d in r["safety_decisions"]["decisions"])


def _inv_rag_cites(r: dict[str, Any]) -> bool:
    cites = {p["cite"] for p in r["rag"]["passages"]}
    return all((found := re.findall(r"\[\d+\]", s)) and set(found) <= cites for s in r["rag"]["grounded_summary"])


def _inv_rag_limits(r: dict[str, Any]) -> bool:
    return bool(r["rag"]["cannot_conclude"])


def _inv_decisions_from_facts(r: dict[str, Any]) -> bool:
    ids = {f["fact_id"] for f in r["graph_facts"]}
    return all(set(d["based_on_facts"]) <= ids for d in r["safety_decisions"]["decisions"])


def _inv_plain_labels(r: dict[str, Any]) -> bool:
    return all(not re.search(r"\b[a-z]+_[a-z_]+\b", f["plain"]["text"] + f["plain"]["title"])
               for f in r["graph_facts"] if f["kind"] == "label_rule")  # fmt: skip


def _inv_trace(r: dict[str, Any]) -> bool:
    return bool(r["query_trace"]) and all(t["cypher"].startswith("MATCH") for t in r["query_trace"])


INVARIANTS = {
    "Every graph fact names its source and whether it was imported or added by the team": _inv_fact_sources,
    'A "nothing found" result is never presented as an imported or curated fact': _inv_absence_not_fact,
    "Every study, allergen-mapping and label fact carries a source link": _inv_source_links,
    'No case ever produces an overall "safe" or "unsafe" verdict': _inv_no_verdict,
    "Decision levels are limited to alert / review / cannot-clear / ask-user / out-of-scope / no-evidence": _inv_levels,
    "Every RAG summary sentence cites a passage that was actually retrieved": _inv_rag_cites,
    "Every RAG result lists what HumanTwin cannot conclude": _inv_rag_limits,
    "Every decision points only to facts that exist (decisions are derived from facts)": _inv_decisions_from_facts,
    "Label timing rules are shown in plain language, with no raw field names": _inv_plain_labels,
    "Every case has a recorded trace of the Cypher queries that were really executed": _inv_trace,
}


@pytest.mark.parametrize("invariant", list(INVARIANTS))
def test_invariant(invariant: str, results: dict[str, dict[str, Any]], kg: KnowledgeGraph) -> None:
    meta = kg.test_meta()
    assert meta is not None and invariant in {i["invariant"] for i in meta["invariants"]}
    failing = [name for name, r in results.items() if not INVARIANTS[invariant](r)]
    assert failing == []
