# nextsession: notes for Claude

Pre-open Brief for NIFTY and BANK NIFTY, live at https://brief.nextsession.in (Cloudflare Pages project
`next-session`, also next-session.pages.dev and 018sachu.github.io/nextsession). GitHub: 018sachu/nextsession, branch `main`.
Part of https://nextsession.in, the homepage for three tools: this Brief, SPAN Margins (018sachu/span-margins)
and the Pump & Dump Scanner (018sachu/pump-dump-scanner).

**The brief updates itself on GitHub; no Claude or ChatGPT schedule is needed.** This file is for conversations
with the owner (design, fixes, questions).

## Rules
- Ask before every commit or push.
- Never hand-edit `index.html` or `_headers`: change `template.html` or `data/*.json`, then run `python3 build.py`.
- Keep `build.py`'s safety checks (`BAD_TEMPLATE`, one inline `<script>`, https-only links). The only cookie
  allowed is the shared `ns-theme` theme cookie. Never weaken the checks to make a change fit.
- Nothing private on the site. The repo root is published as-is, so every file here (this one too) is public.
- Market information only, not investment advice. No Kite connector.

## Where things are
- `template.html`: layout, CSS and the single inline script (`__DATA__` / `__EXTRA__` placeholders).
- `build.py`: template + `data/*.json` -> `index.html`, and `_headers` with the CSP hash of that script.
- `data/`: brief.json, stories.json, cues.json, events.json, regulatory.json, stocks.json, market.json, extra.json.
- `market_data.py` + `.github/workflows/market.yml`: NSE end-of-day numbers. Started hourly by the Cloudflare Worker
  `nextsession-timer` (its GitHub token is a Worker secret, never in this repo); GitHub's own schedule is only a backup.
- `auto_brief.py`: everything else (news via Gemini's free tier, with OpenRouter then Groq as backups, ban list, flows, SEBI, calendar, headline). It leaves
  stories alone for 18 hours after a person or another tool edits them. `health.py`: stale-data check.
  `global_cues.py`: overnight cues.

## Working
- `git pull --rebase` first: bots commit to `main` several times an hour, so `index.html` conflicts are common.
  On a conflict, take main's `data/` and `index.html`, re-apply the template change, run `build.py` again.
- After editing the template: `python3 build.py`, then open `index.html` in a browser (light, dark, 390px phone).
- A push to `main` is live in about a minute.

## Shared look (all four sites)
- White `#ffffff`, warm grey `#faf8f5`, ink `#16140f`, hairlines `#ece8e1`, accent orange `#e8590c` / `#c2410c`.
  Dark: `#0c0b0a`, ink `#efece6`, accent `#fb8a3c`. Market up/down stay green/red.
- Serif headings ("Iowan Old Style", Palatino, Charter, Georgia), system sans body, mono labels, no Google Fonts.
- Header: the Next Session logo (lime tile, green line, coral dot) links to https://nextsession.in/.
  Round moon/sun button on the right switches the theme.
- Theme: one choice for all sites in the `ns-theme` cookie on `.nextsession.in` (default light). Open pages follow
  it on focus/visibility. Keep that cookie name and logic identical in all four sites.

## Homepage (nextsession.in)
- Cloudflare Worker `nextsession-home` with static assets, not in any git repo. The owner deploys it by uploading
  a zip (index.html, theme.js, _headers, favicons, robots.txt, sitemap.xml) in Workers & Pages -> nextsession-home.
  To change it, ask the owner for the current files or the zip.

## Keeping queries cheap
Answer checks without code changes unless asked. Read only the files the question needs; `template.html` is large,
so grep for the section first.
