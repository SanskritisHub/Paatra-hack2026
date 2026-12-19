"""Conversation orchestrator, shared by the web app and WhatsApp.

States: AWAIT_CONSENT -> PROFILING -> RESULTS. Global commands in any state:
DELETE / मिटाओ, RESTART / नया, HELP / मदद.
"""

from __future__ import annotations

import copy
import re
import uuid
from typing import Any

from app.paatra import rules, store
from app.paatra.ops import log_event, now_ist
from app.paatra.rules import (
    RELATION_HI,
    evaluate,
    load_questions,
    load_schemes,
    plan_next,
    rank,
    who_en,
    who_hi,
)
from app.paatra.speech import cached_tts, private_tts, safe_tts
from app.paatra.understand import (
    DECLINE,
    llm_match_option,
    match_members_multi,
    match_option,
    norm,
    parse_members,
    unsure_kind,
)

NOTICE_VERSION = "v1"
MULTI_DONT_KNOW = {"value": "dont_know", "label_hi": "पता नहीं", "label_en": "Don't know"}
DONT_KNOW_OPTION = MULTI_DONT_KNOW  # added to every yes/no question, so nobody has to guess
# "ठीक है" / "OK" agree as clearly as "हाँ" does; "सहमत हूँ" is the button's own wording.
CONSENT_AGREE = {"ठीक है", "ठीक", "ठीक है जी", "जी ठीक है", "ok", "okay", "ओके", "सहमत", "सहमत हूँ",
                 "मैं सहमत हूँ", "मंज़ूर", "मंज़ूर है", "agree", "i agree"}
SEX_HI = {"F": "महिला", "M": "पुरुष"}

CONSENT_HI = (
    "नमस्ते! मैं पात्र हूँ। कुछ आसान सवालों से मैं बताऊँगा कि आपके परिवार को कौन-सी सरकारी योजनाएँ मिल सकती हैं, "
    "क्यों, और कौन-से कागज़ चाहिए।\n\n"
    "• हम नाम, आधार नंबर या पता नहीं माँगते — सिर्फ़ रिश्ता, उम्र और हाँ/नहीं वाले जवाब।\n"
    "• जवाब ताले में (एन्क्रिप्टेड) रखे जाते हैं और 60 दिन में अपने-आप मिट जाते हैं।\n"
    "• आवाज़ की रिकॉर्डिंग सेव नहीं होती।\n"
    "• कभी भी 'मिटाओ' लिखकर सब कुछ तुरंत मिटा सकते हैं।\n\n"
    "क्या आप सहमत हैं?"
)
CONSENT_EN = (
    "Hello! I'm Paatra. A few simple questions, and I'll tell you which government schemes your family "
    "appears eligible for, why, and which documents to bring. No names, Aadhaar or address — only relation, "
    "age and yes/no answers. Answers are encrypted and auto-deleted after 60 days; voice recordings are never "
    "saved. Type 'DELETE' any time to erase everything. Do you agree?"
)
CONSENT_OPTIONS = [
    {"value": "agree", "label_hi": "हाँ, सहमत हूँ", "label_en": "Yes, I agree"},
    {"value": "decline", "label_hi": "नहीं", "label_en": "No"},
]
DISCLAIMER_HI = "आप पात्र लगते हैं — अंतिम फ़ैसला संबंधित विभाग करता है। नियम आधिकारिक स्रोतों से लिए गए हैं; दूसरी जाँच अभी बाकी है।"
DISCLAIMER_EN = "You appear eligible — the department makes the final decision. Rules are from official sources; a second check is pending."

COMMANDS = {
    "delete": {"delete", "मिटाओ", "मिटा दो", "डिलीट"},
    "restart": {"restart", "नया", "फिर से", "शुरू"},
    "help": {"help", "मदद"},
    "back": {"back", "undo", "वापस", "वापिस", "पीछे", "पिछला सवाल", "पिछला जवाब बदलें"},
}
UNDO_KEEP = 20  # answers that can be taken back, newest last


def new_session(channel: str) -> dict[str, Any]:
    return {
        "state": "AWAIT_CONSENT", "channel": channel, "pending": None, "messages": [],
        "profile": {"household": {"state": "UP"}, "members": [], "members_listed": False,
                    "asked": [], "declined": []},
        "created": now_ist().isoformat(),
    }


