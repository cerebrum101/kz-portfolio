#!/usr/bin/env python3
"""Rebuild the page's dataset table and its summary line from the CSV.

`data/data.js` carries one row per line in `dataset.lines`, and `index.html`
carries the same table in HTML plus a sentence counting the security-days and
naming the panel's first and last session. All of it describes the CSV the page
invites people to download, so all of it can be recomputed from that CSV and
checked instead of drifting away from the file.

Definitions, recovered from the shipped table and asserted by the tests:

    rows                    sessions the line appears in the CSV
    first / last            first and last such session
    days_traded_pct         share of its rows with volume above zero
    zero_return_pct         share of its span's sessions on which the close did
                            not move, on a forward-filled close
    first_order_autocorr    lag-one autocorrelation of daily returns taken on
                            the closes the line actually printed
    median_daily_value_kzt  median of the value column as the line reports it

    python scripts/build_dataset_stats.py --check   # report drift, write nothing
    python scripts/build_dataset_stats.py           # rewrite data.js and index.html
"""
import argparse
import csv
import datetime as dt
import json
import pathlib
import re
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "aix_daily.csv"
DATA_JS = ROOT / "data" / "data.js"
INDEX = ROOT / "index.html"

FIELDS = ("code", "issuer", "isin", "instrument", "currency", "asset_class", "state",
          "rows", "first", "last", "days_traded_pct", "zero_return_pct",
          "first_order_autocorr", "median_daily_value_kzt")
# the shipped table's own rounding, and the one field it rounds differently
TOLERANCE = {"first_order_autocorr": 0.002}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_ROW = re.compile(r"<tr><td>([^<]+)</td><td>([^<]*)</td><td>([^<]*)</td>"
                  r"<td class='n'>([^<]*)</td><td class='n'>([^<]*)</td>"
                  r"<td class='n'>([^<]*)</td></tr>")
_INTRO = re.compile(r"([\d,]+) security-days across (\d+) equity lines listed on the "
                    r"Astana International Exchange, ([0-9]{1,2} [A-Z][a-z]{2} \d{4}) to "
                    r"([0-9]{1,2} [A-Z][a-z]{2} \d{4})\.")


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def read_csv(path=CSV_PATH):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_data_js(path=DATA_JS):
    match = re.search(r"window\.KZ = (.*);\s*$", path.read_text(encoding="utf-8"), re.S)
    if not match:
        raise ValueError("data.js does not assign window.KZ")
    return json.loads(match.group(1))


def panel_dates(rows):
    return sorted({r["date"] for r in rows})


def short_date(iso):
    day = dt.date.fromisoformat(iso)
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def autocorr(returns):
    n = len(returns)
    if n < 3:
        return 0.0
    mean = sum(returns) / n
    var = sum((x - mean) ** 2 for x in returns) / n
    if not var:
        return 0.0
    cov = sum((returns[i] - mean) * (returns[i - 1] - mean) for i in range(1, n)) / n
    return cov / var


def line_stats(code, rows, dates, state="Active"):
    """One row of the page's dataset table."""
    rows = sorted(rows, key=lambda r: r["date"])
    last_row = rows[-1]
    first, last = rows[0]["date"], rows[-1]["date"]
    traded = sum(1 for r in rows if (number(r["volume"]) or 0) > 0)
    span = [d for d in dates if first <= d <= last]

    closes = {r["date"]: number(r["close"]) for r in rows}
    filled, current = [], None
    for date in span:
        if closes.get(date):
            current = closes[date]
        filled.append(current)
    moves = [(filled[i] - filled[i - 1]) / filled[i - 1]
             for i in range(1, len(filled)) if filled[i] and filled[i - 1]]
    flat = sum(1 for m in moves if m == 0)

    printed = [number(r["close"]) for r in rows if number(r["close"])]
    returns = [(printed[i] - printed[i - 1]) / printed[i - 1]
               for i in range(1, len(printed)) if printed[i - 1]]

    values = [number(r["value"]) for r in rows if number(r["value"])]

    return {
        "code": code,
        "issuer": last_row.get("issuer", ""),
        "isin": last_row.get("isin", ""),
        "instrument": last_row.get("instrument", ""),
        "currency": last_row.get("currency", ""),
        "asset_class": last_row.get("asset_class", ""),
        "state": state,
        "rows": len(rows),
        "first": first,
        "last": last,
        "days_traded_pct": round(100.0 * traded / len(rows), 1),
        "zero_return_pct": round(100.0 * flat / len(span), 1) if span else 0.0,
        "first_order_autocorr": round(autocorr(returns), 3),
        "median_daily_value_kzt": float(round(statistics.median(values))) if values else 0.0,
    }


