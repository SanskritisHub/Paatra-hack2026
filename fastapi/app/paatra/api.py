"""HTTP routes: web app (/api/v1/paatra/*) and Twilio WhatsApp webhook (/api/v1/whatsapp/twilio/*)."""

from __future__ import annotations

import hmac
import secrets
import time
from collections import defaultdict, deque
from typing import Annotated, Any, Literal

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.paatra import doc_check, doc_read, flow, store
from app.paatra.ops import (
    Timer,
    channel_var,
    debug_turns,
    forget_debug,
    log_event,
    now_ist,
    pseudonym,
    record_cost,
    request_id_var,
    session_var,
)
from app.paatra.settings import settings
from app.paatra.speech import MAX_UPLOAD_BYTES, SpeechError, get_audio, transcribe

router = APIRouter()
COOKIE = "paatra_sid"
_rate: dict[str, deque] = defaultdict(lambda: deque(maxlen=200))


def _rate_ok(key: str, limit: int, window_s: int = 600) -> bool:
    q = _rate[key]
    now = time.time()
    while q and now - q[0] > window_s:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


# ---------------------------------------------------------------------------
# Web


class MemberIn(BaseModel):
    relation: Literal["self", "husband", "wife", "son", "daughter", "father", "mother", "father_in_law",
                      "mother_in_law", "daughter_in_law", "son_in_law", "grandson", "granddaughter",
                      "brother", "sister", "other"]
    age: int = Field(ge=0, le=120)
    sex: Literal["F", "M", "O"]


class TurnIn(BaseModel):
    kind: Literal["button", "text", "number", "members"]
    value: str | float | None = None
    text: str | None = Field(default=None, max_length=500)
    members: list[MemberIn] | None = Field(default=None, max_length=15)


def _web_key(request: Request, response: Response) -> tuple[str, str]:
    sid = request.cookies.get(COOKIE)
    if not sid or len(sid) > 64:
        sid = secrets.token_urlsafe(24)
        response.set_cookie(COOKIE, sid, httponly=True, samesite="strict", secure=settings.cookie_secure,
                            max_age=60 * 60 * 24 * settings.retention_days, path="/api/v1/paatra")
    sess = pseudonym("web:" + sid)
    session_var.set(sess)
    channel_var.set("web")
    request.state.paatra_session, request.state.paatra_channel = sess, "web"
    return "web:" + sess, sess


def _response(session: dict, messages: list[dict], inp: dict, sess: str) -> dict:
    turns = debug_turns(sess)
    results, documents = session.get("results_live") if session["state"] == "RESULTS" else None, None
    if results:  # every card gets its documents' status; the document panel opens under the results
        documents, results = doc_check.view(session, results, now_ist().date())
    return {
        "state": session["state"],
        "messages": messages,
        "input": inp,
        "progress": flow.progress(session) if session.get("profile") else {"asked": 0, "remaining_estimate": 0, "max_questions": 12},
        "results": results,
        "documents": documents,
        # 'वापस' / the Back button can take the last answer back (from a question or from the results).
        "can_undo": bool(session.get("history")) and session["state"] in ("PROFILING", "RESULTS"),
        "request_id": request_id_var.get(),
        "debug": {"planner": session.get("last_plan"), "turns": turns,
                  "session_cost_inr": round(sum(t["cost_inr"] for t in turns), 4)},
    }


def _persist(key: str, session: dict, new_messages: list[dict]) -> None:
    if session["state"] == "DELETED":
        return
    session["messages"] = (session.get("messages", []) + new_messages)[-40:]
    store.save(key, session.get("channel", "web"), session)


@router.post("/paatra/session")
def web_start(request: Request, response: Response) -> dict[str, Any]:
    key, sess = _web_key(request, response)
    session = store.load(key)
    if session is None:
        session = flow.new_session("web")
        msgs, inp = flow.start(session)
        _persist(key, session, msgs)
        return _response(session, msgs, inp, sess)
    history = session.get("messages", [])
    if session["state"] == "RESULTS":
        inp = {"kind": "none"}
    elif session["state"] == "AWAIT_CONSENT":
        inp = {"kind": "consent", "options": flow.CONSENT_OPTIONS}
    else:
        inp = flow.question_for(session["pending"], session["profile"])["input"] if session.get("pending") else {"kind": "none"}
    return _response(session, history, inp, sess)


