"""P9 Conversational interaction: a friendly assistant that collects the user's data and answers questions.

How it decides (no hidden AI):
- Data it collects (profile, weight, sleep, activity, medicine, meals) is parsed by fixed rules in English
  and Egyptian Arabic, and every value is saved to the account at once through the same backend functions
  as the forms, so each answer makes a new twin version.
- Food and medicine questions are answered from the knowledge graph and the safety engine.
- Other questions go to a language model only if ANTHROPIC_API_KEY is set (llm.py). Otherwise the bot says so.
Nothing the language model says is saved to the account or used in a safety decision.
"""
import re, unicodedata
from catalogue import FOODS, totals

AR = re.compile(r'[؀-ۿ]')
DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')


def lang_of(text, last='en'):
    return 'ar' if AR.search(text or '') else ('en' if re.search(r'[A-Za-z]', text or '') else last)


def clean(t):
    return ' '.join(unicodedata.normalize('NFKC', t or '').translate(DIG).strip().split())


SKIP = {'skip', 'pass', 'no answer', 'later', 'تخطي', 'تخطى', 'بعدين', 'مش عايز', 'مش عاوز'}
NONE = {'none', 'no', 'nothing', 'nope', 'not really', 'لا', 'لأ', 'مفيش', 'ولا حاجة', 'لا يوجد', 'مافيش', 'معنديش', 'ماعنديش'}
YES = {'yes', 'yeah', 'yep', 'correct', 'right', 'ok', 'okay', 'sure', 'save', 'save it', 'اه', 'آه', 'ايوه', 'أيوه', 'ايوة', 'نعم', 'صح', 'تمام', 'احفظ', 'ماشي'}


def num(t):
    m = re.search(r'(\d+(?:[.,]\d+)?)', t)
    return float(m.group(1).replace(',', '.')) if m else None


