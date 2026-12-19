"""Sarvam speech: speech-to-text (Saaras v4) and text-to-speech (Bulbul v3), with an audio cache.

Privacy and storage:
- Incoming voice notes stay in memory: converted with ffmpeg through pipes, sent to Sarvam, dropped.
- Question audio has no personal data, so it is cached on disk by hash and reused for every family
  (this is the main cost saving: each question is synthesised once).
- Personal audio (the results summary) is kept in memory only, for a short time, never on disk.
"""

from __future__ import annotations

import base64
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from collections import OrderedDict
from pathlib import Path

import httpx

from app.paatra.ops import Timer, log_event, record_cost
from app.paatra.settings import settings

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "audio_cache"
CACHE_LIMIT_BYTES = 50 * 1024 * 1024
MAX_UPLOAD_BYTES = 1_000_000
MAX_SECONDS = 30
SARVAM = "https://api.sarvam.ai"

_private_audio: OrderedDict[str, tuple[float, bytes, str]] = OrderedDict()  # id -> (expires, bytes, mime)


class SpeechError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    pattern = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe")
    hits = glob.glob(pattern)
    return hits[0] if hits else None


def to_wav_16k(data: bytes) -> tuple[bytes, float]:
    """Convert any browser/WhatsApp audio to 16 kHz mono WAV in memory. Returns (wav, seconds)."""
    if data[:4] == b"RIFF":
        wav = data
    else:
        exe = _ffmpeg()
        if not exe:
            raise SpeechError("ffmpeg_missing")
        p = subprocess.run(
            [exe, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-t", str(MAX_SECONDS),
             "-ac", "1", "-ar", "16000", "-f", "wav", "pipe:1"],
            input=data, capture_output=True, timeout=20,
        )
        if p.returncode != 0 or len(p.stdout) < 100:
            raise SpeechError("audio_decode_failed")
        wav = p.stdout
    # PCM 16-bit mono 16 kHz after conversion; for RIFF input estimate from header byte rate
    byte_rate = int.from_bytes(wav[28:32], "little") or 32000
    seconds = max(0.0, (len(wav) - 44) / byte_rate)
    return wav, seconds


# Sarvam answers these when the key itself is the problem (invalid, out of credits, rate limited):
# only then is the next backup key worth trying. Bad input or a Sarvam outage fails the same on every key.
_KEY_REJECTED = {401, 402, 403, 429}


def _sarvam_keys() -> list[str]:
    keys = [settings.sarvam_api_key.get_secret_value()] if settings.sarvam_api_key else []
    if settings.sarvam_api_key_backups:
        keys += [k.strip() for k in settings.sarvam_api_key_backups.get_secret_value().split(",")]
    return [k for k in dict.fromkeys(keys) if k]


def _sarvam_post(stage: str, path: str, **kwargs) -> httpx.Response | None:
    """POST to Sarvam with the main key; move to the next backup key only when a key is rejected."""
    keys = _sarvam_keys()
    for i, key in enumerate(keys):
        try:
            r = httpx.post(f"{SARVAM}{path}", headers={"api-subscription-key": key}, timeout=30, **kwargs)
        except httpx.HTTPError:
            return None
        if r.status_code not in _KEY_REJECTED or i == len(keys) - 1:
            return r
        log_event("sarvam_key_fallback", stage=stage, status=r.status_code, operation=f"key_{i + 2}")
    return None


def transcribe(audio: bytes, keyterms: list[str] | None = None) -> str:
    """Hindi speech to text. keyterms (saaras:v4 only) bias recognition toward the answers this
    question expects, e.g. "गाँव", "शहर" or relation words; they don't force them."""
    if not _sarvam_keys():
        raise SpeechError("stt_not_configured")
    if len(audio) > MAX_UPLOAD_BYTES * 3:
        raise SpeechError("audio_too_large")
    wav, seconds = to_wav_16k(audio)
    if seconds < 0.3:
        raise SpeechError("audio_too_short")
    with Timer() as t:
        form = _stt_form(keyterms)
        r = _sarvam_post("stt", "/speech-to-text", files={"file": ("note.wav", wav, "audio/wav")}, data=form)
        if r is not None and r.status_code == 400 and "keyterms" in form:
            # The expected words only help; if Sarvam refuses them, the person's answer still matters more.
            log_event("degrade", stage="stt", error_code="keyterms_rejected")
            form.pop("keyterms")
            r = _sarvam_post("stt", "/speech-to-text", files={"file": ("note.wav", wav, "audio/wav")}, data=form)
        ok = r is not None and r.status_code == 200
    record_cost(stage="stt", price_key="sarvam_stt", units=seconds, duration_ms=t.ms, ok=ok,
                model=settings.sarvam_stt_model, error_code=None if ok else f"http_{getattr(r, 'status_code', 'err')}")
    if not ok:
        raise SpeechError("stt_failed")
    return (r.json().get("transcript") or "").strip()


