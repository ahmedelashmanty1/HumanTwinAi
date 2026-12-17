"""Optional language-model gateway (Technology Stack: ILanguageModelGateway). Off unless ANTHROPIC_API_KEY is set.
Only the user's question and the answer language are sent: no name, records or health data.
Note (stack doc, section 8): sending health questions to a hosted model may be a cross-border transfer under
Egypt's PDPL; keep this off for real users until that is checked."""
import os, httpx

MODEL = os.environ.get('HT_LLM_MODEL', 'claude-sonnet-5-5')
SYSTEM = ("You are HumanTwin's friendly nutrition assistant. Answer in 2-4 short, warm sentences. If the user writes in Arabic, "
          "answer in simple Egyptian Arabic. Give general information only: never diagnose, never change or advise on medicine doses, "
          "never say a specific meal is safe for this person (the app's safety checks decide that). For medical problems, suggest a doctor.")


def enabled():
    return bool(os.environ.get('ANTHROPIC_API_KEY'))


def ask(question, lang='en'):
    if not enabled():
        return None
    try:
        r = httpx.post('https://api.anthropic.com/v1/messages', timeout=30,
                       headers={'x-api-key': os.environ['ANTHROPIC_API_KEY'], 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
                       json={'model': MODEL, 'max_tokens': 400, 'system': SYSTEM, 'messages': [{'role': 'user', 'content': question[:1000]}]})
        r.raise_for_status()
        return ''.join(b.get('text', '') for b in r.json().get('content', [])).strip() or None
    except Exception:
        return None
