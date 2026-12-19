"""Document check (M08) rules: name comparison, the checks between documents, and what each scheme still needs.
Pure functions, no photos, no paid calls."""

from datetime import date

import pytest

from app.paatra import doc_check
from app.paatra.doc_check import (
    add_document,
    check_family,
    compare_names,
    current_docs,
    document_age_for,
    parse_name,
    skeleton,
    view,
)
from tests.test_paatra_families import interview

TODAY = date(2026, 12, 19)
AT = "2026-12-19T10:00:00+05:30"


def cmp(a: str, b: str) -> str:
    return compare_names(parse_name(a), parse_name(b))


# ---------------------------------------------------------------------------
# Names

NAME_PAIRS = [
    # same person, same name
    ("Smt. Kamla Devi", "KAMLA DEVI", "same"),
    ("Kamla Devi", "kamla devi", "same"),
    ("Shri Ramesh Kumar", "Ramesh Kumar", "same"),
    ("श्रीमती कमला देवी", "कमला देवी", "same"),
    # one name in two scripts: only consonants can be compared, and they agree
    ("कमला देवी", "Kamla Devi", "same"),
    ("कमला देवी", "Kamala Devi", "same"),
    ("रमेश कुमार", "Ramesh Kumar", "same"),
    ("संजय शर्मा", "Sanjay Sharma", "same"),
    ("भगवती देवी", "Bhagwati Devi", "same"),
    ("लक्ष्मी", "Laxmi", "same"),
    ("लक्ष्मी", "Lakshmi", "same"),
    ("राम सिंह", "Ram Singh", "same"),
    ("गीता पाण्डेय", "Geeta Pandey", "same"),
    ("ज्ञानेंद्र", "Gyanendra", "same"),
    ("कृष्ण कुमार", "Krishna Kumar", "same"),
    ("चंपा", "Champa", "same"),
    ("प्रिया", "Priya", "same"),
    ("सुनीता यादव", "Sunita Yadav", "same"),
    ("मोहम्मद सलीम", "Mohammad Salim", "same"),
    # same person, written differently: a warning, because bank payments match names letter by letter
    ("Kamla Devi", "Kamala Devi", "spelling"),
    ("Sunita", "Sunitha", "spelling"),
    ("Pooja", "Puja", "spelling"),
    ("Sita", "Seeta", "spelling"),
    ("Ramesh", "Ramesg", "spelling"),
    ("कमला", "कमाला", "spelling"),
    ("Kamla Devi", "Kamla", "suffix"),
    ("Priya Kumari", "Priya", "suffix"),
    ("R. Kumar", "Ramesh Kumar", "initial"),
    ("Ramesh Kr.", "Ramesh Kumar", "initial"),
    ("Mohd Salim", "Mohammad Salim", "initial"),
    ("Sunita", "Sunita Yadav", "partial"),
    ("Sunita Devi Yadav", "Sunita Yadav", "partial"),
    ("Yadav Sunita", "Sunita Yadav", "order"),
    # different names
    ("Ramesh Kumar", "Suresh Kumar", "different"),
    ("Mohan", "Rohan", "different"),
    ("Sita", "Gita", "different"),
    ("Anita Sharma", "Sunita Sharma", "different"),
    ("Kamla Devi", "Vimla Devi", "different"),
    ("रमेश कुमार", "Suresh Kumar", "different"),
    ("राजेश", "Rakesh", "different"),
    ("सुनीता", "Anita", "different"),
    ("कमला", "विमला", "different"),
]


@pytest.mark.parametrize(("a", "b", "expected"), NAME_PAIRS)
def test_name_pairs(a, b, expected):
    assert cmp(a, b) == expected
    assert cmp(b, a) == expected  # order of the two documents doesn't matter