@router.post("/paatra/turn")
def web_turn(body: TurnIn, request: Request, response: Response) -> dict[str, Any]:
    key, sess = _web_key(request, response)
    if not _rate_ok(key, 120):
        raise HTTPException(429, "Too many requests. Please wait a few minutes.")
    session = store.load(key) or flow.new_session("web")
    inbound = body.model_dump()
    if body.members is not None:
        inbound["members"] = [m.model_dump() for m in body.members]
    if body.kind == "button":
        inbound["value"] = str(body.value or "")[:60]
    msgs, inp = flow.handle(session, inbound, key)
    if session["state"] == "DELETED":
        forget_debug(sess)
        response.delete_cookie(COOKIE, path="/api/v1/paatra")
    _persist(key, session, msgs)
    return _response(session, msgs, inp, sess)


@router.post("/paatra/voice")
async def web_voice(request: Request, response: Response,
                    audio: Annotated[UploadFile, File()]) -> dict[str, Any]:
    key, sess = _web_key(request, response)
    if not _rate_ok("voice:" + key, 40):
        raise HTTPException(429, "Too many voice messages. Please wait a few minutes.")
    data = await audio.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Voice note too long (max 30 seconds).")
    session = store.load(key) or flow.new_session("web")
    try:
        text = transcribe(data, flow.keyterms_for(session))
    except SpeechError as e:
        log_event("degrade", stage="stt", error_code=e.code)
        msg = flow._msg("bot", "माफ़ कीजिए, आवाज़ साफ़ नहीं आई। कृपया बटन चुनें या लिखें।",
                        "Sorry, I couldn't hear that clearly. Please tap a button or type.")
        inp = (flow.question_for(session["pending"], session["profile"])["input"]
               if session.get("pending") else {"kind": "consent", "options": flow.CONSENT_OPTIONS})
        return _response(session, [msg], inp, sess)
    finally:
        del data  # the voice note is never stored
    msgs, inp = flow.handle(session, {"kind": "text", "text": text}, key)
    if msgs and msgs[0]["role"] == "user":
        msgs[0]["text_hi"] = "🎤 " + msgs[0]["text_hi"]
    _persist(key, session, msgs)
    return _response(session, msgs, inp, sess)


@router.post("/paatra/voice/preview")
async def web_voice_preview(request: Request, response: Response,
                            audio: Annotated[UploadFile, File()]) -> dict[str, Any]:
    """Transcribe a spoken answer and say what it would fill in. Nothing is applied or stored:
    the web app shows the filled answer, and the person corrects it or sends it as a normal turn."""
    key, _sess = _web_key(request, response)
    if not _rate_ok("voice:" + key, 40):
        raise HTTPException(429, "Too many voice messages. Please wait a few minutes.")
    data = await audio.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Voice note too long (max 30 seconds).")
    session = store.load(key) or flow.new_session("web")
    try:
        text = transcribe(data, flow.keyterms_for(session))
    except SpeechError as e:
        log_event("degrade", stage="stt", error_code=e.code)
        return {"transcript": "", "understood": False, "proposal": {"kind": "none"},
                "error": e.code, "request_id": request_id_var.get()}
    finally:
        del data  # the voice note is never stored
    proposal = flow.preview(session, text)
    understood = any(k in proposal for k in ("value", "values", "members"))
    log_event("voice_preview", stage=proposal["kind"], ok=understood)  # the transcript itself is never logged
    return {"transcript": text, "understood": understood, "proposal": proposal, "request_id": request_id_var.get()}


@router.delete("/paatra/session")
def web_delete(request: Request, response: Response) -> dict[str, bool]:
    key, sess = _web_key(request, response)
    store.delete(key)
    forget_debug(sess)
    response.delete_cookie(COOKIE, path="/api/v1/paatra")
    log_event("delete", state="DELETED")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Document check (M08): web app only for now


def _doc_session(key: str) -> dict:
    session = store.load(key)
    if not session or session.get("state") != "RESULTS":
        raise HTTPException(409, "Document check opens after the results. · दस्तावेज़ जाँच नतीजों के बाद खुलती है।")
    return session


