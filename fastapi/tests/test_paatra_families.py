"""Whole-interview tests: scripted families answer every question through the real flow (no audio, no paid calls).

These are the families used for manual testing and the demo; the expected results come from the rules in
data/schemes.yaml.
"""

from app.paatra import flow

SEX = {"husband": "M", "wife": "F", "son": "M", "daughter": "F", "mother": "F", "mother_in_law": "F"}
NO_GATES = {"disabled_member": "none", "maternity_member": "none"}

FAMILIES = {
    # The demo family: village, very low income, widowed mother-in-law.
    "A": dict(
        members=[("self", 34, "F"), ("husband", 38), ("daughter", 15), ("son", 9), ("mother_in_law", 67)],
        hh=dict(area="rural", income="b1", land="before_2019", pmkisan_excluded="no", income_tax="never",
                bank_all="all", lpg="false", pmuy_deprivation_any="no", **NO_GATES),
        mem={("mother_in_law", "widowed"): "true", ("daughter", "mksy_event"): "true"}),
    # Urban elderly couple, income inside the urban pension limit (₹56,460).
    "B": dict(
        members=[("self", 72, "M"), ("wife", 68)],
        hh=dict(area="urban", income="b2", land="none", pmkisan_excluded="no", income_tax="never",
                bank_all="all", lpg="true", pmuy_deprivation_any="no", **NO_GATES),
        mem={}),
    # Young family: husband 40%+ disabled, wife pregnant with a second child of unknown sex; income above BPL limits.
    "C": dict(
        members=[("self", 24, "F"), ("husband", 27), ("son", 2)],
        hh=dict(area="rural", income="b3", land="none", pmkisan_excluded="no", income_tax="never",
                bank_all="all", lpg="false", pmuy_deprivation_any="no",
                disabled_member="husband", maternity_member="self"),
        mem={("self", "child_order"): "second_unknown"}),
    # Unsure family: only some adults banked, income unknown, declines the sensitive questions.
    "D": dict(
        members=[("self", 45, "M"), ("wife", 42), ("daughter", 11), ("mother", 63)],
        hh=dict(area="rural", income="dont_know", land="before_2019", pmkisan_excluded="no", income_tax="never",
                bank_all="some", unbanked_members=["wife", "mother"], lpg="false", pmuy_deprivation_any="dont_know",
                disabled_member="__decline__", maternity_member="__decline__"),
        mem={("mother", "widowed"): "true"}),
    # Better-off family: taxpayer, government job, ₹8 lakh+.
    "E": dict(
        members=[("self", 40, "M"), ("wife", 37), ("son", 12)],
        hh=dict(area="urban", income="b6", land="none", pmkisan_excluded="yes", income_tax="last_year",
                taxpayer_members=["self"], bank_all="all", lpg="true", pmuy_deprivation_any="yes", **NO_GATES),
        mem={}),
}


def _answer(fact: str, profile: dict, fam: dict) -> dict:
    if fact == "household.members_listed":
        return {"kind": "members", "members": [
            {"relation": m[0], "age": m[1], "sex": m[2] if len(m) > 2 else SEX[m[0]]} for m in fam["members"]]}
    if fact.startswith("household."):
        value = fam["hh"][fact.split(".", 1)[1]]
        if fact in ("household.disabled_member", "household.maternity_member") and value not in ("none", "__decline__"):
            value = next(m["id"] for m in profile["members"] if m["relation"] == value)
        if isinstance(value, list):  # "who-all" question: relations -> member ids, sent like the web app does
            value = ",".join(m["id"] for m in profile["members"] if m["relation"] in value)
        return {"kind": "button", "value": value}
    mid, name = fact.removeprefix("member:").split(".", 1)
    relation = next(m["relation"] for m in profile["members"] if m["id"] == mid)
    return {"kind": "button", "value": fam["mem"].get((relation, name), "false")}


def interview(key: str) -> tuple[dict, dict]:
    """Run one family through consent and every question. Returns (session, results)."""
    fam = FAMILIES[key]
    s = flow.new_session("web")
    flow.start(s, with_audio=False)
    flow.handle(s, {"kind": "button", "value": "agree"}, "test", with_audio=False)
    for _ in range(25):
        if not s.get("pending"):
            break
        flow.handle(s, _answer(s["pending"], s["profile"], fam), "test", with_audio=False)
    assert not s.get("pending"), "interview did not finish"
    return s, flow.build_results(s["profile"], with_audio=False)


def picks(items: list[dict]) -> list[tuple[str, str | None]]:
    return [(i["scheme_id"], i["member"]["relation"] if i["member"] else None) for i in items]


def test_family_a_demo():
    s, r = interview("A")
    assert len(s["profile"]["asked"]) == 12
    assert picks(r["top"]) == [
        ("up-old-age-pension", "mother_in_law"), ("pm-kisan", None), ("up-kanya-sumangala", "daughter"),
        ("pm-ujjwala-yojana", None), ("pmsby", "self")]
    assert all(i["status"] == "eligible" for i in r["top"])
    assert ("up-destitute-women-pension", "mother_in_law") in picks(r["others"])  # alternative, one pension per person
    assert [(u["scheme_id"], u["member"]["relation"], u["years"]) for u in r["upcoming"]] == [
        ("ab-pmjay-vay-vandana", "mother_in_law", 3)]
    assert "household.disabled_member" not in s["profile"]["asked"]  # question budget ran out ...
    assert "'नया'" in r["disclaimer_hi"]                                # ... so the restart note is shown


