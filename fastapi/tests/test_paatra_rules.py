"""Rules engine tests: truth tables, the demo family (golden), ranking and edge cases."""

import itertools

import pytest

from app.paatra import rules
from app.paatra.rules import Tri, evaluate, plan_next, rank, tri_and, tri_not, tri_or

T, U, F = Tri.TRUE, Tri.UNKNOWN, Tri.FALSE


def test_truth_tables():
    expect_and = {(T, T): T, (T, U): U, (T, F): F, (U, U): U, (U, F): F, (F, F): F}
    expect_or = {(T, T): T, (T, U): T, (T, F): T, (U, U): U, (U, F): U, (F, F): F}
    for a, b in itertools.product([T, U, F], repeat=2):
        key = (a, b) if (a, b) in expect_and else (b, a)
        assert tri_and([a, b]) is expect_and[key]
        assert tri_or([a, b]) is expect_or[key]
    assert tri_not(T) is F and tri_not(F) is T and tri_not(U) is U


def sunita_family(**household):
    """Demo family from the product brief (illustrative): Barabanki, UP."""
    hh = {
        "state": "UP", "area": "rural", "income": "b1", "land": "before_2019",
        "pmkisan_excluded": "no", "income_tax": "never", "bank_all": "all", "lpg": False,
        "pmuy_deprivation_any": "no", "disabled_member": "none", "maternity_member": "none",
    }
    hh.update(household)
    return {
        "household": hh,
        "members_listed": True,
        "members": [
            {"id": "m1", "relation": "self", "age": 34, "sex": "F"},
            {"id": "m2", "relation": "husband", "age": 38, "sex": "M"},
            {"id": "m3", "relation": "daughter", "age": 15, "sex": "F", "mksy_event": True},
            {"id": "m4", "relation": "son", "age": 9, "sex": "M"},
            {"id": "m5", "relation": "mother_in_law", "age": 67, "sex": "F", "widowed": True, "receives_pension": False},
        ],
        "asked": [], "declined": [],
    }


def status(results, scheme_id, member_id=None):
    return next(r.status for r in results if r.scheme_id == scheme_id and r.member_id == member_id)


def test_demo_family_golden():
    res = evaluate(sunita_family())
    assert status(res, "pm-kisan") == "eligible"
    assert status(res, "up-old-age-pension", "m5") == "eligible"
    assert status(res, "up-destitute-women-pension", "m5") == "eligible"
    assert status(res, "pmsby", "m5") == "eligible"            # 67: inside 18–69
    assert status(res, "pmjjby", "m5") == "not_eligible"       # over 50
    assert status(res, "pmjjby", "m1") == "eligible"
    assert status(res, "atal-pension-yojana", "m1") == "eligible"
    assert status(res, "atal-pension-yojana", "m2") == "eligible"  # 38 <= 39
    assert status(res, "up-kanya-sumangala", "m3") == "eligible"   # 15: Class 9 stage, 2 children
    assert status(res, "pm-ujjwala-yojana") == "eligible"
    assert status(res, "ab-pmjay") == "undecided"                  # list-based, never self-decided
    vay = next(r for r in res if r.scheme_id == "ab-pmjay-vay-vandana" and r.member_id == "m5")
    assert vay.status == "not_eligible" and vay.upcoming_years == 3


def test_one_pension_per_person_and_top_3_to_5():
    top, others = rank(evaluate(sunita_family()))
    assert 3 <= len(top) <= 5
    pensions_m5 = [t for t in top if t.scheme.get("group") == "up_pension" and t.result.member_id == "m5"]
    assert len(pensions_m5) == 1                      # never both pensions for one person in the list
    alt = [o for o in others if o.scheme.get("group") == "up_pension" and o.result.member_id == "m5"]
    assert alt and alt[0].conflict_notes             # the alternative is explained, not dropped
    assert all(t.result.status == "eligible" for t in top)
    values = [t.scheme["rank_value_inr"] for t in top]
    assert values == sorted(values, reverse=True)    # value order among eligible


def test_income_band_boundaries():
    # b2 = 46,081–56,460: rural old-age limit 46,080 fails, urban 56,460 passes
    rural = evaluate(sunita_family(income="b2"))
    urban = evaluate(sunita_family(income="b2", area="urban"))
    assert status(rural, "up-old-age-pension", "m5") == "not_eligible"
    assert status(urban, "up-old-age-pension", "m5") == "eligible"
    # widow pension limit is ₹2 lakh for both
    assert status(rural, "up-destitute-women-pension", "m5") == "eligible"


def test_unknown_income_keeps_scheme_undecided_and_planner_asks_it():
    p = sunita_family()
    del p["household"]["income"]
    res = evaluate(p)
    assert status(res, "up-old-age-pension", "m5") == "undecided"
    plan = plan_next(res, p)
    assert plan.kind == "ask" and plan.fact == "household.income"


