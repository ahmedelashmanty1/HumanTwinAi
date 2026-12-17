"""Team meal catalogue and food-composition records (demo subset).

Nutrients are per 100 g from USDA FoodData Central, SR Legacy (values carried over from the
team's live demo, read from the FDC API on 9 Dec 2026). fb=None means the value is missing in
the source and is kept unknown, never zero.

`kg` is the ingredient name declared for the knowledge graph. Each one resolves to an exact
graph entity (FoodOn or DDID) through the graph's own alias table; that is checked at start-up
and reported by /api/catalogue, never assumed.
"""

FOODS = {
    'eggs':    {'n': 'Scrambled eggs',      'k': 149, 'p': 9.99, 'c': 1.61, 'f': 11,   'fb': 0,   'fdc': 172187, 'src': 'Egg, whole, cooked, scrambled', 'kg': ['egg']},
    'bread':   {'n': 'Whole-wheat bread',   'k': 252, 'p': 12.4, 'c': 42.7, 'f': 3.5,  'fb': 6,   'fdc': 172688, 'src': 'Bread, whole-wheat, commercially prepared', 'kg': ['wheat']},
    'cheese':  {'n': 'Feta cheese',         'k': 265, 'p': 14.2, 'c': 3.88, 'f': 21.5, 'fb': 0,   'fdc': 173420, 'src': 'Cheese, feta', 'kg': ['milk']},
    'hash':    {'n': 'Hash brown',          'k': 265, 'p': 3,    'c': 35.1, 'f': 12.5, 'fb': 3.2, 'fdc': 170036, 'src': 'Potatoes, hash brown, home-prepared', 'kg': ['hash brown']},
    'chicken': {'n': 'Grilled chicken',     'k': 165, 'p': 31,   'c': 0,    'f': 3.57, 'fb': 0,   'fdc': 171477, 'src': 'Chicken breast, meat only, roasted (nearest record)', 'kg': ['chicken']},
    'rice':    {'n': 'White rice',          'k': 130, 'p': 2.69, 'c': 28.2, 'f': .28,  'fb': .4,  'fdc': 169757, 'src': 'Rice, white, long-grain, cooked', 'kg': ['white rice']},
    'veg':     {'n': 'Cooked vegetables',   'k': 65,  'p': 2.86, 'c': 13.1, 'f': .15,  'fb': 4.4, 'fdc': 170472, 'src': 'Vegetables, mixed, frozen, boiled', 'kg': ['mixed vegetables']},
    'greens':  {'n': 'Green salad',         'k': 15,  'p': 1.36, 'c': 2.87, 'f': .15,  'fb': 1.3, 'fdc': 169249, 'src': 'Lettuce, green leaf, raw (nearest record)', 'kg': ['lettuce']},
    'peanut':  {'n': 'Peanut dressing',     'k': 598, 'p': 22.2, 'c': 22.3, 'f': 51.4, 'fb': 5,   'fdc': 172470, 'src': 'Peanut butter, smooth (dressing base)', 'kg': ['peanut']},
    'lentils': {'n': 'Lentils',             'k': 116, 'p': 9.02, 'c': 20.1, 'f': .38,  'fb': 7.9, 'fdc': 172421, 'src': 'Lentils, cooked, boiled', 'kg': ['lentil']},
}

# Catalogue meals (D1: the real curated catalogue replaces this list). Meal A is a labelled test fixture.
MEALS = [
    {'id': 'A', 'n': 'Chicken salad, peanut dressing', 'fixture': True,  'items': [['chicken', 120], ['greens', 80], ['peanut', 30]]},
    {'id': 'B', 'n': 'Chicken, rice, vegetables',      'fixture': False, 'items': [['chicken', 120], ['rice', 150], ['veg', 150]]},
    {'id': 'C', 'n': 'Chicken, lentils, vegetables',   'fixture': False, 'items': [['chicken', 120], ['lentils', 150], ['veg', 150]]},
    {'id': 'D', 'n': 'Eggs, bread, salad',             'fixture': False, 'items': [['eggs', 120], ['bread', 60], ['greens', 80]]},
]


def totals(items):
    """Energy and macros for [[food_id, grams], ...]; unknown foods are listed, missing values flagged."""
    t = {'k': 0.0, 'p': 0.0, 'c': 0.0, 'f': 0.0, 'fb': 0.0, 'incomplete': False, 'unknown_foods': []}
    for fid, g in items:
        d = FOODS.get(fid)
        if not d:
            t['unknown_foods'].append(fid)
            t['incomplete'] = True
            continue
        for x in 'kpcf':
            t[x] += d[x] * g / 100
        if d['fb'] is None:
            t['incomplete'] = True
        else:
            t['fb'] += d['fb'] * g / 100
    return {k: (round(v, 1) if isinstance(v, float) else v) for k, v in t.items()}
