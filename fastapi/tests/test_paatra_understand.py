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
    ("मेरी उम्र 34, बेटी 15", [("self", 34, None), ("daughter", 15, "F")]),
    ("पति की उम्र 38, मैं 35", [("husband", 38, "M"), ("self", 35, "F")]),
    ("मैं 25, बेटी 6 महीने की", [("self", 25, None), ("daughter", 0, "F")]),   # months -> age 0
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
    assert "आप (34 वर्ष, महिला)" in readback and "पति (38 वर्ष)" in readback and "'वापस'" in readback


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
    p = flow.preview(_profiling("household.area"), "हम आई स्कूल से आए हैं")
    assert p["kind"] == "buttons" and "value" not in p and p["hint_hi"]   # not understood: says what to say
    s = _profiling("household.unbanked_members", MEMBERS, area="rural", bank_all="some")
    assert flow.preview(s, "पत्नी और माँ का नहीं है") == {"kind": "multi", "values": ["m2", "m5"]}
    assert flow.preview(s, "पता नहीं") == {"kind": "multi", "value": "dont_know"}
    c = flow.new_session("web")
    assert flow.preview(c, "हाँ, सहमत हूँ") == {"kind": "consent", "value": "agree"}


YES_NO = [{"value": "true", "label_hi": "हाँ", "label_en": "Yes"}, {"value": "false", "label_hi": "नहीं", "label_en": "No"},
          dict(flow.DONT_KNOW_OPTION)]


@pytest.mark.parametrize("text, expected", [
    # Regression: "पता नहीं" contains "नहीं" and used to be saved as "No".
    ("पता नहीं", "dont_know"), ("मुझे नहीं पता", "dont_know"), ("मालूम नहीं", "dont_know"), ("don’t know", "dont_know"),
    ("नहीं बताना चाहती", "dont_know"),                     # rather not say: unknown, never "No"
    ("नहीं, पता है उनको पेंशन नहीं मिलती", "false"),       # "no, I know ...": the comma keeps it a plain no
    ("नहीं", "false"), ("हाँ", "true"),
])
def test_dont_know_and_rather_not_say_are_never_read_as_no(text, expected):
    assert understand.match_option(text, YES_NO) == expected


def test_yes_no_questions_offer_dont_know_and_save_it_as_unknown():
    s = _profiling("household.lpg", MEMBERS, area="rural")
    opts = flow.question_for("household.lpg", s["profile"])["input"]["options"]
    assert [o["value"] for o in opts] == ["true", "false", "dont_know"]
    flow.handle(s, {"kind": "text", "text": "पता नहीं"}, "test", with_audio=False)
    assert "household.lpg" in s["profile"]["declined"] and "lpg" not in s["profile"]["household"]


def test_rather_not_say_picks_the_prefer_not_to_say_button():
    s = _profiling("household.disabled_member", MEMBERS, area="rural")
    opts = flow.question_for("household.disabled_member", s["profile"])["input"]["options"]
    assert understand.match_option("नहीं बताना चाहते", opts) == "__decline__"
    assert understand.match_option("पता नहीं", opts) == "__decline__"


def test_dont_know_without_such_a_button_is_asked_again_not_guessed(monkeypatch):
    monkeypatch.setattr(flow, "llm_match_option", lambda *a: pytest.fail("LLM asked to guess"))
    s = _profiling("household.area")
    out, _ = flow.handle(s, {"kind": "text", "text": "पता नहीं"}, "test", with_audio=False)
    assert s["pending"] == "household.area" and "समझ नहीं पाया" in out[-1]["text_hi"]


@pytest.mark.parametrize("text, expected", [
    ("ठीक है", "agree"), ("OK", "agree"), ("सहमत हूँ", "agree"), ("हाँ", "agree"),
    ("नहीं", "decline"), ("पता नहीं", None), ("क्या?", None),
])
def test_consent_words(text, expected):
    assert flow.interpret_consent(text) == expected


