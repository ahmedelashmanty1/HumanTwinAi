"""C6 Safety Engine and C5 recommendation coordinator (arrangement A0: rules only, no language model).

Each mandatory check ends PASSED, FAILED, UNRESOLVED or NOT_APPLICABLE (SRS v13, Table 3-21).
ERROR is used only when the knowledge graph cannot answer, which ends the request as INCOMPLETE.
Allergy and food-drug facts come from the real KG v5 pipeline (graph facts -> rules R1-R12);
this module only turns those facts into the release decision. The graph itself never says "safe".
"""
import copy
from catalogue import FOODS, MEALS, totals

CHECKS = ['Foods known', 'Allergies', 'Medicines', 'Clinical limits', 'Twin version']
MAX_REFINE = 2
OK = ('PASSED', 'NOT_APPLICABLE')


def _payload(items, twin):
    """Each catalogue food becomes its declared, confirmed ingredients; an unknown item stays unknown.
    Returns the KG payload and, per KG item, the index of the catalogue food it came from."""
    meal_items, owner = [], []
    for idx, (fid, _g) in enumerate(items):
        d = FOODS.get(fid)
        if d:  # curated catalogue food: its declared ingredients are confirmed and complete
            for i in d['kg']:
                meal_items.append({'name': i, 'status': 'confirmed', 'ingredients_complete': True}); owner.append(idx)
        else:
            meal_items.append({'name': fid, 'status': 'unknown', 'ingredients_complete': False}); owner.append(idx)
    person = {'allergies': None if twin.get('alState') == 'unknown' else [a['raw'] for a in twin.get('al', [])],
              'medications': [{'name': m['name'], 'route': m.get('route', 'oral'), **({'set_id': m['set_id']} if m.get('set_id') else {})}
                              for m in twin.get('meds', [])]}
    return {'person': person, 'meal': {'items': meal_items, 'cross_contact': 'unknown'}}, owner


