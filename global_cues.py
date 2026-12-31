"""Refresh GIFT Nifty (NSE IX) and US, European and Asian index cues (Yahoo Finance regular-session quotes)."""
import json
import math
import sys
from datetime import datetime, timedelta, timezone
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
    "kospi": ("^KS11", "Asia/Seoul"),
    "nikkei": ("^N225", "Asia/Tokyo"),
    "hsi": ("^HSI", "Asia/Hong_Kong"),
    "shcomp": ("000001.SS", "Asia/Shanghai"),
}
NSEIX_URL = "https://www.nseix.com/api/derivatives-watch?inst_type1=IDX&inst_type2=STK&type=live"
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nseix.com/",
}
INDIA = ZoneInfo("Asia/Kolkata")
CUES = Path(__file__).resolve().parent / "data" / "cues.json"
MARKET = CUES.with_name("market.json")
INDIAN = {"NIFTY 50": "^NSEI", "NIFTY BANK": "^NSEBANK", "INDIA VIX": "^INDIAVIX"}


def fetch_quote(symbol):
    encoded = quote(symbol, safe="")
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        url = f"https://{host}/v8/finance/chart/{encoded}?range=5d&interval=1d"
        try:
            request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(request, timeout=10) as response:
                return json.load(response)["chart"]["result"][0]
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            print(f"{symbol}: {host}: {error}", file=sys.stderr)
    return None


def previous_session_close(result, exchange_zone, session_date):
    """Close of the last daily bar before session_date. Yahoo's meta previousClose is sometimes a day stale."""
    closes = result.get("indicators", {}).get("quote", [{}])[0].get("close") or []
    earlier = [
        close
        for stamp, close in zip(result.get("timestamp") or [], closes)
        if close and datetime.fromtimestamp(stamp, timezone.utc).astimezone(exchange_zone).date() < session_date
    ]
    return earlier[-1] if earlier else None


def update_row(row, symbol, exchange_zone, result, now):
    meta = result["meta"]
    stamp = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc)
    previous_stamp = row.get("quote_at")
    if stamp > now or stamp.astimezone(exchange_zone).date() != now.astimezone(exchange_zone).date():
        return
    if previous_stamp and stamp < datetime.fromisoformat(previous_stamp):
        return
    price = float(meta["regularMarketPrice"])
    previous_close = float(
        previous_session_close(result, exchange_zone, stamp.astimezone(exchange_zone).date())
        or meta.get("previousClose")
        or meta["chartPreviousClose"]
    )
    if not all(math.isfinite(value) and value > 0 for value in (price, previous_close)):
        return
    change = price - previous_close
    regular = meta.get("currentTradingPeriod", {}).get("regular", {})
    is_close = bool(regular.get("end")) and meta["regularMarketTime"] >= regular["end"]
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


def fetch_gift():
    """Return the most-traded GIFT Nifty futures contract from NSE IX's live derivatives watch."""
    try:
        with urlopen(Request(NSEIX_URL, headers=BROWSER_HEADERS), timeout=15) as response:
            rows = json.load(response)["data"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"GIFT Nifty: NSE IX: {error}", file=sys.stderr)
        return None
    futures = [r for r in rows if r.get("SYMBOL") == "NIFTY" and r.get("INSTRUMENTTYPE") == "FUTIDX" and r.get("LASTPRICE")]
    if not futures:
        print("GIFT Nifty: NSE IX returned no NIFTY futures", file=sys.stderr)
        return None
    return max(futures, key=lambda r: r.get("CONTRACTSTRADED") or 0)