# ---------- wording: friendly, short, English and Egyptian Arabic ----------
T = {
    'hello': ("Hi! I'm your HumanTwin assistant 👋 I'll ask a few quick questions so every meal idea fits you. You can type or tap the mic and just talk. What should I call you?",
              "أهلاً! أنا مساعدك في HumanTwin 👋 هسألك كام سؤال سريع عشان كل اقتراح أكل يناسبك. تقدر تكتب أو تدوس على المايك وتتكلم عادي. أناديك بإيه؟"),
    'back': ("Welcome back, {name}! 😊 Tell me anything: your weight, what you ate, how you slept. Or ask me what to eat.",
             "أهلاً بيك تاني يا {name}! 😊 قولّي أي حاجة: وزنك، أكلت إيه، نمت إزاي. أو اسألني آكل إيه."),
    'age': ("Nice to meet you, {name}! How old are you?", "تشرفنا يا {name}! عندك كام سنة؟"),
    'gender': ("Thanks! Are you female or male? (You can say skip.)", "شكراً! حضرتك بنت ولا ولد؟ (ممكن تقول تخطي)"),
    'height': ("How tall are you, in cm?", "طولك كام سم؟"),
    'weight': ("And your weight today, in kg?", "ووزنك النهارده كام كيلو؟"),
    'allergies': ("Do you have any food allergies? Say 'none' if you don't. This one really matters for your safety.",
                  "عندك حساسية من أي أكل؟ قول 'لا' لو مفيش. السؤال ده مهم جداً لسلامتك."),
    'dislikes': ("Any foods you don't like? (or 'none')", "فيه أكل مش بتحبه؟ (أو 'لا')"),
    'goal': ("What's your main goal?", "إيه هدفك الأساسي؟"),
    'act': ("How active are you usually?", "عادةً بتتحرك قد إيه؟"),
    'cui': ("What kind of food do you love? For example Egyptian, Mediterranean… (or skip)", "بتحب أنهي نوع أكل؟ مثلاً مصري، متوسطي… (أو تخطي)"),
    'cond': ("Any health conditions I should know about? (or 'none')", "عندك أي مشكلة صحية لازم أعرفها؟ (أو 'لا')"),
    'meds': ("Do you take any medicine or supplement? Tell me its name, or 'none'.", "بتاخد أي دوا أو مكمل غذائي؟ قولّي اسمه، أو 'لا'."),
    'product': ("I found {drug} in my medicine library. Which exact product is it? The label instructions differ by product.",
                "لقيت {drug} في مكتبة الأدوية. أنهي منتج بالظبط؟ تعليمات الاستخدام بتختلف من منتج للتاني."),
    'sleep': ("How did you sleep? Tell me when you fell asleep and woke up, like '11:30 pm to 7'.", "نمت إزاي؟ قولّي نمت إمتى وصحيت إمتى، زي 'من ١١:٣٠ بليل لـ ٧'."),
    'activity': ("Did you move today? For example 'walked 30 minutes' (or 'no').", "اتحركت النهارده؟ مثلاً 'مشيت ٣٠ دقيقة' (أو 'لا')."),
    'meal': ("Last one! What did you eat today? For example 'eggs and bread' (or skip).", "آخر سؤال! أكلت إيه النهارده؟ مثلاً 'بيض وعيش' (أو تخطي)."),
    'done': ("All set, {name}! 🎉 Everything is saved to your account. Ask me 'what should I eat?', 'can I eat tahini?', or tell me new things any time.",
             "تمام يا {name}! 🎉 كل حاجة اتحفظت في حسابك. اسألني 'آكل إيه؟' أو 'ينفع آكل طحينة؟'، أو قولّي أي جديد في أي وقت."),
    'saved': ("Saved ✅", "اتحفظ ✅"),
    'skipped': ("No problem, I'll leave it as unknown.", "ولا يهمك، هسيبها غير معروفة."),
    'again': ("Sorry, I didn't catch that. {hint}", "معلش مفهمتش. {hint}"),
    'meal_confirm': ("I found: {items}. That's about {kcal} kcal (standard portions, you can change the grams on the Meals screen). Save it?",
                     "لقيت: {items}. ده تقريباً {kcal} سعر حراري (كميات قياسية، تقدر تغير الجرامات من شاشة الوجبات). أحفظها؟"),
    'meal_unknown': ("I don't know '{words}' yet, so I won't guess it.", "لسه معرفش '{words}'، فمش هخمّن."),
    'meal_none': ("I couldn't match any food from my list. Try words like eggs, bread, rice, chicken, lentils, salad.",
                  "ملقتش أكل من القائمة. جرب كلمات زي بيض، عيش، رز، فراخ، عدس، سلطة."),
    'no_llm': ("I can answer food and medicine questions from my library, and I can find you a safe meal. For other questions I need the AI model, which isn't switched on in this demo.",
               "أقدر أجاوب أسئلة الأكل والدوا من المكتبة، وألاقيلك وجبة آمنة. لكن الأسئلة التانية محتاجة نموذج الذكاء الاصطناعي، ومش متشغل في الديمو ده."),
}
Q = {  # quick-reply chips per step
    'gender': [('Female', 'بنت'), ('Male', 'ولد'), ('Skip', 'تخطي')],
    'allergies': [('None', 'لا'), ('Peanut', 'فول سوداني'), ('Sesame', 'سمسم'), ('Milk', 'لبن')],
    'dislikes': [('None', 'لا'), ('Rice', 'رز'), ('Lentils', 'عدس')],
    'goal': [('Lose weight', 'أخس'), ('Maintain weight', 'أحافظ على وزني'), ('More energy', 'طاقة أكتر')],
    'act': [('Lightly active', 'حركة خفيفة'), ('Moderately active', 'حركة متوسطة'), ('Very active', 'حركة كتير')],
    'cui': [('Egyptian', 'مصري'), ('Mediterranean', 'متوسطي'), ('Skip', 'تخطي')],
    'cond': [('None', 'لا'), ('Type 2 diabetes', 'سكر نوع تاني')],
    'meds': [('None', 'لا'), ('Metformin', 'metformin')],
    'sleep': [('11:30 pm to 7', 'من ١١:٣٠ لـ ٧'), ('Skip', 'تخطي')],
    'activity': [('Walked 30 minutes', 'مشيت ٣٠ دقيقة'), ('No', 'لا')],
    'meal': [('Eggs and bread', 'بيض وعيش'), ('Skip', 'تخطي')],
    'meal_confirm': [('Yes, save it', 'أيوه احفظ'), ('No', 'لا')],
    'free': [('What should I eat?', 'آكل إيه؟'), ('Can I eat tahini?', 'ينفع آكل طحينة؟'), ('My progress', 'تقدمي')],
}
ORDER = ['name', 'age', 'gender', 'height', 'weight', 'allergies', 'dislikes', 'goal', 'act', 'cui', 'cond', 'meds', 'sleep', 'activity', 'meal']
HINT = {'age': ('A number, like 25.', 'رقم، زي ٢٥.'), 'height': ('In cm, like 165.', 'بالسنتيمتر، زي ١٦٥.'), 'weight': ('In kg, like 68.5.', 'بالكيلو، زي ٦٨.٥.'),
        'goal': ('Tap one of the options.', 'اختار من الاختيارات.'), 'act': ('Tap one of the options.', 'اختار من الاختيارات.'),
        'sleep': ("Like '11 pm to 7'.", "زي 'من ١١ لـ ٧'."), 'gender': ('Female, male, or skip.', 'بنت، ولد، أو تخطي.')}