def build(rows, states=None):
    """Every line in the panel, by code."""
    states = states or {}
    dates = panel_dates(rows)
    grouped = {}
    for row in rows:
        grouped.setdefault(row["code"], []).append(row)
    return [line_stats(code, grouped[code], dates, states.get(code, "Active"))
            for code in sorted(grouped)]


def order_like(lines, shipped):
    """Keep the shipped order for codes it already has, then the rest by code."""
    rank = {row["code"]: i for i, row in enumerate(shipped)}
    return sorted(lines, key=lambda r: (rank.get(r["code"], len(rank)), r["code"]))


def compare(computed, shipped):
    """[(code, field, computed, shipped)] for every field that drifted."""
    have = {row["code"]: row for row in shipped}
    drift = []
    for row in computed:
        old = have.get(row["code"])
        if old is None:
            drift.append((row["code"], "missing from data.js", row.get("rows"), None))
            continue
        for field in FIELDS:
            if field == "state" or field not in old:
                continue
            got, want = row[field], old[field]
            if isinstance(want, (int, float)) and isinstance(got, (int, float)):
                if abs(got - want) <= TOLERANCE.get(field, 0):
                    continue
            elif got == want:
                continue
            drift.append((row["code"], field, got, want))
    for code in have:
        if code not in {row["code"] for row in computed}:
            drift.append((code, "in data.js but not in the CSV", None, have[code].get("rows")))
    return drift


def rewrite(lines, data_end, path=DATA_JS, built=None):
    """Replace dataset.lines (and the data_end it describes) in place."""
    payload = load_data_js(path)
    shipped = payload.get("dataset", {}).get("lines", [])
    payload.setdefault("dataset", {})["lines"] = order_like(lines, shipped)
    meta = payload.setdefault("meta", {})
    meta["data_end"] = data_end
    if built:
        meta["built"] = built
    path.write_text("window.KZ = " + json.dumps(payload, ensure_ascii=False) + ";\n",
                    encoding="utf-8")


def html_row(line, issuer, currency):
    return (f"<tr><td>{line['code']}</td><td>{issuer}</td><td>{currency}</td>"
            f"<td class='n'>{line['rows']}</td>"
            f"<td class='n'>{round(line['days_traded_pct'])}%</td>"
            f"<td class='n'>{line['zero_return_pct']:.1f}%</td></tr>")


def sync_page(text, lines):
    """Move the dataset table and its summary sentence onto `lines`.

    The page's own row order and its short issuer names are kept; only the three
    counts move. A line the table does not carry is an error, because the table
    is presented as covering the whole panel.
    """
    by_code = {line["code"]: line for line in lines}
    seen = set()

    def repl(match):
        code = match.group(1).strip()
        line = by_code.get(code)
        if line is None:
            return match.group(0)
        seen.add(code)
        return html_row(line, match.group(2), match.group(3))

    text = _ROW.sub(repl, text)
    uncovered = sorted(set(by_code) - seen)
    if uncovered:
        raise ValueError(f"the page's table has no row for {', '.join(uncovered)}")

    total = sum(line["rows"] for line in lines)
    first = short_date(min(line["first"] for line in lines))
    last = short_date(max(line["last"] for line in lines))
    text, count = _INTRO.subn(
        f"{total:,} security-days across {len(lines)} equity lines listed on the "
        f"Astana International Exchange, {first} to {last}.", text)
    if count != 1:
        raise ValueError("index.html does not carry the dataset summary sentence")
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true",
                    help="report drift against data.js and index.html and exit non-zero")
    ap.add_argument("--built", help="override meta.built, e.g. '31 December 2026'")
    args = ap.parse_args(argv)

    rows = read_csv()
    payload = load_data_js()
    shipped = payload.get("dataset", {}).get("lines", [])
    states = {row["code"]: row.get("state", "Active") for row in shipped}
    lines = order_like(build(rows, states), shipped)
    drift = compare(lines, shipped)

    page = INDEX.read_text(encoding="utf-8")
    page_after = sync_page(page, lines)
    page_drift = page_after != page

    if args.check:
        for code, field, got, want in drift:
            print(f"{code:10} {field:22} computed {got!r:>14}  data.js {want!r:>14}")
        print(f"{len(drift)} drifting field(s) in data.js, "
              f"page {'drifted' if page_drift else 'in step'}")
        return 1 if drift or page_drift else 0

    data_end = max(panel_dates(rows))
    rewrite(lines, data_end, built=args.built)
    INDEX.write_text(page_after, encoding="utf-8")
    print(f"{len(lines)} lines, data_end {data_end}, {len(drift)} field(s) moved in "
          f"data.js, page {'rewritten' if page_drift else 'already in step'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
