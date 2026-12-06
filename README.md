# nextsession

Pre-open briefing for NIFTY and BANK NIFTY, live at **https://brief.nextsession.in** (Cloudflare Pages, also at
https://next-session.pages.dev) and https://018sachu.github.io/nextsession/ (GitHub Pages). Both publish automatically from `main`.

- Cloudflare Pages project `next-session`, connected to this repo with no build command and output directory `/`.
  It applies `_headers` (security headers), which GitHub Pages ignores. Don't rename the project: its name is the address, and `brief.nextsession.in` is attached to it as a custom domain.

Part of **https://nextsession.in**, the homepage for the market tools (Pre-open Brief, SPAN Margins, Pump & Dump Scanner).

- `index.html`: the published page. It's generated, so don't edit it by hand.
- `template.html`: layout, styles and scripts, with `__DATA__` / `__EXTRA__` placeholders.
- `data/*.json`: the numbers and stories for each brief.
- `build.py`: rebuilds `index.html` from the template and data.
- `RUNBOOK.md`: the steps the scheduled evening and pre-open updates follow.
- `market_data.py` + `.github/workflows/market.yml`: fill index levels, charts, VIX, options, futures,
  movers and stock prices from NSE's public end-of-day files after every push (no Kite login needed).

Market information only, not investment advice.