def _keyterm_parts(term: str) -> list[str]:
    """Sarvam rejects a keyterm containing ',' or ';' (HTTP 400, "send each keyterm as a separate item"), so
    "हाँ, सबका है" -> "हाँ", "सबका है" and "₹46,080 तक" -> "₹46080 तक"."""
    term = re.sub(r"(?<=\d),(?=\d)", "", term)
    return [p.strip()[:64] for p in re.split(r"[,;]", term) if p.strip()]


def _stt_form(keyterms: list[str] | None) -> dict[str, str]:
    data = {"model": settings.sarvam_stt_model, "language_code": "hi-IN", "mode": "transcribe"}
    terms = [p for t in (keyterms or []) if t for p in _keyterm_parts(t)]
    if terms and settings.sarvam_stt_model.startswith("saaras:v4"):
        data["keyterms"] = json.dumps(list(dict.fromkeys(terms))[:50], ensure_ascii=False)
    return data


def _tts_call(text: str, codec: str) -> bytes:
    if not _sarvam_keys():
        raise SpeechError("tts_not_configured")
    body = {"text": text[:2400], "target_language_code": "hi-IN", "model": settings.sarvam_tts_model}
    if codec == "mp3":
        body["output_audio_codec"] = "mp3"
    with Timer() as t:
        r = _sarvam_post("tts", "/text-to-speech", json=body)
        ok = r is not None and r.status_code == 200
    record_cost(stage="tts", price_key="sarvam_tts_bulbul_v3", units=len(text), duration_ms=t.ms, ok=ok,
                model=settings.sarvam_tts_model, error_code=None if ok else f"http_{getattr(r, 'status_code', 'err')}")
    if not ok:
        raise SpeechError("tts_failed")
    return base64.b64decode(r.json()["audios"][0])


def _trim_cache() -> None:
    files = sorted(CACHE_DIR.glob("*.*"), key=lambda p: p.stat().st_atime)
    total = sum(p.stat().st_size for p in files)
    while files and total > CACHE_LIMIT_BYTES:
        f = files.pop(0)
        total -= f.stat().st_size
        f.unlink(missing_ok=True)


def cached_tts(text: str, codec: str = "mp3") -> str:
    """Synthesize non-personal text (questions, fixed replies) once; return an audio id."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{settings.sarvam_tts_model}|{codec}|{text}".encode()).hexdigest()[:20]
    ext = "mp3" if codec == "mp3" else "wav"
    path = CACHE_DIR / f"q-{key}.{ext}"
    if path.exists():
        record_cost(stage="tts", price_key="sarvam_tts_bulbul_v3", units=len(text), duration_ms=0,
                    cache_hit=True, model=settings.sarvam_tts_model)
        return f"q-{key}"
    path.write_bytes(_tts_call(text, codec))
    _trim_cache()
    return f"q-{key}"


def private_tts(text: str, codec: str = "mp3", ttl_seconds: int = 3600) -> str:
    """Synthesize personal text (a family's results); kept in memory only, expires after ttl."""
    audio = _tts_call(text, codec)
    aid = "p-" + hashlib.sha256(os.urandom(16)).hexdigest()[:20]
    _private_audio[aid] = (time.time() + ttl_seconds, audio, "audio/mpeg" if codec == "mp3" else "audio/wav")
    while len(_private_audio) > 200:
        _private_audio.popitem(last=False)
    return aid


def get_audio(aid: str) -> tuple[bytes, str] | None:
    if aid.startswith("q-") and all(c.isalnum() or c == "-" for c in aid):
        for ext, mime in (("mp3", "audio/mpeg"), ("wav", "audio/wav")):
            p = CACHE_DIR / f"{aid}.{ext}"
            if p.exists():
                return p.read_bytes(), mime
        return None
    item = _private_audio.get(aid)
    if not item:
        return None
    expires, data, mime = item
    if time.time() > expires:
        _private_audio.pop(aid, None)
        return None
    return data, mime


def safe_tts(fn, *args, **kw) -> str | None:
    """Never let speech failure block a reply: degrade to text-only."""
    try:
        return fn(*args, **kw)
    except SpeechError as e:
        log_event("degrade", stage="tts", error_code=e.code)
        return None
