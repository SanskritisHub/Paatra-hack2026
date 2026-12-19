"""Reading typed or spoken answers: family lists, "who-all" answers, and the WhatsApp text for them."""

import pytest

from app.paatra import api, flow, understand
from app.paatra.understand import (
    match_members_multi,
    parse_members,
    parse_members_rule_based,
)


def people(text):
    found, complete = parse_members_rule_based(text)
    return [(m["relation"], m["age"], m["sex"]) for m in found], complete


@pytest.mark.parametrize("text, expected", [
    # Regression: a word between "मैं" and the age used to drop the respondent silently.
    ("मैं औरत 34, पति 38, बेटी 15, बेटा 9, सास 67",
     [("self", 34, "F"), ("husband", 38, "M"), ("daughter", 15, "F"), ("son", 9, "M"), ("mother_in_law", 67, "F")]),
    ("मैं 34, पति 38", [("self", 34, "F"), ("husband", 38, "M")]),          # has a husband -> a woman
    ("मैं 40, पत्नी 37, बेटा 12", [("self", 40, "M"), ("wife", 37, "F"), ("son", 12, "M")]),
    ("मैं 34 साल की हूँ, बेटा 5", [("self", 34, "F"), ("son", 5, "M")]),    # "की" -> a woman
    ("मैं ३० साल का हूँ, माँ ६२", [("self", 30, "M"), ("mother", 62, "F")]),  # Devanagari digits
    ("मेरी उम्र 34, बेटी 15", [("self", 34, "O"), ("daughter", 15, "F")]),
    ("पति की उम्र 38, मैं 35", [("husband", 38, "M"), ("self", 35, "F")]),
    ("मैं 25, बेटी 6 महीने की", [("self", 25, "O"), ("daughter", 0, "F")]),   # months -> age 0
    ("मैं आदमी 50", [("self", 50, "M")]),
])
def test_family_lists(text, expected):
    found, complete = people(text)
    assert found == expected
    assert complete


@pytest.mark.parametrize("text", ["मैं और पति 38", "मैं चौंतीस, पति 38", "सास बहुत बूढ़ी है, पति 38"])
def test_unreadable_person_marks_the_list_incomplete(text):
    found, complete = people(text)
    assert ("husband", 38, "M") in found
    assert not complete


def test_incomplete_list_goes_to_the_llm_not_silently_partial(monkeypatch):
    calls = []
    monkeypatch.setattr(understand, "llm_members", lambda t: calls.append(t) or [])
    assert parse_members("मैं और पति 38") == []        # nothing usable -> the question is asked again
    assert calls == ["मैं और पति 38"]
    monkeypatch.setattr(understand, "llm_members", lambda t: [{"relation": "self", "age": 36, "sex": "O"},
                                                             {"relation": "husband", "age": 38, "sex": "M"}])
    assert parse_members("मैं छत्तीस और पति 38")[0] == {"relation": "self", "age": 36, "sex": "F"}


def test_complete_list_never_calls_the_llm(monkeypatch):
    monkeypatch.setattr(understand, "llm_members", lambda t: pytest.fail("LLM called"))
    assert len(parse_members("मैं 34, पति 38, बेटी 15, बेटा 9, सास 67")) == 5


MEMBERS = [{"id": "m1", "relation": "self", "age": 45, "sex": "M"}, {"id": "m2", "relation": "wife", "age": 42, "sex": "F"},
           {"id": "m3", "relation": "son", "age": 20, "sex": "M"}, {"id": "m4", "relation": "son", "age": 19, "sex": "M"},
           {"id": "m5", "relation": "mother", "age": 63, "sex": "F"}]
OPTS = [{"value": m["id"], "label_hi": m["relation"], "label_en": m["relation"]} for m in MEMBERS]
DK = [{"value": "dont_know", "label_hi": "पता नहीं", "label_en": "Don't know"}]


@pytest.mark.parametrize("text, expected", [
    ("2, 5", ["m2", "m5"]),
    ("2 और 5", ["m2", "m5"]),
    ("५", ["m5"]),
    ("पत्नी और माँ", ["m2", "m5"]),
    ("मेरा और माँ का", ["m1", "m5"]),
    ("6", "dont_know"),
    ("पता नहीं", "dont_know"),
    ("2, 6", None),       # a person and "don't know" together is unclear
    ("9", None),          # no such number
    ("बेटा", None),       # two sons: ask for numbers
    ("कोई बात नहीं", None),
])
def test_who_all_answers(text, expected):
    assert match_members_multi(text, OPTS, DK, MEMBERS) == expected


def _session_at(fact, members):
    s = flow.new_session("whatsapp")
    s["state"] = "PROFILING"
    s["profile"].update({"members": members, "members_listed": True})
    s["profile"]["household"].update({"area": "rural", "bank_all": "some"})
    s["pending"] = fact
    return s