FOOD_WORDS = {  # catalogue food -> words in English and Arabic, with standard portion
    'eggs': (['egg', 'eggs', 'omelette', 'بيض', 'بيضة', 'بيضتين'], 120), 'bread': (['bread', 'toast', 'عيش', 'خبز', 'توست'], 60),
    'cheese': (['cheese', 'feta', 'جبنة', 'جبن'], 40), 'hash': (['hash brown', 'hashbrown'], 40), 'chicken': (['chicken', 'فراخ', 'دجاج', 'فرخة'], 120),
    'rice': (['rice', 'رز', 'أرز', 'ارز'], 150), 'veg': (['vegetables', 'veggies', 'veg', 'خضار', 'خضروات'], 150),
    'greens': (['salad', 'lettuce', 'سلطة', 'سلطه', 'خس'], 80), 'peanut': (['peanut', 'peanuts', 'peanut butter', 'فول سوداني', 'زبدة فول سوداني'], 30),
    'lentils': (['lentil', 'lentils', 'عدس', 'شوربة عدس'], 150)}
FILLER = {'i', 'ate', 'had', 'and', 'with', 'some', 'a', 'an', 'the', 'for', 'breakfast', 'lunch', 'dinner', 'today', 'g', 'grams', 'of', 'plate', 'cup',
          'أكلت', 'اكلت', 'و', 'مع', 'شوية', 'طبق', 'فطار', 'غدا', 'عشا', 'النهارده', 'جرام', 'على', 'في'}


def parse_meal(text):
    t = ' ' + clean(text).lower() + ' '
    t = re.sub(r'(?<=\s)و(?=[\u0600-\u06FF]{2,})', '', t)  # Arabic 'and' joined to the next word
    items, used = [], t
    for fid, (words, g) in FOOD_WORDS.items():
        for w in sorted(words, key=len, reverse=True):
            m = re.search(r'(?:(\d+)\s*(?:g|gm|grams?|جرام)\s*(?:of\s+)?)?(?<![\w؀-ۿ])' + re.escape(w) + r'(?![a-z])', t)
            if m:
                grams = float(m.group(1)) if m.group(1) else g
                if not any(i[0] == fid for i in items):
                    items.append([fid, grams])
                used = used.replace(w, ' ')
                break
    left = [w for w in re.findall(r'[A-Za-z؀-ۿ]+', used) if w.lower() not in FILLER and len(w) > 1 and not w.startswith('و' * 2)]
    left = [w for w in left if not any(w in ws for ws, _ in FOOD_WORDS.values())]
    return items, left


def parse_time(s, evening=False):
    s = s.strip().lower()
    m = re.search(r'(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|ص|م|صباحا|الصبح|بليل|مساء)?', s)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3) or ''
    if h > 23 or mi > 59:
        return None
    if ap in ('pm', 'م', 'بليل', 'مساء') and h < 12:
        h += 12
    elif ap in ('am', 'ص', 'صباحا', 'الصبح') and h == 12:
        h = 0
    elif not ap and evening and 7 <= h <= 11:
        h += 12
    return f'{h:02d}:{mi:02d}'


def parse_sleep(text):
    t = clean(text).lower()
    parts = re.split(r'\s*(?:to|till|until|-|–|لـ|ل |لحد|الى|إلى|و صحيت|وصحيت)\s*', t, maxsplit=1)
    if len(parts) != 2:
        return None
    a, b = parse_time(parts[0], evening=True), parse_time(parts[1])
    return (a, b) if a and b else None


def parse_activity(text):
    t = clean(text).lower()
    mins = None
    m = re.search(r'(\d+(?:\.\d+)?)\s*(min|mins|minutes|دقيقة|دقايق|دقائق|h|hr|hour|hours|ساعة|ساعه|ساعات)', t)
    if m:
        mins = float(m.group(1)) * (60 if m.group(2).startswith(('h', 'س')) else 1)
    act = 'Cycling' if re.search(r'cycl|bike|عجل', t) else 'Gym workout' if re.search(r'gym|workout|exercise|جيم|تمرين', t) else 'Walking'
    return act, (int(mins) if mins is not None else None)


def choose(text, options):
    t = clean(text).lower()
    for i, (en, ar) in enumerate(options):
        if t == en.lower() or t == ar or en.lower() in t or ar in t:
            return i
    return None