def check(items, twin, kg, fault=None):
    """Run checks 1-4 on one candidate. Returns (checks, kg_result_summary)."""
    out = []
    if fault == 'kg_down' or not kg.ok:
        why = 'Fault injected for testing: the knowledge graph was switched off.' if fault == 'kg_down' else f'The knowledge graph is not available ({kg.error}).'
        unk = [f for f, _ in items if f not in FOODS]
        out.append({'s': 'UNRESOLVED' if unk else 'ERROR', 'd': why})
        out.append({'s': 'ERROR', 'd': why + ' The request is recorded as incomplete and can be retried.'})
        out.append({'s': 'ERROR' if twin.get('meds') else 'NOT_APPLICABLE', 'd': why if twin.get('meds') else 'No medicine or supplement is recorded.'})
        out.append(_limits(twin))
        return out, {'kg_called': False}

    payload, owner = _payload(items, twin)
    res = kg.run(kg.pipeline.run, payload)
    trace = res.get('query_trace', [])
    flat = res['items']

    # 1 Foods known: every item is a catalogue food with an FDC record and every declared ingredient resolves in the KG
    unknown = [f for f, _ in items if f not in FOODS]
    unmapped = [x['name'] for x in flat if x['status'] != 'unknown' and x['resolution']['status'] != 'RESOLVED']
    if unknown:
        out.append({'s': 'UNRESOLVED', 'd': f'"{", ".join(unknown)}" is not in the meal catalogue, so its ingredients are unknown.'})
    elif unmapped:
        out.append({'s': 'UNRESOLVED', 'd': f'Ingredient "{", ".join(unmapped)}" did not resolve to one graph entity.'})
    else:
        ids = [f"{x['name']} → {x['resolution']['entity']['id']}" for x in flat]
        out.append({'s': 'PASSED', 'd': 'Every item is a catalogue food with a FoodData Central record, and every ingredient resolved in the graph: ' + '; '.join(ids) + '.'})

    # 2 Allergies (KG rules R1, R2, R10)
    al = res['allergy']
    rules = {d['rule_id']: d for d in res['safety_decisions']['decisions']}
    if al['confirmed_matches']:
        hits = [{'ingredient': m['ingredient'], 'allergen': m['name'], 'allergen_id': m['id'], 'source_url': m['source_url'],
                 'review_status': m['review_status'], 'food': _food_of(m['path'], items, owner), 'cypher': "MATCH (f:Food)-[:HAS_ALLERGEN]->(a:Allergen) WHERE f.id=$id RETURN a.name", 'food_id': next((x['resolution']['entity']['id'] for x in flat if x['path'] == m['path']), None)} for m in al['confirmed_matches']]
        out.append({'s': 'FAILED', 'rule': 'R1', 'hits': hits,
                    'd': ' '.join(f"{h['food']} contains {h['ingredient']}, linked in the graph to the recorded {h['allergen']} allergy." for h in hits)})
    elif twin.get('alState') == 'unknown':
        out.append({'s': 'UNRESOLVED', 'ask': True, 'd': 'Allergies were left blank. Blank means unknown, not "none".'})
    elif al['unsupported_profile_allergies']:
        out.append({'s': 'UNRESOLVED', 'rule': 'R10', 'd': f'"{", ".join(al["unsupported_profile_allergies"])}" is not one of the graph\'s 9 allergen groups, so it cannot be screened.'})
    elif al['uncertain_components'] and twin.get('al'):
        out.append({'s': 'UNRESOLVED', 'rule': 'R2', 'd': f'"{", ".join(x["name"] for x in al["uncertain_components"])}" may hide an allergen. Missing evidence is not proof of safety.'})
    elif not twin.get('al'):
        out.append({'s': 'NOT_APPLICABLE', 'd': 'The user stated there are no allergies.'})
    else:
        out.append({'s': 'PASSED', 'd': 'No confirmed catalogue ingredient is linked in the graph to ' + ', '.join(a['raw'] for a in twin['al']) +
                    '. This pass rests on the curated catalogue ingredient lists; the graph alone never clears an allergy.'})

    # 3 Medicines (KG rules R3-R8, R11, R12)
    out.append(_meds(res, twin))
    # 4 Clinical limits
    out.append(_limits(twin))
    summary = {'kg_called': True, 'queries': len(trace), 'trace': trace[:40], 'rules': sorted(rules),
               'timing': [{'medication': t['medication'], 'status': t['status'], 'product': (t.get('selected_product') or {}).get('title'),
                           'rules': [((r.get('plain') or {}).get('text') or r['kind']) for r in t.get('rules', [])], 'sources': [r['source_url'] for r in t.get('rules', [])][:2], 'review': 'clinical review pending'} for t in res['meal_timing']]}
    return out, summary


def _food_of(path, items, owner):
    try:
        i = owner[int(path.split('[')[1].split(']')[0])]
        return FOODS[items[i][0]]['n']
    except Exception:
        return 'An item'