def test_fuzzy_score_failure_cases_are_fixed():
    """The cases a token_set_ratio threshold got wrong (see the M08 review)."""
    assert cmp("Kamla Devi", "Kamala Devi") != "same"      # scored 95 = "match"
    assert cmp("Ramesh Kumar", "Suresh Kumar") == "different"  # scored 83 = "minor variation"
    assert cmp("कमला देवी", "Kamla Devi") == "same"        # also scored 95: script noise is not a difference


def test_skeleton():
    assert skeleton("kamla") == skeleton("kamala") == "kml"
    assert skeleton(doc_check.deva_to_latin("कमला")) == "kml"
    assert skeleton("singh") == skeleton(doc_check.deva_to_latin("सिंह"))
    assert skeleton("ramesh") != skeleton("suresh")


def test_parse_name_drops_digits_and_honorifics():
    n = parse_name("Smt. Kamla Devi")
    assert n.words == ("kamla",) and n.suffix == ("devi",)
    assert parse_name("कु. प्रिया कुमारी").words == ("प्रिया",)
    assert parse_name("   ") is None and parse_name(None) is None


# ---------------------------------------------------------------------------
# Checks between documents

def family() -> dict:
    return {"household": {}, "members": [
        {"id": "m1", "relation": "self", "age": 34, "sex": "F"},
        {"id": "m2", "relation": "husband", "age": 38, "sex": "M"},
        {"id": "m3", "relation": "mother_in_law", "age": 67, "sex": "F"},
    ]}


def doc(member: str, doc_type: str, **fields) -> dict:
    relation = {"m1": "self", "m2": "husband", "m3": "mother_in_law"}[member]
    base = {"id": f"{member}-{doc_type}", "member_id": member, "relation": relation, "doc_type": doc_type, "at": AT}
    return {**base, **{k: fields.get(k) for k in doc_check.STORED_FIELDS}}


AADHAAR_M1 = dict(name_hi="कमला देवी", name_en="Kamla Devi", dob="1992-05-10", sex="F", aadhaar_last4="4821",
                  aadhaar_masked=True)


def codes(issues):
    return sorted((i["code"], i["severity"]) for i in issues)


def test_matching_documents_have_no_issues():
    docs = [doc("m1", "aadhaar", **AADHAAR_M1),
            doc("m1", "pan", name_en="KAMLA DEVI", dob="1992-05-10"),
            doc("m1", "voter_id", name_hi="कमला देवी", name_en="Kamla Devi", sex="F", yob=1992)]
    assert check_family(family(), docs, TODAY) == []


def test_spelling_difference_is_a_warning_with_the_place_to_fix_it():
    docs = [doc("m1", "aadhaar", **AADHAAR_M1), doc("m1", "bank_passbook", name_en="Kamala Devi")]
    [issue] = check_family(family(), docs, TODAY)
    assert (issue["code"], issue["severity"]) == ("name_differs", "warning")
    assert "Kamala Devi" in issue["text_hi"] and "बैंक शाखा" in issue["text_hi"]  # fix the passbook, at the bank
    assert issue["doc_ids"] == ["m1-aadhaar", "m1-bank_passbook"]


def test_different_name_is_a_problem():
    docs = [doc("m1", "aadhaar", **AADHAAR_M1), doc("m1", "pan", name_en="SUNITA SHARMA", dob="1992-05-10")]
    assert codes(check_family(family(), docs, TODAY)) == [("name_mismatch", "problem")]


def test_birth_date_must_agree_between_documents():
    docs = [doc("m1", "aadhaar", **AADHAAR_M1), doc("m1", "pan", name_en="KAMLA DEVI", dob="1993-05-10")]
    [issue] = check_family(family(), docs, TODAY)
    assert issue["code"] == "dob_mismatch" and "10-05-1992" in issue["text_hi"] and "10-05-1993" in issue["text_hi"]
    assert "जैसी" in issue["text_hi"]  # "जन्म तिथि ... आधार जैसी" (feminine)
    # a year of birth agrees with a full date in the same year
    docs[1] = doc("m1", "voter_id", name_en="Kamla Devi", yob=1992)
    assert check_family(family(), docs, TODAY) == []


