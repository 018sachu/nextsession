"""
Fill NextSession's market data from NSE's public end-of-day files (no login needed).
Run by .github/workflows/market.yml after every push and in the evening; the briefing runs don't touch these fields.

    python3 market_data.py            # update the data files, then run build.py

Writes:
  data/market.json   indices (13), NIFTY and BANK NIFTY daily candles (30), snapshot
  data/extra.json    vix (30 closes), deriv (NIFTY weekly / BANK NIFTY monthly option OI, PCR, max pain,
                     futures), movers (NIFTY 50 constituents already listed there); other keys untouched
  data/stocks.json   last / prev / pct of each listed stock; other fields untouched
  fo_symbols.txt     every underlying in NSE's F&O segment, one per line (the briefing runs check against it)

Sources (nsearchives.nseindia.com, published after each trading day's close):
  content/indices/ind_close_all_DDMMYYYY.csv                    index open/high/low/close
  content/fo/BhavCopy_NSE_FO_0_0_0_YYYYMMDD_F_0000.csv.zip      every F&O contract: close, prev close, OI
  content/cm/BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip      every stock: close, prev close
Only standard-library Python. If NSE can't be reached, the existing numbers are kept and it exits non-zero.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CACHE = ROOT / ".nse_cache"
HOSTS = ["https://nsearchives.nseindia.com", "https://nsearchives.nseindia.in"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://www.nseindia.com/all-reports",
}
IST = timezone(timedelta(hours=5, minutes=30))

# market.json -> indices: page symbol -> name in NSE's index file
INDICES = [
    ("NIFTY 50", "Nifty 50"), ("NIFTY BANK", "Nifty Bank"), ("INDIA VIX", "India VIX"),
    ("NIFTY IT", "Nifty IT"), ("NIFTY AUTO", "Nifty Auto"), ("NIFTY FMCG", "Nifty FMCG"),
    ("NIFTY METAL", "Nifty Metal"), ("NIFTY PHARMA", "Nifty Pharma"), ("NIFTY ENERGY", "Nifty Energy"),
    ("NIFTY REALTY", "Nifty Realty"), ("NIFTY PSU BANK", "Nifty PSU Bank"),
    ("NIFTY FIN SERVICE", "Nifty Financial Services"), ("NIFTY MIDCAP 100", "NIFTY Midcap 100"),
]
CANDLES = 30


def get(path: str) -> bytes | None:
    """Download from NSE's archive (cached for the run). None if not published / not reachable."""
    CACHE.mkdir(exist_ok=True)
    cached = CACHE / path.replace("/", "_")
    if cached.exists():
        return cached.read_bytes()
    for host in HOSTS:
        try:
            with urllib.request.urlopen(urllib.request.Request(host + path, headers=HEADERS), timeout=60) as r:
                data = r.read()
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
        if len(data) < 200 or data[:1] == b"<":  # an HTML error page, not the file
            continue
        cached.write_bytes(data)
        time.sleep(0.3)  # be polite to NSE
        return data
    return None


def csv_rows(data: bytes) -> list[dict]:
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            data = z.read(z.namelist()[0])
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig", "replace"))))


def num(x) -> float | None:
    try:
        return float(str(x).replace(",", "").strip())
    except ValueError:
        return None


def r2(x):
    return None if x is None else round(x, 2)


def pct(last, prev):
    return round((last - prev) / prev * 100, 2) if last is not None and prev else None


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# ------------------------------------------------------------------ indices and candles
def index_history(today: date) -> list[tuple[date, dict]]:
    """[(day, {index name: row})] for the last CANDLES+1 trading days with an index file, oldest first."""
    out, d = [], today
    for _ in range(80):
        if d.weekday() < 5:
            data = get(f"/content/indices/ind_close_all_{d:%d%m%Y}.csv")
            if data:
                out.append((d, {r["Index Name"].strip(): r for r in csv_rows(data)}))
                if len(out) > CANDLES:
                    break
        d -= timedelta(days=1)
    return sorted(out, key=lambda x: x[0])


