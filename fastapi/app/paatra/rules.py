"""Paatra rules engine: tri-state evaluation, question planner, ranking.

Pure functions, no I/O, no AI, no randomness. The same profile and data always give the same answer.
Only this module decides eligibility ("Claude/LLM talks, Python decides").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
MAX_QUESTIONS = 12
UNANSWERABLE = {"household.in_pmjay_list"}
UNKNOWN = object()  # sentinel: fact not known yet

# Documents a photo check can read (M08). "age_proof" in a scheme's doc_checks means any of these that
# prints a date of birth or an age. doc_checks.who says whose document it must be (see schemes.yaml).
DOC_TYPES = ("aadhaar", "pan", "voter_id", "bank_passbook", "income_certificate", "ration_card",
             "land_record", "caste_certificate")
DOC_WHO = {"member", "anyone", "guardian", "adult_woman", "each_adult"}


class Tri(Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


def tri_and(values: list[Tri]) -> Tri:
    if any(v is Tri.FALSE for v in values):
        return Tri.FALSE
    if any(v is Tri.UNKNOWN for v in values):
        return Tri.UNKNOWN
    return Tri.TRUE


def tri_or(values: list[Tri]) -> Tri:
    if any(v is Tri.TRUE for v in values):
        return Tri.TRUE
    if any(v is Tri.UNKNOWN for v in values):
        return Tri.UNKNOWN
    return Tri.FALSE


def tri_not(v: Tri) -> Tri:
    return {Tri.TRUE: Tri.FALSE, Tri.FALSE: Tri.TRUE, Tri.UNKNOWN: Tri.UNKNOWN}[v]


# ---------------------------------------------------------------------------
# Data loading


@lru_cache(maxsize=1)
def load_schemes() -> dict[str, Any]:
    data = yaml.safe_load((DATA_DIR / "schemes.yaml").read_text(encoding="utf-8"))
    required = {"id", "name_hi", "name_en", "level", "applies_to", "eligibility", "rank_value_inr",
                "benefit_hi", "benefit_en", "documents_hi", "how_to_apply_hi", "source_url",
                "source_title", "last_checked"}
    for s in data["schemes"]:
        missing = required - s.keys()
        if missing:
            raise ValueError(f"scheme {s.get('id')} is missing {sorted(missing)}")
        checks = s.get("doc_checks")
        if checks is None:
            continue
        if len(checks) != len(s["documents_hi"]):
            raise ValueError(f"scheme {s['id']}: doc_checks needs one entry per documents_hi line")
        for c in checks:
            if c is None:
                continue
            bad = set(c.get("types") or ["?"]) - set(DOC_TYPES) - {"age_proof"}
            if bad or c.get("who", "member") not in DOC_WHO:
                raise ValueError(f"scheme {s['id']}: bad doc_checks entry {c}")
    return data


@lru_cache(maxsize=1)
def load_questions() -> dict[str, Any]:
    return yaml.safe_load((DATA_DIR / "questions_hi.yaml").read_text(encoding="utf-8"))


def income_interval(code: str) -> tuple[int, int] | None:
    for opt in load_questions()["household.income"]["options"]:
        if opt["value"] == code and "interval" in opt:
            return int(opt["interval"][0]), int(opt["interval"][1])
    return None


# ---------------------------------------------------------------------------
# Profile helpers
#
# profile = {
#   "household": {"state": "UP", "area": "rural", "income": "b1", ...},
#   "members": [{"id": "m1", "relation": "self", "age": 34, "sex": "F", ...}],
#   "members_listed": True,
#   "asked": ["household.area", ...], "declined": [...],
# }

RELATION_HI = {
    "self": "आप", "husband": "पति", "wife": "पत्नी", "son": "बेटा", "daughter": "बेटी",
    "father": "पिता", "mother": "माँ", "father_in_law": "ससुर", "mother_in_law": "सास",
    "daughter_in_law": "बहू", "son_in_law": "दामाद", "grandson": "पोता", "granddaughter": "पोती",
    "brother": "भाई", "sister": "बहन", "other": "अन्य सदस्य",
}
RELATION_EN = {
    "self": "you", "husband": "husband", "wife": "wife", "son": "son", "daughter": "daughter",
    "father": "father", "mother": "mother", "father_in_law": "father-in-law",
    "mother_in_law": "mother-in-law", "daughter_in_law": "daughter-in-law", "son_in_law": "son-in-law",
    "grandson": "grandson", "granddaughter": "granddaughter", "brother": "brother", "sister": "sister",
    "other": "family member",
}
DEFAULT_SEX = {
    "husband": "M", "wife": "F", "son": "M", "daughter": "F", "father": "M", "mother": "F",
    "father_in_law": "M", "mother_in_law": "F", "daughter_in_law": "F", "son_in_law": "M",
    "grandson": "M", "granddaughter": "F", "brother": "M", "sister": "F",
}


def who_hi(m: dict) -> str:
    return f"{RELATION_HI.get(m['relation'], 'सदस्य')} ({m['age']} वर्ष)"


def who_en(m: dict) -> str:
    return f"your {RELATION_EN.get(m['relation'], 'member')} ({m['age']})" if m["relation"] != "self" else f"you ({m['age']})"


def mksy_stage(age: int) -> str:
    if age == 0:
        return "birth"
    if 1 <= age <= 2:
        return "vaccination"
    if 5 <= age <= 8:
        return "class1"
    if 10 <= age <= 13:
        return "class6"
    if 14 <= age <= 15:
        return "class9"
    if 16 <= age <= 20:
        return "degree"
    return "none"


def _member_by_id(profile: dict, mid: str) -> dict | None:
    return next((m for m in profile.get("members", []) if m["id"] == mid), None)


def resolve(profile: dict, fact: str, member: dict | None) -> tuple[Any, str | None]:
    """Return (value, missing_fact). value is UNKNOWN when the fact isn't known yet.

    missing_fact is the fully qualified fact to ask (or an unanswerable fact) that would decide it.
    """
    hh = profile.get("household", {})
    listed = profile.get("members_listed", False)

    if fact.startswith("household."):
        name = fact.split(".", 1)[1]
        if name == "state":
            return hh.get("state", "UP"), None
        if name == "income":
            code = hh.get("income")
            if code is None:
                return UNKNOWN, fact
            iv = income_interval(code)
            return (iv if iv else UNKNOWN), (None if iv else fact)
        if name in ("has_adult_woman", "num_children"):
            if not listed:
                return UNKNOWN, "household.members_listed"
            ms = profile["members"]
            if name == "has_adult_woman":
                return any(m["sex"] == "F" and m["age"] >= 18 for m in ms), None
            return sum(1 for m in ms if m["relation"] in ("son", "daughter")), None
        if name in hh and hh[name] is not None:
            return hh[name], None
        return UNKNOWN, fact

    # member facts
    assert fact.startswith("member.") and member is not None, fact
    name = fact.split(".", 1)[1]
    q = f"member:{member['id']}.{name}"
    if name in ("age", "sex", "relation"):
        return member[name], None
    if name == "mksy_stage":
        return mksy_stage(member["age"]), None
    if name in member and member[name] is not None:
        return member[name], None
    if name == "widowed":
        # Edge case: a respondent whose spouse is listed is not widowed, and nor is that spouse.
        rels = {m["relation"] for m in profile.get("members", [])}
        if member["relation"] == "self" and rels & {"husband", "wife"}:
            return False, None
        if member["relation"] in ("husband", "wife") and "self" in rels:
            return False, None
        return UNKNOWN, q
    if name == "has_bank_account":
        v = hh.get("bank_all")
        if v is None:
            return UNKNOWN, "household.bank_all"
        if v == "all":
            return member["age"] >= 18, None
        if v == "none":
            return False, None
        # "some": one family-level question names everyone without an account.
        unbanked = hh.get("unbanked_members")
        if unbanked is None:
            return UNKNOWN, "household.unbanked_members"
        return member["age"] >= 18 and member["id"] not in unbanked, None
    if name == "ever_paid_income_tax":
        v = hh.get("income_tax")
        if v is None:
            return UNKNOWN, "household.income_tax"
        if v == "never":
            return False, None
        payers = hh.get("taxpayer_members")
        if payers is None:
            return UNKNOWN, "household.taxpayer_members"
        return member["id"] in payers, None
    if name == "govt_regular_employee":
        v = hh.get("pmkisan_excluded")
        if v is None:
            return UNKNOWN, "household.pmkisan_excluded"
        if v == "no":
            return False, None
        return UNKNOWN, q
    if name == "disability_40":
        v = hh.get("disabled_member")
        if v is None:
            return UNKNOWN, "household.disabled_member"
        return v == member["id"], None
    if name == "maternity":
        v = hh.get("maternity_member")
        if v is None:
            return UNKNOWN, "household.maternity_member"
        return v == member["id"], None
    return UNKNOWN, q


# ---------------------------------------------------------------------------
# Evaluation


@dataclass
class TraceItem:
    fact: str
    op: str
    value: Any
    actual: Any
    result: Tri


@dataclass
class Result:
    scheme_id: str
    member_id: str | None
    status: str  # eligible | not_eligible | undecided
    missing_facts: frozenset[str]
    trace: list[TraceItem]
    borderline_actions: list[str] = field(default_factory=list)
    upcoming_years: int | None = None
    upcoming_condition_hi: str | None = None


def _compare(actual: Any, op: str, value: Any) -> Tri:
    if isinstance(actual, tuple):  # an interval (lo, hi), e.g. an income band
        lo, hi = actual
        if op == "<=":
            return Tri.TRUE if hi <= value else Tri.FALSE if lo > value else Tri.UNKNOWN
        if op == "<":
            return Tri.TRUE if hi < value else Tri.FALSE if lo >= value else Tri.UNKNOWN
        if op == ">=":
            return Tri.TRUE if lo >= value else Tri.FALSE if hi < value else Tri.UNKNOWN
        if op == ">":
            return Tri.TRUE if lo > value else Tri.FALSE if hi <= value else Tri.UNKNOWN
        raise ValueError(f"operator {op} not supported for intervals")
    if op == "==":
        ok = actual == value
    elif op == "!=":
        ok = actual != value
    elif op == "in":
        ok = actual in value
    elif op == "not_in":
        ok = actual not in value
    elif op in ("<", "<=", ">", ">="):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            raise TypeError(f"numeric comparison on non-number {actual!r}")
        ok = {"<": actual < value, "<=": actual <= value, ">": actual > value, ">=": actual >= value}[op]
    else:
        raise ValueError(f"unknown operator {op}")
    return Tri.TRUE if ok else Tri.FALSE


def eval_node(node: dict, profile: dict, member: dict | None) -> tuple[Tri, frozenset[str], list[TraceItem]]:
    if "all" in node or "any" in node:
        parts = [eval_node(n, profile, member) for n in node.get("all", node.get("any"))]
        vals = [p[0] for p in parts]
        v = tri_and(vals) if "all" in node else tri_or(vals)
        missing = frozenset().union(*(p[1] for p in parts)) if v is Tri.UNKNOWN else frozenset()
        if "any" in node and v is Tri.TRUE:
            # keep only the branch that made it true, so reasons never cite a branch that didn't apply
            return v, missing, [t for p in parts if p[0] is Tri.TRUE for t in p[2]]
        return v, missing, [t for p in parts for t in p[2]]
    if "not" in node:
        v, missing, trace = eval_node(node["not"], profile, member)
        return tri_not(v), missing, trace
    actual, missing_fact = resolve(profile, node["fact"], member)
    if actual is UNKNOWN:
        t = TraceItem(node["fact"], node["op"], node["value"], None, Tri.UNKNOWN)
        return Tri.UNKNOWN, frozenset({missing_fact or node["fact"]}), [t]
    r = _compare(actual, node["op"], node["value"])
    return r, frozenset(), [TraceItem(node["fact"], node["op"], node["value"], actual, r)]


def _upcoming(trace: list[TraceItem], member: dict) -> tuple[int | None, str | None]:
    """Not eligible only because of an age floor (e.g. age >= 70 at 67): eligible in N years."""
    false_items = [t for t in trace if t.result is Tri.FALSE]
    if not false_items or any(t.fact != "member.age" or t.op not in (">=", ">") for t in false_items):
        return None, None
    if any(t.result is Tri.UNKNOWN for t in trace):
        return None, None
    need = max(t.value + (1 if t.op == ">" else 0) for t in false_items)
    years = need - member["age"]
    if 0 < years <= 5:
        return years, f"{need} वर्ष की उम्र होने पर"
    return None, None


def evaluate(profile: dict) -> list[Result]:
    results: list[Result] = []
    listed = profile.get("members_listed", False)
    for s in load_schemes()["schemes"]:
        targets: list[dict | None]
        if s["applies_to"] == "household":
            targets = [None]
        elif not listed:
            results.append(Result(s["id"], None, "undecided", frozenset({"household.members_listed"}), []))
            continue
        else:
            targets = list(profile["members"])
        for m in targets:
            v, missing, trace = eval_node(s["eligibility"], profile, m)
            status = {"TRUE": "eligible", "FALSE": "not_eligible", "UNKNOWN": "undecided"}[v.value]
            res = Result(s["id"], m["id"] if m else None, status, missing, trace)
            # borderline values force "undecided" with a concrete action (e.g. age 69 for PMSBY)
            if status == "eligible":
                for b in s.get("borderline", []) or []:
                    actual, _ = resolve(profile, b["fact"], m)
                    if actual is not UNKNOWN and actual in b["values"]:
                        res.status = "undecided"
                        res.borderline_actions.append(b["action_hi"])
            if status == "not_eligible" and m is not None and s.get("rank_value_inr", 0) >= 5000:
                res.upcoming_years, res.upcoming_condition_hi = _upcoming(trace, m)
            results.append(res)
    return results


# ---------------------------------------------------------------------------
# Planner


@dataclass
class Plan:
    kind: str  # "ask" | "results"
    fact: str | None
    remaining_estimate: int
    reason: str
    candidates: list[tuple[str, float]]


def _question_key(fact: str) -> str:
    """member:m3.widowed -> member.widowed"""
    if fact.startswith("member:"):
        return "member." + fact.split(".", 1)[1]
    return fact


def _askable(fact: str, profile: dict) -> bool:
    if fact in UNANSWERABLE:
        return False
    if fact in profile.get("asked", []) or fact in profile.get("declined", []):
        return False
    return _question_key(fact) in load_questions()


def plan_next(results: list[Result], profile: dict) -> Plan:
    schemes = {s["id"]: s for s in load_schemes()["schemes"]}
    questions = load_questions()
    asked = len(profile.get("asked", []))
    undecided = [r for r in results if r.status == "undecided" and r.missing_facts]
    blocked = set(profile.get("declined", [])) | UNANSWERABLE
    scores: dict[str, float] = {}
    unlocks: dict[str, set[str]] = {}
    for r in undecided:
        askable = [f for f in r.missing_facts if _askable(f, profile)]
        if not askable:
            continue
        # A sensitive gate (e.g. "anyone with a 40% disability certificate?") decides the scheme
        # before its other facts matter, so only the gate gets credit while it is unanswered.
        gates = [f for f in askable if questions.get(_question_key(f), {}).get("sensitive")]
        if gates:
            askable = gates
        value = schemes[r.scheme_id]["rank_value_inr"]
        w = 1 + min(value / 10000, 2)
        # A scheme with a declined ("don't know") or unanswerable fact can no longer be confirmed;
        # asking its other facts can only rule it out, so it gets a quarter of the credit.
        if r.missing_facts & blocked:
            w *= 0.25
        for f in askable:
            scores[f] = scores.get(f, 0.0) + w / len(r.missing_facts)
            unlocks.setdefault(f, set()).add(r.scheme_id)
    # Phase facts (village/town, then the member list) are always asked first while unknown,
    # because they gate the member schemes that can't be evaluated yet (docs: M05 order constraints).
    if any(not r.missing_facts.isdisjoint({"household.members_listed"}) for r in results):
        for f, q in questions.items():
            if q.get("phase") in (1, 2) and _askable(f, profile):
                known = resolve(profile, f, None)[0] is not UNKNOWN if f != "household.members_listed" else profile.get("members_listed")
                if not known:
                    scores.setdefault(f, 0.1)
                    unlocks.setdefault(f, set()).add("member schemes")
    if not scores or asked >= MAX_QUESTIONS:
        reason = "question limit reached" if asked >= MAX_QUESTIONS else "every answerable scheme is decided"
        return Plan("results", None, 0, reason, [])

    def adjusted(f: str) -> float:
        q = questions.get(_question_key(f), {})
        score = scores[f]
        if q.get("sensitive"):
            score *= 0.5
        return score

    phase1 = [f for f in scores if questions.get(_question_key(f), {}).get("phase") == 1]
    phase2 = [f for f in scores if questions.get(_question_key(f), {}).get("phase") == 2]
    non_sensitive = [f for f in scores if not questions.get(_question_key(f), {}).get("sensitive")]
    pool = phase1 or phase2 or non_sensitive or list(scores)
    ranked = sorted(pool, key=lambda f: (-adjusted(f), f))
    best = ranked[0]
    reason = f"decides {len(unlocks[best])} scheme(s): {', '.join(sorted(unlocks[best]))}"
    remaining = min(len(scores), MAX_QUESTIONS - asked)
    cands = sorted(((f, round(adjusted(f), 3)) for f in scores), key=lambda x: -x[1])[:6]
    return Plan("ask", best, remaining, reason, cands)


# ---------------------------------------------------------------------------
# Ranking: value + certainty, whole family, top 3–5


@dataclass
class Ranked:
    result: Result
    scheme: dict
    score: float
    rank: int | None = None
    conflict_notes: list[str] = field(default_factory=list)


def rank(results: list[Result]) -> tuple[list[Ranked], list[Ranked]]:
    """Return (top, others). Rules, in order:

    1. eligible before "check needed" (undecided); not-eligible results are dropped.
    2. higher yearly rupee value first (insurance/health cover counted at 1%).
    3. fewer documents first; then the scheme file order (stable).
    A person can hold only one scheme per `group` (e.g. one UP pension): the best one stays,
    the alternatives move to "others" with a note.
    """
    data = load_schemes()
    schemes = {s["id"]: s for s in data["schemes"]}
    order = {s["id"]: i for i, s in enumerate(data["schemes"])}
    items: list[Ranked] = []
    gates = {"household.disabled_member", "household.maternity_member"}
    for r in results:
        if r.status == "not_eligible":
            continue
        if r.status == "undecided" and r.member_id is None and r.missing_facts == {"household.members_listed"}:
            continue
        if r.status == "undecided" and r.missing_facts & gates:
            continue  # never asked (question limit): covered by one note instead of a card per person
        s = schemes[r.scheme_id]
        certainty = 2 if r.status == "eligible" else 1
        score = certainty * 1_000_000 + s["rank_value_inr"] - 10 * len(s["documents_hi"])
        items.append(Ranked(r, s, score))
    items.sort(key=lambda x: (-x.score, order[x.result.scheme_id], x.result.member_id or ""))

    # one scheme per group per person
    kept: list[Ranked] = []
    moved: list[Ranked] = []
    taken: dict[tuple[str, str], Ranked] = {}
    for it in items:
        g = it.scheme.get("group")
        if g and it.result.member_id:
            key = (g, it.result.member_id)
            if key in taken:
                winner = taken[key]
                it.conflict_notes.append(f"इसकी जगह '{winner.scheme['name_hi']}' ऊपर दिखाई गई है — एक व्यक्ति को इनमें से एक ही पेंशन मिलती है।")
                winner.conflict_notes.append(f"विकल्प: '{it.scheme['name_hi']}' — दोनों एक साथ नहीं मिलतीं।")
                moved.append(it)
                continue
            taken[key] = it
        kept.append(it)

    eligible = [k for k in kept if k.result.status == "eligible"]
    check = [k for k in kept if k.result.status != "eligible"]
    top = eligible[:5]
    if len(top) < 3:
        top += check[: 3 - len(top)]
    for i, t in enumerate(top, 1):
        t.rank = i
    others = [k for k in kept if k not in top] + moved
    others.sort(key=lambda x: (-x.score, order[x.result.scheme_id]))
    return top, others
