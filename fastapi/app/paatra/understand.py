"""Turn a typed or spoken answer into a fact value.

Deterministic first (button numbers, labels, yes/no words, "relation age" pairs). The LLM (Groq) is
used only when that fails, and only to pick one of the offered options or to list family members.
Every LLM answer must quote evidence from the user's own words, or it is rejected.
The LLM never decides eligibility.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache

import httpx

from app.paatra.ops import Timer, log_event, record_cost
from app.paatra.rules import DEFAULT_SEX, RELATION_HI
from app.paatra.settings import settings

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
YES = {"हाँ", "हां", "हा", "हाँजी", "हांजी", "जी", "जीहाँ", "जीहां", "बिल्कुल", "yes", "haan", "han", "ha", "ji", "y"}
NO = {"नहीं", "नही", "ना", "नो", "नहि", "no", "nahi", "nahin", "nai", "n"}

DECLINE = "__decline__"  # "I'd rather not say": the fact stays unknown
# Said instead of an answer. "पता नहीं" contains "नहीं", so these are checked before yes/no words,
# or "don't know" would be saved as "No".
DONT_KNOW_PHRASES = ("पता नहीं", "पता नही", "नहीं पता", "नही पता", "मालूम नहीं", "नहीं मालूम", "पक्का नहीं",
                     "don't know", "dont know", "not sure", "pata nahi", "pata nahin")
DECLINE_PHRASES = ("नहीं बताना", "बताना नहीं", "नहीं बताएँगे", "नहीं बताऊँगा", "नहीं बताऊँगी", "नहीं बता सकते",
                   "नहीं बताते", "prefer not", "rather not")

RELATION_WORDS = {
    "self": ["मैं", "मै", "खुद", "स्वयं", "me", "self"],
    "husband": ["पति", "husband", "pati"],
    "wife": ["पत्नी", "wife", "patni"],
    "son": ["बेटा", "बेटे", "लड़का", "son", "beta"],
    "daughter": ["बेटी", "लड़की", "daughter", "beti"],
    "father": ["पिता", "पिताजी", "बाबूजी", "father", "papa"],
    "mother": ["माँ", "मां", "माता", "mother", "maa"],
    "father_in_law": ["ससुर", "father-in-law", "sasur"],
    "mother_in_law": ["सास", "mother-in-law", "saas", "sas"],
    "daughter_in_law": ["बहू", "बहु", "daughter-in-law", "bahu"],
    "son_in_law": ["दामाद", "son-in-law", "damad"],
    "grandson": ["पोता", "नाती", "grandson", "pota"],
    "granddaughter": ["पोती", "नातिन", "granddaughter", "poti"],
    "brother": ["भाई", "brother", "bhai"],
    "sister": ["बहन", "sister", "behen"],
}


# Spelling variants a transcript or a keyboard may produce for the same word: chandrabindu vs
# anusvara ("गाँव" / "गांव") and the nukta dot ("ज़्यादा" / "ज्यादा", "ड़" / "ड").
FOLD = {0x0901: 0x0902, 0x093C: None}


def fold(text: str) -> str:
    return unicodedata.normalize("NFD", text).translate(FOLD)


def norm(text: str) -> str:
    t = unicodedata.normalize("NFC", fold(text)).translate(DEV_DIGITS).lower()
    t = re.sub(r"[।,.!?;:\"'()\[\]{}]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _soft(text: str) -> str:
    """Like norm() but keeps punctuation, so "नहीं, पता है" (no, I know) is not read as "नहीं पता"."""
    t = unicodedata.normalize("NFC", fold(text)).translate(DEV_DIGITS).lower().replace("’", "'")
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(maxsize=1)
def _unsure_phrases() -> tuple[tuple[str, ...], tuple[str, ...]]:
    return tuple(_soft(p) for p in DECLINE_PHRASES), tuple(_soft(p) for p in DONT_KNOW_PHRASES)


def unsure_kind(text: str) -> str | None:
    """'decline' for "I'd rather not say", 'dont_know' for "I don't know", None for anything else."""
    t = _soft(text)
    decline, dont_know = _unsure_phrases()
    if any(p in t for p in decline):
        return "decline"
    if any(p in t for p in dont_know):
        return "dont_know"
    return None


def label_parts(label: str) -> list[str]:
    """The words a person would say for a button: "शहर / कस्बा" -> ["शहर", "कस्बा"];
    "सास (67 वर्ष)" -> ["सास"]; "हाँ — 2019 के बाद खरीदी" -> ["हाँ"]."""
    base = re.split(r"[(—]", label)[0]
    return [norm(p) for p in base.split("/") if len(norm(p)) >= 2]


def match_option(text: str, options: list[dict]) -> str | None:
    t = norm(text)
    if not t:
        return None
    if re.fullmatch(r"\d{1,2}", t):  # "2" -> second option (WhatsApp numbered list)
        i = int(t) - 1
        return options[i]["value"] if 0 <= i < len(options) else None
    for o in options:
        if t in (norm(o["label_hi"]), norm(o["label_en"]), norm(str(o["value"]))):
            return o["value"]
    unsure = unsure_kind(text)
    if unsure:  # the question's own "don't know" / "prefer not to say" button, or nothing: never a guess
        values = {str(o["value"]) for o in options}
        order = (DECLINE, "dont_know") if unsure == "decline" else ("dont_know", DECLINE)
        return next((v for v in order if v in values), None)
    # A sentence that contains exactly one option's words: "हम गाँव में रहते हैं" -> गाँव.
    padded = f" {t} "
    hits = {o["value"] for o in options if any(f" {p} " in padded for p in label_parts(o["label_hi"]))}
    if len(hits) == 1:
        return hits.pop()
    values = [str(o["value"]) for o in options]
    if set(values) >= {"true", "false"} or set(values) >= {"yes", "no"}:
        words = set(t.replace(" ", "").split()) | set(t.split())
        yes_v = "true" if "true" in values else "yes"
        no_v = "false" if "false" in values else "no"
        if words & NO or any(w in t for w in ("नहीं", "नही")):
            return no_v
        if words & YES or t.startswith(("हाँ", "हां", "जी")):
            return yes_v
    return None


SEX_WORDS = {
    "F": {"महिला", "औरत", "स्त्री", "female", "woman", "aurat", "mahila"},
    "M": {"पुरुष", "आदमी", "मर्द", "male", "man", "aadmi", "purush", "mard"},
}
MONTH_WORDS = {"महीने", "महीना", "माह", "month", "months"}
# Extra ways to say "me", used only to recognise the respondent: "मेरी उम्र 34".
SELF_PHRASES = ["मेरी उम्र", "मेरा उम्र", "मेरी आयु"]


@lru_cache(maxsize=1)
def _member_patterns() -> tuple[dict[str, str], re.Pattern, re.Pattern]:
    word_to_rel = {norm(w): rel for rel, ws in RELATION_WORDS.items() for w in ws}
    word_to_rel.update({norm(p): "self" for p in SELF_PHRASES})
    alt = "|".join(re.escape(w) for w in sorted(word_to_rel, key=len, reverse=True))
    rel = rf"(?<!\S)({alt})(?=\s|\d|$)"
    # Up to 3 words may sit between a relation and its age ("मैं औरत 34", "पति की उम्र 38"),
    # but never another relation word, so one person's age can't be given to another.
    filler = rf"\s+(?!(?:{alt})(?:\s|\d|$))[^\s\d]+"
    unit = r"(?:\s*(साल|वर्ष|बरस|years?|yrs?|महीने|महीना|माह|months?))?"
    person = re.compile(rf"{rel}((?:{filler}){{0,3}}?)\s*(\d{{1,3}})(?!\d){unit}(?:\s+(की|का)(?=\s|$))?")
    return word_to_rel, re.compile(rel), person


def infer_self_sex(members: list[dict]) -> list[dict]:
    """A respondent who lists a husband is a woman; one who lists a wife is a man. Only fills an unknown;
    if neither is listed it stays None, and the interview asks (some schemes are only for women)."""
    rels = {m["relation"] for m in members}
    for m in members:
        if m["relation"] == "self" and m.get("sex") in (None, "O"):
            m["sex"] = "F" if "husband" in rels else "M" if "wife" in rels else None
    return members


def parse_members_rule_based(text: str) -> tuple[list[dict], bool]:
    """Read "relation age" pairs. Returns (members, complete).

    complete is False when a relation word was found but no age could be tied to it
    (e.g. "मैं और पति 38"), so the caller must not silently drop that person.
    """
    t = norm(text)
    word_to_rel, rel_only, person = _member_patterns()
    found: list[dict] = []
    starts: set[int] = set()
    for m in person.finditer(t):
        relation = word_to_rel[m.group(1)]
        age, unit, gender_hint = int(m.group(3)), m.group(4), m.group(5)
        if unit in {norm(w) for w in MONTH_WORDS}:
            age //= 12
        if not 0 <= age <= 120:
            continue
        fillers = set(m.group(2).split())
        sex = next((s for s, ws in SEX_WORDS.items() if fillers & {norm(w) for w in ws}), None)
        if sex is None and relation == "self" and gender_hint:
            sex = "F" if gender_hint == "की" else "M"  # "मैं 34 साल की हूँ" / "34 साल का"
        found.append({"relation": relation, "age": age,
                      "sex": sex or DEFAULT_SEX.get(relation) or (None if relation == "self" else "O")})
        starts.add(m.start(1))
    complete = all(r.start(1) in starts for r in rel_only.finditer(t))
    return infer_self_sex(found), complete


def parse_members(text: str) -> list[dict]:
    """Rules first; the LLM only when the rules found nobody or skipped someone."""
    found, complete = parse_members_rule_based(text)
    if found and complete:
        return found
    return infer_self_sex(llm_members(text))


ANY_SELF = {"मैं", "मै", "मेरा", "मेरी", "मेरे", "खुद", "आप", "me", "my", "self"}


def match_members_multi(text: str, options: list[dict], exclusive: list[dict], members: list[dict]) -> list[str] | str | None:
    """Several people from one answer: numbers ("1, 3"), or relation words ("पति और सास").

    Returns a list of member ids, an exclusive option's value (e.g. "dont_know"), or None if unclear.
    """
    t = norm(text)
    if not t:
        return None
    for o in exclusive:
        if t in (norm(o["label_hi"]), norm(o["label_en"])) or ("पता" in t and "नहीं" in t):
            return o["value"]
    everything = options + exclusive
    if re.fullmatch(r"[\d\s]+|[\d\s]*(?:\d\s*(?:और|and|व)\s*)+\d[\d\s]*", t):
        idx = [int(n) - 1 for n in re.findall(r"\d{1,2}", t)]
        if not idx or any(not 0 <= i < len(everything) for i in idx):
            return None
        picked = [everything[i]["value"] for i in dict.fromkeys(idx)]
        excl = {o["value"] for o in exclusive}
        if excl & set(picked):
            return picked[0] if len(picked) == 1 else None
        return picked
    tokens = set(t.split())
    by_id = {m["id"]: m for m in members}
    picked = []
    for o in options:
        m = by_id[o["value"]]
        words = {norm(w) for w in RELATION_WORDS.get(m["relation"], [])} | (
            {norm(w) for w in ANY_SELF} if m["relation"] == "self" else set())
        if tokens & words:
            same = [x for x in options if by_id[x["value"]]["relation"] == m["relation"]]
            if len(same) > 1:
                return None  # "बेटा" with two sons: ask for numbers instead
            picked.append(o["value"])
    return picked or None


# Groq answers these when the key itself is the problem (invalid, no access, rate limited): only then
# is the next backup key worth trying. Bad input or a Groq outage fails the same on every key.
_GROQ_KEY_REJECTED = {401, 403, 429}


def _groq_keys() -> list[str]:
    keys = [settings.groq_api_key.get_secret_value()] if settings.groq_api_key else []
    if settings.groq_api_key_backups:
        keys += [k.strip() for k in settings.groq_api_key_backups.get_secret_value().split(",")]
    return [k for k in dict.fromkeys(keys) if k]


def _groq_post(stage: str, body: dict) -> httpx.Response | None:
    """POST to Groq with the main key; move to the next backup key only when a key is rejected."""
    keys = _groq_keys()
    for i, key in enumerate(keys):
        try:
            r = httpx.post("https://api.groq.com/openai/v1/chat/completions",
                           headers={"Authorization": f"Bearer {key}"}, json=body, timeout=20)
        except httpx.HTTPError:
            return None
        if r.status_code not in _GROQ_KEY_REJECTED or i == len(keys) - 1:
            return r
        log_event("groq_key_fallback", stage=stage, status=r.status_code, operation=f"key_{i + 2}")
    return None


def _groq(system: str, user: str, schema: dict, stage: str) -> dict | None:
    if not _groq_keys():
        return None
    body = {
        "model": settings.groq_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
        "max_completion_tokens": 600,
        "response_format": {"type": "json_schema", "json_schema": {"name": stage, "schema": schema, "strict": True}},
    }
    with Timer() as t:
        r = _groq_post(stage, body)
        ok = r is not None and r.status_code == 200
    usage = (r.json().get("usage") if ok else None) or {}
    pin, pout = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    record_cost(stage=stage, price_key="groq_gpt_oss_120b_input", units=pin, duration_ms=t.ms, ok=ok,
                model=settings.groq_model, input_tokens=pin,
                error_code=None if ok else f"http_{getattr(r, 'status_code', 'err')}")
    record_cost(stage=stage, price_key="groq_gpt_oss_120b_output", units=pout, duration_ms=0, ok=ok,
                model=settings.groq_model, output_tokens=pout)
    if not ok:
        return None
    try:
        return json.loads(r.json()["choices"][0]["message"]["content"])
    except (KeyError, ValueError, TypeError):
        log_event("degrade", stage=stage, error_code="llm_bad_json")
        return None


SYSTEM_OPTION = (
    "You map a Hindi/English answer from an Indian family to one of the given options for the question. "
    "Return value=null if the answer does not clearly choose one option. Never guess. "
    "evidence must be an exact substring copied from the user's answer that supports the choice."
)


def llm_match_option(question_hi: str, options: list[dict], answer: str, note: str | None = None) -> str | None:
    """note: the question's own rule for the model, e.g. that a district name alone doesn't answer it."""
    values = [str(o["value"]) for o in options]
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {"value": {"type": ["string", "null"], "enum": values + [None]},
                       "evidence": {"type": "string"}},
        "required": ["value", "evidence"],
    }
    opts = "\n".join(f"- {o['value']}: {o['label_hi']} / {o['label_en']}" for o in options)
    rule = f"Rule for this question: {note}\n" if note else ""
    out = _groq(SYSTEM_OPTION, f"Question: {question_hi}\n{rule}Options:\n{opts}\nAnswer: {answer}", schema, "extract")
    if not out or out.get("value") not in values:
        return None
    if norm(out.get("evidence", "")) not in norm(answer):
        log_event("degrade", stage="extract", error_code="evidence_not_in_answer")
        return None
    return out["value"]


SYSTEM_MEMBERS = (
    "Extract the family members a person lists, as relation (to the speaker) and age in whole years. "
    "Only include people with an age stated in the text. Use relation 'self' for the speaker. "
    "Do not invent people or ages. evidence is the exact substring that mentions that person."
)


def llm_members(answer: str) -> list[dict]:
    rels = list(RELATION_HI.keys())
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {"members": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"relation": {"type": "string", "enum": rels}, "age": {"type": "integer"},
                           "sex": {"type": "string", "enum": ["F", "M", "O"]}, "evidence": {"type": "string"}},
            "required": ["relation", "age", "sex", "evidence"]}}},
        "required": ["members"],
    }
    out = _groq(SYSTEM_MEMBERS, answer, schema, "extract_members") or {}
    members = []
    for m in out.get("members", []):
        if not (0 <= int(m.get("age", -1)) <= 120):
            continue
        if str(m["age"]) not in norm(answer) and norm(m.get("evidence", "")) not in norm(answer):
            continue  # age must come from the user's words
        members.append({"relation": m["relation"], "age": int(m["age"]), "sex": m["sex"]})
    return members
