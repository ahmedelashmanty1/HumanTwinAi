"""Bridge to the existing HumanTwin KG v5 package (Ladybug). Nothing in the KG is rebuilt or copied:
its own engine.py, pipeline.py and rules are imported from the KG folder and the graph is opened read-only.

The KG folder is found from the HUMANTWIN_KG environment variable, or ../HumanTwin_KG next to this app.
If the folder or the Ladybug package is missing, the bridge reports itself unavailable and every
safety check that needs the graph ends UNRESOLVED/INCOMPLETE, never PASSED.
"""
import os, sys, pathlib, threading, json

APP_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _kg_root():
    env = os.environ.get('HUMANTWIN_KG')
    for p in [env, APP_ROOT.parent / 'HumanTwin_KG', APP_ROOT / 'HumanTwin_KG']:
        if p and (pathlib.Path(p) / 'core' / 'engine.py').is_file() and (pathlib.Path(p) / 'humantwin.lbug').is_file():
            return pathlib.Path(p).resolve()
    return None


class KG:
    def __init__(self):
        self.root = _kg_root()
        self.graph = None
        self.pipeline = None
        self.error = None
        self.lock = threading.Lock()  # one Ladybug connection, used by one request at a time
        if not self.root:
            self.error = 'KG folder not found. Put HumanTwin_KG next to HumanTwin_App or set HUMANTWIN_KG.'
            return
        try:
            sys.path.insert(0, str(self.root / 'core'))
            from engine import Graph
            from pipeline import Pipeline
            from runtime import engine_label
            self.graph = Graph()
            self.pipeline = Pipeline(self.graph)
            self.engine = engine_label()
            self.manifest = self.graph.manifest
        except Exception as e:  # missing ladybug, locked file, wrong Python
            self.graph = None
            self.error = f'{type(e).__name__}: {e}'

    @property
    def ok(self):
        return self.graph is not None

    def run(self, fn, *a, **kw):
        if not self.ok:
            raise RuntimeError(self.error)
        with self.lock:
            return fn(*a, **kw)

    def traced(self, fn, *a, **kw):
        """Run a KG call and return (result, list of the Cypher queries actually executed)."""
        if not self.ok:
            raise RuntimeError(self.error)
        with self.lock:
            self.graph.trace = []
            try:
                out = fn(*a, **kw)
                return out, list(self.graph.trace)
            finally:
                self.graph.trace = None

    def counts(self):
        q = {'foods': 'MATCH (n:Food) RETURN count(*) AS n', 'drugs': 'MATCH (n:Drug) RETURN count(*) AS n',
             'studies': 'MATCH (n:Study) RETURN count(*) AS n', 'products': 'MATCH (n:Product) RETURN count(*) AS n',
             'allergen_links': 'MATCH ()-[r:HAS_ALLERGEN]->() RETURN count(*) AS n'}
        return {k: self.run(self.graph.query, v)[0]['n'] for k, v in q.items()}

    def test_meta(self):
        try:
            return json.loads((self.root / 'results' / 'test_run_meta.json').read_text(encoding='utf-8'))
        except Exception:
            return None
