#!/usr/bin/env python3
"""Refresh the board snapshot the page draws, from the exchange's own feed.

`data/quotes.json` is the "last session on the board" panel: last trade, previous
close, top of book and the session's totals, per line. The daily panel
(`data/aix_daily.csv`) cannot supply it - bid, offer and trade counts are not in
a daily close - so it is fetched from the exchange's market board at run time.

    python scripts/build_quotes.py            # fetch and write data/quotes.json
    python scripts/build_quotes.py --dry-run  # print what would be written
    python scripts/build_quotes.py --from rows.json

The page keeps the board's own order (turnover, then code), so a visitor sees
the lines that traded first. The session block says whether the exchange is open
and when the last trade printed, which is how the page can say how fresh it is.
"""
import argparse
import csv
import datetime as dt
import json
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUOTES = ROOT / "data" / "quotes.json"
PANEL = ROOT / "data" / "aix_daily.csv"
AIX_URL = "https://market-backend.aixkz.com/api/table/mw-main-records?search=&instrument=EQTY"
HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (compatible; kz-portfolio refresh)",
    "Origin": "https://market.aixkz.com",
    "Referer": "https://market.aixkz.com/",
}
HOURS = ("11:00 pre-open, 11:30 continuous, 16:45 pre-close, 17:00 closing auction, "
         "17:05 close, Astana time, Monday to Friday")
CLOSE = (17, 5)   # Astana
OPEN = (11, 0)
ALMATY = dt.timezone(dt.timedelta(hours=5))
SOURCE = ("AIX market data (market-backend.aixkz.com): last trade, previous close, "
          "top of book")


def fetch(url=AIX_URL):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def map_row(rec):
    """One exchange record -> one row of the board panel."""
    return {
        "code": rec.get("secCode") or "",
        "name": rec.get("shortName") or rec.get("secCode") or "",
        "issuer": rec.get("issuer") or "",
        "currency": rec.get("currency") or "",
        "state": rec.get("state") or "",
        "last": rec.get("lastTrade"),
        "prev_close": rec.get("previousClose"),
        "change_pct": rec.get("percentChange"),
        "bid": rec.get("bidPrice"),
        "bid_qty": rec.get("bidQty"),
        "offer": rec.get("offerPrice"),
        "offer_qty": rec.get("offerQty"),
        "volume": rec.get("volume"),
        "turnover": rec.get("value"),
        "trades": rec.get("numberOfTrades"),
        "open": rec.get("open"),
        "high": rec.get("highPrice"),
        "low": rec.get("lowPrice"),
        "vwap": rec.get("averageWeightedPrice"),
        "last_trade_at": rec.get("timestamp"),
    }


def session_status(now):
    """The exchange's own clock: open between 11:00 and 17:05 on a weekday."""
    if now.weekday() >= 5:
        return "closed"
    return "open" if OPEN <= (now.hour, now.minute) < CLOSE else "closed"


def panel_last_session(path=PANEL):
    """The last date the daily panel carries, or None when there is no panel."""
    try:
        with path.open(newline="", encoding="utf-8") as fh:
            dates = [row["date"] for row in csv.DictReader(fh) if row.get("date")]
    except OSError:
        return None
    return max(dates) if dates else None


def build(records, now=None, panel_session=None):
    """The board snapshot: the numbers, and the session they belong to.

    A quiet holiday leaves the board serving the previous session, so the
    snapshot dates itself from the newest trade it carries - the numbers and
    the label come from one source - and falls back to the daily panel, then
    the clock, only when the board shows no trade at all.
    """
    now = now or dt.datetime.now(ALMATY)
    rows = [map_row(r) for r in records if (r.get("securityGroup") or r.get("assetClass")) == "EQTY"]
    rows.sort(key=lambda r: (-(r["turnover"] or 0), r["code"]))
    stamps = [r["last_trade_at"] for r in rows if r["last_trade_at"]]
    newest = max(stamps) if stamps else None
    if newest:
        last_session = newest[:10]
    else:
        last_session = panel_session or now.date().isoformat()
    return {
        "snapshot_at": now.replace(microsecond=0).isoformat(),
        "source": SOURCE,
        "session": {
            "status": session_status(now),
            "hours": HOURS,
            "last_trade_at": newest,
            "last_session": last_session,
        },
        "rows": rows,
    }


def render(payload):
    """The file as committed: one space of indent, one line per field.

    The panel was authored that way, so a refresh shows up in review as the
    numbers that moved rather than as the whole file rewritten.
    """
    return json.dumps(payload, ensure_ascii=False, indent=1) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="source", help="a JSON file of exchange records")
    ap.add_argument("--out", type=pathlib.Path, default=QUOTES)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    records = json.loads(pathlib.Path(args.source).read_text()) if args.source else fetch()
    payload = build(records, panel_session=panel_last_session())
    if not payload["rows"]:
        print("the board returned no equity rows; nothing written", file=sys.stderr)
        return 1
    text = render(payload)
    traded = sum(1 for r in payload["rows"] if (r["volume"] or 0) > 0)
    print(f"{len(payload['rows'])} lines, {traded} traded, session {payload['session']['status']}, "
          f"last session {payload['session']['last_session']}, snapshot {payload['snapshot_at']}")
    if args.dry_run:
        return 0
    args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