def _msg(role: str, text_hi: str, text_en: str | None = None, audio_id: str | None = None) -> dict:
    return {"id": uuid.uuid4().hex[:10], "role": role, "text_hi": text_hi, "text_en": text_en,
            "audio_url": f"/api/v1/paatra/audio/{audio_id}" if audio_id else None,
            "at": now_ist().isoformat(timespec="seconds")}


# ---------------------------------------------------------------------------
# Questions


def _member(profile: dict, mid: str) -> dict:
    return next(m for m in profile["members"] if m["id"] == mid)


def question_for(fact: str, profile: dict) -> dict:
    """Build {text_hi, text_en, input} for a planner fact."""
    qb = load_questions()
    key = rules._question_key(fact)
    q = qb[key]
    who, who_e = "", ""
    if fact.startswith("member:"):
        m = _member(profile, fact.removeprefix("member:").split(".", 1)[0])
        who, who_e = who_hi(m), who_en(m)
    if key == "member.mksy_event":
        stage = rules.mksy_stage(m["age"])
        text_hi, text_en = q["stage_text"][stage]["hi"], q["stage_text"][stage]["en"]
    else:
        text_hi, text_en = q["text_hi"], q["text_en"]
    text_hi = text_hi.replace("{who}", who)
    text_en = text_en.replace("{who_en}", who_e).replace("{who}", who_e)
    if q.get("sensitive"):
        text_hi = f"{text_hi}\n({q['reason_hi']})"

    if q["kind"] == "members":
        rel = [{"value": r, "label_hi": RELATION_HI[r], "label_en": r.replace("_", "-"),
                "default_sex": rules.DEFAULT_SEX.get(r)} for r in RELATION_HI]
        inp = {"kind": "members", "relations": rel}
    elif q["kind"] == "member_choice":
        ms = profile["members"]
        if q.get("member_filter") == "adult":
            ms = [m for m in ms if m["age"] >= 18]
        elif q.get("member_filter") == "woman_childbearing":
            ms = [m for m in ms if m["sex"] == "F" and 15 <= m["age"] <= 49]
        opts = [{"value": "none", "label_hi": q["none_label_hi"], "label_en": q["none_label_en"]}]
        opts += [{"value": m["id"], "label_hi": who_hi(m), "label_en": who_en(m)} for m in ms]
        opts.append({"value": DECLINE, "label_hi": "बताना नहीं चाहते", "label_en": "Prefer not to say"})
        inp = {"kind": "buttons", "options": opts, "allow_voice": True, "allow_text": True}
    elif q["kind"] == "member_multi":
        ms = profile["members"]
        if q.get("member_filter") == "adult":
            ms = [m for m in ms if m["age"] >= 18]
        opts = [{"value": m["id"], "label_hi": who_hi(m), "label_en": who_en(m)} for m in ms]
        inp = {"kind": "multi", "options": opts, "exclusive": [MULTI_DONT_KNOW],
               "allow_voice": True, "allow_text": True}
    else:
        opts = [{k: o[k] for k in ("value", "label_hi", "label_en")} for o in q["options"]]
        if {o["value"] for o in opts} == {"true", "false"}:
            opts.append(dict(DONT_KNOW_OPTION))
        inp = {"kind": "buttons", "options": opts, "allow_voice": True, "allow_text": True}
    return {"text_hi": text_hi, "text_en": text_en, "input": inp}


# ---------------------------------------------------------------------------
# Applying answers


def _apply(session: dict, fact: str, value: Any) -> None:
    p = session["profile"]
    if value == DECLINE or value == "dont_know":
        p["declined"].append(fact)
        p["asked"].append(fact)
        return
    if isinstance(value, str) and value in ("true", "false"):
        value = value == "true"
    if fact == "household.members_listed":
        p["members"] = [{"id": f"m{i}", "relation": m["relation"], "age": int(m["age"]), "sex": m["sex"]}
                        for i, m in enumerate(value, 1)]
        p["members_listed"] = True
    elif fact.startswith("household."):
        name = fact.split(".", 1)[1]
        if name == "lpg" and isinstance(value, str):
            value = value == "true"
        p["household"][name] = value
    else:
        mid, name = fact.removeprefix("member:").split(".", 1)
        _member(p, mid)[name] = value
    p["asked"].append(fact)


