"""HumanTwin AI demo backend (FastAPI). Run:  python -m uvicorn main:app --port 8770  (from this folder)

Real: accounts and sessions, the SQLite record store, twin versioning, outdated detection,
the chat assistant, the safety engine and every knowledge-graph call (KG v5 on Ladybug, read-only).
Simulated (and labelled so in the API): the meal-photo model, because no model has been chosen yet (Decision D7).
"""
import json, pathlib, re
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from kg_bridge import KG, APP_ROOT
from store import Store
from catalogue import FOODS, MEALS, totals
import safety

kg = KG()
import os
store = Store(os.environ.get('HT_DB', str(APP_ROOT / 'data' / 'humantwin_demo.db')))
app = FastAPI(title='HumanTwin AI demo API', version='0.1.0')
# The published, offline copy of the page may call a backend running on the same computer.
app.add_middleware(CORSMiddleware, allow_origin_regex=r'https?://(localhost|127\.0\.0\.1)(:\d+)?|https://.*\.claude\.(ai|site)|https://.*claudeusercontent\.com',
                   allow_methods=['*'], allow_headers=['*'])


@app.middleware('http')
async def private_network(request: Request, call_next):
    # lets the published (https) copy of the page reach a backend on this computer (Chrome Private Network Access)
    resp = await call_next(request)
    resp.headers['Access-Control-Allow-Private-Network'] = 'true'
    return resp

# resolve every catalogue ingredient once, through the graph's own alias table
CAT_KG = {}
if kg.ok:
    for fid, d in FOODS.items():
        CAT_KG[fid] = [kg.run(kg.graph.resolve, i) for i in d['kg']]

DEFAULT_STATE = {'name': '', 'age': None, 'gender': '', 'height': None, 'al': [], 'alState': 'unknown', 'dis': [], 'goal': '', 'act': '',
                 'cui': '', 'cond': '', 'lab': '', 'meds': [], 'obs': None, 'meals': [], 'feedback': []}


@app.exception_handler(RuntimeError)
async def kg_error(_req: Request, e: RuntimeError):
    return JSONResponse({'detail': f'Knowledge graph unavailable: {e}'}, status_code=503)


def auth(authorization, role=None):
    tok = (authorization or '').removeprefix('Bearer ').strip()
    u = store.who(tok)
    if not u:
        raise HTTPException(401, 'Sign in first. The session is missing or has ended.')
    if role and u['role'] != role:
        raise HTTPException(403, 'This account cannot do that.')
    return u


def state_of(user):
    last = store.latest(user)
    return dict(DEFAULT_STATE, **(last['state'] if last else {}))


def save_state(user, st, why):
    r = store.new_version(user, st, why, safety.signature, safety.dislike_hit)
    return r


# ---------- health, catalogue, front end ----------
@app.get('/')
def home():
    return FileResponse(APP_ROOT / 'frontend' / 'home.html', headers={'Cache-Control': 'no-cache'})


@app.get('/full')
def index():
    return FileResponse(APP_ROOT / 'frontend' / 'index.html')


# ---------- mobile app (installable web app, same API) ----------
@app.get('/m')
def mobile():
    return FileResponse(APP_ROOT / 'frontend' / 'mobile.html', headers={'Cache-Control': 'no-cache'})


@app.get('/manifest.webmanifest')
def manifest():
    return FileResponse(APP_ROOT / 'frontend' / 'manifest.webmanifest', media_type='application/manifest+json')


@app.get('/sw.js')
def service_worker():
    return FileResponse(APP_ROOT / 'frontend' / 'sw.js', media_type='text/javascript', headers={'Cache-Control': 'no-cache'})


@app.get('/assets/{name}')
def asset(name: str):
    p = (APP_ROOT / 'frontend' / 'assets' / name).resolve()
    if p.parent != (APP_ROOT / 'frontend' / 'assets').resolve() or not p.is_file():
        raise HTTPException(404, 'Not found.')
    return FileResponse(p)


def recognizer_status():
    from recognizer import recognizer
    return recognizer.status()


@app.get('/api/health')
def health():
    out = {'status': 'ok', 'backend': 'FastAPI', 'store': 'SQLite (stand-in for PostgreSQL)', 'kg': {'connected': kg.ok}}
    if kg.ok:
        out['kg'].update({'engine': kg.engine, 'path': str(kg.root), 'counts': kg.counts(), 'source_date': kg.manifest.get('created_on'),
                          'tests': kg.test_meta(), 'catalogue_resolved': all(r['status'] == 'RESOLVED' for v in CAT_KG.values() for r in v)})
    else:
        out['kg']['error'] = kg.error
    out['simulated'] = ['sample photo in the guided demo']
    out['vision'] = recognizer_status()
    out['vlm'] = __import__('vlm').status()
    out['llm'] = {'enabled': __import__('llm').enabled(), 'model': __import__('llm').MODEL}
    return out