GOALS = ['Weight management', 'Maintain weight', 'More energy']
ACTS = ['Lightly active', 'Moderately active', 'Very active']
GOAL_WORDS = [['lose', 'weight loss', 'slim', 'أخس', 'اخس', 'تخسيس', 'رجيم'], ['maintain', 'keep', 'أحافظ', 'احافظ', 'ثبات'], ['energy', 'طاقة', 'نشاط']]
ACT_WORDS = [['light', 'little', 'not much', 'خفيف', 'قليل', 'شوية'], ['moderate', 'medium', 'average', 'متوسط', 'عادي'], ['very', 'lot', 'athlete', 'كتير', 'جداً', 'جدا', 'رياضي']]


def word_choice(text, words):
    t = clean(text).lower()
    for i, ws in enumerate(words):
        if any(w in t for w in ws):
            return i
    return None


QUESTION = re.compile(r'(\?|؟)\s*$|^(what|how|why|when|where|which|who|can|could|should|is|are|do|does|will|tell me|explain|ايه|إيه|ازاي|إزاي|ليه|امتى|إمتى|هل|ممكن|ينفع|اقدر|أقدر|عايز اعرف|عاوز اعرف|يعني ايه)\b', re.I)
CAN_EAT = re.compile(r'(?:can i (?:eat|have)|is (.+?) (?:ok|safe|fine)|ينفع (?:آكل|اكل)|أقدر آكل|اقدر اكل|ممكن آكل|ممكن اكل)\s*(.*?)[?؟]?$', re.I)
WHAT_EAT = re.compile(r'what (?:should|can) i eat|suggest|recommend|lunch idea|meal idea|آكل إيه|اكل ايه|آكل ايه|أكل إيه|اقترح|ترشح', re.I)
PROGRESS = re.compile(r'progress|how am i doing|summary|تقدمي|تقدم|ملخص|عامل ايه', re.I)
WEIGHT_STMT = re.compile(r'(?:i weigh|(?:my )?weight(?: is| now| is now)?[: ]?|وزني|وزنى|الوزن)\s*(?:بقى|بقا|=)?\s*(\d+(?:[.,]\d+)?)', re.I)
ALLERGY_STMT = re.compile(r'(?:allergic to|allergy to|عندي حساسية من|عندى حساسية من|حساسية من)\s*(.+)', re.I)
ATE_STMT = re.compile(r'^(?:i ate|i had|أكلت|اكلت|فطرت|اتغديت|اتعشيت)\b', re.I)
SLEPT_STMT = re.compile(r'(?:i slept|slept from|نمت من|نمت الساعة|نمت)', re.I)
MOVED_STMT = re.compile(r'(?:i walked|walked|ran|cycled|gym|مشيت|جريت|اتمرنت|لعبت)', re.I)


# ---------- the conversation ----------
def _t(key, L, **kw):
    return T[key][L].format(**kw)


def _chips(key, L):
    return [c[L] for c in Q.get(key, [])]


def _split_list(t):
    parts = re.split(r'\s*(?:,|،|\band\b|&|\+|\s+و(?=\S))\s*', t)
    return [p.strip(' .') for p in parts if p.strip(' .')]


class Out:
    def __init__(self):
        self.lines, self.saved, self.facts, self.chips, self.card, self.llm = [], [], [], [], None, False

    def say(self, s):
        self.lines.append(s)


def start(S, api, L):
    st = api.state()
    S.update(step='free' if st.get('name') else 'name', pending=None)
    o = Out()
    if st.get('name'):
        o.say(_t('back', L, name=st['name'])); o.chips = _chips('free', L)
    else:
        o.say(_t('hello', L))
    return o


def ask(step, S, api, L, o):
    """Move to `step` and add its question."""
    S['step'] = step
    name = api.state().get('name') or ''
    key = step if step in T else None
    if step == 'done':
        o.say(_t('done', L, name=name)); o.chips = _chips('free', L); S['step'] = 'free'; return
    if key:
        o.say(_t(key, L, name=name)); o.chips = _chips(step, L)


def next_step(S, api, L, o):
    i = ORDER.index(S['step']) if S['step'] in ORDER else len(ORDER) - 1
    ask(ORDER[i + 1] if i + 1 < len(ORDER) else 'done', S, api, L, o)


