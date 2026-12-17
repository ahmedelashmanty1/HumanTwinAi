"""C3.1 ingredient recognition with Qwen2.5-VL, the vision-language model selected in Chapter 4 (Section 4.3.7).

Qwen2.5-VL-3B-Instruct lists the ingredients it can see. It gives free-text names and no calibrated
confidence score, so none is shown. Every name stays "predicted" until the user confirms it (FR08, FR09),
and a predicted ingredient never clears an allergy (rules R2, R9).

Two ways to run the model (set HT_VLM before starting the app):
  HT_VLM=ollama   Qwen2.5-VL on this computer through Ollama (https://ollama.com), model qwen2.5vl:3b.
                  Install Ollama, run:  ollama pull qwen2.5vl:3b   (about 3.2 GB, works on the CPU, slow).
  HT_VLM=remote   Qwen2.5-VL-3B-Instruct on a Google Colab GPU, started from colab/HumanTwin_Qwen_Colab.ipynb.
                  Set HT_VLM_URL to the https address the notebook prints.
Optional: HT_VLM_MODEL (Ollama model name), HT_OLLAMA_URL (default http://127.0.0.1:11434).

The photo goes only to the model you configure: your own computer (Ollama) or your own Colab session.
"""
import base64, io, json, os, re, time
import httpx

# Qwen2.5-VL is always on: on Colab when HT_VLM_URL is set, otherwise local Ollama.
MODE = (os.environ.get('HT_VLM') or ('remote' if (os.environ.get('HT_VLM_URL') or '').strip() else 'ollama')).strip().lower()
OLLAMA_URL = os.environ.get('HT_OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
OLLAMA_MODEL = os.environ.get('HT_VLM_MODEL', 'qwen2.5vl:3b')
REMOTE_URL = (os.environ.get('HT_VLM_URL') or '').strip().strip('"').rstrip('/')
TIMEOUT = float(os.environ.get('HT_VLM_TIMEOUT', '300'))

# The app's own prompt. The Colab notebook sends the same text, so both ways give comparable output.
PROMPT = ('List the foods and ingredients you can see in this photo. '
          'Reply with only a JSON array of short English names in lower case, for example ["white rice", "grilled chicken", "tomato"]. '
          'Name only what is visible. Do not guess hidden ingredients, oils or sauces. If there is no food, reply [].')

NOTE = ('Qwen2.5-VL lists the ingredients it can see, in its own words. It gives no confidence score, it cannot see hidden '
        'ingredients, oil or sauces, and it does not weigh the food, so you confirm each ingredient and its grams.')


def enabled():
    return MODE in ('ollama', 'remote')


def model_name():
    if MODE == 'ollama':
        return f'Qwen2.5-VL via Ollama ({OLLAMA_MODEL})'
    if MODE == 'remote':
        return 'Qwen2.5-VL-3B-Instruct on Colab'
    return None


def status():
    if not enabled():
        return {'enabled': False, 'model': None, 'state': 'off',
                'install': 'Qwen2.5-VL is off. Start the app with START_WITH_QWEN_WINDOWS.bat (Ollama) or set HT_VLM=remote and HT_VLM_URL (Colab).'}
    try:
        if MODE == 'ollama':
            r = httpx.get(OLLAMA_URL + '/api/tags', timeout=3)
            r.raise_for_status()
            names = [m.get('name', '') for m in r.json().get('models', [])]
            have = any(n == OLLAMA_MODEL or n.split(':')[0] == OLLAMA_MODEL.split(':')[0] and n.endswith(OLLAMA_MODEL.split(':')[-1]) for n in names)
            if not have:
                return {'enabled': True, 'model': model_name(), 'state': 'model not pulled',
                        'install': f'Ollama is running but the model is missing. Run:  ollama pull {OLLAMA_MODEL}'}
            return {'enabled': True, 'model': model_name(), 'state': 'ready'}
        if not REMOTE_URL:
            return {'enabled': True, 'model': model_name(), 'state': 'no address', 'install': 'Set HT_VLM_URL to the address the Colab notebook prints.'}
        r = httpx.get(REMOTE_URL + '/health', timeout=8)
        r.raise_for_status()
        return {'enabled': True, 'model': r.json().get('model') or model_name(), 'state': 'ready'}
    except Exception as e:
        where = 'Ollama is not running. Open the Ollama app, or run:  ollama serve' if MODE == 'ollama' else 'The Colab server cannot be reached. Is the notebook still running, and is HT_VLM_URL the latest address?'
        return {'enabled': True, 'model': model_name(), 'state': 'unreachable', 'install': where, 'error': f'{type(e).__name__}'}


def parse_names(text):
    """Turn the model's reply into a clean list of names. Accepts a JSON array, or falls back to a comma/line list."""
    text = (text or '').strip()
    m = re.search(r'\[.*?\]', text, re.S)
    names = None
    if m:
        try:
            v = json.loads(m.group(0))
            if isinstance(v, list):
                names = [str(x) for x in v if isinstance(x, (str, int, float))]
        except ValueError:
            names = None
    if names is None:
        names = re.split(r'[,\n;]|\band\b', re.sub(r'^[^:\n]*:\s*', '', text))
    out = []
    for n in names:
        n = re.sub(r'^[\s\-\*\d\.\)"\']+|[\s"\'\.]+$', '', n).lower()
        n = ' '.join(n.split())
        if 1 < len(n) <= 40 and n not in out:
            out.append(n)
    return out[:12]


def _jpeg_b64(img, side=896):
    im = img.copy()
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=88)
    return base64.b64encode(buf.getvalue()).decode()


