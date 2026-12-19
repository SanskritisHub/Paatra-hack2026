"""Build an Excel cost report from logs/requests.jsonl.

Usage (from the fastapi folder):  .venv\\Scripts\\python scripts\\cost_report.py
Writes reports/cost_report_<timestamp>.xlsx with: Summary, Operations, Per family, Requests, Prices.

Costs are estimates: usage recorded at call time x the list prices in data/prices.yaml.
Reconcile with the Sarvam, Groq and Twilio dashboards. Groq prices are not confirmed (shown as ₹0).
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
LOGS = sorted((ROOT / "logs").glob("requests.jsonl*"))
HEADER_FILL = PatternFill("solid", fgColor="24452B")
HEADER_FONT = Font(bold=True, color="F8F8F0")
INR = '"₹"#,##0.0000'


def read_lines() -> list[dict]:
    rows = []
    for f in LOGS:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    rows.sort(key=lambda r: r.get("ts", ""))
    return rows


def sheet(wb: Workbook, title: str, headers: list[str], rows: list[list], money_cols: tuple[int, ...] = ()):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append(r)
    for col in money_cols:
        for cell in ws.iter_cols(min_col=col, max_col=col, min_row=2):
            for c in cell:
                c.number_format = INR
    for i, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:300] if i - 1 < len(r)]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(max(width, 10), 60)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252 (no ₹)
    lines = read_lines()
    if not lines:
        print("No log lines found in logs/requests.jsonl — run the app first.")
        return 1
    prices = yaml.safe_load((ROOT / "data" / "prices.yaml").read_text(encoding="utf-8"))
    vendor = [r for r in lines if r.get("type") == "vendor"]
    requests = [r for r in lines if r.get("type") == "request"]

    wb = Workbook()
    wb.remove(wb.active)

    # --- Summary
    by_vendor: dict[str, dict] = defaultdict(lambda: {"calls": 0, "cost": 0.0, "saved": 0.0, "units": defaultdict(float)})
    for r in vendor:
        v = by_vendor[r.get("vendor", "?")]
        v["calls"] += 1
        v["cost"] += r.get("cost_inr", 0) or 0
        if r.get("cache_hit"):
            v["saved"] += (r.get("units", 0) or 0) * (r.get("unit_price_inr") or 0)
        v["units"][r.get("unit", "?")] += r.get("units", 0) or 0
    sessions = {r["session"] for r in vendor if r.get("session") not in (None, "-")}
    families_with_results = {r["session"] for r in lines if r.get("type") == "results"}
    total = sum(v["cost"] for v in by_vendor.values())
    summary_rows = [[k, v["calls"], round(v["cost"], 4), round(v["saved"], 4),
                     ", ".join(f"{round(n, 1)} {u}" for u, n in v["units"].items())] for k, v in sorted(by_vendor.items())]
    summary_rows.append(["TOTAL", sum(v["calls"] for v in by_vendor.values()), round(total, 4),
                         round(sum(v["saved"] for v in by_vendor.values()), 4), ""])
    ws = sheet(wb, "Summary", ["Vendor", "Paid calls (incl. cache hits)", "Cost ₹ (estimate)", "Saved by cache ₹", "Units used"],
               summary_rows, money_cols=(3, 4))
    ws.append([])
    facts = [
        ("Report generated", datetime.now().isoformat(timespec="seconds")),
        ("Log period", f"{lines[0].get('ts')} → {lines[-1].get('ts')}"),
        ("HTTP requests logged", len(requests)),
        ("Sessions (families) with any paid call", len(sessions)),
        ("Families who reached results", len(families_with_results)),
        ("Average cost per family with results ₹", round(total / len(families_with_results), 4) if families_with_results else "n/a"),
        ("Note", "Estimates = recorded usage × list price (data/prices.yaml, read 19 Dec 2026, excl. GST). "
                 "Groq token prices not confirmed from its pricing page → counted as ₹0; tokens are recorded. "
                 "Twilio/Meta WhatsApp fees in USD converted at ₹92.3/$. Sandbox billing not confirmed."),
    ]
    for k, v in facts:
        ws.append([k, v])

    # --- Operations (where the money went, call by call)
    op_rows = []
    for r in vendor:
        saved = (r.get("units", 0) or 0) * (r.get("unit_price_inr") or 0) if r.get("cache_hit") else 0
        op_rows.append([r.get("ts"), r.get("request_id"), r.get("session"), r.get("channel"), r.get("stage"),
                        r.get("vendor"), r.get("operation"), r.get("model"), r.get("units"), r.get("unit"),
                        r.get("unit_price_inr"), r.get("cost_inr", 0), r.get("cost_status"), round(saved, 6),
                        r.get("input_tokens"), r.get("output_tokens"), r.get("duration_ms"), r.get("ok"), r.get("error_code")])
    ws = sheet(wb, "Operations", ["Timestamp (IST)", "Request ID", "Session (pseudonym)", "Channel", "Stage", "Vendor",
                                  "Operation", "Model", "Units", "Unit", "Unit price ₹", "Cost ₹", "Cost status",
                                  "Saved by cache ₹", "Input tokens", "Output tokens", "Duration ms", "OK", "Error"],
               op_rows, money_cols=(11, 12, 14))
    n = len(op_rows) + 1
    ws.append(["TOTAL"] + [""] * 10 + [f"=SUM(L2:L{n})", "", f"=SUM(N2:N{n})"])
    for c in (ws.cell(row=n + 1, column=12), ws.cell(row=n + 1, column=14)):
        c.number_format, c.font = INR, Font(bold=True)

    # --- Per family
    fam: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    meta: dict[str, dict] = defaultdict(dict)
    for r in lines:
        s = r.get("session")
        if s in (None, "-"):
            continue
        m = meta[s]
        m.setdefault("first", r.get("ts"))
        m["last"] = r.get("ts")
        m["channel"] = r.get("channel")
        if r.get("type") == "request":
            fam[s]["requests"] += 1
        if r.get("type") == "question":
            fam[s]["questions"] += 1
        if r.get("type") == "results":
            fam[s]["results"] = 1
        if r.get("type") == "vendor":
            fam[s][f"cost_{r.get('vendor')}"] += r.get("cost_inr", 0) or 0
            fam[s]["cost_total"] += r.get("cost_inr", 0) or 0
            if r.get("stage") == "stt":
                fam[s]["stt_seconds"] += r.get("units", 0) or 0
            if r.get("stage") == "tts" and not r.get("cache_hit"):
                fam[s]["tts_chars"] += r.get("units", 0) or 0
            if r.get("cache_hit"):
                fam[s]["cache_hits"] += 1
    fam_rows = [[s, meta[s].get("channel"), meta[s].get("first"), meta[s].get("last"), int(v["questions"]),
                 "yes" if v["results"] else "no", round(v["stt_seconds"], 1), int(v["tts_chars"]), int(v["cache_hits"]),
                 round(v["cost_sarvam"], 4), round(v["cost_groq"], 4), round(v["cost_twilio"] + v["cost_meta (via twilio)"], 4),
                 round(v["cost_total"], 4)] for s, v in fam.items()]
    sheet(wb, "Per family", ["Session (pseudonym)", "Channel", "First seen", "Last seen", "Questions asked", "Reached results",
                             "Speech-to-text seconds", "Text-to-speech chars (billed)", "Cache hits", "Sarvam ₹", "Groq ₹",
                             "WhatsApp ₹", "Total ₹"], fam_rows, money_cols=(10, 11, 12, 13))

    # --- Requests (debugging)
    req_rows = [[r.get("ts"), r.get("request_id"), r.get("session"), r.get("channel"), r.get("method"), r.get("path"),
                 r.get("status"), r.get("duration_ms")] for r in requests]
    sheet(wb, "Requests", ["Timestamp (IST)", "Request ID", "Session", "Channel", "Method", "Path", "Status", "Duration ms"], req_rows)

    # --- Prices & assumptions
    pr_rows = [[k, v.get("vendor"), v.get("operation"), v.get("unit"), v.get("price_inr"), v.get("price_usd"),
                v.get("price_label"), v.get("source")] for k, v in prices["items"].items()]
    pr_rows.append(["usd_to_inr", "", "exchange rate", "", prices["usd_to_inr"], "", "Project cost plan rate (18 Dec 2026)", ""])
    sheet(wb, "Prices & assumptions", ["Key", "Vendor", "Operation", "Unit", "Price ₹/unit", "Price $/unit", "Label", "Source"], pr_rows)

    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"cost_report_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    wb.save(out)
    print(f"Wrote {out}  ({len(vendor)} paid calls, ₹{total:.4f} total estimate, {len(families_with_results)} families with results)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