def handle(text, S, api):
    L = 1 if lang_of(text, 'ar' if S.get('lang') == 'ar' else 'en') == 'ar' else 0
    S['lang'] = 'ar' if L else 'en'
    t = clean(text)
    if not t or S.get('step') is None:
        return start(S, api, L)
    o, low, step = Out(), t.lower(), S['step']
    skip = low in SKIP
    none = low in NONE or low.rstrip('.!') in NONE

    # pending confirmations first
    if step == 'meal_confirm':
        if any(w == low or w in low for w in YES):
            v = api.save_meal(S['pending']); o.say(_t('saved', L) + f' (v{v})'); o.saved.append(['Meal', S['pending_label'], v])
        else:
            o.say("Okay, I didn't save it." if not L else 'تمام، محفظتهاش.')
        S['pending'] = None
        back = S.pop('return_to', None)
        if back:
            S['step'] = back; next_step(S, api, L, o) if back == 'meal' else ask(back, S, api, L, o)
        else:
            S['step'] = 'free'; o.chips = _chips('free', L)
        return o
    if step == 'product':
        opts = S['pending']
        i = next((k for k, p in enumerate(opts) if p['label'].lower() == low or p['label'].lower() in low), None)
        if i is None:
            m = re.match(r'^(\d)$', low)
            i = int(m.group(1)) - 1 if m and 0 < int(m.group(1)) <= len(opts) else None
        if i is not None:
            p = opts[i]; v = api.save_med(S['med_name'], p['set_id'], p['label'])
            o.say((f"Got it: {p['label']}. Saved ✅" if not L else f"تمام: {p['label']}. اتحفظ ✅") + f' (v{v})'); o.saved.append(['Medicine product', p['label'], v])
        else:
            o.say("Okay, I'll keep it as 'product not confirmed'. Meal ideas will ask about it before they're released." if not L else 'تمام، هسيبه "المنتج مش مؤكد". اقتراحات الأكل هتسأل عنه قبل ما تظهر.')
        S['pending'] = None; S['step'] = S.pop('return_to', 'free')
        if S['step'] == 'free':
            o.chips = _chips('free', L)
        else:
            next_step(S, api, L, o)
        return o

    # questions and statements can come at any time
    if step == 'free' or QUESTION.search(t) and step != 'name' or step not in ('weight', 'name') and WEIGHT_STMT.search(t):
        handled = free(t, low, S, api, L, o)
        if step != 'free':
            if not handled:
                o.say(_t('no_llm', L))
            o.say(("Back to my question: " if not L else 'نرجع لسؤالي: '))
            ask(step, S, api, L, o)
        return o

    # ---- onboarding slots ----
    if skip:
        o.say(_t('skipped', L)); next_step(S, api, L, o); return o
    ok = True
    if step == 'name':
        n = re.sub(r"^(my name is|i'm|i am|call me|it's|its|name is|اسمي|انا|أنا|اسمى)\s+", '', t, flags=re.I).strip(' .!')
        n = n.split()[0].capitalize() if n and not AR.search(n) else n.split()[0] if n else ''
        if not n or len(n) > 40:
            ok = False
        else:
            v = api.save_profile(name=n); o.saved.append(['Name', n, v])
    elif step == 'age':
        x = num(t); ok = x is not None and 1 <= x <= 120
        if ok: v = api.save_profile(age=int(x)); o.saved.append(['Age', str(int(x)), v])
    elif step == 'gender':
        g = 'Female' if re.search(r'female|woman|girl|lady|f\b|بنت|ست|انثى|أنثى|سيدة', low) else 'Male' if re.search(r'\bmale|man|boy|m\b|ولد|راجل|ذكر|رجل', low) else None
        ok = g is not None
        if ok: v = api.save_profile(gender=g); o.saved.append(['Gender', g, v])
    elif step == 'height':
        x = num(t)
        x = x * 100 if x and x < 3 else x
        ok = x is not None and 50 <= x <= 250
        if ok: v = api.save_profile(height=round(x)); o.saved.append(['Height', f'{round(x)} cm', v])
    elif step == 'weight':
        x = num(t); ok = x is not None and 20 <= x <= 400
        if ok: v = api.save_daily(weight=round(x, 1)); o.saved.append(['Weight', f'{round(x, 1)} kg', v])
    elif step == 'allergies':
        if none:
            v, info = api.save_allergies([]); o.saved.append(['Allergies', 'none', v])
        else:
            t2 = re.sub(r'^(?:yes,?\s*)?(?:i\s*(?:am|\'m)\s*allergic to|i have (?:an? )?allergy to|allergic to|allergy to|عندي حساسية من|عندى حساسية من|حساسية من)\s*', '', t, flags=re.I)
            v, info = api.save_allergies(_split_list(t2)); o.saved.append(['Allergies', ', '.join(a['raw'] for a in info), v])
            for a in info:
                o.facts.append(('KG', f"Allergy “{a['raw']}” → " + (f"{a['id']} group" if a['id'] else 'not one of the 9 groups (R10)')))
            bad = [a['raw'] for a in info if not a['id']]
            if bad:
                o.say(f"Heads up: I can't screen for {', '.join(bad)} yet, so I'll hold back meal ideas until someone checks it." if not L else f"خلي بالك: لسه مقدرش أفحص {', '.join(bad)}، فهوقف اقتراحات الأكل لحد ما حد يراجعها.")
    elif step == 'dislikes':
        items = [] if none else _split_list(t)
        v = api.save_profile(dis=[i.lower() for i in items]); o.saved.append(['Dislikes', ', '.join(items) or 'none', v])
    elif step == 'goal':
        i = choose(t, Q['goal']); i = word_choice(t, GOAL_WORDS) if i is None else i; ok = i is not None
        if ok: v = api.save_profile(goal=GOALS[i]); o.saved.append(['Goal', GOALS[i], v])
    elif step == 'act':
        i = choose(t, Q['act']); i = word_choice(t, ACT_WORDS) if i is None else i; ok = i is not None
        if ok: v = api.save_profile(act=ACTS[i]); o.saved.append(['Activity level', ACTS[i], v])
    elif step == 'cui':
        v = api.save_profile(cui=t[:60]); o.saved.append(['Cuisine', t[:60], v])
    elif step == 'cond':
        c = '' if none else t[:120]
        v = api.save_profile(cond=c); o.saved.append(['Health conditions', c or 'none', v])
    elif step == 'meds':
        if none:
            v = api.save_med(None); o.saved.append(['Medicines', 'none', v])
        else:
            name = re.sub(r'^(i take|i use|باخد|بستخدم)\s+', '', t, flags=re.I).strip(' .')
            r = api.drug(name)
            v = api.save_med(name); o.saved.append(['Medicine', name, v])
            o.facts.append(('KG', f"{name} → {r['drug']['status']}" + (f" ({r['drug']['entity']['id']}), {len(r['product_options'])} product labels" if r['drug'].get('entity') else '')))
            if r['drug']['status'] != 'RESOLVED':
                o.say(f"I don't know “{name}” in my medicine library, so I won't guess (R8). I saved it as you said it." if not L else f"مش لاقي “{name}” في مكتبة الأدوية، فمش هخمّن. حفظته زي ما قلته.")
            elif r['product_options']:
                opts = [{'set_id': p['set_id'], 'label': f"{p['title'].title()} ({p['formulation']})"} for p in r['product_options'][:4]]
                S.update(pending=opts, med_name=name, return_to='meds', step='product')
                o.say(_t('product', L, drug=r['drug']['entity']['name']))
                o.chips = [p['label'] for p in opts] + (["I don't know"] if not L else ['مش عارف'])
                return o
    elif step == 'sleep':
        if none:
            o.say(_t('skipped', L))
        else:
            sl = parse_sleep(t); ok = sl is not None
            if ok: v = api.save_daily(s1=sl[0], s2=sl[1]); o.saved.append(['Sleep', f'{sl[0]} to {sl[1]}', v])
    elif step == 'activity':
        if none:
            v = api.save_daily(act='None', mins=0); o.saved.append(['Activity', 'none today', v])
        else:
            a, m = parse_activity(t); ok = m is not None
            if ok: v = api.save_daily(act=a, mins=m); o.saved.append(['Activity', f'{a}, {m} min', v])
    elif step == 'meal':
        if none:
            o.say(_t('skipped', L))
        else:
            return meal_flow(t, S, api, L, o, return_to='meal')
    if not ok:
        h = HINT.get(step)
        o.say(_t('again', L, hint=h[L] if h else ''))
        o.chips = _chips(step, L)
        return o
    if o.saved and step not in ('allergies',):
        o.say(_t('saved', L) + f' (v{o.saved[-1][2]})')
    elif step == 'allergies':
        o.say(_t('saved', L) + f' (v{o.saved[-1][2]})')
    next_step(S, api, L, o)
    return o