def test_hindi_and_english_name_on_one_card_must_match():
    docs = [doc("m1", "voter_id", name_hi="सुनीता देवी", name_en="Kamla Devi", yob=1992)]
    assert codes(check_family(family(), docs, TODAY)) == [("name_inside_differs", "warning")]


def test_age_differs_from_what_family_said_offers_document_age():
    docs = [doc("m3", "aadhaar", name_en="Shanti Devi", dob="1964-01-01", sex="F", aadhaar_last4="1111", aadhaar_masked=True)]
    [issue] = check_family(family(), docs, TODAY)
    assert issue["code"] == "age_mismatch" and issue["severity"] == "warning"
    assert issue["action"] == {"kind": "use_doc_age", "member_id": "m3", "age": 62}
    assert document_age_for({"profile": family(), "documents": docs}, "m3", TODAY) == 62


def test_age_within_a_year_is_fine():
    docs = [doc("m3", "aadhaar", name_en="Shanti Devi", yob=1959, sex="F", aadhaar_last4="1111", aadhaar_masked=True)]
    assert check_family(family(), docs, TODAY) == []  # 1959 -> 66 or 67; the family said 67


def test_wrong_person_by_sex_or_age_is_one_problem_per_document():
    docs = [doc("m2", "aadhaar", **AADHAAR_M1)]  # the wife's Aadhaar added for the husband: female, 34 not 38
    assert codes(check_family(family(), docs, TODAY)) == [("wrong_person", "problem")]
    docs = [doc("m3", "pan", name_en="KAMLA DEVI", dob="1992-05-10")]  # 34-year-old's PAN for the 67-year-old
    assert codes(check_family(family(), docs, TODAY)) == [("wrong_person", "problem")]


def test_same_document_for_two_people():
    docs = [doc("m1", "aadhaar", **AADHAAR_M1), doc("m3", "aadhaar", **AADHAAR_M1)]
    found = codes(check_family(family(), docs, TODAY))
    assert ("same_person_twice", "problem") in found


def test_expired_and_unmasked_aadhaar():
    docs = [doc("m1", "aadhaar", **{**AADHAAR_M1, "aadhaar_masked": False}),
            doc("m1", "income_certificate", name_hi="कमला देवी", valid_until="2025-03-31")]
    assert codes(check_family(family(), docs, TODAY)) == [("aadhaar_unmasked", "tip"), ("expired", "problem")]


# ---------------------------------------------------------------------------
# What the results show


def family_a() -> dict:
    s, _ = interview("A")
    return s


def by_id(results, scheme_id):
    return next(i for i in results["top"] + results["others"] if i["scheme_id"] == scheme_id)


def test_results_show_missing_documents_then_ok():
    s = family_a()
    mil = next(m for m in s["profile"]["members"] if m["relation"] == "mother_in_law")
    section, res = view(s, s["results_live"], TODAY)
    pension = by_id(res, "up-old-age-pension")
    assert [line["state"] for line in pension["doc_status"]] == [
        "missing", "missing", "missing", "missing", "not_checkable", "not_checkable"]
    assert any(x["member_id"] == mil["id"] and x["types"] == ["aadhaar"] for x in section["missing"])
    assert section["notice_accepted"] is False and section["checked"] == []

    reading = {"doc_type": "aadhaar", "legibility": "good", "problems": [], "name_hi": "शांति देवी",
               "name_en": "Shanti Devi", "yob": 1959, "sex": "F", "aadhaar_last4": "2222", "aadhaar_masked": True}
    out = add_document(s, mil["id"], reading, TODAY, AT)
    assert out["status"] == "checked" and out["issues"] == [] and out["doc"]["state"] == "ok"
    section, res = view(s, s["results_live"], TODAY)
    pension = by_id(res, "up-old-age-pension")
    # Aadhaar line ok, and the same Aadhaar (with a birth year) also proves the age
    assert [line["state"] for line in pension["doc_status"]][:4] == ["ok", "missing", "ok", "missing"]
    assert not any(x["member_id"] == mil["id"] and x["types"] == ["aadhaar"] for x in section["missing"])
    assert s["results_live"]["top"][0].get("doc_status") is None  # the stored results are not changed