@app.get('/api/catalogue')
def catalogue():
    return {'foods': {k: {**v, 'kg_resolution': CAT_KG.get(k)} for k, v in FOODS.items()}, 'meals': MEALS,
            'note': 'Nutrients: USDA FoodData Central SR Legacy, per 100 g. Meal list is a demo subset of the curated catalogue (D1).'}


# ---------- accounts (FR01) ----------
class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


@app.post('/api/login')
def login(b: Login):
    r = store.login(b.email, b.password)
    if not r:
        raise HTTPException(401, 'Email or password is incorrect.')
    store.log(r['user'], 'Auth', 'Signed in.')
    return r


@app.post('/api/logout')
def logout(authorization: str = Header(None)):
    store.logout((authorization or '').removeprefix('Bearer ').strip())
    return {'ok': True}


@app.post('/api/reset')
def reset(authorization: str = Header(None)):
    u = auth(authorization)
    store.reset()
    CHAT.pop(u['user'], None)
    return {'ok': True}


# ---------- knowledge graph (read-only) ----------
class Resolve(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: str = 'food'


@app.post('/api/kg/resolve')
def kg_resolve(b: Resolve):
    if b.kind not in ('food', 'drug'):
        raise HTTPException(400, 'kind must be food or drug')
    r, trace = kg.traced(kg.graph.resolve, b.name, b.kind)
    return {**r, 'query_trace': trace}


@app.get('/api/kg/products')
def kg_products(drug: str):
    if not 0 < len(drug) <= 200:
        raise HTTPException(400, 'drug name required')
    r, trace = kg.traced(kg.graph.timing, {'name': drug, 'route': 'oral'})
    return {**r, 'query_trace': trace}


class Pair(BaseModel):
    food: str = Field(max_length=200)
    drug: str = Field(max_length=200)


@app.post('/api/kg/pair')
def kg_pair(b: Pair):
    r, trace = kg.traced(kg.graph.pair, b.food, b.drug, 'oral')
    return {**r, 'query_trace': trace}


@app.post('/api/kg/check')
def kg_check(payload: dict):
    return kg.run(kg.pipeline.run, payload, payload.get('question'))


@app.get('/api/kg/queries')
def kg_queries():
    """Run the 12 read-only example queries shipped with KG v5 (queries.cypher), live."""
    text = (kg.root / 'queries.cypher').read_text(encoding='utf-8')
    out = []
    for block in re.split(r'\n(?=// Q\d\d \|)', text):
        m = re.match(r'// (Q\d\d) \| (.*?) \| (.*?)\n(.*)', block, re.S)
        if not m:
            continue
        cy = m.group(4).strip().rstrip(';')
        try:
            rows = kg.run(kg.graph.query, cy)
            out.append({'id': m.group(1), 'shows': m.group(2), 'expected': m.group(3), 'cypher': cy, 'rows': len(rows),
                        'sample': [{k: (str(v)[:160]) for k, v in r.items()} for r in rows[:3]], 'ok': True})
        except Exception as e:
            out.append({'id': m.group(1), 'shows': m.group(2), 'cypher': cy, 'ok': False, 'error': str(e)})
    return {'queries': out}


# ---------- user records (C3 -> C4) ----------
class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    age: int | None = Field(None, ge=1, le=120)
    gender: str = ''
    height: float | None = Field(None, ge=50, le=250)
    allergies: str = ''
    dislikes: str = ''
    goal: str = ''
    act: str = ''
    cui: str = ''
    cond: str = ''
    lab: str = ''


def _norm(s):
    return ' '.join(s.strip().lower().split())


@app.post('/api/profile')
def profile(b: Profile, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    st = state_of(u['user'])
    raw = [x.strip() for x in re.split(r'[,،]', b.allergies) if x.strip()]
    none = _norm(b.allergies) == 'none'
    al = []
    if kg.ok and not none:
        for x in raw:  # same allergen-name table the graph uses (data/allergens.json)
            al.append({'raw': x, 'id': kg.graph.allergy_aliases.get(__import__('common').normalize(x))})
    else:
        al = [{'raw': x, 'id': None} for x in ([] if none else raw)]
    first = not store.latest(u['user'])
    st.update(name=b.name.strip(), age=b.age, gender=b.gender, height=b.height, al=al, alState='none' if none else ('listed' if al else 'unknown'),
              dis=[_norm(x) for x in re.split(r'[,،]', b.dislikes) if x.strip()], goal=b.goal, act=b.act, cui=b.cui.strip(), cond=b.cond.strip(), lab=b.lab.strip())
    for a in al:
        store.log(u['user'], 'KG', f'Allergy "{a["raw"]}" ' + (f'matched to the {a["id"]} group.' if a['id'] else 'is not one of the 9 graph groups. It blocks clearance.'), 'P' if a['id'] else 'F')
    return save_state(u['user'], st, 'profile created' if first else 'profile changed')


class MealIn(BaseModel):
    items: list[tuple[str, float]]
    meal_time: str = Field(max_length=20)
    source: str = 'manual'
    replaces: int | None = None
    rejected: list[str] = []


@app.post('/api/meals')
def add_meal(b: MealIn, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    if not b.items or any(g <= 0 or g > 1500 for _, g in b.items):
        raise HTTPException(422, 'Keep at least one food, each with a portion from 1 to 1500 g.')
    unknown = [f for f, _ in b.items if f not in FOODS]
    if unknown:
        raise HTTPException(422, f'Not in the food list: {", ".join(unknown)}. Unknown foods are not guessed.')
    st = state_of(u['user'])
    if not store.latest(u['user']):
        raise HTTPException(409, 'Save the profile first.')
    t = totals(b.items)
    v_next = store.latest(u['user'])['v'] + 1
    mid = store.save_meal(u['user'], b.items, b.meal_time, b.source, v_next, b.replaces)
    meals = [m for m in st['meals'] if m['id'] != b.replaces] + [{'id': mid, 'time': b.meal_time, 'items': b.items, 'kcal': t['k']}]
    st['meals'] = meals
    for x in b.rejected:
        store.log(u['user'], 'Twin', f'Photo guess "{x}" rejected. Not saved.')
    store.log(u['user'], 'Nutrition', f'Meal stored once: {t["k"]} kcal.', 'P')
    r = save_state(u['user'], st, 'meal corrected' if b.replaces else 'meal confirmed')
    # informational allergy screen of what she ate, from the real KG (not a release decision)
    kgr = None
    if kg.ok and st['alState'] != 'unknown':
        kgr = kg.run(kg.pipeline.run, safety._payload(b.items, st)[0])['allergy']
    return {**r, 'meal_id': mid, 'totals': t, 'allergy': kgr}


# ---------- food recognition (C3.1) ----------
import base64, time as _time
from recognizer import recognizer, check_quality, MODEL_ID

FOOD101_NOTE = ('The model names what it sees, only from the classes it was trained on. It does not list hidden '
                'ingredients, oil or sauces, and it does not weigh the food, so you confirm the foods and grams.')


def _decode(data):
    if not data:
        raise HTTPException(422, 'Attach a photo.')
    try:
        return base64.b64decode(data.split(',', 1)[1] if data.startswith('data:') else data, validate=False)
    except Exception:
        raise HTTPException(422, 'The photo could not be read.')


import vlm


def analyse_photo_vlm(img, q, allergies):
    """Qwen2.5-VL lists ingredients; each one goes to the graph (identity, allergy rules) and to the catalogue."""
    out = {'simulated': False, 'engine': 'vlm', 'model': vlm.status(), 'quality': q, 'note': vlm.NOTE, 'predictions': [], 'saved': False}
    try:
        names, raw, secs = vlm.recognize(img)
    except RuntimeError as e:
        return {**out, 'model': vlm.status(), 'status': 'MODEL_UNAVAILABLE', 'reason': str(e)}
    out.update(inference_seconds=secs, raw_reply=raw, model={'enabled': True, 'model': vlm.model_name(), 'state': 'ready'})
    for i, name in enumerate(names):
        row = {'label': name, 'name': name, 'score': None, 'kg': None, 'allergy': None, 'catalogue': vlm.catalogue_match(name)}
        if kg.ok and i < 8:
            r = kg.run(kg.graph.resolve, name)
            row['kg'] = {'status': r['status'], 'entity': r.get('entity'), 'candidates': [c['name'] for c in r.get('candidates', [])][:3]}
            if allergies:
                res = kg.run(kg.pipeline.run, {'person': {'allergies': allergies, 'medications': []},
                                               'meal': {'items': [{'name': name, 'status': 'predicted', 'ingredients_complete': False}]}})
                dec = [{'rule': d['rule_id'], 'level': d['level'], 'text': d['decision']} for d in res['safety_decisions']['decisions']]
                row['allergy'] = {'potential': [m['name'] for m in res['allergy']['potential_matches']],
                                  'unsupported': res['allergy']['unsupported_profile_allergies'], 'decisions': dec}
        out['predictions'].append(row)
    if not names:
        return {**out, 'status': 'UNRESOLVED', 'reason': 'Qwen2.5-VL did not name any food in this photo. Retake it, or enter the meal by hand.'}
    return {**out, 'status': 'PREDICTED', 'reason': 'Predictions only. Nothing counts until you confirm the ingredients and grams.'}


def analyse_photo(raw, allergies):
    img, q = check_quality(raw)
    if vlm.enabled():
        if not q['ok']:
            return {'simulated': False, 'engine': 'vlm', 'model': vlm.status(), 'quality': q, 'note': vlm.NOTE, 'predictions': [], 'saved': False,
                    'status': 'UNRESOLVED', 'reason': q['reason']}
        return analyse_photo_vlm(img, q, allergies)
    out = {'simulated': False, 'model': recognizer.status(), 'quality': q, 'note': FOOD101_NOTE, 'predictions': [], 'saved': False}
    if not q['ok']:
        return {**out, 'status': 'UNRESOLVED', 'reason': q['reason']}
    try:
        preds, secs = recognizer.predict(img)
    except RuntimeError as e:
        return {**out, 'model': recognizer.status(), 'status': 'MODEL_UNAVAILABLE', 'reason': str(e)}
    out['model'] = recognizer.status(); out['inference_seconds'] = secs
    for i, pr in enumerate(preds):
        name = pr['label'].replace('_', ' ')
        row = {**pr, 'name': name, 'kg': None, 'allergy': None}
        if kg.ok and i < 3:
            r = kg.run(kg.graph.resolve, name)
            row['kg'] = {'status': r['status'], 'entity': r.get('entity'), 'candidates': [c['name'] for c in r.get('candidates', [])][:3]}
            if allergies:
                res = kg.run(kg.pipeline.run, {'person': {'allergies': allergies, 'medications': []},
                                               'meal': {'items': [{'name': name, 'status': 'predicted', 'ingredients_complete': False}]}})
                dec = [{'rule': d['rule_id'], 'level': d['level'], 'text': d['decision']} for d in res['safety_decisions']['decisions']]
                row['allergy'] = {'potential': [m['name'] for m in res['allergy']['potential_matches']],
                                  'unsupported': res['allergy']['unsupported_profile_allergies'], 'decisions': dec}
        out['predictions'].append(row)
    top = preds[0]['score'] if preds else 0
    if top < 0.30:
        return {**out, 'status': 'UNRESOLVED', 'reason': f'The model is only {round(top * 100)}% sure. The photo may show a dish it was not trained on, or no food. Enter the meal by hand.'}
    return {**out, 'status': 'PREDICTED', 'reason': 'Predictions only. Nothing counts until you confirm the foods and grams.'}


_TRY = {}


class TryIn(BaseModel):
    image: str = Field(max_length=12_000_000)
    allergies: list[str] = Field(default_factory=list, max_length=10)


@app.post('/api/photo/try')
def photo_try(b: TryIn, request: Request):
    """Free trial without an account. Nothing is saved; the photo stays in memory for this request only."""
    ip = request.client.host if request.client else '?'
    now_t = _time.time()
    _TRY[ip] = [t for t in _TRY.get(ip, []) if now_t - t < 600] + [now_t]
    if len(_TRY[ip]) > 20:
        raise HTTPException(429, 'Free trial limit reached (20 photos in 10 minutes). Sign in, or wait a few minutes.')
    allergies = [a.strip() for a in b.allergies if a.strip()][:10]
    store.log('guest', 'Vision', 'Free trial photo analysed. Nothing stored.')
    return {**analyse_photo(_decode(b.image), allergies), 'guest': True}


class PhotoIn(BaseModel):
    image: str | None = Field(None, max_length=12_000_000)


@app.post('/api/photo/analyse')
def photo(b: PhotoIn | None = None, authorization: str = Header(None)):
    """With an image: the real model. Without one: the fixed SIMULATED sample used by the guided demo."""
    u = auth(authorization, 'user')
    if b and b.image:
        st = state_of(u['user'])
        al = [a['raw'] for a in st['al']] if st['alState'] == 'listed' else []
        r = analyse_photo(_decode(b.image), al)
        store.log(u['user'], 'Vision', f'Photo analysed: {r["status"]}' + (f', top guess {r["predictions"][0]["name"]}.' if r['predictions'] else '.'))
        return r
    return {'simulated': True, 'model': 'none (sample photo, simulated output)', 'candidates': [
        {'id': 'eggs', 'conf': .91, 'g': 120}, {'id': 'bread', 'conf': .87, 'g': 60}, {'id': 'cheese', 'conf': .64, 'g': 40}, {'id': 'hash', 'conf': .22, 'g': 40}]}


@app.get('/api/photo/status')
def photo_status():
    if vlm.enabled():
        return {**vlm.status(), 'engine': 'vlm'}
    recognizer.reset()
    return recognizer.status()


# ---------- progress (FR11, FR15, FR35) ----------
@app.get('/api/progress')
def progress(authorization: str = Header(None)):
    return progress_data(auth(authorization, 'user')['user'])


def progress_data(us):
    meals = [m for m in store.meals(us) if not m['replaced_by']]
    days = {}
    for m in meals:
        d = m['at'][:10]
        t = totals(m['items'])
        x = days.setdefault(d, {'day': d, 'kcal': 0, 'p': 0, 'c': 0, 'f': 0, 'fb': 0, 'meals': 0, 'incomplete': False})
        for k in 'pcf':
            x[k] = round(x[k] + t[k], 1)
        x['kcal'] = round(x['kcal'] + t['k'], 1); x['fb'] = round(x['fb'] + t['fb'], 1); x['meals'] += 1
        x['incomplete'] = x['incomplete'] or t['incomplete']
    vers = store.versions(us)
    weights, seen = [], set()
    for v in vers:
        for w in (v['state'].get('weights') or []):
            key = (w['at'], w['kg'])
            if key not in seen:
                seen.add(key); weights.append(w)
    recs = store.recs(us)
    status = {}
    for r in recs:
        status[r['status']] = status.get(r['status'], 0) + 1
    fb = store.rows('SELECT adherence, COUNT(*) AS n FROM feedback WHERE user=? GROUP BY adherence', us)
    return {'days': sorted(days.values(), key=lambda x: x['day']), 'weights': weights, 'rec_status': status,
            'adherence': {r['adherence']: r['n'] for r in fb}, 'versions': [{'v': v['v'], 'at': v['at'], 'why': v['why']} for v in vers],
            'targets': None, 'note': 'No daily target is shown: none has a sourced value yet (Dietary Reference Intakes not loaded).'}


class Med(BaseModel):
    name: str = Field(max_length=120)
    set_id: str | None = None
    product: str | None = None


class Daily(BaseModel):
    act: str = ''
    mins: int = Field(0, ge=0, le=600)
    at: str = ''
    s1: str = ''
    s2: str = ''
    weight: float | None = Field(None, ge=20, le=400)
    meds: list[Med] = []


@app.post('/api/daily')
def daily(b: Daily, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    if not store.latest(u['user']):
        raise HTTPException(409, 'Save the profile first.')
    st = state_of(u['user'])
    first = st.get('obs') is None
    st['obs'] = {'act': b.act, 'mins': b.mins, 'at': b.at, 's1': b.s1, 's2': b.s2, 'weight': b.weight}
    if b.weight is not None and (not st.get('weights') or st['weights'][-1]['kg'] != b.weight):
        from store import now as _now
        st['weights'] = (st.get('weights') or []) + [{'at': _now(), 'kg': b.weight}]
    st['meds'] = [{'name': m.name.strip(), 'route': 'oral', **({'set_id': m.set_id, 'product': m.product} if m.set_id else {})} for m in b.meds if m.name.strip()]
    for m in st['meds']:
        store.log(u['user'], 'KG', f'Medicine "{m["name"]}": ' + (f'exact product {m.get("product")}.' if m.get('set_id') else 'exact product not confirmed.'), 'P' if m.get('set_id') else 'F')
    return save_state(u['user'], st, 'sleep, activity and medicine added' if first else 'day record changed')


# ---------- recommendations (C5 + C6) ----------
class RecIn(BaseModel):
    trial: str | None = None          # 'sauce' | 'allergy' | 'med' | 'kg_down' run on a copy, nothing stored
    only: str | None = None


@app.post('/api/recommend')
def recommend(b: RecIn, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    opts = {}
    if b.trial:
        last = store.recs(u['user'])
        rel = [r for r in last if r['status'] == 'RELEASED']
        only = next((m['id'] for m in MEALS if rel and m['n'] == rel[-1]['name']), None)
        opts = {'trial': b.trial, 'only': only, **{'sauce': {'extra_item': 'house sauce'}, 'allergy': {'inject_allergy': 'Sesame'},
                                                   'med': {'trial_med': 'simvastatin'}, 'kg_down': {'fault': 'kg_down'}}.get(b.trial, {})}
        store.log(u['user'], 'Trial', f'Test on a copy of the twin: {b.trial}.')
    store.log(u['user'], 'Coordinator', 'Request: "What should I eat for lunch today?"')
    return safety.recommend(kg, store, u['user'], opts)


class ItemsIn(BaseModel):
    items: list[tuple[str, float]]


@app.post('/api/check')
def check_meal(b: ItemsIn, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    return safety.check_one(kg, store, u['user'], b.items)


class Cmp(BaseModel):
    rec_id: int
    alternative: list[tuple[str, float]]


@app.post('/api/comparisons')
def comparison(b: Cmp, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    r = store.rec(b.rec_id)
    if not r or r['user'] != u['user']:
        raise HTTPException(404, 'Recommendation not found.')
    v = store.latest(u['user'])['v']
    cid = store.add('comparison', rec_id=b.rec_id, v=v, original=r['items'], alternative=b.alternative)
    store.log(u['user'], 'Twin', f'What-if saved for R{b.rec_id} on v{v}. The meal record is unchanged.', 'P')
    return {'id': cid, 'v': v}


class Fb(BaseModel):
    rec_id: int
    adherence: str
    reason: str = Field('', max_length=300)
    energy: int | None = Field(None, ge=1, le=5)
    add_dislike: str | None = None


@app.post('/api/feedback')
def feedback(b: Fb, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    if b.adherence not in ('Followed', 'Partly followed', 'Declined'):
        raise HTTPException(422, 'Adherence must be followed, partly followed or declined.')
    r = store.rec(b.rec_id)
    if not r or r['user'] != u['user']:
        raise HTTPException(404, 'Recommendation not found.')
    store.add('feedback', rec_id=b.rec_id, user=u['user'], adherence=b.adherence, reason=b.reason, energy=b.energy)
    st = state_of(u['user'])
    st['feedback'] = st['feedback'] + [{'rec': b.rec_id, 'adherence': b.adherence, 'energy': b.energy}]
    why = 'feedback added'
    if b.add_dislike and _norm(b.add_dislike) not in st['dis']:
        st['dis'] = st['dis'] + [_norm(b.add_dislike)]
        why = f'dislikes {_norm(b.add_dislike)}'
    store.log(u['user'], 'Twin', f'Feedback on R{b.rec_id}: {b.adherence.lower()}. Energy {b.energy or "unknown"}. No model is retrained.')
    return save_state(u['user'], st, why)


@app.get('/api/records')
def records(authorization: str = Header(None)):
    u = auth(authorization, 'user')
    us = u['user']
    return {'versions': store.versions(us), 'meals': store.meals(us), 'recs': store.recs(us),
            'feedback': store.rows('SELECT * FROM feedback WHERE user=? ORDER BY id', us),
            'comparisons': store.rows('SELECT c.* FROM comparison c JOIN recommendation r ON r.id=c.rec_id WHERE r.user=? ORDER BY c.id', us)}


@app.get('/api/audit')
def audit(authorization: str = Header(None)):
    auth(authorization)
    return {'log': store.audit()}


# ---------- chat assistant (P9) ----------
import chat as chatmod, llm
from common import normalize as _kgnorm
CHAT = {}


def map_allergies(raw):
    if kg.ok:
        return [{'raw': x, 'id': kg.graph.allergy_aliases.get(_kgnorm(x))} for x in raw]
    return [{'raw': x, 'id': None} for x in raw]


class ChatAPI:
    """Everything the assistant may do. Each save goes through the same record store and twin versioning as the forms."""
    def __init__(self, user):
        self.u = user

    def state(self):
        return state_of(self.u)

    def _save(self, st, why):
        r = save_state(self.u, st, why)
        return r['v']

    def save_profile(self, **ch):
        st = self.state(); first = not store.latest(self.u)
        st.update(ch)
        return self._save(st, 'profile created' if first else 'chat: ' + ', '.join(ch))

    def save_allergies(self, raw):
        st = self.state(); al = map_allergies(raw)
        st.update(al=al, alState='listed' if al else 'none')
        for a in al:
            store.log(self.u, 'KG', f'Allergy "{a["raw"]}" ' + (f'matched to the {a["id"]} group.' if a['id'] else 'is not one of the 9 graph groups.'), 'P' if a['id'] else 'F')
        return self._save(st, 'chat: allergies'), al

    def save_daily(self, **ch):
        st = self.state(); obs = dict(st.get('obs') or {'act': '', 'mins': 0, 'at': '', 's1': '', 's2': '', 'weight': None})
        obs.update(ch); st['obs'] = obs
        if 'weight' in ch and (not st.get('weights') or st['weights'][-1]['kg'] != ch['weight']):
            from store import now as _now
            st['weights'] = (st.get('weights') or []) + [{'at': _now(), 'kg': ch['weight']}]
        return self._save(st, 'chat: ' + ', '.join(ch))

    def save_med(self, name, set_id=None, product=None):
        st = self.state()
        st['meds'] = [] if not name else [{'name': name, 'route': 'oral', **({'set_id': set_id, 'product': product} if set_id else {})}]
        if st.get('obs') is None:
            st['obs'] = {'act': '', 'mins': 0, 'at': '', 's1': '', 's2': '', 'weight': None}
        return self._save(st, 'chat: medicine')

    def save_meal(self, items):
        st = self.state(); v_next = store.latest(self.u)['v'] + 1
        from store import now as _now
        mid = store.save_meal(self.u, items, _now()[11:16], 'chat', v_next)
        st['meals'] = st['meals'] + [{'id': mid, 'time': _now()[11:16], 'items': items, 'kcal': totals(items)['k']}]
        return self._save(st, 'chat: meal')

    def drug(self, name):
        return kg.run(kg.graph.timing, {'name': name, 'route': 'oral'}) if kg.ok else {'drug': {'status': 'UNKNOWN_ENTITY'}, 'product_options': []}

    def resolve(self, name):
        return kg.run(kg.graph.resolve, name) if kg.ok else {'status': 'UNKNOWN_ENTITY'}

    def check_food(self, food):
        st = self.state()
        return kg.run(kg.pipeline.run, {'person': {'allergies': [a['raw'] for a in st['al']], 'medications': [{'name': m['name'], 'route': 'oral', **({'set_id': m['set_id']} if m.get('set_id') else {})} for m in st['meds']]},
                                        'meal': {'items': [{'name': food, 'status': 'confirmed', 'ingredients_complete': False}]}})

    def recommend(self):
        if not store.latest(self.u):
            return {'status': 'NEEDS_INFORMATION', 'msg': 'Tell me about yourself first.', 'rows': []}
        return safety.recommend(kg, store, self.u, {})

    def progress(self):
        return progress_data(self.u)

    def llm(self, q, lang):
        return llm.ask(q, lang)


class ChatIn(BaseModel):
    text: str = Field('', max_length=1000)


@app.post('/api/chat')
def chat_send(b: ChatIn, authorization: str = Header(None)):
    u = auth(authorization, 'user')
    S = CHAT.setdefault(u['user'], {'step': None, 'lang': 'en'})
    if b.text.strip():
        store.add('chat', user=u['user'], role='user', text=b.text.strip())
    o = chatmod.handle(b.text, S, ChatAPI(u['user']))
    reply = '\n\n'.join(o.lines)
    store.add('chat', user=u['user'], role='bot', text=reply)
    for f in o.facts:
        store.log(u['user'], f[0], f[1])
    return {'reply': reply, 'lang': S['lang'], 'chips': o.chips, 'saved': o.saved, 'facts': o.facts, 'card': o.card, 'llm': o.llm, 'step': S['step']}


@app.get('/api/chat/history')
def chat_history(authorization: str = Header(None)):
    u = auth(authorization, 'user')
    return {'messages': store.rows('SELECT role, text, at FROM chat WHERE user=? ORDER BY id DESC LIMIT 60', u['user'])[::-1],
            'llm': llm.enabled(), 'step': CHAT.get(u['user'], {}).get('step')}


# ---------- "Same plate, different person" stage demo ----------
import logging as _logging


class _QuietStagePoll(_logging.Filter):
    """The projector page asks for /api/stage every second; keep those lines out of the console."""
    def filter(self, rec):
        return '/api/stage?since=' not in rec.getMessage()


_logging.getLogger('uvicorn.access').addFilter(_QuietStagePoll())
# Three fictional people (synthetic data). Guests join a seat from a QR code, photograph the same plate,
# confirm the ingredients, and the EXISTING five checks (safety.check_one) decide. The projector page polls /api/stage.
import time as _time
PERSONAS = {
    'nour':  {'name': 'Nour',  'age': 24, 'gender': 'female', 'allergies': 'none',   'meds': [],              'color': 'green',
              'line': 'No allergies. No medicines.'},
    'karim': {'name': 'Karim', 'age': 41, 'gender': 'male',   'allergies': 'Peanut', 'meds': [],              'color': 'red',
              'line': 'Allergic to peanuts.'},
    'hoda':  {'name': 'Hoda',  'age': 63, 'gender': 'female', 'allergies': 'none',   'meds': ['simvastatin'], 'color': 'amber',
              'line': 'Takes simvastatin (a cholesterol medicine).'},
}
PLATE = [['chicken', 150], ['rice', 150], ['veg', 100], ['peanut', 30]]   # the real plate on the table: all four are catalogue foods
STAGE = {'seq': 0, 'seats': {}}
for _k, _p in PERSONAS.items():
    store.add_account('stage_' + _k, f'{_k}@stage.humantwin', 'user', _p['name'])


def _bump(seat, **kw):
    STAGE['seq'] += 1
    STAGE['seats'].setdefault(seat, {}).update(kw, at=_time.time(), seq=STAGE['seq'])


def _seat_of(authorization):
    u = auth(authorization, 'user')
    if not u['user'].startswith('stage_') or u['user'][6:] not in PERSONAS:
        raise HTTPException(403, 'Only the three stage seats can do this.')
    return u, u['user'][6:]


class SeatIn(BaseModel):
    seat: str


class StagePhoto(BaseModel):
    thumb: str = Field('', max_length=400_000)
    names: list[str] = Field(default_factory=list, max_length=20)
    seconds: float | None = None
    model: str = ''
    manual: bool = False


@app.get('/stage')
def stage_page():
    return FileResponse(APP_ROOT / 'frontend' / 'stage.html', headers={'Cache-Control': 'no-cache'})


@app.get('/join')
def join_page():
    return FileResponse(APP_ROOT / 'frontend' / 'join.html', headers={'Cache-Control': 'no-cache'})


@app.get('/cards')
def cards_page():
    return FileResponse(APP_ROOT / 'frontend' / 'cards.html', headers={'Cache-Control': 'no-cache'})


@app.get('/api/stage/qr')
def stage_qr(u: str):
    if not re.match(r'^https?://[\w.\-:\[\]]+/[\w/?=&.\-%]*$', u) or len(u) > 300:
        raise HTTPException(422, 'Not a link this app makes.')
    import io, qrcode, qrcode.image.svg
    buf = io.BytesIO()
    qrcode.make(u, image_factory=qrcode.image.svg.SvgPathFillImage, border=2).save(buf)
    from fastapi import Response
    return Response(buf.getvalue(), media_type='image/svg+xml', headers={'Cache-Control': 'max-age=3600'})


@app.get('/api/stage/personas')
def stage_personas():
    return {'personas': PERSONAS, 'plate': PLATE, 'foods': {k: FOODS[k]['n'] for k in FOODS}}


@app.post('/api/stage/join')
def stage_join(b: SeatIn):
    if b.seat not in PERSONAS:
        raise HTTPException(404, 'No such seat.')
    p, user = PERSONAS[b.seat], 'stage_' + b.seat
    store.reset_user(user)
    CHAT.pop(user, None)
    tok = store.token_for(user)
    H = 'Bearer ' + tok
    r = profile(Profile(name=p['name'], age=p['age'], gender=p['gender'], allergies=p['allergies']), H)
    if p['meds']:
        r = daily(Daily(meds=[Med(name=m) for m in p['meds']]), H)
    STAGE['seats'][b.seat] = {}
    _bump(b.seat, state='joined', v=r['v'])
    store.log(user, 'Stage', f'Seat {p["name"]} taken; twin v{r["v"]} created from the card.')
    return {'token': tok, 'seat': b.seat, 'persona': p, 'v': r['v'], 'plate': PLATE, 'foods': {k: FOODS[k]['n'] for k in FOODS}}


@app.post('/api/stage/photo')
def stage_photo(b: StagePhoto, authorization: str = Header(None)):
    u, seat = _seat_of(authorization)
    if b.thumb and not b.thumb.startswith('data:image/'):
        raise HTTPException(422, 'Not an image.')
    _bump(seat, state='photo', thumb=b.thumb, names=b.names[:12], seconds=b.seconds, model=b.model[:80], manual=b.manual,
          check=None, alt=None)
    return {'ok': True}


@app.post('/api/stage/check')
def stage_check(b: ItemsIn, authorization: str = Header(None)):
    u, seat = _seat_of(authorization)
    if not b.items:
        raise HTTPException(422, 'Confirm at least one food.')
    r = safety.check_one(kg, store, u['user'], b.items)
    items = [{'id': f, 'n': FOODS.get(f, {}).get('n', f), 'g': g} for f, g in b.items]
    store.log(u['user'], 'Stage', f'Plate checked on twin v{r["v"]}: {r["verdict"]} ({", ".join(i["n"] for i in items)}).')
    _bump(seat, state='checked', items=items, check={'cells': r['cells'], 'verdict': r['verdict'], 'v': r['v'], 'kcal': r['totals'].get('k')})
    return {**r, 'items': items}


@app.post('/api/stage/alt')
def stage_alt(authorization: str = Header(None)):
    u, seat = _seat_of(authorization)
    r = safety.recommend(kg, store, u['user'], {})
    pick = next((x for x in r['rows'] if x.get('vd') == 'RELEASED'), None)
    alt = {'status': r['status'], 'msg': r.get('msg') or '', 'v': r['v'],
           'pick': {'n': pick['n'], 'kcal': pick.get('kcal'), 'cells': pick.get('cells')} if pick else None}
    store.log(u['user'], 'Stage', 'Asked "what can I eat instead?": ' + (f'{pick["n"]} released.' if pick else r['status']))
    _bump(seat, state='alt', alt=alt)
    return alt


@app.get('/api/stage')
def stage_state(since: int = 0):
    out = {}
    for k, p in PERSONAS.items():
        s = STAGE['seats'].get(k)
        if s:
            s = dict(s)
            s['log'] = [dict(x) for x in store.rows('SELECT at, tag, text FROM audit WHERE actor=? ORDER BY id DESC LIMIT 8', 'stage_' + k)][::-1]
            if since and s.get('seq', 0) <= since:
                s.pop('thumb', None)   # unchanged seat: skip the photo bytes
        out[k] = {'persona': p, 'seat': s}
    return {'seq': STAGE['seq'], 'seats': out, 'vlm': vlm.status() if vlm.enabled() else {'enabled': False, 'state': 'off'}}


@app.post('/api/stage/reset')
def stage_reset():
    for k in PERSONAS:
        store.reset_user('stage_' + k)
        CHAT.pop('stage_' + k, None)
    STAGE['seats'].clear()
    STAGE['seq'] += 1
    return {'ok': True, 'seq': STAGE['seq']}
