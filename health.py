#!/usr/bin/env python3
"""Fails (so GitHub emails the owner) if a part of the brief has gone stale. Reads data/ only."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
IST = timezone(timedelta(hours=5, minutes=30))


def load(name, default=None):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def problems(now):
    hol, out = load("holidays.json", {}), []
    b, market, extra = load("brief.json")[0], load("market.json"), load("extra.json")
    d = now.date() if now.hour >= 20 else now.date() - timedelta(days=1)
    while d.weekday() > 4 or d.isoformat() in hol:
        d -= timedelta(days=1)
    for label, have in (("NSE prices", market["nifty"][-1]["date"]), ("FII/DII flows", extra["flows"][-1]["date"])):
        if have < d.isoformat():
            out.append(f"{label}: last data is {have}, expected {d}")
    news = b.get("news_at")
    trading_day = now.weekday() < 5 and now.date().isoformat() not in hol
    limit = 5 if trading_day and now.hour >= 10 else 20   # news slots are at most 4 hours apart on trading days
    if news and now - datetime.fromisoformat(news) > timedelta(hours=limit):
        out.append(f"News: last updated {b.get('news_updated_at')}")
    if news and b.get("news_by") == "headlines":
        out.append("Gemini and its backups failed on the last news update, so plain headlines are showing")
    for r in load("cues.json") + extra["extra_cues"]:
        q = r.get("quote_at")
        if q and now - datetime.fromisoformat(q) > timedelta(days=4):
            out.append(f"{r['name']}: quote is from {r['as_of']}")
    if now.month == 1 or (now.month == 12 and now.day > 20):
        year = now.year + (now.month == 12)
        if sum(k.startswith(str(year)) for k in hol) < 5:
            out.append(f"NSE's {year} holiday list hasn't been read: add it to data/holidays.json by hand")
    return out


if __name__ == "__main__":
    found = problems(datetime.now(IST))
    print("\n".join("STALE  " + p for p in found) or "All parts of the brief are fresh.")
    sys.exit(bool(found))