def recognize(img):
    """Returns (names, raw_reply, seconds). Raises RuntimeError with a user-facing reason."""
    if not enabled():
        raise RuntimeError(status()['install'])
    b64 = _jpeg_b64(img)
    t = time.time()
    try:
        if MODE == 'ollama':
            r = httpx.post(OLLAMA_URL + '/api/chat', timeout=TIMEOUT, json={
                'model': OLLAMA_MODEL, 'stream': False, 'options': {'temperature': 0},
                'messages': [{'role': 'user', 'content': PROMPT, 'images': [b64]}]})
            r.raise_for_status()
            raw = r.json().get('message', {}).get('content', '')
        else:
            if not REMOTE_URL:
                raise RuntimeError('Set HT_VLM_URL to the address the Colab notebook prints.')
            r = httpx.post(REMOTE_URL + '/recognize', timeout=TIMEOUT, json={'image': b64, 'prompt': PROMPT})
            r.raise_for_status()
            raw = r.json().get('text', '')
    except httpx.TimeoutException:
        raise RuntimeError(f'Qwen2.5-VL did not answer within {int(TIMEOUT)} seconds. On a CPU the first photo is slow; try again, or use the Colab GPU.')
    except httpx.HTTPError as e:
        st = status()
        raise RuntimeError(st.get('install') or f'Qwen2.5-VL request failed: {type(e).__name__}')
    return parse_names(raw), raw[:600], round(time.time() - t, 1)


# Names Qwen may use for the 10 demo catalogue foods. 'exact' = the same food; 'nearest' = the closest record, to be checked.
SYNONYMS = {
    'eggs': ('exact', ['egg', 'eggs', 'scrambled egg', 'scrambled eggs', 'fried egg', 'boiled egg', 'omelette', 'omelet']),
    'bread': ('exact', ['bread', 'whole wheat bread', 'whole-wheat bread', 'brown bread', 'toast']),
    'cheese': ('exact', ['feta', 'feta cheese', 'white cheese']),
    'hash': ('exact', ['hash brown', 'hash browns']),
    'chicken': ('exact', ['chicken', 'grilled chicken', 'chicken breast', 'roast chicken', 'roasted chicken']),
    'rice': ('exact', ['rice', 'white rice', 'cooked rice', 'steamed rice']),
    'veg': ('exact', ['vegetables', 'mixed vegetables', 'cooked vegetables', 'steamed vegetables']),
    'greens': ('exact', ['lettuce', 'green salad', 'salad', 'salad greens', 'greens', 'leafy greens']),
    'peanut': ('exact', ['peanut', 'peanuts', 'peanut sauce', 'peanut dressing', 'peanut butter']),
    'lentils': ('exact', ['lentil', 'lentils', 'cooked lentils']),
}
NEAREST = {'veg': ['carrot', 'carrots', 'peas', 'green beans', 'broccoli', 'zucchini', 'corn'],
           'bread': ['pita', 'pita bread', 'baladi bread', 'flatbread'],
           'cheese': ['cheese']}


def catalogue_match(name):
    n = name.lower().strip()
    for fid, (_, names) in SYNONYMS.items():
        if n in names:
            return {'food': fid, 'match': 'exact'}
    for fid, names in NEAREST.items():
        if n in names:
            return {'food': fid, 'match': 'nearest'}
    return None
