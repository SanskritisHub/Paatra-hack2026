"""Request log (JSON lines, timestamped) and cost meter.

The log is an allow-list: only the fields below are ever written. Phone numbers, names,
transcripts, answers and audio never reach the log.
"""

from __future__ import annotations

import contextvars
import hashlib
import hmac
import json
import logging
import sys
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

import yaml

from app.paatra.settings import settings

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = ROOT / "logs"
LOG_FILE = LOG_DIR / "requests.jsonl"

ALLOWED = {
    "ts", "type", "request_id", "session", "channel", "method", "path", "status", "duration_ms",
    "stage", "vendor", "model", "operation", "units", "unit", "unit_price_inr", "cost_inr",
    "cost_status", "input_tokens", "output_tokens", "cache_hit", "ok", "error_code", "state",
    "fact", "question_no", "result_count", "price_key", "doc_type",
}

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
session_var: contextvars.ContextVar[str] = contextvars.ContextVar("session", default="-")
channel_var: contextvars.ContextVar[str] = contextvars.ContextVar("channel", default="-")

_logger: logging.Logger | None = None
_debug: dict[str, deque] = defaultdict(lambda: deque(maxlen=60))  # per-session turns, memory only


def now_ist() -> datetime:
    return datetime.now(IST)


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def pseudonym(raw: str) -> str:
    """HMAC of a session id or phone number. Used in logs instead of the raw value."""
    return hmac.new(settings.hmac_pepper.encode(), raw.encode(), hashlib.sha256).hexdigest()[:16]


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        LOG_DIR.mkdir(exist_ok=True)
        lg = logging.getLogger("paatra.requests")
        lg.setLevel(logging.INFO)
        lg.propagate = False
        h = RotatingFileHandler(LOG_FILE, maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(message)s"))
        lg.addHandler(h)
        if settings.log_stdout:  # same allow-listed lines; a container's files are lost on restart
            s = logging.StreamHandler(sys.stdout)
            s.setFormatter(logging.Formatter("%(message)s"))
            lg.addHandler(s)
        _logger = lg
    return _logger


def log_event(type_: str, **fields: Any) -> dict:
    rec = {
        "ts": now_ist().isoformat(timespec="milliseconds"),
        "type": type_,
        "request_id": request_id_var.get(),
        "session": session_var.get(),
        "channel": channel_var.get(),
    }
    rec.update({k: v for k, v in fields.items() if k in ALLOWED and v is not None})
    _get_logger().info(json.dumps(rec, ensure_ascii=False))
    return rec


@lru_cache(maxsize=1)
def prices() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "data" / "prices.yaml").read_text(encoding="utf-8"))


def unit_price_inr(price_key: str) -> float | None:
    p = prices()
    item = p["items"][price_key]
    if item.get("price_inr") is not None:
        return float(item["price_inr"])
    if item.get("price_usd") is not None:
        return float(item["price_usd"]) * float(p["usd_to_inr"])
    return None


def record_cost(*, stage: str, price_key: str, units: float, duration_ms: int, ok: bool = True,
                model: str | None = None, error_code: str | None = None, cache_hit: bool = False,
                input_tokens: int | None = None, output_tokens: int | None = None) -> float:
    """Log one vendor call with its cost. Returns cost in ₹ (0 for cache hits and unpriced items)."""
    item = prices()["items"][price_key]
    price = unit_price_inr(price_key)
    billable = 0 if cache_hit else units
    cost = round(billable * price, 6) if price is not None else 0.0
    cost_status = "cache_hit" if cache_hit else ("priced" if price is not None else "unpriced")
    log_event("vendor", stage=stage, vendor=item["vendor"], operation=item["operation"], model=model,
              units=round(units, 3), unit=item["unit"], unit_price_inr=price, cost_inr=cost,
              cost_status=cost_status, duration_ms=duration_ms, ok=ok, error_code=error_code,
              cache_hit=cache_hit, input_tokens=input_tokens, output_tokens=output_tokens,
              price_key=price_key)
    add_debug(stage, item["vendor"], duration_ms, cost)
    return cost


def add_debug(stage: str, vendor: str | None, duration_ms: int, cost: float) -> None:
    _debug[session_var.get()].append({
        "request_id": request_id_var.get(), "at": now_ist().isoformat(timespec="seconds"),
        "stage": stage, "vendor": vendor, "duration_ms": duration_ms, "cost_inr": round(cost, 4),
    })


def debug_turns(session: str) -> list[dict]:
    return list(_debug.get(session, []))


def forget_debug(session: str) -> None:
    _debug.pop(session, None)


class Timer:
    def __enter__(self) -> "Timer":
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.ms = int((time.perf_counter() - self.t0) * 1000)
