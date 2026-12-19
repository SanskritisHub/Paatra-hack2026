"""Document check through the HTTP API, as the web app uses it. The photo reader returns prepared readings,
speech is switched off: no paid calls."""

import io
import json
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.paatra import api, doc_read, flow, store
from app.paatra.ops import pseudonym
from tests.test_paatra_families import interview

BASE = "/api/v1/paatra"


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1200, 800), "white").save(buf, "PNG")
    return buf.getvalue()


def reading(**fields) -> dict:
    base = {"doc_type": "aadhaar", "type_unconfirmed": False, "name_hi": None, "name_en": None, "dob": None,
            "yob": None, "age_printed": None, "age_as_of": None, "sex": None, "issue_date": None, "valid_until": None,
            "aadhaar_last4": None, "aadhaar_masked": None, "legibility": "good", "problems": []}
    return {**base, **fields}


@pytest.fixture
def family(monkeypatch):
    """Family A at the results screen, a browser cookie for it, and a queue of photo readings."""
    monkeypatch.setattr(flow, "safe_tts", lambda *a, **k: None)
    queue: list = []

    def fake_read(jpeg: bytes, today):
        assert jpeg[:2] == b"\xff\xd8"  # the reader only ever gets the shrunk JPEG
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(doc_read, "read_document", fake_read)
    client = TestClient(app)
    sid = "test-" + uuid.uuid4().hex
    client.cookies.set("paatra_sid", sid)
    session, _ = interview("A")
    key = "web:" + pseudonym("web:" + sid)
    store.save(key, "web", session)
    ids = {m["relation"]: m["id"] for m in session["profile"]["members"]}
    yield client, key, ids, queue
    store.delete(key)


def upload(client, member_id, data=None, mime="image/png"):
    return client.post(f"{BASE}/documents", data={"member_id": member_id},
                       files={"image": ("photo.png", data or png(), mime)})


def test_results_carry_document_status_and_the_notice_comes_first(family):
    client, _, ids, _ = family
    r = client.post(f"{BASE}/session").json()
    assert r["state"] == "RESULTS"
    assert r["documents"]["notice_accepted"] is False and r["documents"]["checked"] == []
    assert all("doc_status" in i for i in r["results"]["top"])
    assert {m["id"] for m in r["documents"]["members"]} == set(ids.values())
    assert upload(client, ids["self"]).status_code == 409  # notice not accepted yet
    r = client.post(f"{BASE}/documents/notice").json()
    assert r["documents"]["notice_accepted"] is True


def test_upload_compare_and_remove(family):
    client, key, ids, queue = family
    client.post(f"{BASE}/documents/notice")
    queue.append(reading(name_hi="कमला देवी", name_en="Kamla Devi", dob="1992-05-10", sex="F",
                         aadhaar_last4="4821", aadhaar_masked=True))
    r = upload(client, ids["self"]).json()
    assert r["document_check"]["status"] == "checked" and r["document_check"]["issues"] == []
    assert r["documents"]["checked"][0]["name_en"] == "Kamla Devi"

    queue.append(reading(doc_type="bank_passbook", name_en="Kamala Devi"))
    r = upload(client, ids["self"]).json()
    assert [i["code"] for i in r["document_check"]["issues"]] == ["name_differs"]
    passbook = r["document_check"]["doc"]["id"]
    pmsby = next(i for i in r["results"]["top"] if i["scheme_id"] == "pmsby")
    assert pmsby["doc_status"][1]["state"] == "warning"

    queue.append(reading(doc_type="pan", name_en="SUNITA SHARMA", dob="1992-05-10"))
    r = upload(client, ids["self"]).json()
    assert "name_mismatch" in [i["code"] for i in r["documents"]["issues"]]

    r = client.delete(f"{BASE}/documents/{passbook}").json()
    assert passbook not in [d["id"] for d in r["documents"]["checked"]]
    assert client.delete(f"{BASE}/documents/{passbook}").status_code == 404

    saved = store.load(key)
    docs = json.dumps(saved["documents"], ensure_ascii=False)
    assert not re.search(r"\d{5,}", re.sub(r"\d{4}-\d{2}-\d{2}", "", docs))  # no ID or account number kept
    assert "base64" not in json.dumps(saved) and "image" not in saved  # the photo itself is never saved


def test_bad_uploads(family):
    client, _, ids, queue = family
    client.post(f"{BASE}/documents/notice")
    assert upload(client, "m99").status_code == 422
    assert upload(client, ids["self"], b"GIF89a....", "image/gif").status_code == 415
    queue.append(doc_read.DocReadError("vision_unavailable"))
    assert upload(client, ids["self"]).status_code == 503
    queue.append(reading(legibility="unreadable", problems=["glare"]))
    r = upload(client, ids["self"]).json()
    assert r["document_check"]["status"] == "retake" and r["documents"]["checked"] == []


def test_use_document_age_and_undo(family):
    client, key, ids, queue = family
    client.post(f"{BASE}/documents/notice")
    mil = ids["mother_in_law"]
    queue.append(reading(name_en="Shanti Devi", dob="1964-01-01", sex="F", aadhaar_last4="1111", aadhaar_masked=True))
    r = upload(client, mil).json()
    [issue] = r["document_check"]["issues"]
    assert issue["action"] == {"kind": "use_doc_age", "member_id": mil, "age": 62}
    assert [u["years"] for u in r["results"]["upcoming"] if u["scheme_id"] == "ab-pmjay-vay-vandana"] == [3]

    r = client.post(f"{BASE}/documents/use-age", json={"member_id": mil}).json()
    assert r["state"] == "RESULTS"
    assert next(m for m in store.load(key)["profile"]["members"] if m["id"] == mil)["age"] == 62
    assert not [u for u in r["results"]["upcoming"] if u["scheme_id"] == "ab-pmjay-vay-vandana"]  # 70+ is 8 years off
    assert r["documents"]["issues"] == []  # the age now agrees with the document
    assert client.post(f"{BASE}/documents/use-age", json={"member_id": mil}).status_code == 409

    r = client.post(f"{BASE}/turn", json={"kind": "text", "text": "वापस"}).json()
    assert r["state"] == "RESULTS"
    assert next(m for m in store.load(key)["profile"]["members"] if m["id"] == mil)["age"] == 67


def test_documents_need_results_first(monkeypatch):
    monkeypatch.setattr(flow, "safe_tts", lambda *a, **k: None)
    client = TestClient(app)
    client.post(f"{BASE}/session")
    assert client.post(f"{BASE}/documents/notice").status_code == 409


def test_whatsapp_photo_is_not_read(monkeypatch):
    sent, saved = [], []
    monkeypatch.setattr(api, "_wa_send", lambda to, body, media=None: sent.append(body))
    monkeypatch.setattr(api.store, "save", lambda *a: saved.append(a))
    monkeypatch.setattr(api.httpx, "get", lambda *a, **k: pytest.fail("the photo must not be downloaded"))
    api._wa_process({"From": "whatsapp:+919999999999", "NumMedia": "1", "MediaContentType0": "image/jpeg",
                     "MediaUrl0": "https://example.invalid/m", "MessageSid": "SM1"}, "rid")
    assert len(sent) == 1 and "वेब ऐप" in sent[0] and saved == []