def update_market(hist) -> date:
    m = load("market.json")
    day, rows = hist[-1]
    indices = []
    for sym, name in INDICES:
        r = rows.get(name)
        if not r:
            continue
        last, chg = num(r["Closing Index Value"]), num(r["Points Change"])
        prev = r2(last - chg) if last is not None and chg is not None else None
        indices.append({"symbol": sym, "last": r2(last), "prev_close": prev, "pct": pct(last, prev)})
    m["indices"] = indices

    def candles(name):
        out = []
        for d, rs in hist[-CANDLES:]:
            r = rs.get(name)
            if r:
                out.append({"date": d.isoformat(), "open": r2(num(r["Open Index Value"])), "high": r2(num(r["High Index Value"])),
                            "low": r2(num(r["Low Index Value"])), "close": r2(num(r["Closing Index Value"]))})
        return out
    m["nifty"], m["bank"] = candles("Nifty 50"), candles("Nifty Bank")
    m["snapshot"] = f"{day.day} {day:%b %Y}, NSE close"
    save("market.json", m)
    return day


# ------------------------------------------------------------------ options, futures, movers, stocks
def latest_bhavcopy(kind: str, today: date) -> tuple[date, list[dict]] | tuple[None, None]:
    d = today
    for _ in range(10):
        if d.weekday() < 5:
            data = get(f"/content/{kind.lower()}/BhavCopy_NSE_{kind}_0_0_0_{d:%Y%m%d}_F_0000.csv.zip")
            if data:
                return d, csv_rows(data)
        d -= timedelta(days=1)
    return None, None


def chain(fo: list[dict], sym: str, spot: float, step: int, rows_lo: int, rows_hi: int, pcr_span: int, monthly: bool):
    trade = fo[0]["TradDt"]
    opts = [r for r in fo if r["TckrSymb"] == sym and r["FinInstrmTp"] == "IDO" and r["XpryDt"] > trade]
    if not opts:
        return None
    exps = sorted({r["XpryDt"] for r in opts})
    by_month: dict[str, list] = {}
    for e in exps:
        by_month.setdefault(e[:7], []).append(e)
    month_ends = {v[-1] for v in by_month.values()}
    expiry = next((e for e in exps if e in month_ends), exps[0]) if monthly else exps[0]
    oi: dict[float, dict] = {}
    for r in opts:
        if r["XpryDt"] != expiry:
            continue
        k = num(r["StrkPric"])
        if k is None or k % step:
            continue
        oi.setdefault(k, {"ce": 0, "pe": 0})["ce" if r["OptnTp"] == "CE" else "pe"] += int(num(r["OpnIntrst"]) or 0)
    near = {k: v for k, v in oi.items() if spot - pcr_span <= k <= spot + pcr_span}
    if not near:
        return None
    ce_tot, pe_tot = sum(v["ce"] for v in near.values()), sum(v["pe"] for v in near.values())

    def pain(s):  # what option buyers would collect if the index settled at s
        return sum(v["ce"] * max(0.0, s - k) + v["pe"] * max(0.0, k - s) for k, v in near.items())
    max_pain = min(near, key=pain)
    rows = [{"strike": int(k), "ce": v["ce"], "pe": v["pe"]} for k, v in sorted(oi.items())
            if spot - rows_lo <= k <= spot + rows_hi]
    ed = date.fromisoformat(expiry)
    futs = sorted((r for r in fo if r["TckrSymb"] == sym and r["FinInstrmTp"] == "IDF" and r["XpryDt"] > trade),
                  key=lambda r: r["XpryDt"])
    fut = None
    if futs:
        f = futs[0]
        fd = date.fromisoformat(f["XpryDt"])
        fut = {"label": f"{'NIFTY' if sym == 'NIFTY' else 'BANK NIFTY'} {fd:%b} futures", "last": r2(num(f["ClsPric"])),
               "prev": r2(num(f["PrvsClsgPric"])), "oi": int(num(f["OpnIntrst"]) or 0)}
    lo, hi = min(near), max(near)
    return {
        "expiry": f"{ed:%a} {ed.day} {ed:%b %Y} ({'monthly' if expiry in month_ends else 'weekly'})",
        "spot": r2(spot), "fut": fut, "pcr": round(pe_tot / ce_tot, 2) if ce_tot else None,
        "pcr_note": f"strikes {int(lo):,}–{int(hi):,}", "max_pain": int(max_pain), "rows": rows, "step": step,
    }