def meal_flow(t, S, api, L, o, return_to=None):
    items, left = parse_meal(t)
    if left:
        o.say(_t('meal_unknown', L, words=', '.join(left[:4])))
    if not items:
        o.say(_t('meal_none', L))
        if return_to:
            S['step'] = return_to; o.chips = _chips('meal', L)
        return o
    label = ', '.join(f"{FOODS[f]['n'].lower()} {int(g)} g" for f, g in items)
    S.update(pending=items, pending_label=label, step='meal_confirm')
    if return_to:
        S['return_to'] = return_to
    o.say(_t('meal_confirm', L, items=label, kcal=round(totals(items)['k'])))
    o.chips = _chips('meal_confirm', L)
    o.card = {'type': 'meal', 'items': items}
    return o


def free(t, low, S, api, L, o):
    """Answers anything said outside the onboarding order. Returns False if nothing matched."""
    m = WEIGHT_STMT.search(t)
    if m:
        x = float(m.group(1).replace(',', '.'))
        if 20 <= x <= 400:
            v = api.save_daily(weight=round(x, 1)); o.saved.append(['Weight', f'{x} kg', v])
            o.say((f"Got it, {x} kg. Saved ✅ (v{v})" if not L else f"تمام، {x} كيلو. اتحفظ ✅ (v{v})")); o.chips = _chips('free', L); return True
    m = ALLERGY_STMT.search(t)
    if m:
        cur = [a['raw'] for a in api.state().get('al', [])]
        new = _split_list(m.group(1))
        v, info = api.save_allergies(cur + [n for n in new if n.lower() not in [c.lower() for c in cur]])
        o.saved.append(['Allergies', ', '.join(a['raw'] for a in info), v])
        o.say((f"Thanks for telling me. I added it to your allergy rules (v{v}). Earlier meal ideas will be checked again." if not L else f"شكراً إنك قلتلي. ضفتها لقواعد الحساسية (v{v}). الاقتراحات القديمة هتتراجع تاني."))
        return True
    if ATE_STMT.search(t):
        meal_flow(t, S, api, L, o); return True
    if SLEPT_STMT.search(t) and parse_sleep(t):
        a, b = parse_sleep(t); v = api.save_daily(s1=a, s2=b); o.saved.append(['Sleep', f'{a} to {b}', v])
        o.say((f"Sleep saved: {a} to {b} ✅ (v{v})" if not L else f"النوم اتحفظ: من {a} لـ {b} ✅ (v{v})")); return True
    if MOVED_STMT.search(t):
        a, mins = parse_activity(t)
        if mins:
            v = api.save_daily(act=a, mins=mins); o.saved.append(['Activity', f'{a}, {mins} min', v])
            o.say((f"Nice! {a} for {mins} minutes, saved ✅ (v{v})" if not L else f"برافو! {mins} دقيقة، اتحفظت ✅ (v{v})")); return True
    if WHAT_EAT.search(t):
        r = api.recommend(); o.card = {'type': 'rec', 'status': r['status'], 'rec': r.get('rec'), 'msg': r.get('msg')}
        if r['status'] == 'RELEASED':
            rec = r['rec']; kc = round(totals(rec['items'])['k'])
            o.say((f"How about {rec['name'].lower()}? About {kc} kcal. It passed all 5 safety checks on your current twin (v{rec['v']}). 😋" if not L else f"إيه رأيك في {rec['name']}؟ حوالي {kc} سعر حراري. عدّت الـ ٥ فحوصات على نسختك الحالية (v{rec['v']}). 😋"))
            blocked = [x['n'] for x in r['rows'] if x.get('vd') == 'BLOCKED']
            if blocked:
                o.say((f"I skipped {blocked[0].lower()} because of your allergy." if not L else f"شلت {blocked[0]} بسبب الحساسية."))
        else:
            o.say((f"I couldn't find a meal I'm sure about yet. {r['msg']}" if not L else f"لسه ملقتش وجبة متأكد منها. {r['msg']}"))
        o.facts.append(('Safety', f"Recommendation: {r['status']}")); o.chips = _chips('free', L); return True
    m = CAN_EAT.search(t)
    if m:
        food = (m.group(2) or m.group(1) or '').strip(' ?؟.')
        if food:
            food_check(food, api, L, o); return True
    if PROGRESS.search(t):
        p = api.progress(); d = p['days'][-1] if p['days'] else None
        w = p['weights'][-1]['kg'] if p['weights'] else None
        o.say((f"Here's your snapshot: {round(d['kcal']) if d else 0} kcal logged today" + (f", weight {w} kg" if w else '') + f", {p['rec_status'].get('RELEASED', 0)} released meal ideas, {len(p['versions'])} twin versions. Open the Progress screen for the charts. 📈")
              if not L else (f"ملخصك: {round(d['kcal']) if d else 0} سعر حراري النهارده" + (f"، وزنك {w} كيلو" if w else '') + f"، {p['rec_status'].get('RELEASED', 0)} اقتراحات معتمدة، {len(p['versions'])} نسخ من التوأم. افتح شاشة التقدم للرسومات. 📈"))
        return True
    items, _ = parse_meal(t)
    if items and not QUESTION.search(t):
        meal_flow(t, S, api, L, o); return True
    ans = api.llm(t, 'ar' if L else 'en')
    if ans:
        o.say(ans); o.llm = True; o.facts.append(('AI', 'Answer written by the language model. Not saved, not used in safety checks.')); return True
    if S['step'] == 'free':
        o.say(_t('no_llm', L)); o.chips = _chips('free', L)
    return False


