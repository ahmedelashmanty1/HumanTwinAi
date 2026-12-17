"""Read-only bridge to the team's KG v5 package (services/kg), ported from the legacy kg_bridge.py.

The KG's own engine.py, pipeline.py and rules.py are imported unchanged from KG_PATH/core and the graph is
opened read-only. If the folder or Ladybug is missing, the bridge reports itself unavailable; every check that
needs the graph must then end UNRESOLVED/INCOMPLETE, never PASSED.
"""

import json
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

COUNT_QUERIES = {
    "foods": "MATCH (n:Food) RETURN count(*) AS n",
    "drugs": "MATCH (n:Drug) RETURN count(*) AS n",
    "studies": "MATCH (n:Study) RETURN count(*) AS n",
    "products": "MATCH (n:Product) RETURN count(*) AS n",
    "allergen_links": "MATCH ()-[r:HAS_ALLERGEN]->() RETURN count(*) AS n",
}


def kg_files_present(root: Path) -> bool:
    return (root / "core" / "engine.py").is_file() and (root / "humantwin.lbug").is_file()


class KnowledgeGraph:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.graph: Any = None
        self.pipeline: Any = None
        self.engine = "unavailable"
        self.manifest: dict[str, Any] = {}
        self.error: str | None = None
        self._lock = threading.Lock()  # one Ladybug connection, used by one caller at a time

    def open(self) -> "KnowledgeGraph":
        if not kg_files_present(self.root):
            self.error = f"KG files not found under {self.root.name}/ (need core/engine.py and humantwin.lbug)."
            return self
        try:
            core = str(self.root / "core")
            if core not in sys.path:
                sys.path.insert(0, core)
            from engine import Graph  # type: ignore[import-not-found]
            from pipeline import Pipeline  # type: ignore[import-not-found]
            from runtime import engine_label  # type: ignore[import-not-found]

            self.graph = Graph()
            self.pipeline = Pipeline(self.graph)
            self.engine = engine_label()
            self.manifest = self.graph.manifest
        except Exception as exc:  # missing ladybug, locked file, wrong Python
            self.graph = None
            self.error = f"{type(exc).__name__}: {exc}"
        return self

    @property
    def ok(self) -> bool:
        return self.graph is not None

    def run(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        if not self.ok:
            raise RuntimeError(self.error or "KG unavailable")
        with self._lock:
            return fn(*args, **kwargs)

    def traced(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> tuple[Any, list[dict[str, Any]]]:
        """Run a KG call and return (result, the Cypher queries actually executed)."""
        if not self.ok:
            raise RuntimeError(self.error or "KG unavailable")
        with self._lock:
            self.graph.trace = []
            try:
                out = fn(*args, **kwargs)
                return out, list(self.graph.trace)
            finally:
                self.graph.trace = None

    def query(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return list(self.run(self.graph.query, cypher, params))

    def counts(self) -> dict[str, int]:
        return {k: int(self.query(q)[0]["n"]) for k, q in COUNT_QUERIES.items()}

    def check_meal(self, payload: dict[str, Any], question: str | None = None) -> dict[str, Any]:
        """Full KG pipeline: graph query -> facts -> rule decisions -> RAG evidence pack (with Cypher trace)."""
        return dict(self.run(self.pipeline.run, payload, question))

    def resolve_food(self, name: str) -> dict[str, Any]:
        """Exact KG resolution of a food name or id: RESOLVED, AMBIGUOUS_ENTITY or UNKNOWN_ENTITY (never a guess)."""
        return dict(self.run(self.graph.resolve, name, "food"))

    def timing(self, medication: dict[str, Any]) -> dict[str, Any]:
        """KG medication lookup: drug, exact product options, selected label source text (R6-R8, R11, R12)."""
        return dict(self.run(self.graph.timing, medication))

    def test_meta(self) -> dict[str, Any] | None:
        try:
            data: dict[str, Any] = json.loads(
                (self.root / "results" / "test_run_meta.json").read_text(encoding="utf-8")
            )
            return data
        except (OSError, ValueError):
            return None

    def status(self) -> dict[str, Any]:
        if not self.ok:
            return {"status": "down", "error": self.error}
        return {
            "status": "up",
            "engine": self.engine,
            "created_on": self.manifest.get("created_on"),
            "counts": self.counts(),
            "validation": "NOT_CLINICALLY_VALIDATED",
        }

    def close(self) -> None:
        if self.graph is not None:
            self.graph.close()
            self.graph = None


class AllergenTable:
    """The KG's 9 allergen groups and alias table (data/allergens.json), with the KG's own name normaliser.

    Plain data, read once; it does not need Ladybug, so allergy matching still works when the graph is down.
    A name outside the table is UNSUPPORTED: it is stored and shown, but no check can clear it (KG rule R10).
    """

    def __init__(self, root: Path) -> None:
        core = str(root / "core")
        if core not in sys.path:
            sys.path.insert(0, core)
        from common import normalize  # type: ignore[import-not-found]

        self._normalize = normalize
        groups = json.loads((root / "data" / "allergens.json").read_text(encoding="utf-8"))
        self.groups: dict[str, str] = {g["id"]: g["name"] for g in groups}
        self.aliases: dict[str, str] = {
            normalize(v): g["id"] for g in groups for v in [g["id"], g["name"], *g["aliases"]]
        }

    def match(self, name: str) -> str | None:
        return self.aliases.get(self._normalize(name))


_products: dict[str, dict[str, Any]] | None = None


def get_products() -> dict[str, dict[str, Any]]:
    """openFDA product records from data/products.json, by SPL set id (manufacturer and DailyMed source URL)."""
    global _products
    if _products is None:
        from app.core.config import get_settings

        rows = json.loads((get_settings().kg_path / "data" / "products.json").read_text(encoding="utf-8"))
        _products = {r["set_id"]: r for r in rows}
    return _products


_kg: KnowledgeGraph | None = None
_allergens: AllergenTable | None = None


def get_allergens() -> AllergenTable:
    global _allergens
    if _allergens is None:
        from app.core.config import get_settings

        _allergens = AllergenTable(get_settings().kg_path.resolve())
    return _allergens


def get_kg() -> KnowledgeGraph:
    global _kg
    if _kg is None:
        from app.core.config import get_settings

        s = get_settings()
        _kg = KnowledgeGraph(s.kg_path)
        if s.kg_enabled:
            _kg.open()
        else:
            _kg.error = "KG disabled by configuration (KG_ENABLED=false)."
    return _kg