@router.post("/paatra/documents/notice")
def web_doc_notice(request: Request, response: Response) -> dict[str, Any]:
    """The family read the just-in-time notice (what a photo check reads and keeps) and agreed."""
    key, sess = _web_key(request, response)
    session = _doc_session(key)
    if not session.get("doc_notice_at"):
        session["doc_notice_at"] = now_ist().isoformat()
        store.log_consent(key, "documents_notice")
    _persist(key, session, [])
    return _response(session, [], {"kind": "none"}, sess)


@router.post("/paatra/documents")
async def web_document(request: Request, response: Response, image: Annotated[UploadFile, File()],
                       member_id: Annotated[str, Form(max_length=4)]) -> dict[str, Any]:
    """Read one document photo for one family member, compare it with everything else, and say what to fix.
    The photo stays in memory for this request only."""
    key, sess = _web_key(request, response)
    if not _rate_ok("doc:" + key, 30):
        raise HTTPException(429, "Too many photos. Please wait a few minutes.")
    session = _doc_session(key)
    if not session.get("doc_notice_at"):
        raise HTTPException(409, "Please read the note about photos first. · पहले फ़ोटो वाली सूचना पढ़ें।")
    if not any(m["id"] == member_id for m in session["profile"]["members"]):
        raise HTTPException(422, "Choose whose document this is. · बताइए यह किसका दस्तावेज़ है।")
    data = await image.read(doc_read.MAX_UPLOAD_BYTES + 1)
    today = now_ist().date()
    try:
        reading = await run_in_threadpool(doc_read.read_photo, data, today)
    except doc_read.DocReadError as e:
        log_event("degrade", stage="doc_read", error_code=e.code)
        if e.code == "too_large":
            raise HTTPException(413, "Photo too large (max 8 MB). · फ़ोटो बहुत बड़ी है।") from None
        if e.code in ("unsupported_type", "not_an_image"):
            raise HTTPException(415, "Send a JPG or PNG photo. · JPG या PNG फ़ोटो भेजें।") from None
        raise HTTPException(503, "Could not read the photo right now. Please try again. · अभी फ़ोटो नहीं पढ़ पाए, फिर कोशिश करें।") from None
    finally:
        del data  # the photo is never stored
    check = doc_check.add_document(session, member_id, reading, today, now_ist().isoformat(timespec="seconds"))
    log_event("doc_check", doc_type=reading["doc_type"], stage=check["status"],
              result_count=len([i for i in check["issues"] if i["severity"] != "tip"]))
    _persist(key, session, [])
    out = _response(session, [], {"kind": "none"}, sess)
    out["document_check"] = check
    return out


@router.delete("/paatra/documents/{doc_id}")
def web_document_delete(doc_id: str, request: Request, response: Response) -> dict[str, Any]:
    key, sess = _web_key(request, response)
    session = _doc_session(key)
    if not doc_check.remove_document(session, doc_id[:16]):
        raise HTTPException(404, "Document not found.")
    _persist(key, session, [])
    return _response(session, [], {"kind": "none"}, sess)


class DocAgeIn(BaseModel):
    member_id: str = Field(max_length=4)


@router.post("/paatra/documents/use-age")
def web_document_age(body: DocAgeIn, request: Request, response: Response) -> dict[str, Any]:
    """Use the age printed on a checked document instead of the one the family told us. The server works the age
    out again from the stored document; the client only says whose."""
    key, sess = _web_key(request, response)
    session = _doc_session(key)
    age = doc_check.document_age_for(session, body.member_id, now_ist().date())
    if age is None:
        raise HTTPException(409, "No document age to use for this person.")
    msgs, inp = flow.use_document_age(session, body.member_id, age)
    _persist(key, session, msgs)
    return _response(session, msgs, inp, sess)


@router.get("/paatra/audio/{audio_id}")
def audio(audio_id: str) -> Response:
    if len(audio_id) > 40:
        raise HTTPException(404)
    found = get_audio(audio_id)
    if not found:
        raise HTTPException(404)
    data, mime = found
    cache = "public, max-age=86400" if audio_id.startswith("q-") else "private, no-store"
    return Response(data, media_type=mime, headers={"Cache-Control": cache})