def update_extra(hist, fo_day, fo, cm) -> None:
    e = load("extra.json")
    e["vix"] = [{"date": d.isoformat(), "close": r2(num(rs["India VIX"]["Closing Index Value"]))}
                for d, rs in hist[-CANDLES:] if "India VIX" in rs]
    if fo:
        closes = {name: num(rs[name]["Closing Index Value"]) for name in ("Nifty 50", "Nifty Bank")
                  for d, rs in hist if d == fo_day and name in rs}
        for key, sym, name, step, lo, hi, span, monthly in (
                ("nifty", "NIFTY", "Nifty 50", 100, 1100, 1400, 1600, False),
                ("bank", "BANKNIFTY", "Nifty Bank", 500, 4000, 4000, 4000, True)):
            spot = closes.get(name)
            c = chain(fo, sym, spot, step, lo, hi, span, monthly) if spot else None
            if c:
                e["deriv"][key] = {**e["deriv"].get(key, {}), **c,
                                   "name": "NIFTY 50" if sym == "NIFTY" else "BANK NIFTY"}
        e["deriv"]["as_of"] = f"{fo_day.day} {fo_day:%b %Y} close"
    if cm:
        px = {r["TckrSymb"]: r for r in cm if r["SctySrs"] in ("EQ", "BE", "BZ")}
        movers = []
        for mv in e.get("movers", []):
            r = px.get(mv["symbol"])
            if r:
                last, prev = r2(num(r["ClsPric"])), r2(num(r["PrvsClsgPric"]))
                movers.append({"symbol": mv["symbol"], "last": last, "prev": prev, "pct": pct(last, prev)})
            else:
                print(f"movers: {mv['symbol']} not in the equity bhavcopy (renamed or delisted?); kept as is")
                movers.append(mv)
        e["movers"] = movers
    save("extra.json", e)


def update_stocks(cm) -> None:
    s = load("stocks.json")
    px = {r["TckrSymb"]: r for r in cm if r["SctySrs"] in ("EQ", "BE", "BZ")}
    for row in s:
        r = px.get(row.get("symbol"))
        if r:
            last, prev = r2(num(r["ClsPric"])), r2(num(r["PrvsClsgPric"]))
            row.update({"last": last, "prev": prev, "pct": pct(last, prev)})
    save("stocks.json", s)


def main() -> int:
    today = datetime.now(IST).date()
    hist = index_history(today)
    if len(hist) < 2:
        print("NSE index files not reachable: market data left as it was")
        return 1
    day = update_market(hist)
    fo_day, fo = latest_bhavcopy("FO", today)
    _, cm = latest_bhavcopy("CM", today)
    update_extra(hist, fo_day, fo, cm)
    if cm:
        update_stocks(cm)
    if fo:
        syms = sorted({r["TckrSymb"] for r in fo if r["FinInstrmTp"] in ("STF", "STO", "IDF", "IDO")})
        (ROOT / "fo_symbols.txt").write_text("\n".join(syms) + "\n", encoding="utf-8", newline="\n")
    print(f"market data: index close {day}, F&O bhavcopy {fo_day}, equity bhavcopy {'ok' if cm else 'missing'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
