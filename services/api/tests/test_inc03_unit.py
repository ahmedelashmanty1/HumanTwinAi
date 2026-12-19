"""INC-03 unit tests: reply parsing, adapters (request shape, privacy, failures), quality checks."""

import base64
import io
import json
from typing import Any

import httpx
import pytest
from PIL import Image

from app.analyzer.adapters import GroqAnalyzer, OllamaAnalyzer, get_analyzer
from app.analyzer.base import PROMPT, for_model, parse_dish, parse_reply
from app.core.config import Settings
from app.media.quality import check_photo


def _jpeg(size: tuple[int, int] = (2000, 1500)) -> bytes:
    im = Image.new("RGB", size, (200, 150, 100))
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # camera make: metadata that must not reach the model
    im.save(buf, "JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_parse_reply_formats() -> None:
    assert [(p.name, p.grams) for p in parse_reply('{"foods": [{"name": "White Rice", "grams": 150}]}')] == [
        ("white rice", 150)
    ]
    assert [p.name for p in parse_reply('["koshari", "tomato sauce", "koshari"]')] == ["koshari", "tomato sauce"]
    assert [p.name for p in parse_reply("<think>hmm, rice?</think>\n- Falafel\n- Tahini")] == ["falafel", "tahini"]
    assert [p.name for p in parse_reply("I can see: bread, eggs and cheese.")] == ["bread", "eggs", "cheese"]
    assert parse_reply('{"foods": []}') == [] and parse_reply("") == []
    assert [p.name for p in parse_reply('["soup", "cup", "spoon", "bread roll"]')] == ["soup", "bread roll"]
    weird = parse_reply('{"foods": [{"name": "rice", "grams": 99999}, {"name": "x"}, {"name": true}, 5]}')
    assert [(p.name, p.grams) for p in weird] == [("rice", None)]  # impossible grams dropped, junk names dropped
    assert len(parse_reply(json.dumps([f"food {i}" for i in range(30)]))) == 12


def test_parse_dish() -> None:
    assert parse_dish('{"dish": "Koshari", "foods": [{"name": "rice"}]}') == "koshari"
    assert parse_dish('<think>x</think>{"dish": null, "foods": []}') is None
    assert parse_dish('{"dish": "unknown", "foods": []}') is None and parse_dish("rice, beans") is None
    assert parse_dish('{"dish": 5}') is None


def test_model_copy_is_small_and_has_no_metadata() -> None:
    small = for_model(_jpeg())
    with Image.open(io.BytesIO(small)) as im:
        assert max(im.size) == 1024 and "exif" not in im.info


class Recorder:
    def __init__(self, response: httpx.Response | Exception) -> None:
        self.response, self.calls = response, []  # type: ignore[var-annotated]

    def __call__(self, url: str, **kwargs: Any) -> httpx.Response:
        self.calls.append((url, kwargs))
        if isinstance(self.response, Exception):
            raise self.response
        self.response.request = httpx.Request("POST", url)
        return self.response


def _settings(**kw: Any) -> Settings:
    return Settings(groq_api_key="test-key", ollama_url="http://ollama:11434", **kw)


def test_groq_request_carries_only_the_photo_and_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    reply = {"model": "qwen/qwen3.8-27b", "choices": [{"message": {"content": '{"foods": [{"name": "ful"}]}'}}],
             "usage": {"prompt_tokens": 2100, "completion_tokens": 20}}  # fmt: skip
    rec = Recorder(httpx.Response(200, json=reply))
    monkeypatch.setattr(httpx, "post", rec)
    r = GroqAnalyzer(_settings()).analyze(_jpeg(), 30)
    assert (r.outcome, r.analyzer, r.model_id, r.model_version) == (
        "ok",
        "groq",
        "qwen/qwen3.8-27b",
        "qwen/qwen3.8-27b",
    )
    assert [p.name for p in r.predictions] == ["ful"] and r.usage == {"prompt_tokens": 2100, "completion_tokens": 20}
    url, kw = rec.calls[0]
    assert url == "https://api.groq.com/openai/v1/chat/completions" and kw["timeout"] == 30
    body = kw["json"]
    assert set(body) == {"model", "temperature", "max_completion_tokens", "response_format", "messages"}
    content = body["messages"][0]["content"]
    assert [c["type"] for c in content] == ["text", "image_url"] and content[0]["text"] == PROMPT
    image = base64.b64decode(content[1]["image_url"]["url"].split(",", 1)[1])
    assert image[:2] == b"\xff\xd8"  # a JPEG and nothing else: no user id, name or profile (CI04)


@pytest.mark.parametrize(
    ("response", "outcome"),
    [
        (httpx.TimeoutException("slow"), "timeout"),
        (httpx.ConnectError("down"), "unavailable"),
        (httpx.Response(401, json={}), "unavailable"),
        (httpx.Response(429, json={}), "unavailable"),
        (httpx.Response(400, json={}), "error"),
        (httpx.Response(200, json={"choices": [{"message": {"content": '{"foods": []}'}}]}), "no_food"),
    ],
)
def test_failures_are_explicit(monkeypatch: pytest.MonkeyPatch, response: Any, outcome: str) -> None:
    monkeypatch.setattr(httpx, "post", Recorder(response))
    r = GroqAnalyzer(_settings()).analyze(_jpeg(), 30)
    assert r.outcome == outcome and r.predictions == [] and r.message  # never an empty "success"


def test_groq_without_key_is_not_configured() -> None:
    r = GroqAnalyzer(Settings(groq_api_key=None)).analyze(_jpeg(), 30)
    assert r.outcome == "not_configured" and "GROQ_API_KEY" in (r.message or "")


def test_ollama_request(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = Recorder(httpx.Response(200, json={"message": {"content": '{"foods": [{"name": "koshari", "grams": 350}]}'}}))
    monkeypatch.setattr(httpx, "post", rec)
    r = OllamaAnalyzer(_settings()).analyze(_jpeg(), 30)
    assert r.outcome == "ok" and r.predictions[0].grams == 350
    chat = next(kw for url, kw in rec.calls if url.endswith("/api/chat"))
    assert (
        chat["json"]["model"] == "qwen3.5:9b"
        and chat["json"]["think"] is False
        and chat["json"]["messages"][0]["content"] == PROMPT
    )


def test_factory() -> None:
    assert get_analyzer("none", _settings()) is None
    assert isinstance(get_analyzer("groq", _settings()), GroqAnalyzer)
    assert isinstance(get_analyzer("ollama", _settings()), OllamaAnalyzer)


def test_quality_checks() -> None:
    assert check_photo(b"").code == "empty"
    assert check_photo(b"x" * (9 * 1024 * 1024)).code == "too_large"
    assert check_photo(b"GIF89a....").code == "not_an_image"
    gif = io.BytesIO()
    Image.new("RGB", (800, 600)).save(gif, "GIF")
    assert check_photo(gif.getvalue()).code == "unsupported_format"


def test_evaluation_scoring_counts_every_photo() -> None:
    from app.analyzer.evaluate import Row, Truth, per_food, score, summarise

    syn = {"baladi bread": {"pita bread"}}
    t = Truth("a.jpg", ["White rice", "lentils", "pita bread", "fried onions"], [150, 100, 60, None])
    r = score(t, [("rice", 140.0), ("baladi bread", None), ("lentils", 130.0), ("tomato", None)], syn)
    assert r.matched == [("White rice", "rice"), ("pita bread", "baladi bread"), ("lentils", "lentils")]
    assert (r.missed, r.extra, r.gram_errors) == (["fried onions"], ["tomato"], [10.0, 30.0])
    r.adapter, r.latency_ms = "groq", 900
    failed = Row("b.jpg", "groq", "timeout", 30000, ["koshari"], [], missed=["koshari"])
    s = summarise([r, failed], "groq")
    assert (s["photos"], s["failures"], s["failure_kinds"]) == (2, 1, {"timeout": 1})
    assert (s["found"], s["foods_in_truth"], s["extra"]) == (3, 5, 1)  # the failed photo's food counts as missed
    assert (s["precision"], s["recall"], s["grams_mae"]) == (0.75, 0.6, 20.0)
    assert s["latency_p95_ms"] == 30000.0
    foods = {x["food"]: x for x in per_food([r, failed])}
    assert foods["koshari"]["recall"] == 0.0 and foods["lentil"]["precision"] == 1.0


def test_match_levels_are_fair_but_not_loose() -> None:
    from app.analyzer.evaluate import match_level

    syn = {"kushari": {"kushari"}, "koshari": {"kushari"}}
    assert match_level("Koshari", "kushari", syn) == 3  # synonym group
    assert match_level("chicken", "grilled chicken", {}) == 2  # all words inside the other name
    assert match_level("penne pasta", "Pasta with cherry tomatoes", {}) == 2  # penne is in the pasta family
    assert match_level("pasta with cheese", "Pasta with pumpkin and parmesan", {}) == 1  # shared food word only
    assert match_level("bun", "Bread", {}) == 2 and match_level("cod", "grilled fish", {}) == 2  # food families
    assert match_level("green beans", "green falafel", {}) == 0  # a colour is not a food
    assert match_level("boiled carrots", "boiled eggs", {}) == 0  # nor is a cooking word


def test_sample_is_repeatable_per_source() -> None:
    from app.analyzer.evaluate import Truth, sample

    truths = [Truth(f"{s}{i}.jpg", ["x"], [None], source=s) for s in "ab" for i in range(50)]
    one, two = sample(truths, 10), sample(truths + [Truth("c1.jpg", ["x"], [None], source="c")], 10)
    assert len(one) == 20 and [t.file for t in one] == [t.file for t in two if t.source != "c"]
