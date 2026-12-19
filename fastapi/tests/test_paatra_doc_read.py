"""Reading a document photo (M08): image checks, validation of the model's answer, no number leaks, no disk writes.
The Groq call is replaced by recorded answers: no paid calls."""

import builtins
import io
import json
import random
import re
import tempfile
from datetime import date

import pytest
from PIL import Image

from app.paatra import doc_read, ops
from app.paatra.doc_read import DocReadError, prepare_image, validate

TODAY = date(2026, 12, 19)


def photo(fmt: str = "PNG", size=(2400, 1500)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "white").save(buf, fmt)
    return buf.getvalue()


GOOD = {
    "type_evidence": "भारत सरकार GOVERNMENT OF INDIA मेरा आधार, मेरी पहचान", "doc_type": "aadhaar",
    "name_hi": "कमला देवी", "name_en": "Kamla Devi", "dob": "1992-05-10", "yob": None, "age_printed": None,
    "age_as_of": None, "sex": "F", "issue_date": None, "valid_until": None, "aadhaar_last4": "4821",
    "aadhaar_masked": True, "legibility": "good", "problems": [],
}


class FakeResponse:
    def __init__(self, content: dict, status: int = 200, text: str = "", headers: dict | None = None):
        self.status_code = status
        self.text, self.headers = text, headers or {}
        self._body = {"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}],
                      "usage": {"prompt_tokens": 900, "completion_tokens": 80}}

    def json(self):
        return self._body


# ---------------------------------------------------------------------------
# Image


def test_prepare_image_shrinks_and_reencodes():
    out = prepare_image(photo("PNG", (3000, 2000)))
    with Image.open(io.BytesIO(out)) as im:
        assert im.format == "JPEG" and max(im.size) == doc_read.MAX_SIDE


@pytest.mark.parametrize(("data", "code"), [
    (b"not an image at all", "not_an_image"),
    (photo("GIF", (50, 50)), "unsupported_type"),
    (b"x" * (doc_read.MAX_UPLOAD_BYTES + 1), "too_large"),
])
def test_prepare_image_rejects(data, code):
    with pytest.raises(DocReadError) as e:
        prepare_image(data)
    assert e.value.code == code


# ---------------------------------------------------------------------------
# Validation of what the model returned


def test_good_reading_passes():
    r = validate(GOOD, TODAY)
    assert r["doc_type"] == "aadhaar" and r["name_en"] == "Kamla Devi" and r["yob"] == 1992
    assert r["aadhaar_last4"] == "4821" and r["aadhaar_masked"] is True


def test_type_needs_printed_evidence():
    r = validate({**GOOD, "type_evidence": "TEST SAMPLE"}, TODAY)  # what a plain test page produced
    assert r["doc_type"] == "other" and r["type_unconfirmed"] is True
    assert validate({**GOOD, "doc_type": "pan", "type_evidence": "आयकर विभाग INCOME TAX DEPARTMENT"}, TODAY)["doc_type"] == "pan"
    assert validate({**GOOD, "doc_type": "voter_id", "type_evidence": "भारत निर्वाचन आयोग"}, TODAY)["doc_type"] == "voter_id"


def test_bad_values_become_null():
    r = validate({**GOOD, "dob": "2031-01-01", "sex": "X", "aadhaar_last4": "48211", "legibility": "great",
                  "problems": ["blur", "nonsense"], "valid_until": "soon"}, TODAY)
    assert r["dob"] is None and r["yob"] is None and r["sex"] is None and r["aadhaar_last4"] is None
    assert r["legibility"] == "partial" and r["problems"] == ["blur"] and r["valid_until"] is None


def test_aadhaar_fields_only_on_an_aadhaar():
    r = validate({**GOOD, "doc_type": "pan", "type_evidence": "INCOME TAX DEPARTMENT"}, TODAY)
    assert r["aadhaar_last4"] is None and r["aadhaar_masked"] is None


def test_no_long_number_survives():
    """Whatever the model puts in any field, no ID or account number reaches what is stored."""
    rnd = random.Random(7)
    for _ in range(200):
        num = " ".join("".join(rnd.choice("0123456789") for _ in range(4)) for _ in range(rnd.choice([3, 4])))
        pan = "ABCDE" + num[:4] + "F"
        raw = {k: (f"{v} {num} {pan}" if isinstance(v, str) else v) for k, v in GOOD.items()}
        raw["aadhaar_last4"] = num.replace(" ", "")
        out = validate(raw, TODAY)
        flat = json.dumps({k: v for k, v in out.items() if k not in ("dob", "issue_date", "valid_until", "age_as_of")})
        assert not re.search(r"\d[\d\s-]{4,}\d", flat), flat
        assert pan not in flat


# ---------------------------------------------------------------------------
# The vision call (recorded answers)


def test_read_document_with_recorded_answer(monkeypatch):
    sent = {}

    def fake_post(stage, body):
        sent.update(body)
        return FakeResponse(GOOD)

    monkeypatch.setattr(doc_read, "_groq_post", fake_post)
    r = doc_read.read_photo(photo(), TODAY)
    assert r["name_hi"] == "कमला देवी"
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert sent["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


@pytest.mark.parametrize("response", [None, FakeResponse(GOOD, status=500)])
def test_vision_failure_is_a_clean_error(monkeypatch, response):
    monkeypatch.setattr(doc_read, "_groq_post", lambda stage, body: response)
    with pytest.raises(DocReadError) as e:
        doc_read.read_photo(photo(), TODAY)
    assert e.value.code == "vision_unavailable"


def rate_limited(text: str, retry_after: str) -> FakeResponse:
    return FakeResponse({}, status=429, text=text, headers={"retry-after": retry_after})


def test_rate_limit_waits_as_groq_asks_then_reads(monkeypatch):
    """Three ID photos in a row hit Groq's per-minute token limit; wait the short hint, not the long header."""
    answers = [rate_limited("Please try again in 2.648s. Need more tokens?", "24"),
               rate_limited("Please try again in 891.4ms.", "1"), FakeResponse(GOOD)]
    slept = []
    monkeypatch.setattr(doc_read, "_groq_post", lambda stage, body: answers.pop(0))
    monkeypatch.setattr(doc_read.time, "sleep", slept.append)
    assert doc_read.read_photo(photo(), TODAY)["name_hi"] == "कमला देवी"
    assert slept == pytest.approx([2.948, 1.1914])


@pytest.mark.parametrize("text, header", [("Please try again in 1h40m48s.", "6048"), ("", "400")])
def test_rate_limit_too_long_fails_at_once(monkeypatch, text, header):
    """The daily request cap (or any wait past the budget) is a clean error, not a hung upload."""
    slept = []
    monkeypatch.setattr(doc_read, "_groq_post", lambda stage, body: rate_limited(text, header))
    monkeypatch.setattr(doc_read.time, "sleep", slept.append)
    with pytest.raises(DocReadError) as e:
        doc_read.read_photo(photo(), TODAY)
    assert e.value.code == "vision_unavailable" and slept == []


def test_nothing_is_written_to_disk(monkeypatch):
    ops._get_logger()  # the request log is already open before a photo arrives

    def refuse(*a, **k):
        raise AssertionError("a document photo must never touch the disk")

    monkeypatch.setattr(doc_read, "_groq_post", lambda stage, body: FakeResponse(GOOD))
    monkeypatch.setattr(builtins, "open", refuse)
    for name in ("NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile", "mkstemp", "mkdtemp"):
        monkeypatch.setattr(tempfile, name, refuse)
    assert doc_read.read_photo(photo("JPEG"), TODAY)["doc_type"] == "aadhaar"