def test_pm_kisan_exclusions():
    assert status(evaluate(sunita_family(income_tax="last_year")), "pm-kisan") == "not_eligible"
    assert status(evaluate(sunita_family(income_tax="earlier")), "pm-kisan") == "eligible"
    assert status(evaluate(sunita_family(pmkisan_excluded="yes")), "pm-kisan") == "not_eligible"
    assert status(evaluate(sunita_family(pmkisan_excluded="group_d_only")), "pm-kisan") == "eligible"
    after = next(r for r in evaluate(sunita_family(land="after_2019")) if r.scheme_id == "pm-kisan")
    assert after.status == "undecided" and after.borderline_actions


def test_pmsby_age_boundaries():
    p = sunita_family()
    p["members"][4]["age"] = 69
    r69 = next(r for r in evaluate(p) if r.scheme_id == "pmsby" and r.member_id == "m5")
    assert r69.status == "undecided" and r69.borderline_actions
    p["members"][4]["age"] = 70
    assert status(evaluate(p), "pmsby", "m5") == "not_eligible"
    assert status(evaluate(p), "ab-pmjay-vay-vandana", "m5") == "eligible"


def test_respondent_with_listed_spouse_is_never_asked_if_widowed():
    p = sunita_family()
    assert status(evaluate(p), "up-destitute-women-pension", "m1") == "not_eligible"  # husband is listed
    plan = plan_next(evaluate(p), p)
    assert plan.fact != "member:m1.widowed"


def test_reasons_only_cite_the_branch_that_applied():
    res = evaluate(sunita_family())
    r = next(x for x in res if x.scheme_id == "up-old-age-pension" and x.member_id == "m5")
    income_limits = [t.value for t in r.trace if t.fact == "household.income"]
    assert income_limits == [46080]  # rural limit only, not the urban one


def test_sensitive_gate_asked_before_its_follow_ups():
    p = sunita_family()
    for k in ("disabled_member", "maternity_member"):
        del p["household"][k]
    del p["members"][4]["receives_pension"]
    plan = plan_next(evaluate(p), p)
    assert plan.fact != "member:m1.receives_pension"


def test_kanya_sumangala_family_size_cap():
    p = sunita_family()
    p["members"].append({"id": "m6", "relation": "son", "age": 5, "sex": "M"})  # 3 children
    assert status(evaluate(p), "up-kanya-sumangala", "m3") == "not_eligible"


def test_ujjwala_needs_no_lpg_and_adult_woman():
    assert status(evaluate(sunita_family(lpg=True)), "pm-ujjwala-yojana") == "not_eligible"
    p = sunita_family()
    p["members"] = [m for m in p["members"] if m["sex"] == "M"]
    assert status(evaluate(p), "pm-ujjwala-yojana") == "not_eligible"


def test_planner_order_starts_with_area_then_members():
    p = {"household": {"state": "UP"}, "members": [], "members_listed": False, "asked": [], "declined": []}
    assert plan_next(evaluate(p), p).fact == "household.area"
    p["household"]["area"] = "rural"
    p["asked"] = ["household.area"]
    assert plan_next(evaluate(p), p).fact == "household.members_listed"


def test_full_interview_ends_within_question_limit():
    """Simulate answers from the demo family until the planner says 'results'."""
    truth = sunita_family()
    p = {"household": {"state": "UP"}, "members": [], "members_listed": False, "asked": [], "declined": []}
    for _ in range(rules.MAX_QUESTIONS + 2):
        plan = plan_next(evaluate(p), p)
        if plan.kind == "results":
            break
        f = plan.fact
        p["asked"].append(f)
        if f == "household.members_listed":
            p["members"] = [{k: m[k] for k in ("id", "relation", "age", "sex")} for m in truth["members"]]
            p["members_listed"] = True
        elif f.startswith("household."):
            p["household"][f.split(".", 1)[1]] = truth["household"][f.split(".", 1)[1]]
        else:
            mid, name = f.removeprefix("member:").split(".", 1)
            src = next(m for m in truth["members"] if m["id"] == mid)
            dst = next(m for m in p["members"] if m["id"] == mid)
            dst[name] = src.get(name, False)
    assert len(p["asked"]) <= rules.MAX_QUESTIONS
    top, _ = rank(evaluate(p))
    ids = {(t.result.scheme_id, t.result.member_id) for t in top}
    assert ("pm-kisan", None) in ids


@pytest.mark.parametrize("scheme", rules.load_schemes()["schemes"], ids=lambda s: s["id"])
def test_every_scheme_has_source_and_pending_check(scheme):
    assert scheme["source_url"].startswith("https://")
    assert scheme["last_checked"] == "2026-12-19"
    assert scheme.get("checked_by") is None  # nobody has second-checked yet: UI must say so