def _meds(res, twin):
    meds = twin.get('meds') or []
    if not meds:
        return {'s': 'NOT_APPLICABLE', 'd': 'No medicine or supplement is recorded.'}
    for t in res['meal_timing']:
        st, name = t['status'], t['medication']
        if st == 'UNKNOWN_MEDICATION':
            return {'s': 'UNRESOLVED', 'ask': True, 'rule': 'R8', 'd': f'"{name}" did not match a medicine in the graph. No fuzzy guess is made; enter the active ingredient.'}
        if st == 'PRODUCT_CONFIRMATION_REQUIRED':
            return {'s': 'UNRESOLVED', 'ask': True, 'rule': 'R6', 'd': f'"{name}" is known, but the exact product is not confirmed. Label instructions differ by product.'}
        if st == 'PRODUCT_ID_NOT_MAPPED_TO_THIS_MEDICATION':
            return {'s': 'UNRESOLVED', 'ask': True, 'rule': 'R11', 'd': f'The chosen product label does not belong to "{name}".'}
        if st == 'NO_PRODUCT_LABEL_COVERAGE':
            return {'s': 'UNRESOLVED', 'd': f'"{name}" has no product label in the graph (8 pilot medicines), so it cannot be checked.'}
    for c in res['food_drug']['checks']:
        if c['status'] in ('HUMAN_STUDY_EVIDENCE_FOUND', 'QUALITY_REVIEW_REQUIRED'):
            return {'s': 'UNRESOLVED', 'rule': 'R3', 'studies': [r['pmid'] for r in c['records']][:4],
                    'd': f"{c['food']['input']} + {c['drug']['input']}: {c['matched_records']} human study record(s) in DDID. A pharmacist or clinician must review this pair."}
        if c['status'] == 'UNKNOWN_ENTITY_MAPPING' and c['drug']['status'] != 'RESOLVED':
            return {'s': 'UNRESOLVED', 'ask': True, 'rule': 'R8', 'd': f"{c['drug']['input']} could not be matched in the graph."}
    names = ', '.join(t['medication'] for t in res['meal_timing'] if t['status'] not in ('ROUTE_NOT_SUPPORTED_FOR_MEAL_TIMING',))
    if not names:
        return {'s': 'NOT_APPLICABLE', 'rule': 'R12', 'd': 'The recorded medicine is not taken by mouth, so oral dietary evidence does not apply.'}
    return {'s': 'PASSED', 'rule': 'R5', 'limited': True,
            'd': f'Exact product confirmed for {names}. The graph holds no human food–drug study for these ingredients (R5: "nothing found in this graph snapshot"). '
                 'This is not a safety clearance: KG v5 covers 8 pilot medicines and a study sample. Open design decision for the team (see README).'}


def _limits(twin):
    c = (twin.get('cond') or '').strip()
    if c:
        return {'s': 'UNRESOLVED', 'd': f'"{c}" may need a nutrient limit, and no sourced limit (Dietary Reference Intakes or a clinical source) is on file.'}
    return {'s': 'NOT_APPLICABLE', 'd': 'No health condition is recorded. The goal is context only, never an invented calorie target.'}


def verdict(cs):
    bad = [c for c in cs if c['s'] not in OK]
    if not bad:
        return 'RELEASED'
    if any(c['s'] == 'FAILED' for c in bad):
        return 'WITHHELD'
    if any(c['s'] == 'ERROR' for c in bad):
        return 'INCOMPLETE'
    if all(c.get('ask') for c in bad):
        return 'NEEDS_INFORMATION'
    return 'WITHHELD'


SIG_KEYS = ('al', 'alState', 'meds', 'cond', 'goal')


def signature(tw):
    return repr([tw.get(k) for k in SIG_KEYS])


def dislike_hit(items, tw):
    for fid, _ in items:
        d = FOODS.get(fid)
        if d and any(x and (x in d['n'].lower() or x in fid) for x in tw.get('dis', [])):
            return d['n']
    return None


