"""Safety-rule layer: decisions made FROM graph facts, kept apart from the facts.

Rules are versioned and listed here so a clinician can read them. They raise flags and
requests for review. They never declare a meal "safe".
"""
RULES_VERSION = 'rules-0.1-prototype'

RULES = {
    'R1': 'A user-confirmed ingredient is mapped to a reported allergen group -> raise an allergy alert.',
    'R2': 'A component is unknown, unconfirmed or unmapped -> allergen risk cannot be cleared.',
    'R3': 'Human study records exist for a food-drug pair -> request pharmacist/clinician review; a study hit is not a personal verdict.',
    'R4': 'Records for one food-drug pair carry different DDID effect labels -> flag them for review; do not pick one.',
    'R5': 'No matching record is found in the searched snapshot -> report it as a query result ("nothing found in this graph"), never as an imported fact and never as safe.',
    'R6': 'Medication has no confirmed exact product -> do not apply label instructions.',
    'R7': 'A label timing statement exists -> show it as source text pending clinical review; do not create a schedule.',
    'R8': 'Entity is ambiguous or unknown -> ask the user, never guess.',
    'R9': 'A food or ingredient is only a model prediction that maps to a reported allergen -> ask the user to confirm; no alert is raised from a prediction alone.',
    'R10': 'A reported allergy is outside the graph vocabulary -> the graph cannot check it; no clearance is given.',
    'R11': 'The chosen product ID does not belong to the named medicine -> label instructions are not applied.',
    'R12': 'The medicine route is not oral -> the oral meal/diet evidence is out of scope and is not applied.',
}


def apply_rules(result, facts):
    d = []

    def add(rule, level, title, why, fact_ids):
        d.append({'rule_id': rule, 'rule_text': RULES[rule], 'level': level, 'decision': title,
                  'because': why, 'based_on_facts': fact_ids, 'rules_version': RULES_VERSION})

    ids = lambda kind: [f['fact_id'] for f in facts if f['kind'] == kind]
    a = result['allergy']
    none = []
    for x in a['potential_matches']:
        add('R9', 'ASK_USER', 'Please confirm: ' + x['ingredient'], x['ingredient'] + ' is only a model suggestion and maps to ' + x['name'] + '. Confirm or correct it before any alert.', ids('allergen_mapping'))
    if a['unsupported_profile_allergies']:
        add('R10', 'CANNOT_CLEAR', 'Allergy not covered by the graph: ' + ', '.join(a['unsupported_profile_allergies']),
            'Only 9 major allergen groups are supported. Nothing can be checked for this allergy.', [])
    for m in a['confirmed_matches']:
        add('R1', 'ALERT', 'Allergy alert: do not treat this meal as suitable',
            m['ingredient'] + ' was confirmed by the user and is mapped to ' + m['name'] + ', which the profile reports.',
            ids('allergen_mapping'))
    if a['uncertain_components'] and a['status'] != 'PROFILE_ALLERGIES_NOT_PROVIDED':
        names = sorted({x['name'] for x in a['uncertain_components']})
        add('R2', 'CANNOT_CLEAR', 'Allergen risk cannot be cleared',
            'Unconfirmed or incomplete components: ' + ', '.join(names) + '. Hidden ingredients and cross-contact are unknown.',
            ids('identity'))
    for c in result['food_drug']['checks']:
        label = c['food']['input'] + ' + ' + c['drug']['input']
        if c['food']['status'] == 'AMBIGUOUS_ENTITY' or c['drug']['status'] == 'AMBIGUOUS_ENTITY' or c['status'] == 'UNKNOWN_ENTITY_MAPPING':
            add('R8', 'ASK_USER', 'Name needs clarification: ' + label, 'The name maps to several or no graph entities; no guess is made.', ids('identity'))
        elif c['records']:
            add('R3', 'REVIEW', 'Pharmacist/clinician review requested: ' + label,
                str(c['matched_records']) + ' human study record(s) found. Dose, preparation and the patient\'s own situation are not verified.', ids('study'))
            effects = {s['source_effect'] for s in c['records']}
            if len(effects) > 1:
                add('R4', 'REVIEW', 'Different effect labels reported: ' + label,
                    'DDID effect labels differ across these records: ' + ', '.join(sorted(effects)) + '. The studies may differ in design, dose and participants, so HumanTwin does not pick one. Review requested.', ids('study'))
        elif c['status'] == 'ROUTE_NOT_SUPPORTED_FOR_DIETARY_CHECK':
            add('R12', 'OUT_OF_SCOPE', 'Not applicable to this route: ' + label, 'Route is ' + c['route'] + '. The graph holds oral dietary evidence only.', [])
        elif c['status'] == 'UNKNOWN_NO_MATCHING_HUMAN_EVIDENCE':
            none.append(label)
    if none:
        add('R5', 'NO_EVIDENCE', 'Nothing found in this graph snapshot for: ' + '; '.join(none),
            'The graph is a small prototype. Missing evidence does not mean no interaction.', ids('no_evidence'))
    for t in result['meal_timing']:
        if t['status'] == 'UNKNOWN_MEDICATION':
            add('R8', 'ASK_USER', 'Medicine not recognised: ' + t['medication'], 'No exact or alias match; no fuzzy guess is made.', [])
        elif t['status'] == 'PRODUCT_ID_NOT_MAPPED_TO_THIS_MEDICATION':
            add('R11', 'ASK_USER', 'Product label does not match ' + t['medication'], 'The selected product ID belongs to a different medicine. No label instructions applied.', [])
        elif t['status'] == 'ROUTE_NOT_SUPPORTED_FOR_MEAL_TIMING':
            add('R12', 'OUT_OF_SCOPE', 'Meal timing not applicable: ' + t['medication'], 'Non-oral route. Oral label instructions are not applied.', [])
        elif t['status'] == 'PRODUCT_CONFIRMATION_REQUIRED':
            add('R6', 'ASK_USER', 'Exact product needed for ' + t['medication'], 'A generic name does not identify the formulation.', [])
        elif t.get('rules'):
            add('R7', 'REVIEW', 'Label statement(s) shown for ' + t['medication'], 'Shown as source text only; clinical review is pending for all timing records.', ids('label_rule'))
    order = {'ALERT': 0, 'REVIEW': 1, 'CANNOT_CLEAR': 2, 'ASK_USER': 3, 'OUT_OF_SCOPE': 4, 'NO_EVIDENCE': 5}
    d.sort(key=lambda x: order[x['level']])
    return {'rules_version': RULES_VERSION, 'decisions': d, 'overall_safety': 'NOT_DETERMINED',
            'note': 'No rule in this prototype can output "safe". The highest result is an alert or a request for human review.'}