def test_who_all_question_web_buttons_and_whatsapp_text():
    s = _session_at("household.unbanked_members", MEMBERS)
    q = flow.question_for("household.unbanked_members", s["profile"])
    assert q["input"]["kind"] == "multi"
    assert [o["value"] for o in q["input"]["options"]] == ["m1", "m2", "m3", "m4", "m5"]  # adults only
    wa = api._wa_text({"text_hi": q["text_hi"]}, q["input"])
    assert "6. पता नहीं" in wa and "1, 3" in wa
    msgs, _ = flow.handle(s, {"kind": "button", "value": "m2,m5"}, "t", with_audio=False)
    assert s["profile"]["household"]["unbanked_members"] == ["m2", "m5"]
    assert msgs[0]["role"] == "user" and "पत्नी" in msgs[0]["text_hi"]


def test_who_all_rejects_unknown_ids():
    s = _session_at("household.unbanked_members", MEMBERS)
    flow.handle(s, {"kind": "button", "value": "m2,m99"}, "t", with_audio=False)
    assert "unbanked_members" not in s["profile"]["household"]
    assert s["pending"] == "household.unbanked_members"


def test_typed_family_is_read_back():
    s = flow.new_session("whatsapp")
    s["state"] = "PROFILING"
    s["profile"]["household"]["area"] = "rural"
    s["pending"] = "household.members_listed"
    msgs, _ = flow.handle(s, {"kind": "text", "text": "मैं 34, पति 38, बेटी 15"}, "t", with_audio=False)
    readback = next(m["text_hi"] for m in msgs if m["text_hi"].startswith("समझ गया"))
    assert "आप (34 वर्ष, महिला)" in readback and "पति (38 वर्ष)" in readback and "'नया'" in readback


AREA = [{"value": "rural", "label_hi": "गाँव", "label_en": "Village"},
        {"value": "urban", "label_hi": "शहर / कस्बा", "label_en": "Town / city"}]


@pytest.mark.parametrize("text, expected", [
    ("हम गांव में रहते हैं।", "rural"),        # transcript spelling (anusvara) vs label (chandrabindu)
    ("हम कस्बे में नहीं, शहर में रहते हैं", "urban"),
    ("गाँव", "rural"),
    ("2", "urban"),
    ("गाँव और शहर दोनों", None),              # both named: unclear, so not guessed
])
def test_option_named_inside_a_sentence(text, expected, monkeypatch):
    from app.paatra.understand import match_option
    assert match_option(text, AREA) == expected


def _profiling(fact, members=None, **household):
    s = flow.new_session("web")
    s["state"] = "PROFILING"
    if members is not None:
        s["profile"].update({"members": members, "members_listed": True})
    s["profile"]["household"].update(household)
    s["pending"] = fact
    return s


def test_keyterms_follow_the_question():
    s = _profiling("household.area")
    assert {"गाँव", "शहर", "कस्बा", "हाँ", "नहीं"} <= set(flow.keyterms_for(s))
    s = _profiling("household.members_listed", area="rural")
    assert {"पति", "सास", "बेटी", "साल"} <= set(flow.keyterms_for(s))
    s = _profiling("household.unbanked_members", MEMBERS, area="rural", bank_all="some")
    terms = flow.keyterms_for(s)
    assert "पता नहीं" in terms and all(len(t) <= 64 for t in terms) and len(terms) <= 50


def test_voice_preview_fills_but_does_not_apply(monkeypatch):
    monkeypatch.setattr(understand, "llm_members", lambda t: pytest.fail("LLM called"))
    s = _profiling("household.members_listed", area="rural")
    before = (s["pending"], list(s["profile"]["asked"]), len(s["messages"]))
    p = flow.preview(s, "मैं 34 साल की हूँ, मेरे पति 38 के, बेटी 15, बेटा 9 और सास 67 साल की।")
    assert p["kind"] == "members"
    assert p["members"][0] == {"relation": "self", "age": 34, "sex": "F"}
    assert [m["relation"] for m in p["members"]] == ["self", "husband", "daughter", "son", "mother_in_law"]
    assert (s["pending"], s["profile"]["asked"], len(s["messages"])) == before   # nothing applied


def test_voice_preview_leaves_unknown_sex_blank_for_the_person_to_pick():
    s = _profiling("household.members_listed", area="rural")
    p = flow.preview(s, "मैं 34, बेटी 15")
    assert p["members"][0] == {"relation": "self", "age": 34, "sex": None}


def test_voice_preview_buttons_multi_consent_and_not_understood(monkeypatch):
    monkeypatch.setattr(flow, "llm_match_option", lambda *a: None)
    assert flow.preview(_profiling("household.area"), "हम गांव में रहते हैं") == {"kind": "buttons", "value": "rural"}
    assert flow.preview(_profiling("household.area"), "हम आई स्कूल से आए हैं") == {"kind": "buttons"}
    s = _profiling("household.unbanked_members", MEMBERS, area="rural", bank_all="some")
    assert flow.preview(s, "पत्नी और माँ का नहीं है") == {"kind": "multi", "values": ["m2", "m5"]}
    assert flow.preview(s, "पता नहीं") == {"kind": "multi", "value": "dont_know"}
    c = flow.new_session("web")
    assert flow.preview(c, "हाँ, सहमत हूँ") == {"kind": "consent", "value": "agree"}
