"""Document check (M08): compare what was read from document photos with each other and with the family's answers.

Pure functions: no I/O, no AI, no clock (`today` is passed in). The vision model only copies printed fields
(doc_read.py); this module decides what is wrong, the same way rules.py decides eligibility.

Names are compared word by word, not with a fuzzy score. A fuzzy score rates "Kamla Devi" / "Kamala Devi"
(a real difference that can stop a bank payment) the same as "कमला देवी" / "Kamla Devi" (one name in two
scripts), so no threshold can tell them apart. Instead:
- same script (English-English or Hindi-Hindi): the words must match letter for letter; a difference is reported;
- different scripts: only the consonants are compared ("skeleton"), because the Hindi and English spellings of
  one name differ in their vowels ("कमला" is written "Kamla"). A consonant difference means a different name.

What is stored per document (session["documents"], inside the encrypted blob): type, member, the printed
name(s), date or year of birth, sex, validity dates, Aadhaar last 4 digits. Never the photo or any other number.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import date
from itertools import combinations
from typing import Any

from app.paatra.rules import load_schemes, who_en, who_hi

MAX_DOCS = 30
HOUSEHOLD_TYPES = frozenset({"ration_card", "land_record", "income_certificate"})
AGE_PROOF_TYPES = ("aadhaar", "voter_id", "pan")
SEVERITY_ORDER = {"problem": 0, "warning": 1, "tip": 2}
STATE_ORDER = {"ok": 0, "warning": 1, "problem": 2, "missing": 3}

DOC_LABEL: dict[str, tuple[str, str]] = {
    "aadhaar": ("आधार कार्ड", "Aadhaar card"),
    "pan": ("पैन कार्ड", "PAN card"),
    "voter_id": ("वोटर आईडी", "Voter ID"),
    "bank_passbook": ("बैंक पासबुक", "bank passbook"),
    "income_certificate": ("आय प्रमाण पत्र", "income certificate"),
    "ration_card": ("राशन कार्ड", "ration card"),
    "land_record": ("ज़मीन का रिकॉर्ड (खतौनी)", "land record (khatauni)"),
    "caste_certificate": ("जाति प्रमाण पत्र", "caste certificate"),
    "age_proof": ("उम्र का प्रमाण (आधार / वोटर आईडी / पैन)", "age proof (Aadhaar / voter ID / PAN)"),
}

# Where a wrong detail on each document is corrected, for the fix instruction.
FIX_WHERE: dict[str, tuple[str, str]] = {
    "aadhaar": ("आधार सेवा केंद्र या आधार नामांकन केंद्र पर", "at an Aadhaar Seva Kendra or enrolment centre"),
    "pan": ("PAN सुधार फ़ॉर्म से (Protean/NSDL या UTIITSL की वेबसाइट)", "with the PAN correction form (Protean/NSDL or UTIITSL website)"),
    "voter_id": ("फ़ॉर्म 8 से (voters.eci.gov.in या अपने BLO के पास)", "with Form 8 (voters.eci.gov.in or your BLO)"),
    "bank_passbook": ("अपनी बैंक शाखा में", "at your bank branch"),
    "income_certificate": ("तहसील या e-District से नया बनवाकर", "by getting a new one from the tehsil or e-District"),
    "ration_card": ("राशन कार्ड कार्यालय (खाद्य एवं रसद विभाग) में", "at the ration card office (food & supply department)"),
    "land_record": ("तहसील या लेखपाल के पास", "at the tehsil or with the lekhpal"),
    "caste_certificate": ("तहसील या e-District से", "at the tehsil or e-District"),
}

NOT_GENUINE_HI = "हम यह नहीं जाँच सकते कि दस्तावेज़ असली है या नहीं — हम सिर्फ़ छपी जानकारी मिलाते हैं।"
NOT_GENUINE_EN = "We can't tell whether a document is genuine — we only compare what is printed on it."

# ---------------------------------------------------------------------------
# Names

_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_HON_LATIN = {"smt", "shrimati", "shri", "sri", "shree", "sh", "mr", "mrs", "ms", "miss", "km", "kum", "kumari",
              "dr", "late"}
_HON_DEVA = {"श्रीमती", "श्री", "श्रीमान", "सुश्री", "कु", "कुमारी", "स्व", "स्वर्गीय", "डॉ", "डा"}
_SUFFIX = {"devi": "devi", "kumari": "kumari", "bai": "bai", "ben": "ben",
           "देवी": "devi", "कुमारी": "kumari", "बाई": "bai", "बेन": "ben"}

_DEVA_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}
_DEVA_VOWEL = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri", "ए": "e", "ऐ": "ai",
               "ओ": "o", "औ": "au", "ऍ": "e", "ऑ": "o"}
_DEVA_MATRA = {"ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
               "ौ": "au", "ॅ": "e", "ॉ": "o"}
_VIRAMA, _ANUSVARA = "्", "ं"
_DIGRAPHS = (("chh", "c"), ("kh", "k"), ("gh", "g"), ("ch", "c"), ("jh", "j"), ("th", "t"), ("dh", "d"),
             ("ph", "p"), ("bh", "b"), ("sh", "s"))
_LETTERS = str.maketrans({"x": "ks", "q": "k", "z": "j", "f": "p", "w": "v"})
# Short forms common on bank records: "Ramesh Kr.", "Mohd Salim", "Ram Pd."
_SHORT = {"kr": "kumar", "md": "mohammad", "mohd": "mohammad", "pd": "prasad"}


def _fold(text: str) -> str:
    """Spelling variants of one letter: chandrabindu -> anusvara, the nukta dot dropped ("ज़" -> "ज")."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).translate({0x0901: 0x0902, 0x093C: None}))


