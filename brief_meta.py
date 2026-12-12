#!/usr/bin/env python3
"""Keeps data/brief.json's timestamp current, 24/7 (weekends and holidays included).

Run by the GitHub workflow on every refresh. It restamps `prepared_at` and `next_refresh` at most once an hour,
so the page's "Last updated" pill never goes stale. It does not touch the headline, session or any editorial field.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
FILE = Path(__file__).parent / "data" / "brief.json"
FMT = "%a %d %b %Y, %H:%M"


def main() -> None:
    rows = json.loads(FILE.read_text(encoding="utf-8"))
    row = rows[0]
    now = datetime.now(IST)
    m = re.match(r"^(.*?) IST$", row.get("prepared_at", ""))
    if m:
        try:
            last = datetime.strptime(m[1], FMT).replace(tzinfo=IST)
            if timedelta(0) <= now - last < timedelta(minutes=55):
                return
        except ValueError:
            pass
    row["prepared_at"] = f"{now.strftime(FMT)} IST"
    row["next_refresh"] = "Refreshed every hour, 24/7, weekends included"
    FILE.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
