"""C3.1 Food recognition behind a fixed interface (NFR13), so the team's own model can replace it later.

No model is bundled or downloaded. The team's own model is used (Decision D7):
put an image-classification model saved with model.save_pretrained(...) and the image processor's
save_pretrained(...) in HumanTwin_App/models/food_model, or set HT_FOOD_MODEL to its folder.
Whatever the model, the user still confirms the foods and grams (FR08, FR09).
The photo is processed in memory and never written to disk.
"""
import io, os, threading, time

_LOCAL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'models', 'food_model')
MODEL_ID = os.environ.get('HT_FOOD_MODEL') or (_LOCAL if os.path.isfile(os.path.join(_LOCAL, 'config.json')) else None)
NO_MODEL = 'No food model is configured. Put your trained model in HumanTwin_App\\models\\food_model (see models/README.txt), or set HT_FOOD_MODEL.'
MAX_BYTES = 8 * 1024 * 1024


def check_quality(raw):
    """Image checks that need no model (FR07 'Handle Unclear Image'). Returns (image or None, quality dict)."""
    from PIL import Image, ImageStat, ImageFilter, UnidentifiedImageError
    if len(raw) > MAX_BYTES:
        return None, {'ok': False, 'reason': 'The photo is larger than 8 MB.'}
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError):
        return None, {'ok': False, 'reason': 'This file is not a readable image.'}
    img = img.convert('RGB')
    w, h = img.size
    if min(w, h) < 96:
        return None, {'ok': False, 'reason': f'The photo is too small ({w}×{h} px). Use at least 96 px on each side.'}
    small = img.copy()
    small.thumbnail((512, 512))
    gray = small.convert('L')
    bright = ImageStat.Stat(gray).mean[0]
    lap = gray.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128))
    gw, gh = lap.size
    sharp = ImageStat.Stat(lap.crop((4, 4, gw - 4, gh - 4))).var[0]  # Laplacian variance, frame edges excluded
    q = {'ok': True, 'width': w, 'height': h, 'brightness': round(bright, 1), 'sharpness': round(sharp, 1)}
    if bright < 35:
        q.update(ok=False, reason='The photo is too dark to read. Retake it in better light, or enter the meal by hand.')
    elif bright > 245:
        q.update(ok=False, reason='The photo is almost white (overexposed). Retake it, or enter the meal by hand.')
    elif sharp < 8:
        q.update(ok=False, reason='The photo looks blurred. Hold the phone still and retake it, or enter the meal by hand.')
    return img, q


class Recognizer:
    def __init__(self):
        self.pipe = None
        self.error = None
        self.state = 'not_loaded'
        self.lock = threading.Lock()
        self.load_seconds = None

    def status(self):
        if not MODEL_ID:
            return {'model': None, 'state': 'no model', 'install': NO_MODEL}
        if self.state == 'not_loaded':
            try:
                import transformers, PIL  # noqa: F401
                avail = True
            except ImportError:
                avail = False
            return {'model': MODEL_ID, 'state': 'installed, loads on first photo' if avail else 'not installed',
                    'install': None if avail else 'Run INSTALL_FOOD_MODEL_WINDOWS.bat (or pip install -r requirements-vision.txt).'}
        return {'model': MODEL_ID, 'state': self.state, 'error': self.error, 'load_seconds': self.load_seconds}

    def _load(self):
        if self.pipe or self.state == 'failed':
            return self.pipe is not None
        if not MODEL_ID:
            self.error = NO_MODEL
            return False
        t = time.time()
        try:
            from transformers import pipeline
            self.pipe = pipeline('image-classification', model=MODEL_ID, device=-1)
            self.state, self.load_seconds = 'ready', round(time.time() - t, 1)
        except ImportError:
            self.state, self.error = 'failed', 'The food model is not installed. Run INSTALL_FOOD_MODEL_WINDOWS.bat.'
        except Exception as e:  # no internet on first download, wrong model id, out of memory
            self.state, self.error = 'failed', f'The model could not be loaded: {type(e).__name__}: {str(e)[:200]}'
        return self.pipe is not None

    def predict(self, img, k=5):
        with self.lock:
            if not self._load():
                raise RuntimeError(self.error)
            t = time.time()
            out = self.pipe(img, top_k=k)
            return [{'label': o['label'], 'score': round(float(o['score']), 4)} for o in out], round(time.time() - t, 2)

    def reset(self):
        """Allow a new load attempt (for example after the user installs the packages)."""
        if self.state == 'failed':
            self.state, self.error = 'not_loaded', None


recognizer = Recognizer()