def _interpret(session: dict, inbound: dict) -> tuple[Any, str | None]:
    """Return (value, user_echo_text). value None = not understood."""
    fact = session["pending"]
    q = question_for(fact, session["profile"])
    kind = inbound.get("kind")
    if q["input"]["kind"] == "members":
        if kind == "members":
            ms = inbound.get("members") or []
            echo = ", ".join(f"{RELATION_HI.get(m['relation'], m['relation'])} {m['age']}" for m in ms)
            return (ms if 1 <= len(ms) <= 15 else None), echo
        text = inbound.get("text") or ""
        ms = parse_members(text)
        return (ms if 1 <= len(ms) <= 15 else None), text
    if q["input"]["kind"] == "multi":
        return _interpret_multi(session["profile"], q["input"], inbound)
    options = q["input"]["options"]
    if kind == "button":
        v = inbound.get("value")
        label = next((o["label_hi"] for o in options if o["value"] == v), None)
        return (v if label else None), label
    if kind == "number":
        return None, str(inbound.get("value"))
    text = inbound.get("text") or ""
    v = match_option(text, options)
    if v is None and not unsure_kind(text):  # "पता नहीं" with no such button: ask again, never let the LLM guess
        note = load_questions()[rules._question_key(fact)].get("llm_note")
        v = llm_match_option(q["text_hi"], options, text, note)
    return v, text


def _retry_hint(fact: str) -> tuple[str, str] | None:
    """A question's own explanation for when an answer didn't fit, e.g. a district name for "village or town?"."""
    q = load_questions()[rules._question_key(fact)]
    return (q["retry_hi"], q["retry_en"]) if q.get("retry_hi") else None


def _interpret_multi(profile: dict, inp: dict, inbound: dict) -> tuple[Any, str | None]:
    """'Who-all' questions: a list of member ids, or 'dont_know'."""
    labels = {o["value"]: o["label_hi"] for o in inp["options"] + inp["exclusive"]}
    if inbound.get("kind") == "button":
        raw = [v for v in str(inbound.get("value") or "").split(",") if v]
        if raw == [MULTI_DONT_KNOW["value"]]:
            return MULTI_DONT_KNOW["value"], MULTI_DONT_KNOW["label_hi"]
        ids = {o["value"] for o in inp["options"]}
        if not raw or any(v not in ids for v in raw):
            return None, None
        picked: Any = list(dict.fromkeys(raw))
        return picked, ", ".join(labels[v] for v in picked)
    text = inbound.get("text") or ""
    # A list of ids, "dont_know", or None (not understood, so the question is asked again).
    return match_members_multi(text, inp["options"], inp["exclusive"], profile["members"]), text


def interpret_consent(text: str) -> str | None:
    """'agree', 'decline' or None from a typed or spoken yes/no."""
    if norm(text) in {norm(w) for w in CONSENT_AGREE}:
        return "agree"
    v = match_option(text, [{"value": "agree", "label_hi": "हाँ", "label_en": "yes"},
                            {"value": "decline", "label_hi": "नहीं", "label_en": "no"}])
    if text and not v:
        v = {"true": "agree", "false": "decline"}.get(match_option(text, [
            {"value": "true", "label_hi": "हाँ", "label_en": "yes"}, {"value": "false", "label_hi": "नहीं", "label_en": "no"}]) or "")
    return v if v in ("agree", "decline") else None


def keyterms_for(session: dict) -> list[str]:
    """Words the current question expects, sent to speech-to-text to bias recognition toward them."""
    if session.get("state") == "AWAIT_CONSENT":
        return ["हाँ", "नहीं", "सहमत", "मिटाओ"]
    fact = session.get("pending")
    if session.get("state") != "PROFILING" or not fact:
        return []
    inp = question_for(fact, session["profile"])["input"]
    if inp["kind"] == "members":
        terms = [r["label_hi"] for r in inp["relations"]] + ["मैं", "साल", "महीने", "महिला", "पुरुष"]
    else:
        # "सास (67 वर्ष)" -> "सास"; "शहर / कस्बा" -> "शहर", "कस्बा"; "हाँ — 2019 के बाद खरीदी" -> "हाँ"
        terms = [p.strip() for o in inp.get("options", []) + inp.get("exclusive", [])
                 for p in re.split(r"[(—]", o["label_hi"])[0].split("/")]
        terms += ["हाँ", "नहीं"]
    return list(dict.fromkeys(t.strip() for t in terms if t.strip()))[:50]


