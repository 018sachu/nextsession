#!/usr/bin/env python3
"""Checks the backup AI keys with today's headlines. Writes nothing. Run by .github/workflows/keytest.yml."""
import os
import sys
from datetime import datetime, timezone

import auto_brief as a


def main() -> int:
    now = datetime.now(timezone.utc)
    _, items = a.headlines(now, 72, a.load("holidays.json"))
    items = items[:a.READ_ITEMS]
    if len(items) < 3:
        print("RESULT  not tested: too few headlines right now")
        return 1
    for it in items:
        it["body"] = a.article_text(it["url"]) or ""
    failed = False
    for name, secret, ask in (("OpenRouter", "OPENROUTER_API_KEY", a.ask_openrouter), ("Groq", "GROQ_API_KEY", a.ask_groq)):
        if not os.environ.get(secret, "").strip():
            print(f"RESULT  {name}: no key ({secret})")
            failed = True
            continue
        picks = ask(items)
        failed |= not picks
        print(f"RESULT  {name}: " + (f"works, {len(picks)} usable summaries" if picks else "FAILED, see the lines above"))
        for p in (picks or [])[:3]:
            print(f"        - {p['headline']}: {p['what'][:160]}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