def test_family_b_urban_elderly():
    s, r = interview("B")
    top = picks(r["top"])
    assert ("up-old-age-pension", "self") in top and ("up-old-age-pension", "wife") in top
    assert ("ab-pmjay-vay-vandana", "self") in top                     # 72: 70+
    assert ("pmsby", "wife") in top and ("pmsby", "self") not in top   # PMSBY ends at 70
    assert ("ab-pmjay-vay-vandana", "wife", 2) in [(u["scheme_id"], u["member"]["relation"], u["years"])
                                                    for u in r["upcoming"]]
    assert not any(f.endswith(".widowed") for f in s["profile"]["asked"])  # both spouses listed


def test_family_c_disability_and_maternity():
    s, r = interview("C")
    shown = picks(r["top"]) + picks(r["others"])
    assert "household.disabled_member" in s["profile"]["asked"]
    assert "household.maternity_member" in s["profile"]["asked"]
    assert ("up-divyang-pension", "husband") not in shown              # income above the BPL limit
    pmmvy = next(i for i in r["top"] + r["others"] if i["scheme_id"] == "pmmvy")
    assert pmmvy["status"] == "undecided" and pmmvy["actions_hi"]      # second child: only a girl qualifies
    assert all(i["status"] == "eligible" for i in r["top"])


def test_family_d_some_banked_asks_once_and_reaches_pm_kisan():
    """Regression: 'some adults have accounts' used to ask one question per adult and run out of budget."""
    s, r = interview("D")
    asked = s["profile"]["asked"]
    assert asked.count("household.unbanked_members") == 1
    assert not any(f.endswith(".has_bank_account") for f in asked)
    assert "household.land" in asked
    top = {(i["scheme_id"], i["status"]) for i in r["top"]}
    assert ("pm-kisan", "eligible") in top
    pmsby = {i["member"]["relation"] for i in r["top"] + r["others"] if i["scheme_id"] == "pmsby"}
    assert pmsby == {"self"}                                            # wife and mother have no account
    pension = next(i for i in r["top"] + r["others"] if i["scheme_id"] == "up-old-age-pension")
    assert pension["status"] == "undecided" and pension["why_hi"]      # income unknown: says what to check
    assert "household.income" in s["profile"]["declined"]


def test_family_e_better_off():
    s, r = interview("E")
    assert s["profile"]["asked"].count("household.taxpayer_members") == 1
    assert ("atal-pension-yojana", "wife") in picks(r["top"])           # she never paid tax
    shown = {sid for sid, _ in picks(r["top"]) + picks(r["others"])}
    assert not shown & {"pm-kisan", "pm-ujjwala-yojana", "up-old-age-pension", "up-kanya-sumangala"}
    assert {sid for sid, _ in picks(r["top"])} <= {"pmsby", "pmjjby", "atal-pension-yojana"}
    assert len(s["profile"]["asked"]) <= 8


def _back(s):
    return flow.handle(s, {"kind": "text", "text": "वापस"}, "test", with_audio=False)


def test_back_walks_answers_back_one_at_a_time_and_prefills_the_family():
    s = flow.new_session("web")
    flow.start(s, with_audio=False)
    flow.handle(s, {"kind": "button", "value": "agree"}, "test", with_audio=False)
    flow.handle(s, {"kind": "button", "value": "rural"}, "test", with_audio=False)
    fam = _answer("household.members_listed", s["profile"], FAMILIES["A"])
    flow.handle(s, fam, "test", with_audio=False)
    after_family = s["pending"]
    assert after_family not in ("household.area", "household.members_listed")

    out, inp = _back(s)                                     # take back the family
    assert s["pending"] == "household.members_listed" and not s["profile"].get("members_listed")
    assert inp["previous"]["members"][4] == {"relation": "mother_in_law", "age": 67, "sex": "F"}  # comes back filled in
    assert "आपने कहा था" in out[0]["text_hi"]
    flow.handle(s, fam, "test", with_audio=False)           # same family again: same next question
    assert s["pending"] == after_family

    _back(s), _back(s)                                      # family, then village/town
    assert s["pending"] == "household.area" and "area" not in s["profile"]["household"]
    out, _ = _back(s)                                       # nothing left to take back
    assert s["pending"] == "household.area" and "कोई पिछला जवाब नहीं" in out[0]["text_hi"]


def test_back_from_the_results_reopens_the_last_question():
    s, r = interview("A")
    last = s["profile"]["asked"][-1]
    out, inp = _back(s)
    assert s["state"] == "PROFILING" and s["pending"] == last and "results_live" not in s
    assert inp["kind"] == "buttons" and len(s["profile"]["asked"]) == 11   # the question budget comes back too
    flow.handle(s, _answer(last, s["profile"], FAMILIES["A"]), "test", with_audio=False)
    assert s["state"] == "RESULTS"
    assert picks(flow.build_results(s["profile"], with_audio=False)["top"]) == picks(r["top"])