def preview(session: dict, transcript: str) -> dict:
    """What a spoken answer would fill in for the current question, WITHOUT applying it.

    The person sees it filled in, can correct it by tapping, editing or speaking again, and then sends it.
    """
    if session.get("state") == "AWAIT_CONSENT":
        v = interpret_consent(transcript)
        return {"kind": "consent", "value": v} if v else {"kind": "consent"}
    fact = session.get("pending")
    if session.get("state") != "PROFILING" or not fact:
        return {"kind": "none"}
    kind = question_for(fact, session["profile"])["input"]["kind"]
    value, _ = _interpret(session, {"kind": "text", "text": transcript})
    if value is None:
        hint = _retry_hint(fact)
        return {"kind": kind, "hint_hi": hint[0], "hint_en": hint[1]} if hint else {"kind": kind}
    if kind == "members":
        # An unknown sex for "you" is left blank, so the person picks it instead of us guessing.
        return {"kind": kind, "members": [
            {"relation": m["relation"], "age": m["age"],
             "sex": None if m["relation"] == "self" and m["sex"] in (None, "O") else m["sex"]} for m in value]}
    if kind == "multi" and isinstance(value, list):
        return {"kind": kind, "values": value}
    return {"kind": kind, "value": value}


def _family_readback(profile: dict) -> tuple[str, str]:
    """Say back who we understood, so a mistake in a typed or spoken family list can be caught."""
    parts_hi, parts_en = [], []
    for m in profile["members"]:
        sex = SEX_HI.get(m["sex"]) if m["relation"] == "self" else None
        parts_hi.append(f"{RELATION_HI.get(m['relation'], 'सदस्य')} ({m['age']} वर्ष{', ' + sex if sex else ''})")
        parts_en.append(who_en(m))
    return ("समझ गया — परिवार में: " + ", ".join(parts_hi) + "। कुछ गलत हो तो 'वापस' लिखकर फिर से बताइए।",
            "Understood — family: " + ", ".join(parts_en) + ". If anything is wrong, type 'BACK' and tell us again.")


# ---------------------------------------------------------------------------
# Results


def _cond_hi(t: rules.TraceItem) -> str | None:
    a, v, op = t.actual, t.value, t.op
    f = t.fact
    if f == "member.age":
        bound = {">=": f"{v} वर्ष या अधिक", "<=": f"{v} वर्ष तक", ">": f"{v} वर्ष से अधिक", "<": f"{v} वर्ष से कम"}[op]
        return f"उम्र {a} वर्ष (शर्त: {bound})"
    if f == "household.income":
        return f"परिवार की सालाना आय ₹{a[0]:,}–₹{a[1]:,} (सीमा: ₹{v:,} {'तक' if op == '<=' else 'से कम'})"
    labels = {
        "household.area": {"rural": "गाँव में रहते हैं", "urban": "शहर में रहते हैं"}.get(a, ""),
        "member.sex": "महिला" if a == "F" else None,
        "member.widowed": "विधवा",
        "member.receives_pension": "अभी कोई दूसरी पेंशन नहीं",
        "member.has_bank_account": "बैंक/डाकघर खाता है",
        "member.ever_paid_income_tax": "कभी आयकर नहीं भरा",
        "household.land": "परिवार के नाम पर खेती की ज़मीन है",
        "household.pmkisan_excluded": "परिवार में कोई बाहर रखे गए वर्ग (सरकारी कर्मचारी, ₹10,000+ पेंशन, आयकर आदि) में नहीं",
        "household.income_tax": "पिछले साल परिवार में किसी ने आयकर नहीं भरा",
        "household.has_adult_woman": "परिवार में वयस्क महिला है",
        "household.lpg": "अभी कोई LPG/PNG कनेक्शन नहीं",
        "household.pmuy_deprivation_any": "वंचन घोषणा की कोई शर्त लागू नहीं",
        "member.relation": "परिवार की बेटी",
        "member.mksy_event": "इस चरण की शर्त पूरी है",
        "household.num_children": f"परिवार में {a} बच्चे (अधिकतम 2)",
        "member.maternity": "गर्भवती / 1 साल से छोटे बच्चे की माँ",
        "member.child_order": {"first": "पहला बच्चा", "second_girl": "दूसरी संतान बेटी", "second_unknown": "दूसरी संतान"}.get(a),
        "member.govt_regular_employee": "सरकारी नियमित कर्मचारी नहीं",
        "member.disability_40": "40% या अधिक दिव्यांगता",
        "household.in_pmjay_list": "सूची में नाम",
    }
    return labels.get(f) or None


