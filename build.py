#!/usr/bin/env python3
"""Rebuild index.html from template.html and the JSON files in data/.

Usage: python3 build.py
Checks that each data file parses and has its required keys, then writes index.html.
"""
import json, sys, pathlib
import re, hashlib
from datetime import datetime, timedelta, timezone

NUMERIC = {"level", "change", "change_pct", "last", "prev", "pct", "prev_close", "open", "high",
           "low", "close", "oi", "ce", "pe", "strike", "fii", "dii", "spot", "pcr", "max_pain",
           "mtd_fii", "mtd_dii", "step", "rank"}
BAD_TEXT = re.compile(r"<\s*(script|iframe|object|embed|svg|img|link|meta|style|form|base)\b|javascript:|data:text|vbscript:|\bon[a-z]+\s*=", re.I)
BAD_TEMPLATE = re.compile(r"<script[^>]+src=|\bfetch\s*\(|XMLHttpRequest|WebSocket|\beval\s*\(|new Function|document\.cookie(?!\.match\(/\(\?:\^\|; \)ns-theme=| = \x22ns-theme=)|sendBeacon|importScripts", re.I)

def check(obj, path="data"):
    """Reject anything in the data files that could inject code or point somewhere unsafe."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}"
            if k in NUMERIC and v is not None and not (isinstance(v, (int, float)) and not isinstance(v, bool)):
                sys.exit(f"{p}: must be a number or null, got {type(v).__name__}")
            if k.endswith("url") and v not in (None, "") and not (isinstance(v, str) and v.startswith("https://")):
                sys.exit(f"{p}: links must start with https://")
            check(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            check(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        if len(obj) > 2500:
            sys.exit(f"{path}: text longer than 2,500 characters")
        if BAD_TEXT.search(obj):
            sys.exit(f"{path}: contains markup or a script-like pattern, which isn't allowed in data")
    elif not (obj is None or isinstance(obj, (bool, int, float))):
        sys.exit(f"{path}: unexpected value type {type(obj).__name__}")

HEADERS = """/*
  Content-Security-Policy: default-src 'none'; script-src '{script_hash}'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; upgrade-insecure-requests
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  Cross-Origin-Opener-Policy: same-origin

/data/*
  X-Robots-Tag: noindex
"""


ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / "data"

REQUIRED = {
    "brief.json": list, "cues.json": list, "events.json": list, "stories.json": list,
    "market.json": dict, "extra.json": dict, "regulatory.json": list, "stocks.json": list,
}

def load(name):
    obj = json.loads((DATA / name).read_text(encoding="utf-8"))
    if not isinstance(obj, REQUIRED[name]):
        sys.exit(f"{name}: expected {REQUIRED[name].__name__}")
    return obj

def main():
    brief, cues, events, stories = (load(n) for n in ["brief.json", "cues.json", "events.json", "stories.json"])
    market, extra = load("market.json"), load("extra.json")
    regulatory = load("regulatory.json") if (DATA / "regulatory.json").exists() else []
    stocks = load("stocks.json") if (DATA / "stocks.json").exists() else []
    for k in ["snapshot", "indices", "nifty", "bank"]:
        if k not in market: sys.exit(f"market.json missing {k}")
    for k in ["deriv", "vix", "flows", "flows_src", "movers", "extra_cues"]:
        if k not in extra: sys.exit(f"extra.json missing {k}")
    if len(market["nifty"]) < 20 or len(market["bank"]) < 20:
        sys.exit("market.json needs at least 20 daily candles for each index")
    D = {"brief": brief, "cues": cues, "events": events, "stories": stories, "regulatory": regulatory, "stocks": stocks, **market}
    dump = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    tpl = (ROOT / "template.html").read_text(encoding="utf-8")
    if "__DATA__" not in tpl or "__EXTRA__" not in tpl:
        sys.exit("template.html is missing a placeholder")
    check(D); check(extra)
    if BAD_TEMPLATE.search(tpl):
        sys.exit("template.html loads or sends data in a way that isn't allowed (external script, fetch, eval, cookies)")
    if tpl.count("<script") != 1:
        sys.exit("template.html must contain exactly one inline <script>")
    out = tpl.replace("__DATA__", dump(D)).replace("__EXTRA__", dump(extra))
    index = ROOT / "index.html"
    if "__PAGE_UPDATED__" in out:
        fingerprint = hashlib.sha256(out.encode("utf-8")).hexdigest()
        previous = index.read_text(encoding="utf-8") if index.exists() else ""
        stamp = re.search(r'const pageUpdated = "([^"]+)"; // ([0-9a-f]{64})', previous)
        if stamp and stamp[2] == fingerprint:
            updated = stamp[1]
        else:
            now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
            updated = f"{now:%a} {now.day} {now:%b %Y, %H:%M} IST"
        out = out.replace('"__PAGE_UPDATED__";', f'"{updated}"; // {fingerprint}', 1)
    body = out[out.index("<script>") + len("<script>"):out.rindex("</script>")]
    digest = "sha256-" + __import__("base64").b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
    csp = ("default-src 'none'; script-src '" + digest + "'; style-src 'unsafe-inline' https://fonts.googleapis.com; "
           "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'none'; base-uri 'none'; "
           "form-action 'none'; object-src 'none'; upgrade-insecure-requests")
    if out.count("__CSP__") != 1:
        sys.exit("template.html must contain the __CSP__ placeholder once")
    out = out.replace("__CSP__", csp)
    index.write_text(out, encoding="utf-8")
    (ROOT / "_headers").write_text(HEADERS.replace("{script_hash}", digest), encoding="utf-8")
    print(f"index.html written ({len(out):,} bytes), snapshot {market['snapshot']}")

if __name__ == "__main__":
    main()