# ---------------------------------------------------------------------------
# WhatsApp (Twilio sandbox)


def _twilio_auth() -> tuple[str, str] | None:
    if settings.twilio_api_key_sid and settings.twilio_api_key_secret:
        return settings.twilio_api_key_sid, settings.twilio_api_key_secret.get_secret_value()
    if settings.twilio_account_sid and settings.twilio_auth_token:
        return settings.twilio_account_sid, settings.twilio_auth_token.get_secret_value()
    return None


def _wa_text(m: dict, inp: dict | None) -> str:
    text = m["text_hi"]
    if inp and inp.get("kind") in ("buttons", "consent"):
        opts = inp["options"]
        text += "\n\n" + "\n".join(f"{i}. {o['label_hi']}" for i, o in enumerate(opts, 1))
        text += "\n\n(नंबर लिखकर जवाब दें, या बोलकर भेजें)"
    elif inp and inp.get("kind") == "multi":
        opts = inp["options"] + inp["exclusive"]
        text += "\n\n" + "\n".join(f"{i}. {o['label_hi']}" for i, o in enumerate(opts, 1))
        text += "\n\n(एक या ज़्यादा नंबर लिखें, जैसे: 1, 3 — या बोलकर भेजें)"
    elif inp and inp.get("kind") == "members":
        text += "\n\n(लिखकर या बोलकर बताइए)"
    if inp and inp.get("kind") in ("buttons", "multi", "members"):
        text += "\nपिछला जवाब बदलना हो तो 'वापस' लिखें।"
    return text[:1500]


def _wa_send(to: str, body: str, media_path: str | None = None) -> None:
    auth = _twilio_auth()
    if not (auth and settings.twilio_account_sid):
        log_event("degrade", stage="wa_send", error_code="twilio_not_configured")
        return
    data = {"From": settings.twilio_whatsapp_from, "To": to, "Body": body}
    if media_path and settings.public_base_url:
        data["MediaUrl"] = settings.public_base_url.rstrip("/") + media_path
    with Timer() as t:
        try:
            r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json",
                           auth=auth, data=data, timeout=20)
            ok = r.status_code in (200, 201)
        except httpx.HTTPError:
            ok, r = False, None
    error_code = None
    if not ok:
        error_code = f"http_{getattr(r, 'status_code', 'err')}"
        try:  # Twilio's numeric error code (e.g. 21608, 63007) — no PII, makes the log actionable
            error_code += f":twilio_{r.json().get('code')}"
        except (AttributeError, ValueError):
            pass
    record_cost(stage="wa_send", price_key="twilio_whatsapp_message", units=1, duration_ms=t.ms, ok=ok,
                error_code=error_code)
    if ok:
        record_cost(stage="wa_send", price_key="meta_whatsapp_service_in", units=1, duration_ms=0)


def _wa_results_messages(results: dict) -> list[str]:
    out = []
    for t in results["top"]:
        who = f"{t['member']['relation_hi']} ({t['member']['age']} वर्ष)" if t["member"] else "पूरा परिवार"
        status = "✅ पात्र लगते हैं" if t["status"] == "eligible" else "❔ जाँच ज़रूरी"
        lines = [f"*{t['rank']}. {t['name_hi']}*", f"👤 {who} · {status}", f"💰 {t['benefit_hi']}"]
        if t["why_hi"]:
            lines.append("क्यों: " + "; ".join(t["why_hi"][:4]))
        lines.append("📄 कागज़: " + ", ".join(t["documents_hi"][:5]))
        lines.append("📍 कहाँ: " + t["how_to_apply_hi"])
        for a in (t["conflicts_hi"] + t["actions_hi"])[:2]:
            lines.append("⚠️ " + a)
        lines.append(f"🔗 स्रोत: {t['source_url']} (जाँचा {t['last_checked']}; दूसरी जाँच बाकी)")
        out.append("\n".join(lines)[:1500])
    if results["upcoming"]:
        out.append("🗓️ आने वाली पात्रता:\n" + "\n".join(
            f"• {u['name_hi']} — {u['member']['relation_hi']}: {u['years']} साल में" for u in results["upcoming"]))
    out.append(results["disclaimer_hi"] + "\n'नया' = फिर से शुरू · 'मिटाओ' = सब मिटाएँ")
    return out