def deva_to_latin(word: str) -> str:
    """A rough phonetic Latin spelling of one Devanagari word, only for comparing consonants."""
    word = word.replace("ज्ञ", "ग्य")  # ज्ञान is said and written "Gyan"
    out: list[str] = []
    inherent = False  # a consonant's built-in "a", cancelled by a vowel sign or a virama
    for ch in word:
        if ch in _DEVA_CONS:
            if inherent:
                out.append("a")
            out.append(_DEVA_CONS[ch])
            inherent = True
        elif ch in _DEVA_MATRA:
            out.append(_DEVA_MATRA[ch])
            inherent = False
        elif ch == _VIRAMA:
            inherent = False
        else:
            if inherent:
                out.append("a")
                inherent = False
            if ch in _DEVA_VOWEL:
                out.append(_DEVA_VOWEL[ch])
            elif ch == _ANUSVARA:
                out.append("n")
    if inherent:
        out.append("a")
    return "".join(out)


def skeleton(word: str) -> str:
    """Consonants only, aspiration and doubling removed: what a name keeps across Hindi and English spellings.
    "kamla", "kamala", "कमला" -> "kml"; "ramesh" -> "rms"; "suresh" -> "srs"."""
    w = "sinh" if word == "singh" else word  # सिंह is said "sinh"
    w = w.translate(_LETTERS).replace("ck", "k")
    for a, b in _DIGRAPHS:
        w = w.replace(a, b)
    w = re.sub(r"[aeiou]", "", w)
    w = re.sub(r"m(?=[pb])", "n", w)  # "Champa" / "चंपा"
    w = re.sub(r"(.)\1+", r"\1", w)
    if len(w) > 1 and w.endswith("y"):  # "Sanjay" / "संजय" ("sanjaya"), "Priya" / "प्रिया"
        w = w[:-1]
    return w or word[:1]


@dataclass(frozen=True)
class Name:
    script: str  # "latn" | "deva"
    words: tuple[str, ...]  # lower-case, without honorifics or "Devi"-type endings
    suffix: tuple[str, ...]  # "devi", "kumari", ... in Latin, whichever script they were in
    raw: str


def parse_name(raw: str | None) -> Name | None:
    if not raw or not raw.strip():
        return None
    if _DEVANAGARI.search(raw):
        script, text, hon = "deva", re.sub(r"[^\u0900-\u0963\u0966-\u097F]+", " ", _fold(raw)), _HON_DEVA
    else:
        script, text, hon = "latn", re.sub(r"[^a-z]+", " ", raw.lower()), _HON_LATIN
    words = text.split()
    while len(words) > 1 and words[0] in hon:
        words.pop(0)
    suffix: list[str] = []
    while len(words) > 1 and words[-1] in _SUFFIX:
        suffix.insert(0, _SUFFIX[words.pop()])
    if not words:
        return None
    return Name(script, tuple(words), tuple(suffix), raw.strip())


def _latin(word: str, script: str) -> str:
    return deva_to_latin(word) if script == "deva" else word


