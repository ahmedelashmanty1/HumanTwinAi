"""Graph-fact layer: every statement the KG can state, with where it came from.

A fact says what the graph contains ("tahini is mapped to the sesame allergen group").
It never says what should happen to a patient. Decisions live in rules.py.
"""
import json
from runtime import ROOT
from common import normalize
from plain import describe_rule

MANIFEST = json.loads((ROOT / 'data/manifest.json').read_text(encoding='utf-8'))
_SRC = {s['id']: s for s in MANIFEST['sources']}
_CURATED = set()
for _a in json.loads((ROOT / 'data/curated_aliases.json').read_text(encoding='utf-8')):
    for _x in _a['aliases']:
        _CURATED.add((_a['food_id'], normalize(_x)))

SOURCE_CARDS = {
    'FoodOn': {'label': 'FoodOn', 'kind': 'imported',
               'detail': 'Food ontology, version ' + _SRC['FoodOn']['version'] + ' (commit ' + _SRC['FoodOn']['commit'][:8] + ')',
               'url': 'https://foodon.org/'},
    'DDID': {'label': 'DDID', 'kind': 'imported',
             'detail': 'Food/herb-drug interaction database, snapshot of ' + str(_SRC['DDID']['deduplicated_rows']) + ' rows',
             'url': _SRC['DDID']['url']},
    'openFDA': {'label': 'openFDA / DailyMed SPL', 'kind': 'imported',
                'detail': 'US drug labels, retrieved ' + MANIFEST['created_on'] + ', sample of ' + str(_SRC['openFDA']['products']) + ' oral labels',
                'url': _SRC['openFDA']['url']},
    'HumanTwin': {'label': 'HumanTwin curation', 'kind': 'added_by_team',
                  'detail': 'Relations added manually by the project team, supported by FDA guidance; not clinically validated',
                  'url': None},
}


def absence_card(searched, note=''):
    """A 'no match' is a result of OUR query, not a statement made by the dataset."""
    return {'label': 'Query result: nothing found', 'kind': 'query_absence', 'source_id': 'QUERY',
            'detail': 'Searched: ' + searched + '. The graph returned no matching record. This is the outcome of a HumanTwin query, not something the dataset states.',
            'url': None, 'searched': searched, 'note': note}


def source_card(key, **extra):
    return {**SOURCE_CARDS[key], 'source_id': key, **extra}


def entity_origin(entity_id, name_input=None, graph=None):
    """Which source supports this name -> entity link?
    FoodOn wins whenever FoodOn itself has the name as an exact label/synonym for the same term, even if the team
    also added a matching alias. A link that exists only as a team alias (e.g. Arabic names) is team-curated."""
    if entity_id.startswith('FOODON_'):
        key = normalize(name_input) if name_input else None
        team = bool(key and (entity_id, key) in _CURATED)
        foodon = False
        if graph is not None and key:
            rows = graph.query('MATCH (a:Alias)-[r:FOOD_ALIAS]->(n:Food {id:$id}) WHERE a.key=$k AND r.priority=10 RETURN r.mapping_scope AS s',
                               {'id': entity_id, 'k': key})
            foodon = any(str(x['s']).startswith('FoodOn exact') for x in rows)
        elif not team:
            foodon = True
        if foodon:
            return source_card('FoodOn', note=('FoodOn exact label/synonym for ' + entity_id + '; the team also holds a matching alias' if team else 'FoodOn exact label/synonym for ' + entity_id))
        if team:
            return source_card('HumanTwin', note='name matched only through a team-curated alias to FoodOn term ' + entity_id + '; the term itself comes from FoodOn')
        return source_card('FoodOn')
    if entity_id.startswith('DDID:'):
        return source_card('DDID')
    return source_card('HumanTwin')


def study_type(design):
    d = (design or '').lower()
    if 'case' in d:
        return 'Case report'
    if 'random' in d:
        return 'Randomized trial'
    if 'cross' in d:
        return 'Crossover study'
    if 'cohort' in d:
        return 'Cohort study'
    if d.strip() in ('', 'na'):
        return 'Not stated in source'
    return 'Other: ' + design


def build_facts(result, graph=None):
    """Flatten a check_meal result into a list of provenance-tagged graph facts."""
    facts = []
    n = 0

    def add(kind, subject, predicate, obj, source, **extra):
        nonlocal n
        n += 1
        cls = {'query_absence': 'query_derived_absence', 'added_by_team': 'team_curated', 'imported': 'imported_relation'}[source['kind']]
        facts.append({'fact_id': 'F%02d' % n, 'kind': kind, 'fact_class': cls, 'subject': subject,
                      'predicate': predicate, 'object': obj, 'source': source, **extra})
        return 'F%02d' % n

    for it in result['items']:
        res = it['resolution']
        if res['status'] == 'RESOLVED':
            e = res['entity']
            add('identity', it['name'], 'is recognised in the graph as', e['name'] + ' (' + e['id'] + ')',
                entity_origin(e['id'], it['name'], graph), user_status=it['status'])
        else:
            add('identity', it['name'], 'was not matched to a single graph entity (' + res['status'].replace('_', ' ').lower() + ')', 'no entity chosen',
                absence_card('FoodOn terms and HumanTwin aliases', 'name lookup'), user_status=it['status'])
        for m in it['allergen_matches']:
            add('allergen_mapping', it['name'], 'is mapped to allergen group', m['name'],
                source_card('HumanTwin', url=m['source_url'], review_status=m['review_status'],
                            note='FDA guidance supports this team-authored mapping'),
                ingredient_status=it['status'])
    for c in result['food_drug']['checks']:
        d = c['drug']['entity']['name'] if c['drug']['status'] == 'RESOLVED' else c['drug']['input']
        if not c['records']:
            add('no_evidence', c['food']['input'] + ' + ' + d, 'returned no match', 'in the DDID human-study records searched by this graph',
                absence_card('DDID snapshot, human studies, ' + c['food']['input'] + ' + ' + d, 'absence of a record is not absence of an interaction'))
        for s in c['records']:
            add('study', c['food']['input'] + ' + ' + d, 'is reported in a study as', s['reported_result'][:160],
                source_card('DDID', url=s['publication_url'], pmid=s['pmid']),
                study_type=study_type(s['design']), design=s['design'], participants=s['participants'],
                source_effect=s['source_effect'], food_dose=s['food_dose'], drug_dose=s['drug_dose'],
                study_title=s['title'])
        for s in c['quarantined_records']:
            add('quarantined', c['food']['input'] + ' + ' + d, 'has a source row withheld for data quality', ', '.join(s['flags']),
                source_card('DDID', url=s['publication_url'], pmid=s['pmid']), study_title=s['title'])
    for t in result['meal_timing']:
        for r in t.get('rules', []):
            plain = describe_rule(r['kind'], r['parameters'], t['medication'])
            add('label_rule', t['medication'], 'has a label statement:', plain['title'],
                source_card('openFDA', url=r['source_url'], effective_time=r['source_effective_time'],
                            review_status=r['review_status']), parameters=r['parameters'], plain=plain)
    return facts
