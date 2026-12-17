"""Plain-language wording for label-derived timing rules. The raw parameters stay available as technical details."""

LIMIT = 'This is source text with clinical review pending. It is not a personal schedule and does not clear specific food interactions.'


def describe_rule(kind, p, drug):
    d = drug
    if kind == 'MEAL_INDEPENDENT':
        return {'title': 'Meal-independent administration',
                'text': 'The retrieved label passage indicates that %s can be taken without regard to meals.' % d,
                'limits': 'This does not rule out interactions with particular foods or drinks.'}
    if kind == 'BEFORE_BREAKFAST':
        lo, hi = p.get('min_minutes_before'), p.get('max_minutes_before')
        gap = ('%s to %s minutes' % (lo, hi)) if lo and hi else 'before'
        return {'title': 'Taken before breakfast',
                'text': 'The label describes taking %s %s before breakfast%s.' % (d, gap, ', on an empty stomach' if p.get('requires_empty_stomach') else ''),
                'limits': 'Applies to the product label retrieved; check the exact product with a pharmacist.'}
    if kind == 'CATION_SEPARATION':
        b, a = p.get('drug_before_product_min_minutes'), p.get('drug_after_product_min_minutes')
        return {'title': 'Spacing from certain listed products',
                'text': 'The label asks for %s to be taken at least %s minutes before, or at least %s minutes after, the listed interacting products (for example certain mineral-containing products).' % (d, b, a),
                'limits': 'This applies to the products the label lists, not to all foods.'}
    if kind == 'DAIRY_ALONE_CONTEXT':
        return {'title': 'Dairy-related instruction',
                'text': 'The label advises against taking %s with dairy products on their own; a meal that contains dairy is described as an exception. No numeric time window is given.' % d,
                'limits': 'This is not a statement about every dairy food or every meal.'}
    if kind == 'IN_EVENING':
        return {'title': 'Taken in the evening',
                'text': 'The label says to take %s in the evening. No specific clock time is given.' % d,
                'limits': 'Evening dosing is not a food-interaction check.'}
    if kind == 'WITH_EVENING_MEAL':
        return {'title': 'Taken with the evening meal',
                'text': 'The label describes taking %s with the evening meal for the regimen it describes. No numeric time window is given.' % d,
                'limits': 'Only the regimen described in that label is covered.'}
    if kind == 'WITH_MEALS':
        return {'title': 'Taken with meals',
                'text': 'The label says to take %s with meals. No numeric time window is given.' % d,
                'limits': 'This does not say which foods are suitable.'}
    return {'title': 'Label statement', 'text': 'A label statement about %s was found. Read the label passage for the exact wording.' % d,
            'limits': 'The graph does not interpret this statement.'}
