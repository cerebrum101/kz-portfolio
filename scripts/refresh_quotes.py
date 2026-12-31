#!/usr/bin/env python3
"""Append new sessions to data/aix_daily.csv and move the page's data_end.

The page reads data/data.js, whose meta.data_end is the last session it was
built from. This script keeps the quote file and that date in step:

    python scripts/refresh_quotes.py --from rows.json      # rows already fetched
    python scripts/refresh_quotes.py --from https://...    # rows served as JSON

Row shape: {"date": "2026-12-10", "code": "KEGC", "open": 1500.0, ...} with the
same columns as the CSV. Nothing is written unless every new row parses and the
new dates are later than the last session already stored, so a bad fetch leaves
the dataset exactly as it was.

Rebuilding the analysis in data/data.js from new quotes is a separate job; this
script only extends the dataset and the date the page reports.
"""
import argparse
import csv
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "aix_daily.csv"
DATA_JS = ROOT / "data" / "data.js"

COLUMNS = ["date", "code", "isin", "issuer", "instrument", "currency", "asset_class",
           "open", "high", "low", "close", "vwap", "volume", "value"]

# The exchange's market board reads this endpoint; it returns one record per
# listed line for the session in progress or just finished.
AIX_URL = "https://market-backend.aixkz.com/api/table/mw-main-records?search=&instrument=EQTY"
SESSION_CLOSE = (17, 30)  # Asia/Almaty; before this the session is still running
AIX_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (compatible; kz-portfolio refresh)",
    "Origin": "https://market.aixkz.com",
    "Referer": "https://market.aixkz.com/",
}


def read_csv(path=CSV_PATH):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def last_session(rows):
    return max((r["date"] for r in rows), default="")


def fetch_rows(source):
    if source == "aix":
        request = urllib.request.Request(AIX_URL, headers=AIX_HEADERS)
        with urllib.request.urlopen(request, timeout=30) as resp:
            return map_aix(json.loads(resp.read().decode("utf-8")))
    """Rows from a JSON file/URL, or from a CSV file/URL."""
    if source.startswith("http://") or source.startswith("https://"):
        with urllib.request.urlopen(source, timeout=30) as resp:
            body = resp.read().decode("utf-8", "replace")
    else:
        body = pathlib.Path(source).read_text(encoding="utf-8")
    body = body.strip()
    if body.startswith("["):
        return json.loads(body)
    return list(csv.DictReader(body.splitlines()))


def map_aix(records):
    """Exchange records -> rows in this file's columns."""
    rows = []
    for rec in records:
        stamp = rec.get("timestamp") or ""
        if len(stamp) < 10:
            continue
        rows.append({
            "date": stamp[:10],
            "code": rec.get("secCode") or rec.get("shortName") or "",
            "isin": rec.get("isin") or "",
            "issuer": rec.get("issuer") or "",
            "instrument": rec.get("instrument") or "",
            "currency": rec.get("currency") or "",
            "asset_class": rec.get("assetClass") or rec.get("securityGroup") or "",
            "open": rec.get("open"),
            "high": rec.get("highPrice"),
            "low": rec.get("lowPrice"),
            "close": rec.get("lastTrade"),
            "vwap": rec.get("averageWeightedPrice"),
            "volume": rec.get("volume"),
            "value": rec.get("value"),
            "_stamp": stamp,
        })
    return rows


def session_closed(rows):
    """False when the records are stamped inside trading hours."""
    for r in rows:
        stamp = r.get("_stamp") or ""
        try:
            hour, minute = int(stamp[11:13]), int(stamp[14:16])
        except ValueError:
            return True
        if (hour, minute) < SESSION_CLOSE:
            return False
    return True


def normalise(row):
    out = {}
    for col in COLUMNS:
        val = row.get(col, "")
        out[col] = "" if val is None else str(val).strip()
    date = out["date"]
    dt.date.fromisoformat(date)  # raises on a malformed date
    if not out["code"]:
        raise ValueError(f"row without a code: {row}")
    return out


def merge(existing, new_rows):
    """New rows only, for the lines the panel already carries, no duplicates.

    The panel is the study's fixed universe of equity lines: every count on the
    page is arithmetic over it, so a line the board lists but the panel does not
    cover is left out rather than widening the study one session at a time. Use
    `skipped_codes` to say which lines were left out.
    """
    if not new_rows:
        raise ValueError("no rows fetched")
    rows = [normalise(r) for r in new_rows]
    cutoff = last_session(existing)
    universe = {r["code"] for r in existing}
    seen = {(r["date"], r["code"]) for r in existing}
    added = []
    for r in rows:
        if r["date"] <= cutoff:
            continue
        if r["code"] not in universe:
            continue
        if (r["date"], r["code"]) in seen:
            continue
        seen.add((r["date"], r["code"]))
        added.append(r)
    return added


def skipped_codes(existing, new_rows):
    """Board lines the panel does not carry, newest session only."""
    universe = {r["code"] for r in existing}
    cutoff = last_session(existing)
    out = set()
    for r in new_rows:
        row = normalise(r)
        if row["date"] > cutoff and row["code"] not in universe:
            out.add(row["code"])
    return sorted(out)


def write_csv(rows, path=CSV_PATH):
    tmp = path.with_suffix(".csv.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r["date"], r["code"])))
    tmp.replace(path)


_DATA_END = re.compile(r'"data_end"\s*:\s*"(\d{4}-\d{2}-\d{2})"')


def stamp_data_end(data_end, path=DATA_JS):
    """Move meta.data_end forward, and only forward."""
    text = path.read_text(encoding="utf-8")
    match = _DATA_END.search(text)
    if not match:
        raise ValueError("data.js has no data_end in meta")
    old = match.group(1)
    if data_end <= old:
        raise ValueError(f"{data_end} is not later than the stored {old}")
    path.write_text(_DATA_END.sub(f'"data_end": "{data_end}"', text, count=1), encoding="utf-8")
    return old


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--from", dest="source", required=True,
                    help="'aix' for the exchange's own market board, or a JSON or CSV file, or an http(s) URL serving either")
    ap.add_argument("--allow-intraday", action="store_true",
                    help="write the session even though it is still trading")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    existing = read_csv()
    before = last_session(existing)
    try:
        added = merge(existing, fetch_rows(args.source))
    except Exception as exc:  # fail closed: the dataset stays as it was
        print(f"refresh failed, nothing written: {exc}", file=sys.stderr)
        return 1
    if not added:
        print(f"no new sessions since {before}")
        return 0
    if args.source == "aix" and not args.allow_intraday and not session_closed(fetch_rows("aix")):
        # Not an error: the cron ran before the close, or the board has not
        # published yet. Exit clean so a scheduled run is not marked failed,
        # but say so loudly enough to be visible in the job log.
        print("the session is still trading; nothing written (use --allow-intraday to force)")
        return 0
    newest = max(r["date"] for r in added)
    print(f"{len(added)} rows, {before} -> {newest}")
    try:
        outside = skipped_codes(existing, fetch_rows(args.source))
    except Exception:
        outside = []
    if outside:
        print(f"left out {len(outside)} board line(s) the panel does not carry: "
              f"{', '.join(outside)}")
    if args.dry_run:
        return 0
    write_csv(existing + added)
    stamp_data_end(newest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