def update_gift(row, quote, now):
    stamp = datetime.strptime(quote["TIMESTMP"], "%d-%b-%Y %H:%M:%S").replace(tzinfo=INDIA)
    previous_stamp = row.get("quote_at")
    if stamp > now + timedelta(minutes=5) or (previous_stamp and stamp <= datetime.fromisoformat(previous_stamp)):
        return
    price = float(quote["LASTPRICE"])
    change = float(quote["CHANGE"])
    previous_close = price - change
    if not all(math.isfinite(value) and value > 0 for value in (price, previous_close)):
        return
    month = datetime.strptime(quote["EXPIRYDATE"], "%d-%b-%Y")
    row.update(
        name=f"GIFT Nifty ({month:%b} futures)",
        level=round(price, 2),
        change=round(change, 2),
        change_pct=round(change / previous_close * 100, 2),
        as_of=f"{stamp.day} {stamp:%b, %H:%M} IST (NSE IX last trade)",
        quote_at=stamp.isoformat(),
        note=(
            f"Last traded price of the GIFT Nifty {month:%b %Y} futures contract on NSE IX; change is versus the "
            f"contract's previous close of {previous_close:,.2f}. GIFT futures typically trade at a premium to the "
            "Nifty cash index."
        ),
        source="NSE IX",
        source_url="https://www.nseix.com/derivative-watch",
    )


def live_row(result, now):
    """(quote, time) for an Indian index if it has traded today, or None."""
    meta = result["meta"]
    stamp = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc).astimezone(INDIA)
    start = meta.get("currentTradingPeriod", {}).get("regular", {}).get("start")
    if stamp > now or stamp.date() != now.astimezone(INDIA).date() or (start and meta["regularMarketTime"] < start):
        return None
    price, prev = float(meta["regularMarketPrice"]), previous_session_close(result, INDIA, stamp.date())
    if not prev or not all(math.isfinite(v) and v > 0 for v in (price, prev)) or abs(price / prev - 1) > (0.25 if prev > 1000 else 2):
        return None
    return {"last": round(price, 2), "pct": round((price / prev - 1) * 100, 2)}, stamp


def update_live(now):
    """Today's NIFTY 50, BANK NIFTY and India VIX, kept beside NSE's closing data. The page uses them only until today's close arrives."""
    rows, times = {}, []
    for symbol, yahoo in INDIAN.items():
        result = fetch_quote(yahoo)
        try:
            got = live_row(result, now) if result else None
        except (KeyError, OSError, OverflowError, TypeError, ValueError) as error:
            print(f"{yahoo}: invalid quote: {error}", file=sys.stderr)
            continue
        if got:
            rows[symbol] = got[0]
            times.append(got[1])
    if len(rows) < len(INDIAN):   # all three or none, so the page never mixes today's prices with yesterday's
        return
    at = min(times)
    market = json.loads(MARKET.read_text(encoding="utf-8"))
    market["live"] = {"date": at.date().isoformat(), "time": f"{at:%H:%M}", "rows": rows}
    temporary = MARKET.with_suffix(".tmp")
    temporary.write_text(json.dumps(market, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temporary.replace(MARKET)


def main():
    original = CUES.read_text(encoding="utf-8")
    rows = json.loads(original)
    updated = False
    now = datetime.now(timezone.utc)
    update_live(now)
    for row in rows:
        if row["id"] == "gift":
            quote = fetch_gift()
            if quote is None:
                continue
            before = row.copy()
            try:
                update_gift(row, quote, now)
            except (KeyError, OverflowError, TypeError, ValueError) as error:
                print(f"GIFT Nifty: invalid quote: {error}", file=sys.stderr)
            updated |= row != before
            continue
        market = MARKETS.get(row["id"])
        if market is None:
            continue
        symbol, zone_name = market
        result = fetch_quote(symbol)
        if result is None:
            continue
        before = row.copy()
        try:
            update_row(row, symbol, ZoneInfo(zone_name), result, now)
        except (KeyError, OSError, OverflowError, TypeError, ValueError) as error:
            print(f"{symbol}: invalid quote: {error}", file=sys.stderr)
        updated |= row != before
    if updated:
        temporary = CUES.with_suffix(".tmp")
        temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        temporary.replace(CUES)


if __name__ == "__main__":
    main()