def _wa_process(form: dict[str, str], rid: str) -> None:
    request_id_var.set(rid)
    channel_var.set("whatsapp")
    phone = form.get("From", "")
    sess = pseudonym("wa:" + phone)
    session_var.set(sess)
    key = "wa:" + sess
    record_cost(stage="wa_receive", price_key="twilio_whatsapp_message", units=1, duration_ms=0)
    session = store.load(key) or flow.new_session("whatsapp")
    session["phone"] = phone  # encrypted at rest; needed to reply
    text = form.get("Body", "")
    media_type = form.get("MediaContentType0", "")
    if int(form.get("NumMedia", "0") or 0) > 0 and not media_type.startswith("audio/"):
        # Photos and files: the document check runs in the web app for now. Nothing is downloaded or read.
        log_event("degrade", stage="wa_media", error_code="media_not_supported")
        _wa_send(phone, "दस्तावेज़ की फ़ोटो अभी सिर्फ़ वेब ऐप में जाँची जाती है। आपकी फ़ोटो न पढ़ी गई, न सेव हुई। "
                        "यहाँ जवाब लिखकर या बोलकर दें।")
        return
    if int(form.get("NumMedia", "0") or 0) > 0 and media_type.startswith("audio/"):
        try:
            auth = _twilio_auth()
            r = httpx.get(form["MediaUrl0"], auth=auth, timeout=20, follow_redirects=True)
            text = transcribe(r.content, flow.keyterms_for(session)) if r.status_code == 200 else ""
            del r
        except (SpeechError, httpx.HTTPError) as e:
            log_event("degrade", stage="stt", error_code=getattr(e, "code", "media_download_failed"))
            text = ""
        if not text:
            _wa_send(phone, "माफ़ कीजिए, आवाज़ साफ़ नहीं आई। कृपया लिखकर या नंबर से जवाब दें।")
            return
    if session["state"] == "AWAIT_CONSENT" and not session.get("greeted"):
        session["greeted"] = True
        msgs, inp = flow.start(session)
    else:
        msgs, inp = flow.handle(session, {"kind": "text", "text": text}, key)
    bots = [m for m in msgs if m["role"] == "bot"]
    for i, m in enumerate(bots):
        last = i == len(bots) - 1
        media = m["audio_url"] if m.get("audio_url") else None
        _wa_send(phone, _wa_text(m, inp if last else None), media)
    if session["state"] == "RESULTS" and session.get("results_live") and not session.get("results_sent"):
        for body in _wa_results_messages(session["results_live"]):
            _wa_send(phone, body)
        session["results_sent"] = True
    if session["state"] != "DELETED":
        session["messages"] = []  # WhatsApp keeps the chat; we don't need a copy
        store.save(key, "whatsapp", session)


@router.post("/whatsapp/twilio/{secret}", response_class=PlainTextResponse)
async def twilio_webhook(secret: str, request: Request, background: BackgroundTasks) -> str:
    form = {k: str(v) for k, v in (await request.form()).items()}
    if settings.twilio_auth_token:
        from twilio.request_validator import RequestValidator
        url = settings.public_base_url.rstrip("/") + request.url.path
        ok = RequestValidator(settings.twilio_auth_token.get_secret_value()).validate(
            url, form, request.headers.get("X-Twilio-Signature", ""))
    else:
        ok = bool(settings.twilio_webhook_secret) and hmac.compare_digest(secret, settings.twilio_webhook_secret)
    if not ok:
        log_event("security", stage="wa_webhook", error_code="bad_signature")
        raise HTTPException(403)
    sid = form.get("MessageSid", "")
    channel_var.set("whatsapp")
    request.state.paatra_session = pseudonym("wa:" + form.get("From", ""))
    request.state.paatra_channel = "whatsapp"
    if not sid or store.seen_before(sid):
        return "<Response/>"
    if not _rate_ok("wa:" + pseudonym(form.get("From", "")), 60):
        return "<Response/>"
    background.add_task(_wa_process, form, request_id_var.get())
    return "<Response/>"  # acknowledge at once; work happens in the background
