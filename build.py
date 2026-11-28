#!/usr/bin/env python3
"""Rebuild index.html from template.html and the JSON files in data/.

Usage: python3 build.py
Checks that each data file parses and has its required keys, then writes index.html.
"""
import json, sys, pathlib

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
    out = tpl.replace("__DATA__", dump(D)).replace("__EXTRA__", dump(extra))
    (ROOT / "index.html").write_text(out, encoding="utf-8")
    print(f"index.html written ({len(out):,} bytes), snapshot {market['snapshot']}")

if __name__ == "__main__":
    main()
