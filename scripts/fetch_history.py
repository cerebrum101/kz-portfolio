#!/usr/bin/env python3
"""Backfill the daily panel from the exchange's own history endpoints.

The market board that `refresh_quotes.py --from aix` reads serves one session,
the one in progress or just closed. A cron that misses a day therefore leaves a
gap the board cannot fill. The exchange publishes the settled sessions itself:

    /api/historical/all-valid-dates
        every session it has settled, newest first

    /api/historical/table-data?historicalDataFilter={"date":"YYYY-MM-DD"}
        every line it traded that session, with the same open/high/low/close,
        weighted average, volume and value the board carries

This script walks the sessions the panel is missing and appends them through
the same merge, write and stamp path the daily refresh uses.

The universe is whatever is already in the CSV, so a line that lists later
cannot enter the study silently, and the issuer, ISIN and instrument strings
already curated in the CSV are kept rather than re-derived from the exchange.
Every session is fetched and checked before anything is written: a session that
comes back without one of the panel's lines aborts the run and leaves the
dataset exactly as it was.
"""
import argparse
import json
import pathlib
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import refresh_quotes as rq

BASE = "https://market-backend.aixkz.com/api"
TIMEOUT = 40


def get_json(path, params=None, timeout=TIMEOUT):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers=rq.AIX_HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def valid_dates():
    """Sessions the exchange has settled, oldest first."""
    dates = get_json("/historical/all-valid-dates")
    return sorted(d for d in dates if isinstance(d, str) and len(d) == 10)


def session_records(date):
    """Every line the exchange traded on `date`."""
    payload = get_json("/historical/table-data",
                       {"historicalDataFilter": json.dumps({"date": date})})
    return payload.get("historicalTableRows") or []


def universe(existing):
    """code -> the descriptive columns the panel already carries for that line."""
    meta = {}
    for row in existing:
        code = row.get("code") or ""
        if not code:
            continue
        # later rows win, so a corrected issuer string propagates
        meta[code] = {k: row.get(k, "") for k in
                      ("isin", "issuer", "instrument", "currency", "asset_class")}
    return meta


def as_number(value):
    """The exchange sends whole tenge as ints; the CSV carries them as floats."""
    if value is None or value == "":
        return ""
    try:
        return float(value)
    except (TypeError, ValueError):
        return value


def map_session(records, meta):
    """Exchange records -> rows in the CSV's columns, restricted to the panel."""
    rows = []
    for rec in records:
        code = rec.get("secCode") or ""
        if code not in meta:
            continue
        known = meta[code]
        rows.append({
            "date": (rec.get("timeStampPri") or "")[:10],
            "code": code,
            "isin": known["isin"],
            "issuer": known["issuer"],
            "instrument": known["instrument"],
            "currency": rec.get("currency") or known["currency"],
            "asset_class": rec.get("assetClass") or known["asset_class"],
            "open": as_number(rec.get("open")),
            "high": as_number(rec.get("highPrice")),
            "low": as_number(rec.get("lowPrice")),
            "close": as_number(rec.get("closingPrice")),
            "vwap": as_number(rec.get("averageWeightedPrice")),
            "volume": as_number(rec.get("volume")),
            "value": as_number(rec.get("value")),
        })
    return rows


def missing_codes(rows, meta):
    return sorted(set(meta) - {r["code"] for r in rows})


def collect(existing, dates, since=None, until=None, fetch=session_records):
    """[(date, rows)] for every settled session the panel does not have yet."""
    cutoff = rq.last_session(existing)
    wanted = [d for d in dates
              if d > cutoff
              and (since is None or d > since)
              and (until is None or d <= until)]
    meta = universe(existing)
    sessions = []
    for date in wanted:
        rows = map_session(fetch(date), meta)
        gaps = missing_codes(rows, meta)
        if gaps:
            raise ValueError(
                f"{date}: the session is missing {len(gaps)} of the panel's "
                f"{len(meta)} lines ({', '.join(gaps[:5])})")
        sessions.append((date, rows))
    return sessions


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", help="only sessions after this date (YYYY-MM-DD)")
    ap.add_argument("--until", help="only sessions up to and including this date")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    existing = rq.read_csv()
    before = rq.last_session(existing)
    try:
        sessions = collect(existing, valid_dates(), args.since, args.until)
        added = rq.merge(existing, [r for _, rows in sessions for r in rows]) if sessions else []
    except Exception as exc:  # fail closed: the dataset stays as it was
        print(f"backfill failed, nothing written: {exc}", file=sys.stderr)
        return 1

    if not sessions:
        print(f"no settled session after {before}")
        return 0
    newest = max(d for d, _ in sessions)
    print(f"{len(sessions)} sessions, {len(added)} rows, {before} -> {newest}")
    for date, rows in sessions:
        print(f"  {date}  {len(rows)} lines")
    if args.dry_run:
        return 0
    rq.write_csv(existing + added)
    old = rq.stamp_data_end(newest)
    print(f"data_end {old} -> {newest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