ALLERGEN_WORDS = {'peanut': ['peanut', 'فول سوداني'], 'sesame': ['sesame', 'tahini', 'سمسم', 'طحينة'], 'milk': ['milk', 'cheese', 'لبن', 'حليب', 'جبنة'],
                  'egg': ['egg', 'بيض'], 'wheat': ['wheat', 'bread', 'قمح', 'عيش'], 'fish': ['fish', 'سمك'], 'soy': ['soy', 'صويا'],
                  'tree_nuts': ['almond', 'walnut', 'cashew', 'لوز', 'جوز'], 'crustacean': ['shrimp', 'crab', 'جمبري']}


def food_check(food, api, L, o):
    st = api.state()
    r = api.resolve(food)
    o.facts.append(('KG', f"{food} → {r['status']}" + (f" ({r['entity']['id']})" if r.get('entity') else '')))
    if r['status'] == 'AMBIGUOUS_ENTITY':
        o.say((f"“{food}” could mean several things ({', '.join(c['name'] for c in r['candidates'][:3])}). Which one?" if not L else f"“{food}” ممكن تكون كذا حاجة ({', '.join(c['name'] for c in r['candidates'][:3])}). تقصد أنهي؟")); return
    if r['status'] != 'RESOLVED':
        o.say((f"I don't know “{food}” in my food library yet, so I won't guess. 🙏" if not L else f"لسه معرفش “{food}” في مكتبة الأكل، فمش هخمّن. 🙏")); return
    if st.get('alState') == 'unknown':
        o.say((f"I know {r['entity']['name']}. Tell me your allergies first, then I can check it for you." if not L else f"أعرف {r['entity']['name']}. قولّي الحساسية عندك الأول وأنا أشيكلك.")); return
    res = api.check_food(food)
    hits = res['allergy']['confirmed_matches']
    if hits:
        a = hits[0]['name']
        o.say((f"Better not 🚫 {r['entity']['name']} is linked to {a} in my library, and you told me you're allergic to {a.lower()} (rule R1)." if not L else f"الأفضل لأ 🚫 {r['entity']['name']} مرتبطة بـ {a} في المكتبة، وإنت قلتلي عندك حساسية منها (قاعدة R1)."))
        o.facts.append(('KG', f"R1: {food} → {a}")); return
    studies = [c for c in res['food_drug']['checks'] if c['status'] in ('HUMAN_STUDY_EVIDENCE_FOUND', 'QUALITY_REVIEW_REQUIRED')]
    if studies:
        c = studies[0]
        o.say((f"Careful: there are {c['matched_records']} human studies on {food} with {c['drug']['input']}. Please ask your pharmacist before eating it (rule R3)." if not L else f"خلي بالك: فيه {c['matched_records']} دراسة على {food} مع {c['drug']['input']}. اسأل الصيدلي الأول (قاعدة R3)."))
        o.facts.append(('KG', f"R3: {c['matched_records']} DDID studies")); return
    words = {w.lower() for a in st.get('al', []) for w in [a['raw']] + ALLERGEN_WORDS.get(a.get('id') or '', [])}
    hit = next((w for w in words if w and w in food.lower()), None)
    if hit:
        o.say((f"Better not 🚫 Its name contains “{hit}”, which is on your allergy list. My library doesn't link {r['entity']['name']} to it yet, so I'm going by the name to be safe." if not L else f"الأفضل لأ 🚫 اسمها فيه “{hit}” وده في قائمة الحساسية عندك. المكتبة لسه مش رابطاها، فأنا ماشي بالاسم عشان الأمان."))
        o.facts.append(('Safety', f'Name contains allergen word "{hit}"; KG has no link (coverage gap to review)')); return
    o.say((f"I found {r['entity']['name']}. My library has no link between it and your allergies, but I can't clear it: its full ingredients aren't known (rule R2). Check the label, and sauces or kitchen contact can hide allergens." if not L else f"لقيت {r['entity']['name']}. المكتبة مش رابطاها بالحساسية عندك، بس مقدرش أأكد إنها آمنة: مكوناتها كلها مش معروفة (قاعدة R2). اقرا الملصق، والصوص أو المطبخ ممكن يخبّي حساسية."))