def test_household_and_guardian_documents():
    s = family_a()
    adults = [m for m in s["profile"]["members"] if m["age"] >= 18]
    self_ = next(m for m in adults if m["relation"] == "self")
    add_document(s, self_["id"], {"doc_type": "bank_passbook", "legibility": "good", "problems": [],
                                  "name_en": "Kamla Devi"}, TODAY, AT)
    add_document(s, self_["id"], {"doc_type": "ration_card", "legibility": "good", "problems": [],
                                  "name_hi": "कमला देवी"}, TODAY, AT)
    _, res = view(s, s["results_live"], TODAY)
    mksy = by_id(res, "up-kanya-sumangala")  # for the daughter: mother's passbook, family ration card
    assert [line["state"] for line in mksy["doc_status"]][:3] == ["missing", "ok", "ok"]
    pmuy = by_id(res, "pm-ujjwala-yojana")   # every adult's Aadhaar is needed
    each = pmuy["doc_status"][3]
    assert each["who"] == "each_adult" and each["state"] == "missing" and len(each["missing_for"]) == len(adults)


def test_problem_document_marks_the_card():
    s = family_a()
    self_ = next(m for m in s["profile"]["members"] if m["relation"] == "self")
    add_document(s, self_["id"], {"doc_type": "aadhaar", "legibility": "good", "problems": [], **AADHAAR_M1}, TODAY, AT)
    out = add_document(s, self_["id"], {"doc_type": "pan", "legibility": "good", "problems": [],
                                        "name_en": "SUNITA SHARMA", "dob": "1992-05-10"}, TODAY, AT)
    assert out["doc"]["state"] == "problem" and out["issues"][0]["code"] == "name_mismatch"
    section, res = view(s, s["results_live"], TODAY)
    pmsby = next(i for i in res["top"] if i["scheme_id"] == "pmsby" and i["member"]["id"] == self_["id"])
    assert pmsby["doc_status"][2]["state"] == "problem"  # the Aadhaar line: its Aadhaar now conflicts with the PAN
    assert section["issues"][0]["severity"] == "problem"


def test_add_document_replaces_retakes_and_rejects():
    s = family_a()
    self_ = next(m for m in s["profile"]["members"] if m["relation"] == "self")
    base = {"legibility": "good", "problems": []}
    assert add_document(s, self_["id"], {**base, "doc_type": "other", "name_en": "X"}, TODAY, AT)["status"] == "not_a_document"
    out = add_document(s, self_["id"], {"doc_type": "aadhaar", "legibility": "unreadable", "problems": ["blur"]}, TODAY, AT)
    assert out["status"] == "retake" and "धुंधली" in out["text_hi"]
    # Live, a blurred or blank photo comes back as type "other" too: that is a retake, not "not a document".
    out = add_document(s, self_["id"], {"doc_type": "other", "legibility": "unreadable", "problems": ["blur"]}, TODAY, AT)
    assert out["status"] == "retake"
    assert s.get("documents", []) == []  # none is stored
    add_document(s, self_["id"], {**base, "doc_type": "pan", "name_en": "SUNITA SHARMA"}, TODAY, AT)
    out = add_document(s, self_["id"], {**base, "doc_type": "pan", "name_en": "KAMLA DEVI"}, TODAY, AT)
    assert out["replaced"] is True and [d["name_en"] for d in s["documents"]] == ["KAMLA DEVI"]


def test_documents_of_a_removed_person_are_ignored():
    s = family_a()
    first = s["profile"]["members"][0]
    add_document(s, first["id"], {"doc_type": "pan", "legibility": "good", "problems": [], "name_en": "KAMLA DEVI"}, TODAY, AT)
    first["relation"] = "sister"  # the family list was changed and m1 is now someone else
    assert current_docs(s) == []