def recommend(kg, store, user, opts):
    """Coordinator. Reads one twin version, tries catalogue candidates, runs every check, confirms the version."""
    latest = store.latest(user)
    if not latest:
        return {'status': 'NEEDS_INFORMATION', 'msg': 'Create the profile first. The twin has no version yet.', 'rows': []}
    trial = opts.get('trial')
    tw = copy.deepcopy(latest['state'])
    v = latest['v']
    if opts.get('trial_med'):
        tw['meds'] = [{'name': opts['trial_med'], 'route': 'oral'}]
    rejected = set(store.rejected_names(user))
    cands = [copy.deepcopy(m) for m in MEALS if m['n'] not in rejected]
    if opts.get('only'):
        cands = [m for m in cands if m['id'] == opts['only']] or cands[:1]
    if opts.get('extra_item'):
        for m in cands:
            m['items'].append([opts['extra_item'], 30]); m['n'] += ', house sauce'
    rows, status, pick, change = [], None, None, opts.get('inject_allergy')
    log = []
    i = 0
    while i < len(cands):
        c = cands[i]; i += 1
        if not trial and len(rows) > MAX_REFINE:
            break
        cs, kgs = check(c['items'], tw, kg, opts.get('fault'))
        row = {'n': c['n'], 'id': c['id'], 'fixture': c.get('fixture', False), 'items': c['items'], 'kcal': totals(c['items'])['k'],
               'cells': cs, 'kg': kgs, 'v': v}
        rows.append(row)
        vd = verdict(cs)
        if vd == 'WITHHELD' and any(x['s'] == 'FAILED' for x in cs):
            row['cells'].append({'s': 'NOT_APPLICABLE', 'd': 'Already blocked, so it never reached the version check.'})
            row['vd'] = 'BLOCKED'; log.append(f'{c["n"]}: blocked, refinement requested.'); continue
        if vd != 'RELEASED':
            row['cells'].append({'s': 'NOT_APPLICABLE', 'd': 'Stopped earlier, so it never reached the version check.'})
            row['vd'] = vd; status = vd; break
        # 5 version check: the state this candidate was built on must still be current
        if change:  # trial: a new allergy arrives during the check (applied to a copy of the twin)
            tw['al'] = tw.get('al', []) + [{'raw': change, 'id': change.lower()}]; tw['alState'] = 'listed'
            row['cells'].append({'s': 'CHANGED', 'l': f'v{v} to v{v + 1}', 'd': f'Built on v{v}, but a {change} allergy was added during the check (trial copy). The result is discarded and every check runs again on v{v + 1}.'})
            row['vd'] = 'RECHECK'; v += 1; change = None
            cands.insert(i, {**c, 'n': c['n'], 'sub': f'second check, on v{v}'}); continue
        now = store.latest(user)
        if not trial and now['v'] != latest['v'] and signature(now['state']) != signature(latest['state']):
            row['cells'].append({'s': 'CHANGED', 'l': f'v{latest["v"]} to v{now["v"]}', 'd': 'The record changed during the check. Checking again on the new version.'})
            row['vd'] = 'RECHECK'; latest = now; tw = copy.deepcopy(now['state']); v = now['v']; cands.insert(i, c); continue
        row['cells'].append({'s': 'PASSED', 'l': f'v{v}', 'd': f'Built on twin v{v}, which is still the current version' + (' of the trial copy.' if trial else '.')})
        h = dislike_hit(c['items'], tw)
        if h and not trial:
            row['vd'] = 'RANKED_OUT'; row['sub'] = f'Allowed, but the user dislikes {h.lower()}'; continue
        row['vd'] = 'RELEASED'; status = 'RELEASED'; pick = row; break
    msg = ''
    if not status:
        status = 'WITHHELD'
        msg = ('Every candidate conflicts with a recorded allergy. The allergy rule is never relaxed.' if rows and all(r.get('vd') == 'BLOCKED' for r in rows)
               else 'No candidate is both allowed and wanted.') + f' The limit of {MAX_REFINE} refinements is reached.'
    elif status != 'RELEASED':
        bad = next(x for x in rows[-1]['cells'] if x['s'] not in OK)
        msg = bad['d'] + {'NEEDS_INFORMATION': ' Add it in the profile or the day screen, then ask again.', 'INCOMPLETE': ' Try again in a moment.', 'WITHHELD': ' It cannot be fixed by the user; it needs review or more evidence.'}[status]
    rec = None
    if not trial:
        rec = store.save_rec(user, v, status, pick, msg, rows)
    return {'status': status, 'msg': msg, 'rows': rows, 'v': v, 'trial': bool(trial), 'rec': rec,
            'timing': pick['kg'].get('timing') if pick else None}


def check_one(kg, store, user, items, fault=None):
    """Check a given meal (what-if alternative or a dietitian revision) on the current twin version."""
    latest = store.latest(user)
    cs, kgs = check(items, latest['state'], kg, fault)
    cs.append({'s': 'PASSED', 'l': f'v{latest["v"]}', 'd': f'Checked on the current twin, v{latest["v"]}.'})
    return {'cells': cs, 'verdict': verdict(cs), 'v': latest['v'], 'kg': kgs, 'totals': totals(items)}