def test_unknown_sex_from_a_typed_family_is_asked_before_schemes(monkeypatch):
    monkeypatch.setattr(understand, "llm_members", lambda t: pytest.fail("LLM called"))
    s = _profiling("household.members_listed", area="rural")
    flow.handle(s, {"kind": "text", "text": "मैं 60, बेटा 35"}, "test", with_audio=False)
    assert s["pending"] == "member:m1.sex"
    assert [o["label_hi"] for o in flow.question_for(s["pending"], s["profile"])["input"]["options"]] == [
        "महिला", "पुरुष", "अन्य"]
    flow.handle(s, {"kind": "text", "text": "महिला"}, "test", with_audio=False)
    assert s["profile"]["members"][0]["sex"] == "F" and s["pending"] != "member:m1.sex"


@pytest.mark.parametrize("text", ["mai kanpur zila ka hu", "मैं कानपुर ज़िले का हूँ", "कानपुर"])
def test_a_district_name_is_not_guessed_as_village_or_town(text, monkeypatch):
    seen = []
    monkeypatch.setattr(flow, "llm_match_option", lambda q, o, a, note=None: seen.append(note) or None)
    s = _profiling("household.area")
    out, _ = flow.handle(s, {"kind": "text", "text": text}, "test", with_audio=False)
    assert s["pending"] == "household.area"
    assert "ज़िले में गाँव भी होते हैं" in out[-1]["text_hi"]          # says why, not just "didn't understand"
    assert seen and "district" in seen[0]                              # the LLM is told a place name isn't an answer
    p = flow.preview(_profiling("household.area"), text)
    assert p["kind"] == "buttons" and "value" not in p and "ज़िले" in p["hint_hi"]


def test_a_village_inside_a_district_still_counts(monkeypatch):
    monkeypatch.setattr(flow, "llm_match_option", lambda *a, **k: pytest.fail("LLM called"))
    s = _profiling("household.area")
    flow.handle(s, {"kind": "text", "text": "कानपुर ज़िले के एक गाँव में रहते हैं"}, "test", with_audio=False)
    assert s["profile"]["household"]["area"] == "rural"


def test_whatsapp_questions_mention_back():
    q = flow.question_for("household.lpg", {"members": [], "household": {}})
    assert "'वापस'" in api._wa_text({"text_hi": q["text_hi"]}, q["input"])


def test_keyterms_never_carry_commas():
    """Regression: Sarvam answers HTTP 400 to a keyterm with a comma, so every question whose buttons had one
    ("हाँ, सबका है", "₹46,080 तक") failed by voice with "couldn't hear that clearly"."""
    import json

    from app.paatra import speech
    monkey = speech.settings.sarvam_stt_model
    speech.settings.sarvam_stt_model = "saaras:v4"
    try:
        form = speech._stt_form(["हाँ, सबका है", "₹46,080 तक", "a;b", "हाँ"])
    finally:
        speech.settings.sarvam_stt_model = monkey
    assert json.loads(form["keyterms"]) == ["हाँ", "सबका है", "₹46080 तक", "a", "b"]


def test_rejected_keyterms_are_dropped_not_the_answer(monkeypatch):
    from types import SimpleNamespace

    from app.paatra import speech
    sent = []

    def fake_post(stage, path, files, data):
        sent.append(dict(data))
        if "keyterms" in data:
            return SimpleNamespace(status_code=400, json=lambda: {})
        return SimpleNamespace(status_code=200, json=lambda: {"transcript": "हाँ सबका है"})

    monkeypatch.setattr(speech, "_sarvam_post", fake_post)
    monkeypatch.setattr(speech, "to_wav_16k", lambda a: (b"wav", 2.0))
    monkeypatch.setattr(speech.settings, "sarvam_stt_model", "saaras:v4")
    assert speech.transcribe(b"audio", ["हाँ"]) == "हाँ सबका है"
    assert "keyterms" in sent[0] and "keyterms" not in sent[1]
