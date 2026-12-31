# kz-portfolio

The page behind https://kz-portfolio.ataykimwork.workers.dev: a pre-specified test of cross-sectional momentum in Kazakhstani equities, with a stale-price correction, and a market board built from the Astana exchange's own daily quotes.

Static site, no build step. `index.html` plus `assets/` and `data/`.

## Layout

- `index.html` the page
- `assets/style.css` typography and layout
- `assets/app.js` page wiring, `assets/market.js` the market board and charts, `assets/math.js` and `assets/quotes.js` the quote table
- `data/data.js` the precomputed analysis the page reads (meta carries `data_end`)
- `data/quotes.json` last trade per line, `data/candles.json` the chart series
- `data/aix_daily.csv` the underlying daily quotes, one row per line per session

## Not in this repository

Two vendored bundles are served from the deployment but not committed here: `assets/echarts.min.js` and `assets/katex/` (script, stylesheet and fonts). Re-add them from their upstream releases before deploying from this tree; the KaTeX build in use is 0.16.11.

## Known state

- The data ends 9 December 2026. Nothing in the repository refreshes it yet, so the page is a snapshot, not a live feed, and it says so.
- Wide data tables scroll inside their own box on phones; the page itself keeps the device width.