def _edits(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _word(x: str, sx: str, y: str, sy: str) -> str:
    """'same', 'spelling', 'initial' or 'different' for one word of each name."""
    if sx == sy:
        if x == y:
            return "same"
        if sx == "latn" and (len(x) == 1 or len(y) == 1) and x[0] == y[0]:
            return "initial"  # "R. Kumar" / "Ramesh Kumar"
        if sx == "latn" and _short_form(x, y):
            return "initial"  # "Kr." / "Kumar"
        if skeleton(x) == skeleton(y):
            return "spelling"  # "Kamla" / "Kamala", "Sunita" / "Sunitha"
        if min(len(x), len(y)) >= 4 and x[0] == y[0] and _edits(x, y) == 1:
            return "spelling"  # a one-letter slip: "Ramesh" / "Ramesg" (but "Mohan" / "Rohan" stays different)
        return "different"
    lx, ly = _latin(x, sx), _latin(y, sy)
    if _short_form(lx, ly) and (x in _SHORT or y in _SHORT):
        return "initial"
    if (sx == "latn" and len(x) == 1) or (sy == "latn" and len(y) == 1):
        return "initial" if skeleton(lx)[:1] == skeleton(ly)[:1] else "different"
    return "same" if skeleton(lx) == skeleton(ly) else "different"


def _short_form(x: str, y: str) -> bool:
    return any(s in _SHORT and skeleton(_SHORT[s]) == skeleton(full) for s, full in ((x, y), (y, x)))


def compare_names(a: Name, b: Name) -> str:
    """'same', 'spelling', 'suffix', 'initial', 'partial', 'order' or 'different'.

    Across scripts only consonants can be compared, so "same" there means "no difference we can see"."""
    if len(a.words) == len(b.words):
        kinds = [_word(x, a.script, y, b.script) for x, y in zip(a.words, b.words)]
        if "different" in kinds:
            ska = sorted(skeleton(_latin(w, a.script)) for w in a.words)
            skb = sorted(skeleton(_latin(w, b.script)) for w in b.words)
            return "order" if ska == skb and len(a.words) > 1 else "different"
        kind = "spelling" if "spelling" in kinds else "initial" if "initial" in kinds else "same"
    else:
        short, sa, long_, sb = (a.words, a.script, b.words, b.script) if len(a.words) < len(b.words) else \
            (b.words, b.script, a.words, a.script)
        i = 0
        for w in short:  # every word of the shorter name must appear, in order, in the longer one
            while i < len(long_) and _word(w, sa, long_[i], sb) == "different":
                i += 1
            if i == len(long_):
                return "different"
            i += 1
        kind = "partial"
    if kind == "same" and a.suffix != b.suffix:
        return "suffix"
    return kind


NAME_KIND_TEXT = {
    "spelling": ("नाम की स्पेलिंग अलग है", "the spelling is different"),
    "suffix": ("“देवी / कुमारी” जैसा शब्द एक पर है, दूसरे पर नहीं", "a word like “Devi” or “Kumari” is on one but not the other"),
    "initial": ("एक पर नाम छोटा करके लिखा है (पहला अक्षर या “Kr.” जैसा)", "one has a short form (an initial or something like “Kr.”)"),
    "partial": ("एक पर नाम का कोई हिस्सा नहीं है", "part of the name is missing on one"),
    "order": ("नाम के शब्दों का क्रम अलग है", "the words are in a different order"),
}


def _name_pair(da: dict, db: dict) -> tuple[Name, Name] | None:
    """The best pair to compare: English with English, then Hindi with Hindi, then across scripts."""
    for ka, kb in (("name_en", "name_en"), ("name_hi", "name_hi"), ("name_en", "name_hi"), ("name_hi", "name_en")):
        a, b = parse_name(da.get(ka)), parse_name(db.get(kb))
        if a and b:
            return a, b
    return None


def printed_name(doc: dict) -> str:
    return doc.get("name_en") or doc.get("name_hi") or "—"


# ---------------------------------------------------------------------------
# Dates and ages


def _years(born: date, today: date) -> int:
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def doc_age(doc: dict, today: date) -> tuple[int, int] | None:
    """(youngest, oldest) the holder can be today, from a birth date, a birth year or a printed age."""
    if doc.get("dob"):
        a = _years(date.fromisoformat(doc["dob"]), today)
        return a, a
    if doc.get("yob"):
        a = today.year - doc["yob"]
        return a - 1, a
    if doc.get("age_printed") is not None and doc.get("age_as_of"):
        a = doc["age_printed"] + _years(date.fromisoformat(doc["age_as_of"]), today)
        return a, a + 1
    return None


def _birth(doc: dict) -> tuple[str, str] | None:
    """('date', 'YYYY-MM-DD') or ('year', 'YYYY') for comparing two documents."""
    if doc.get("dob"):
        return "date", doc["dob"]
    if doc.get("yob"):
        return "year", str(doc["yob"])
    return None


def show_date(iso: str) -> str:
    """'1959-08-15' -> '15-08-1959', the way Indian documents print it."""
    y, m, d = iso.split("-")
    return f"{d}-{m}-{y}"


def birth_text(doc: dict) -> str | None:
    if doc.get("dob"):
        return show_date(doc["dob"])
    if doc.get("yob"):
        return str(doc["yob"])
    return None


# ---------------------------------------------------------------------------
# Checks


def _issue(code: str, severity: str, member_id: str | None, doc_ids: list[str], text_hi: str, text_en: str,
           action: dict | None = None) -> dict:
    return {"code": code, "severity": severity, "member_id": member_id, "doc_ids": doc_ids,
            "text_hi": text_hi, "text_en": text_en, "action": action}


def _label(t: str) -> tuple[str, str]:
    return DOC_LABEL.get(t, (t, t))


def _fix(da: dict, db: dict, what_hi: str, what_en: str, like_hi: str = "जैसा") -> tuple[str, str]:
    """Which document to correct, and where. The Aadhaar is the reference: bank payments are matched to it."""
    if da["doc_type"] == db["doc_type"]:
        return (f"दोनों में से गलत वाला {FIX_WHERE[da['doc_type']][0]} ठीक करवाएँ।",
                f"Get the wrong one corrected {FIX_WHERE[da['doc_type']][1]}.")
    for ref, other in ((da, db), (db, da)):
        if ref["doc_type"] == "aadhaar":
            t = other["doc_type"]
            return (f"{_label(t)[0]} में {what_hi} आधार {like_hi} {FIX_WHERE[t][0]} ठीक करवाएँ।",
                    f"Get the {what_en} on the {_label(t)[1]} corrected to match the Aadhaar, {FIX_WHERE[t][1]}.")
    return (f"दोनों पर {what_hi} एक {like_hi} करवाएँ — जो आधार पर है, उसी के अनुसार।",
            f"Get the {what_en} made the same on both — the way it is on the Aadhaar.")


def current_docs(session: dict) -> list[dict]:
    """Stored documents whose person is still in the family list (a changed list can renumber people)."""
    members = {m["id"]: m for m in session.get("profile", {}).get("members", [])}
    return [d for d in session.get("documents", [])
            if d["member_id"] in members and members[d["member_id"]]["relation"] == d["relation"]]


def check_family(profile: dict, docs: list[dict], today: date) -> list[dict]:
    """Every problem found across the family's checked documents, most serious first."""
    members = {m["id"]: m for m in profile.get("members", [])}
    issues: list[dict] = []
    for mid, m in members.items():
        mdocs = [d for d in docs if d["member_id"] == mid]
        who, who_e = who_hi(m), who_en(m)
        flagged: set[str] = set()  # documents already reported as someone else's
        for d in mdocs:
            lab, lab_e = _label(d["doc_type"])
            # Inside one document: the Hindi and English names must be the same name.
            hi, en = parse_name(d.get("name_hi")), parse_name(d.get("name_en"))
            if hi and en and compare_names(hi, en) in ("different", "partial"):
                issues.append(_issue(
                    "name_inside_differs", "warning", mid, [d["id"]],
                    f"{who}: {lab} पर हिंदी में नाम “{d['name_hi']}” और अंग्रेज़ी में “{d['name_en']}” है — ये एक नाम नहीं लगते। "
                    f"{FIX_WHERE[d['doc_type']][0]} ठीक करवाएँ।",
                    f"{who_e}: the {lab_e} has “{d['name_hi']}” in Hindi but “{d['name_en']}” in English — these don't look "
                    f"like the same name. Get it corrected {FIX_WHERE[d['doc_type']][1]}."))
            # The person chosen must fit the document.
            if d.get("sex") in ("F", "M") and m.get("sex") in ("F", "M") and d["sex"] != m["sex"]:
                sex_hi = {"F": "महिला", "M": "पुरुष"}[d["sex"]]
                flagged.add(d["id"])
                issues.append(_issue(
                    "wrong_person", "problem", mid, [d["id"]],
                    f"{lab} पर “{printed_name(d)}” ({sex_hi}) है, पर आपने इसे {who} का बताया। क्या सही व्यक्ति चुना है? "
                    "गलत हो तो यह दस्तावेज़ हटाकर सही व्यक्ति चुनें।",
                    f"The {lab_e} is for “{printed_name(d)}” ({'female' if d['sex'] == 'F' else 'male'}), but you chose "
                    f"{who_e}. Is that the right person? If not, remove it and choose the right person."))
            if d.get("valid_until") and date.fromisoformat(d["valid_until"]) < today:
                issues.append(_issue(
                    "expired", "problem", mid, [d["id"]],
                    f"{who}: {lab} की वैधता {show_date(d['valid_until'])} को ख़त्म हो गई है। नया बनवाएँ।",
                    f"{who_e}: the {lab_e} expired on {show_date(d['valid_until'])}. Get a new one."))
            if d["doc_type"] == "aadhaar" and d.get("aadhaar_masked") is False:
                issues.append(_issue(
                    "aadhaar_unmasked", "tip", mid, [d["id"]],
                    "सुरक्षा सुझाव: अगली बार मास्क्ड आधार भेजें — UIDAI की वेबसाइट से डाउनलोड करें, उसमें सिर्फ़ आख़िरी 4 अंक दिखते हैं। "
                    "हमने आपका पूरा आधार नंबर नहीं रखा।",
                    "Safety tip: next time send a masked Aadhaar — download it from the UIDAI website; it shows only the "
                    "last 4 digits. We did not keep your full Aadhaar number."))
        # The age the family told us against the documents (Aadhaar first, then any with a full birth date).
        ranked = sorted((d for d in mdocs if doc_age(d, today) and d["id"] not in flagged),
                        key=lambda d: (d["doc_type"] != "aadhaar", not d.get("dob")))
        if ranked:
            d = ranked[0]
            lo, hi_ = doc_age(d, today)  # type: ignore[misc]
            stated = m["age"]
            gap = lo - 1 - stated if stated < lo - 1 else stated - hi_ - 1 if stated > hi_ + 1 else 0
            if gap > 0:
                lab, lab_e = _label(d["doc_type"])
                age_txt = str(lo) if lo == hi_ else f"{lo}–{hi_}"
                if gap >= 8:
                    issues.append(_issue(
                        "wrong_person", "problem", mid, [d["id"]],
                        f"{lab} पर “{printed_name(d)}” की उम्र {age_txt} वर्ष बनती है, पर आपने {who} चुना था। क्या सही व्यक्ति चुना है? "
                        "गलत हो तो यह दस्तावेज़ हटाकर सही व्यक्ति चुनें।",
                        f"By the {lab_e}, “{printed_name(d)}” is {age_txt}, but you chose {who_e}. Is that the right person? "
                        "If not, remove it and choose the right person."))
                else:
                    issues.append(_issue(
                        "age_mismatch", "warning", mid, [d["id"]],
                        f"{who}: आपने उम्र {stated} वर्ष बताई थी, पर {lab} के अनुसार {age_txt} वर्ष है। उम्र से योजनाएँ बदल सकती हैं — "
                        "दस्तावेज़ सही है तो उसकी उम्र लगाएँ।",
                        f"{who_e}: you told us {stated}, but by the {lab_e} the age is {age_txt}. Age can change which schemes "
                        "apply — if the document is right, use its age.",
                        {"kind": "use_doc_age", "member_id": mid, "age": lo}))
        # Two documents of the same person must agree.
        for da, db in combinations(mdocs, 2):
            la, la_e = _label(da["doc_type"])
            lb, lb_e = _label(db["doc_type"])
            pair = _name_pair(da, db)
            if pair:
                kind = compare_names(*pair)
                if kind == "different":
                    issues.append(_issue(
                        "name_mismatch", "problem", mid, [da["id"], db["id"]],
                        f"{who}: {la} पर नाम “{pair[0].raw}” है, पर {lb} पर “{pair[1].raw}”। ये अलग नाम लगते हैं — "
                        "क्या दोनों दस्तावेज़ इन्हीं के हैं? अगर हाँ, तो आवेदन से पहले नाम एक जैसा करवाएँ।",
                        f"{who_e}: the {la_e} says “{pair[0].raw}” but the {lb_e} says “{pair[1].raw}”. These look like different "
                        "names — are both documents really theirs? If yes, get the name made the same before applying."))
                elif kind != "same":
                    fix_hi, fix_en = _fix(da, db, "नाम", "name")
                    why_hi, why_en = NAME_KIND_TEXT[kind]
                    issues.append(_issue(
                        "name_differs", "warning", mid, [da["id"], db["id"]],
                        f"{who}: {la} पर “{pair[0].raw}”, {lb} पर “{pair[1].raw}” — {why_hi}। नाम अलग होने से पैसा अटक सकता है। {fix_hi}",
                        f"{who_e}: the {la_e} says “{pair[0].raw}”, the {lb_e} says “{pair[1].raw}” — {why_en}. A name that "
                        f"doesn't match can hold up payments. {fix_en}"))
            ba, bb = _birth(da), _birth(db)
            if ba and bb and (ba[1] != bb[1] if ba[0] == bb[0] else ba[1][:4] != bb[1][:4]):
                fix_hi, fix_en = _fix(da, db, "जन्म तिथि", "date of birth", "जैसी")
                issues.append(_issue(
                    "dob_mismatch", "problem", mid, [da["id"], db["id"]],
                    f"{who}: {la} पर जन्म {birth_text(da)} है, पर {lb} पर {birth_text(db)}। दफ़्तर ये मिलाते हैं। {fix_hi}",
                    f"{who_e}: the {la_e} gives birth as {birth_text(da)} but the {lb_e} gives {birth_text(db)}. Offices "
                    f"compare these. {fix_en}"))
    # One document added for two people.
    for da, db in combinations(docs, 2):
        if da["member_id"] == db["member_id"] or da["member_id"] not in members or db["member_id"] not in members:
            continue
        pair = _name_pair(da, db)
        same_name = pair is not None and compare_names(*pair) == "same"
        same_aadhaar = (da["doc_type"] == db["doc_type"] == "aadhaar" and da.get("aadhaar_last4")
                        and da.get("aadhaar_last4") == db.get("aadhaar_last4") and (pair is None or same_name))
        same_person = same_name and _birth(da) is not None and _birth(da) == _birth(db)
        if same_aadhaar or same_person:
            wa, wb = who_hi(members[da["member_id"]]), who_hi(members[db["member_id"]])
            issues.append(_issue(
                "same_person_twice", "problem", db["member_id"], [da["id"], db["id"]],
                f"“{printed_name(da)}” का दस्तावेज़ {wa} और {wb} दोनों के लिए डाला गया है। हर व्यक्ति का अपना दस्तावेज़ डालें — "
                "गलत वाला हटा दें।",
                f"A document of “{printed_name(da)}” was added for both {who_en(members[da['member_id']])} and "
                f"{who_en(members[db['member_id']])}. Each person needs their own — remove the wrong one."))
    issues.sort(key=lambda i: SEVERITY_ORDER[i["severity"]])
    return issues


def doc_states(docs: list[dict], issues: list[dict]) -> dict[str, str]:
    """'ok', 'warning' or 'problem' for each document (tips don't count)."""
    out = {d["id"]: "ok" for d in docs}
    for i in issues:
        if i["severity"] == "tip":
            continue
        for did in i["doc_ids"]:
            if did in out and STATE_ORDER[i["severity"]] > STATE_ORDER[out[did]]:
                out[did] = i["severity"]
    return out


# ---------------------------------------------------------------------------
# Which documents each eligible scheme still needs


def _matches(doc: dict, types: list[str]) -> bool:
    if doc["doc_type"] in types:
        return True
    return "age_proof" in types and doc["doc_type"] in AGE_PROOF_TYPES and bool(
        doc.get("dob") or doc.get("yob") or doc.get("age_printed") is not None)


def _who_default(spec: dict, scheme: dict, member: dict | None) -> str:
    if spec.get("who"):
        return spec["who"]
    if member is None or scheme["applies_to"] == "household" or set(spec["types"]) <= HOUSEHOLD_TYPES:
        return "anyone"
    return "member"


def _best(states: list[str]) -> str:
    return min(states, key=STATE_ORDER.__getitem__) if states else "missing"


def doc_lines(scheme: dict, member: dict | None, profile: dict, docs: list[dict], states: dict[str, str]) -> list[dict]:
    """One status per line of the scheme's document list:
    ok / warning / problem (a checked document covers it), missing, or not_checkable (forms, photos...)."""
    members = profile.get("members", [])
    adults = [m for m in members if m["age"] >= 18]
    checks = scheme.get("doc_checks") or [None] * len(scheme["documents_hi"])
    lines = []
    for label, spec in zip(scheme["documents_hi"], checks):
        line: dict[str, Any] = {"label_hi": label, "state": "not_checkable", "doc_ids": [], "missing_for": [],
                                "types": [], "who": None}
        if spec is None:
            lines.append(line)
            continue
        types, who = list(spec["types"]), _who_default(spec, scheme, member)
        line.update(types=types, who=who)
        if who == "each_adult":
            worst = "ok"
            for m in adults:
                found = [d for d in docs if d["member_id"] == m["id"] and _matches(d, types)]
                st = _best([states[d["id"]] for d in found])
                line["doc_ids"] += [d["id"] for d in found]
                if st == "missing":
                    line["missing_for"].append({"member_id": m["id"], "label_hi": who_hi(m), "label_en": who_en(m)})
                worst = max(worst, st, key=STATE_ORDER.__getitem__)
            line["state"] = worst if adults else "missing"
        else:
            pool = {"member": [member] if member else members, "anyone": members, "guardian": adults,
                    "adult_woman": [m for m in adults if m["sex"] == "F"]}[who]
            ids = {m["id"] for m in pool}
            found = [d for d in docs if d["member_id"] in ids and _matches(d, types)]
            line["doc_ids"] = [d["id"] for d in found]
            line["state"] = _best([states[d["id"]] for d in found])
        lines.append(line)
    return lines


_WHO_TEXT = {
    "anyone": ("परिवार में किसी का", "anyone in the family"),
    "guardian": ("माता / पिता (किसी वयस्क) का", "a parent's (any adult's)"),
    "adult_woman": ("परिवार की वयस्क महिला का", "the adult woman's"),
}


def _types_label(types: list[str]) -> tuple[str, str]:
    return (" या ".join(_label(t)[0] for t in types), " or ".join(_label(t)[1] for t in types))


# ---------------------------------------------------------------------------
# What the API sends


def public_doc(doc: dict, members: dict[str, dict], state: str) -> dict:
    m = members[doc["member_id"]]
    lab, lab_e = _label(doc["doc_type"])
    return {"id": doc["id"], "member_id": doc["member_id"], "member_hi": who_hi(m), "member_en": who_en(m),
            "doc_type": doc["doc_type"], "doc_hi": lab, "doc_en": lab_e,
            "name_hi": doc.get("name_hi"), "name_en": doc.get("name_en"),
            "birth": birth_text(doc), "sex": doc.get("sex"), "aadhaar_last4": doc.get("aadhaar_last4"),
            "state": state, "at": doc["at"]}


def view(session: dict, results: dict, today: date) -> tuple[dict, dict]:
    """(documents section, results with a document status on every card). Nothing in the session changes."""
    profile = session["profile"]
    members = {m["id"]: m for m in profile.get("members", [])}
    docs = current_docs(session)
    issues = check_family(profile, docs, today)
    states = doc_states(docs, issues)
    schemes = {s["id"]: s for s in load_schemes()["schemes"]}

    def annotate(item: dict) -> dict:
        m = members.get(item["member"]["id"]) if item.get("member") else None
        return {**item, "doc_status": doc_lines(schemes[item["scheme_id"]], m, profile, docs, states)}

    res = {**results, "top": [annotate(i) for i in results["top"]], "others": [annotate(i) for i in results["others"]]}

    missing: dict[tuple, dict] = {}
    for item in res["top"]:
        for line in item["doc_status"]:
            if line["state"] != "missing":
                continue
            doc_hi, doc_en = _types_label(line["types"])
            if line["who"] == "member" and item.get("member"):
                m = members[item["member"]["id"]]
                holders = [(m["id"], who_hi(m), who_en(m))]
            elif line["who"] == "each_adult":
                holders = [(x["member_id"], x["label_hi"], x["label_en"]) for x in line["missing_for"]]
            else:
                holders = [(None, *_WHO_TEXT.get(line["who"], _WHO_TEXT["anyone"]))]
            for mid, w_hi, w_en in holders:
                key = (mid, line["who"] if mid is None else "", tuple(line["types"]))
                entry = missing.setdefault(key, {"member_id": mid, "who_hi": w_hi, "who_en": w_en, "doc_hi": doc_hi,
                                                 "doc_en": doc_en, "types": line["types"], "schemes_hi": []})
                if item["name_hi"] not in entry["schemes_hi"]:
                    entry["schemes_hi"].append(item["name_hi"])

    section = {
        "notice_accepted": bool(session.get("doc_notice_at")),
        "members": [{"id": m["id"], "label_hi": who_hi(m), "label_en": who_en(m)} for m in members.values()],
        "checked": [public_doc(d, members, states[d["id"]]) for d in docs],
        "issues": issues,
        "missing": list(missing.values()),
        "not_genuine_hi": NOT_GENUINE_HI, "not_genuine_en": NOT_GENUINE_EN,
    }
    return section, res


# ---------------------------------------------------------------------------
# Adding one checked photo

_PROBLEM_TEXT = {
    "blur": ("फ़ोटो धुंधली है", "the photo is blurred"),
    "glare": ("चमक का धब्बा है", "there is glare"),
    "cropped": ("दस्तावेज़ पूरा नहीं दिख रहा", "part of the document is cut off"),
    "dark": ("फ़ोटो अंधेरी है", "the photo is too dark"),
    "angle": ("फ़ोटो तिरछी है", "the photo is at an angle"),
}
RETAKE_TIPS_HI = "दस्तावेज़ को समतल जगह पर रखें, दिन की रोशनी में बिना फ़्लैश के ऊपर से सीधी फ़ोटो लें, और पूरा दस्तावेज़ फ़्रेम में हो।"
RETAKE_TIPS_EN = "Put the document on a flat surface and take the photo straight from above, in daylight, without flash, with the whole document in the frame."
NOT_A_DOC_HI = ("यह फ़ोटो उन दस्तावेज़ों में से नहीं लगती जिन्हें हम जाँचते हैं: आधार, पैन, वोटर आईडी, बैंक पासबुक, आय प्रमाण पत्र, "
                "राशन कार्ड, खतौनी, जाति प्रमाण पत्र। दस्तावेज़ का सामने वाला हिस्सा भेजें, जिस पर ऊपर उसका नाम छपा हो।")
NOT_A_DOC_EN = ("This doesn't look like one of the documents we check: Aadhaar, PAN, voter ID, bank passbook, income "
                "certificate, ration card, land record, caste certificate. Send the front side, with its title printed on top.")

STORED_FIELDS = ("name_hi", "name_en", "dob", "yob", "age_printed", "age_as_of", "sex", "issue_date", "valid_until",
                 "aadhaar_last4", "aadhaar_masked")


def add_document(session: dict, member_id: str, reading: dict, today: date, at: str) -> dict:
    """Store one reading for a family member and return what to tell them about it.

    The person's older document of the same type is replaced, so a corrected photo takes the old one's place.
    Unreadable photos and non-documents are not stored."""
    profile = session["profile"]
    members = {m["id"]: m for m in profile["members"]}
    reasons = [r for r in reading.get("problems", []) if r in _PROBLEM_TEXT]
    unreadable = reading["legibility"] == "unreadable"
    # A blurred Aadhaar can't show what it is either: ask for a retake before calling it "not a document".
    if reading["doc_type"] == "other" and not unreadable:
        return {"status": "not_a_document", "text_hi": NOT_A_DOC_HI, "text_en": NOT_A_DOC_EN, "doc": None, "issues": []}
    if unreadable or not (reading.get("name_hi") or reading.get("name_en")):
        why_hi = ", ".join(_PROBLEM_TEXT[r][0] for r in reasons) or "नाम साफ़ नहीं पढ़ा जा सका"
        why_en = ", ".join(_PROBLEM_TEXT[r][1] for r in reasons) or "the name could not be read"
        return {"status": "retake", "doc": None, "issues": [],
                "text_hi": f"फ़ोटो ठीक से नहीं पढ़ी जा सकी ({why_hi})। {RETAKE_TIPS_HI}",
                "text_en": f"The photo could not be read properly ({why_en}). {RETAKE_TIPS_EN}"}
    doc = {"id": uuid.uuid4().hex[:8], "member_id": member_id, "relation": members[member_id]["relation"],
           "doc_type": reading["doc_type"], "at": at, **{k: reading.get(k) for k in STORED_FIELDS}}
    kept = [d for d in session.get("documents", []) if not (d["member_id"] == member_id and d["doc_type"] == doc["doc_type"])]
    replaced = len(kept) != len(session.get("documents", []))
    session["documents"] = (kept + [doc])[-MAX_DOCS:]
    docs = current_docs(session)
    issues = check_family(profile, docs, today)
    mine = [i for i in issues if doc["id"] in i["doc_ids"]]
    state = doc_states(docs, issues)[doc["id"]]
    lab, lab_e = _label(doc["doc_type"])
    who, who_e = who_hi(members[member_id]), who_en(members[member_id])
    if state == "ok":
        text_hi = f"{who} का {lab} जाँचा — कोई गड़बड़ी नहीं मिली।"
        text_en = f"Checked {who_e}'s {lab_e} — nothing wrong found."
    else:
        n = sum(1 for i in mine if i["severity"] != "tip")
        text_hi = f"{who} का {lab} जाँचा — {n} बात ठीक करनी है।"
        text_en = f"Checked {who_e}'s {lab_e} — {n} thing{'s' if n != 1 else ''} to fix."
    if reading["legibility"] == "partial":
        text_hi += " फ़ोटो का कुछ हिस्सा साफ़ नहीं था; कुछ गलत पढ़ा दिखे तो साफ़ फ़ोटो दोबारा भेजें।"
        text_en += " Part of the photo wasn't clear; if anything was read wrongly, send a clearer photo."
    return {"status": "checked", "replaced": replaced, "text_hi": text_hi, "text_en": text_en,
            "doc": public_doc(doc, members, state), "issues": mine}


def remove_document(session: dict, doc_id: str) -> bool:
    docs = session.get("documents", [])
    kept = [d for d in docs if d["id"] != doc_id]
    session["documents"] = kept
    return len(kept) != len(docs)


def document_age_for(session: dict, member_id: str, today: date) -> int | None:
    """The age to use when the family accepts a document's age (only what check_family offered)."""
    issues = check_family(session["profile"], current_docs(session), today)
    for i in issues:
        a = i.get("action") or {}
        if a.get("kind") == "use_doc_age" and a.get("member_id") == member_id:
            return int(a["age"])
    return None

