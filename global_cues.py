"""Refresh US and European index cues from Yahoo Finance regular-session quotes."""
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

MARKETS = {
    "spx": ("^GSPC", "America/New_York"),
    "ixic": ("^IXIC", "America/New_York"),
    "dji": ("^DJI", "America/New_York"),
    "ftse": ("^FTSE", "Europe/London"),
    "dax": ("^GDAXI", "Europe/Berlin"),
    "cac": ("^FCHI", "Europe/Paris"),
}
INDIA = ZoneInfo("Asia/Kolkata")
CUES = Path(__file__).resolve().parent / "data" / "cues.json"


def fetch_quote(symbol):
    encoded = quote(symbol, safe="")
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{encoded}?range=1d&interval=5m"
        try:
            request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(request, timeout=10) as response:
                return json.load(response)["chart"]["result"][0]["meta"]
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            print(f"{symbol}: {host}: {error}", file=sys.stderr)
    return None


def update_row(row, symbol, exchange_zone, meta, now):
    stamp = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc)
    previous_stamp = row.get("quote_at")
    if stamp > now or stamp.astimezone(exchange_zone).date() != now.astimezone(exchange_zone).date():
        return
    if previous_stamp and stamp < datetime.fromisoformat(previous_stamp):
        return
    price = float(meta["regularMarketPrice"])
    previous_close = float(meta.get("previousClose") or meta["chartPreviousClose"])
    if not all(math.isfinite(value) and value > 0 for value in (price, previous_close)):
        return
    change = price - previous_close
    regular = meta.get("currentTradingPeriod", {}).get("regular", {})
    is_close = regular.get("end") == meta["regularMarketTime"]
    local = stamp.astimezone(INDIA)
    session = "close" if is_close else "session quote"
    row.update(
        level=round(price, 2),
        change=round(change, 2),
        change_pct=round(change / previous_close * 100, 2),
        as_of=f"{local.day} {local:%b, %H:%M} IST ({session})",
        quote_at=stamp.isoformat(),
        note="Regular-session index reading. Change is versus the previous close.",
        source="Yahoo Finance",
        source_url=f"https://finance.yahoo.com/quote/{quote(symbol, safe='')}/",
    )


def main():
    original = CUES.read_text(encoding="utf-8")
    rows = json.loads(original)
    updated = False
    for row in rows:
        market = MARKETS.get(row["id"])
        if market is None:
            continue
        symbol, zone_name = market
        meta = fetch_quote(symbol)
        if meta is None:
            continue
        before = row.copy()
        try:
            update_row(row, symbol, ZoneInfo(zone_name), meta, datetime.now(timezone.utc))
        except (KeyError, OSError, OverflowError, TypeError, ValueError) as error:
            print(f"{symbol}: invalid quote: {error}", file=sys.stderr)
        updated |= row != before
    if updated:
        temporary = CUES.with_suffix(".tmp")
        temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        temporary.replace(CUES)


if __name__ == "__main__":
    main()