def _missing_hi(fact: str, profile: dict) -> str:
    key = rules._question_key(fact)
    q = load_questions().get(key)
    if fact == "household.in_pmjay_list":
        return ""
    if q:
        return "जानकारी बाकी: " + question_for(fact, profile)["text_hi"].split("\n")[0]
    return f"जानकारी बाकी: {fact}"


def _item(r: rules.Ranked, profile: dict) -> dict:
    s, res = r.scheme, r.result
    m = _member(profile, res.member_id) if res.member_id else None
    why = []
    if res.status == "eligible":
        why = [c for c in (_cond_hi(t) for t in res.trace if t.result is rules.Tri.TRUE) if c]
        why = list(dict.fromkeys(why))
    else:
        why = [x for x in (_missing_hi(f, profile) for f in sorted(res.missing_facts)) if x]
    actions = list(res.borderline_actions) + list(s.get("actions_hi") or [])
    return {
        "scheme_id": s["id"], "name_hi": s["name_hi"], "name_en": s["name_en"], "level": s["level"],
        "member": ({"id": m["id"], "relation": m["relation"], "relation_hi": RELATION_HI[m["relation"]], "age": m["age"]}
                   if m else None),
        "status": res.status, "rank": r.rank, "priority_score": round(r.score, 1),
        "benefit_hi": s["benefit_hi"], "benefit_en": s["benefit_en"],
        "annual_value_inr": s["rank_value_inr"], "why_hi": why, "documents_hi": s["documents_hi"],
        "how_to_apply_hi": s["how_to_apply_hi"], "actions_hi": actions,
        "conflicts_hi": list(dict.fromkeys(list(s.get("conflicts_hi") or []) + r.conflict_notes)),
        "source_url": s["source_url"], "source_title": s["source_title"], "last_checked": s["last_checked"],
        "verification": "two_person_checked" if s.get("checked_by") else "single_check_pending_second",
    }


def build_results(profile: dict, with_audio: bool = True) -> dict:
    res = evaluate(profile)
    top, others = rank(res)
    schemes = {s["id"]: s for s in load_schemes()["schemes"]}
    upcoming = []
    for r in res:
        if r.upcoming_years and r.member_id:
            m = _member(profile, r.member_id)
            s = schemes[r.scheme_id]
            upcoming.append({"scheme_id": s["id"], "name_hi": s["name_hi"], "name_en": s["name_en"],
                             "member": {"id": m["id"], "relation": m["relation"],
                                        "relation_hi": RELATION_HI[m["relation"]], "age": m["age"]},
                             "years": r.upcoming_years, "condition_hi": r.upcoming_condition_hi})
    top_items = [_item(t, profile) for t in top]
    summary = summary_text(top_items)
    disclaimer_hi, disclaimer_en = DISCLAIMER_HI, DISCLAIMER_EN
    hh = profile["household"]
    if hh.get("disabled_member") is None or hh.get("maternity_member") is None:
        disclaimer_hi += " अगर परिवार में कोई 40%+ दिव्यांग या गर्भवती/नवजात की माँ है, तो 'नया' लिखकर फिर बताइए — दिव्यांग पेंशन या मातृ वंदना योजना भी मिल सकती है।"
        disclaimer_en += " If someone has a 40%+ disability or is pregnant/a new mother, restart and tell us: the disability pension or PMMVY may also apply."
    audio = safe_tts(private_tts, summary) if with_audio else None
    log_event("results", result_count=len(top_items), state="RESULTS")
    return {
        "top": top_items, "others": [_item(o, profile) for o in others], "upcoming": upcoming,
        "not_eligible_count": sum(1 for r in res if r.status == "not_eligible"),
        "rules_version": load_schemes()["rules_version"],
        "disclaimer_hi": disclaimer_hi, "disclaimer_en": disclaimer_en,
        "summary_audio_url": f"/api/v1/paatra/audio/{audio}" if audio else None,
        "_summary_hi": summary,
    }


