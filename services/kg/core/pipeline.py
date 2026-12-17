"""One call: graph query -> graph facts -> safety-rule decisions -> RAG evidence pack."""
from facts import build_facts
from rules import apply_rules
from rag import Corpus, build_pack

PROTOTYPE_NOTICE = ('Research prototype. The graph covers 8 pilot medicines, 14 explicit allergen mappings and a '
                    'sample of food-drug studies. It does not cover all foods, medicines or interactions, and it is not clinically validated.')


class Pipeline:
    def __init__(self, graph):
        self.g = graph
        self.corpus = Corpus(graph)

    def run(self, payload, question=None):
        from plain import describe_rule
        self.g.trace = []
        try:
            r = self.g.check_meal(payload)
            for m in r['meal_timing']:
                for rule in m.get('rules', []):
                    rule['plain'] = describe_rule(rule['kind'], rule['parameters'], m['medication'])
            facts = build_facts(r, self.g)  # provenance lookups are graph queries too, so they stay in the trace
            trace = list(self.g.trace)
        finally:
            self.g.trace = None
        dec = apply_rules(r, facts)
        rag = build_pack(self.corpus, self.g, r, question)
        r['overall_safety'] = 'NOT_DETERMINED'
        return {**r, 'prototype_notice': PROTOTYPE_NOTICE, 'graph_facts': facts, 'safety_decisions': dec, 'rag': rag, 'query_trace': trace}