def summary_text(top: list[dict]) -> str:
    if not top:
        return "अभी आपके दिए जवाबों से कोई योजना पक्की नहीं हुई। नज़दीकी CSC पर पूछें।"
    lines = [f"आपके परिवार के लिए {len(top)} मुख्य योजनाएँ:"]
    for t in top:
        who = f"{t['member']['relation_hi']} ({t['member']['age']} वर्ष)" if t["member"] else "पूरा परिवार"
        tag = "" if t["status"] == "eligible" else " — जाँच ज़रूरी"
        lines.append(f"{t['rank']}. {t['name_hi']} — {who}{tag}")
    lines.append("आप पात्र लगते हैं; अंतिम फ़ैसला विभाग करता है।")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Turn handling


def _command(text: str | None) -> str | None:
    if not text:
        return None
    t = norm(text)
    for cmd, words in COMMANDS.items():
        if t in words:
            return cmd
    return None


def _unknown_self_sex(profile: dict) -> str | None:
    """'member:m1.sex' when a typed or spoken family list left the respondent's sex unknown ("मैं 34"):
    asked before any scheme question, because some schemes are only for women. Asked once."""
    for m in profile.get("members", []):
        fact = f"member:{m['id']}.sex"
        if m["relation"] == "self" and m.get("sex") is None and fact not in profile["asked"]:
            return fact
    return None


def _ask_next(session: dict, out: list[dict], with_audio: bool) -> dict:
    p = session["profile"]
    plan = plan_next(evaluate(p), p)
    sex_fact = _unknown_self_sex(p)
    if sex_fact:
        plan = rules.Plan("ask", sex_fact, plan.remaining_estimate + 1,
                          "respondent's sex unknown; some schemes are only for women", [])
    session["last_plan"] = {"fact": plan.fact, "reason": plan.reason,
                            "candidates": [{"fact": f, "score": s} for f, s in plan.candidates]}
    if plan.kind == "results":
        session["state"] = "RESULTS"
        session["pending"] = None
        results = build_results(p, with_audio)
        session["results"] = {k: v for k, v in results.items() if k != "summary_audio_url"}
        out.append(_msg("bot", results.pop("_summary_hi"), "Here are the top schemes for your family.",
                        audio_id=(results["summary_audio_url"] or "").rsplit("/", 1)[-1] or None))
        session["results_live"] = results
        return {"kind": "none"}
    session["pending"] = plan.fact
    q = question_for(plan.fact, p)
    audio = safe_tts(cached_tts, q["text_hi"]) if with_audio else None
    out.append(_msg("bot", q["text_hi"], q["text_en"], audio))
    session["remaining"] = plan.remaining_estimate
    log_event("question", fact=plan.fact.split(".")[0] + "." + plan.fact.split(".")[-1],
              question_no=len(p["asked"]) + 1, state="PROFILING")
    return q["input"]


def start(session: dict, with_audio: bool = True) -> tuple[list[dict], dict]:
    """First contact or resume. Returns (new messages, input spec)."""
    out: list[dict] = []
    if session["state"] == "AWAIT_CONSENT":
        audio = safe_tts(cached_tts, CONSENT_HI) if with_audio else None
        out.append(_msg("bot", CONSENT_HI, CONSENT_EN, audio))
        return out, {"kind": "consent", "options": CONSENT_OPTIONS}
    if session["state"] == "RESULTS":
        return out, {"kind": "none"}
    return out, question_for(session["pending"], session["profile"])["input"] if session.get("pending") else _ask_next(session, out, with_audio)


def _undo(session: dict, with_audio: bool) -> tuple[list[dict], dict]:
    """'वापस': take back the last answer and ask that question again. Works again and again, one answer
    at a time, and from the results too. The family and "who-all" answers come back pre-filled."""
    history = session.get("history") or []
    if session.get("state") not in ("PROFILING", "RESULTS") or not history:
        out = [_msg("bot", "अभी बदलने के लिए कोई पिछला जवाब नहीं है।", "There is no earlier answer to change yet.")]
        if session.get("state") == "PROFILING" and session.get("pending"):
            q = question_for(session["pending"], session["profile"])
            out.append(_msg("bot", q["text_hi"], q["text_en"]))
            return out, q["input"]
        if session.get("state") == "AWAIT_CONSENT":
            return out, {"kind": "consent", "options": CONSENT_OPTIONS}
        return out, {"kind": "none"}
    last = history.pop()
    session["history"] = history
    if last.get("kind") == "doc_age":  # undo "use the document's age": the old age, then the rules again
        session.update(profile=last["profile"], pending=None, state="PROFILING", retry=0)
        session.pop("results", None)
        session.pop("results_live", None)
        out = [_msg("bot", "ठीक है, उम्र पहले जैसी कर दी।", "Okay, the age is back to what you told us.")]
        log_event("undo", fact="doc_age", question_no=len(session["profile"]["asked"]) + 1, state="PROFILING")
        return out, _ask_next(session, out, with_audio)
    session.update(profile=last["profile"], pending=last["fact"], state="PROFILING", retry=0,
                   remaining=last.get("remaining") or session.get("remaining"))
    session.pop("results", None)
    session.pop("results_live", None)
    session["last_plan"] = {"fact": last["fact"], "reason": "went back to change this answer", "candidates": []}
    q = question_for(last["fact"], session["profile"])
    was = f" (आपने कहा था: “{last['echo']}”)" if last.get("echo") else ""
    out = [_msg("bot", f"ठीक है, आपका पिछला जवाब हटा दिया{was}। अब सही जवाब दीजिए:",
                "Okay, your last answer was removed. Please answer again:"),
           _msg("bot", q["text_hi"], q["text_en"], safe_tts(cached_tts, q["text_hi"]) if with_audio else None)]
    inp = dict(q["input"])
    prev = last.get("value")
    if inp["kind"] == "members" and isinstance(prev, list):
        inp["previous"] = {"members": [{"relation": m["relation"], "age": m["age"], "sex": m.get("sex")} for m in prev]}
    elif inp["kind"] == "multi" and isinstance(prev, list):
        inp["previous"] = {"values": prev}
    log_event("undo", fact=rules._question_key(last["fact"]), question_no=len(session["profile"]["asked"]) + 1,
              state="PROFILING")
    return out, inp


def handle(session: dict, inbound: dict, user_key: str, with_audio: bool = True) -> tuple[list[dict], dict]:
    """Apply one user turn. Returns (new messages incl. user echo, input spec)."""
    out: list[dict] = []
    text = inbound.get("text")
    cmd = _command(text) or _command(inbound.get("value") if inbound.get("kind") == "button" else None)
    if cmd == "delete":
        store.delete(user_key)
        session.clear()
        session.update(new_session("deleted"))
        session["state"] = "DELETED"
        out.append(_msg("bot", "आपकी सारी जानकारी मिटा दी गई है। फिर से शुरू करने के लिए कुछ भी लिखें।",
                        "All your data has been deleted. Send anything to start again."))
        return out, {"kind": "none"}
    if cmd == "restart":
        channel = session.get("channel", "web")
        phone = session.get("phone")
        session.clear()
        session.update(new_session(channel))
        if phone:
            session["phone"] = phone
        m, inp = start(session, with_audio)
        return m, inp
    if cmd == "back":
        return _undo(session, with_audio)
    if cmd == "help":
        out.append(_msg("bot", "मदद: जवाब बटन दबाकर, लिखकर या बोलकर दें। 'वापस' = पिछला जवाब बदलें, "
                               "'नया' = फिर से शुरू, 'मिटाओ' = सब मिटाएँ।",
                        "Help: answer by tapping, typing or speaking. 'BACK' changes your last answer, "
                        "'RESTART' starts over, 'DELETE' erases everything."))
        if session.get("pending"):
            q = question_for(session["pending"], session["profile"])
            out.append(_msg("bot", q["text_hi"], q["text_en"]))
            return out, q["input"]
        return out, {"kind": "none"}

    if session["state"] in ("DELETED",):
        session.update(new_session(session.get("channel", "web")))
        return start(session, with_audio)

    if session["state"] == "AWAIT_CONSENT":
        v = inbound.get("value") if inbound.get("kind") == "button" else interpret_consent(text or "")
        label = {"agree": "हाँ, सहमत हूँ", "decline": "नहीं"}.get(v or "", text or "")
        out.append(_msg("user", label))
        if v == "agree":
            session["state"] = "PROFILING"
            session["consent_at"] = now_ist().isoformat()
            store.log_consent(user_key, "given")
            inp = _ask_next(session, out, with_audio)
            return out, inp
        if v == "decline":
            out.append(_msg("bot", "ठीक है। हमने कुछ भी सेव नहीं किया। जब चाहें 'नमस्ते' लिखकर फिर शुरू करें।",
                            "Okay. Nothing was saved. Say hello any time to start."))
            session["state"] = "DELETED"
            return out, {"kind": "none"}
        out.append(_msg("bot", "कृपया 'हाँ' या 'नहीं' चुनें।", "Please choose yes or no."))
        return out, {"kind": "consent", "options": CONSENT_OPTIONS}

    if session["state"] == "RESULTS":
        out.append(_msg("user", text or str(inbound.get("value", ""))))
        out.append(_msg("bot", "आपके नतीजे ऊपर हैं। आख़िरी जवाब बदलना हो तो 'वापस' लिखें, सब नए सिरे से बताना हो तो 'नया'।",
                        "Your results are above. Type 'BACK' to change your last answer, or 'RESTART' to start over."))
        return out, {"kind": "none"}

    # PROFILING
    value, echo = _interpret(session, inbound)
    if echo:
        out.append(_msg("user", echo))
    if value is None:
        tries = session.get("retry", 0) + 1
        session["retry"] = tries
        q = question_for(session["pending"], session["profile"])
        hint = _retry_hint(session["pending"])
        if tries >= 2 and q["input"]["kind"] in ("buttons", "multi"):
            out.append(_msg("bot", "माफ़ कीजिए, समझ नहीं पाया। कृपया नीचे से एक बटन चुनें।",
                            "Sorry, I didn't get that. Please pick one of the buttons below."))
        elif hint:
            out.append(_msg("bot", "माफ़ कीजिए, समझ नहीं पाया। " + hint[0], "Sorry, I didn't get that. " + hint[1]))
        else:
            out.append(_msg("bot", "माफ़ कीजिए, समझ नहीं पाया। एक बार फिर बताइए।\n" + q["text_hi"],
                            "Sorry, I didn't get that. Please answer again."))
        return out, q["input"]
    session["retry"] = 0
    fact = session["pending"]
    # Keep what the answers were before this one, so 'वापस' can take it back (also after the results).
    undo = {"fact": fact, "profile": copy.deepcopy(session["profile"]), "remaining": session.get("remaining"),
            "echo": echo, "value": value}
    session["history"] = (session.get("history", []) + [undo])[-UNDO_KEEP:]
    _apply(session, fact, value)
    if fact == "household.members_listed" and inbound.get("kind") != "members":
        out.append(_msg("bot", *_family_readback(session["profile"])))
    inp = _ask_next(session, out, with_audio)
    return out, inp


def use_document_age(session: dict, member_id: str, age: int, with_audio: bool = True) -> tuple[list[dict], dict]:
    """The family accepts the age on a checked document: change that person's age and run the rules again.
    A new age can open a scheme (60 for the pension), so this may ask more questions before the results.
    'वापस' puts the old age back."""
    p = session["profile"]
    m = _member(p, member_id)
    old = m["age"]
    undo = {"fact": "household.members_listed", "profile": copy.deepcopy(p), "remaining": session.get("remaining"),
            "echo": None, "value": member_id, "kind": "doc_age"}
    session["history"] = (session.get("history", []) + [undo])[-UNDO_KEEP:]
    m["age"] = age
    session.update(state="PROFILING", pending=None, retry=0)
    session.pop("results", None)
    session.pop("results_live", None)
    session.pop("results_sent", None)
    out = [_msg("bot", f"ठीक है — {RELATION_HI.get(m['relation'], 'सदस्य')} की उम्र दस्तावेज़ के अनुसार {age} वर्ष कर दी "
                       f"(पहले {old})। अब योजनाएँ फिर से जाँचीं।",
                f"Okay — the age is now {age} as on the document (was {old}). Schemes checked again.")]
    log_event("doc_age", state="PROFILING")
    return out, _ask_next(session, out, with_audio)


def progress(session: dict) -> dict:
    asked = len(session["profile"]["asked"])
    remaining = 0 if session["state"] == "RESULTS" else session.get("remaining", rules.MAX_QUESTIONS - asked)
    return {"asked": asked, "remaining_estimate": int(remaining), "max_questions": rules.MAX_QUESTIONS}
