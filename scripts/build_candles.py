#!/usr/bin/env python3
"""Rebuild the page's candle chart from the daily panel.

`data/candles.json` is what the board draws: for each line, the last 90 sessions
as [date, open, high, low, close, volume]. It is the panel's own arithmetic, so
it can be recomputed instead of drifting away from the CSV the page publishes.

The line order and the short display names are the page's editorial choices and
are kept from the committed file; only the bars move.

    python scripts/build_candles.py --check        # compare, write nothing
    python scripts/build_candles.py                # rewrite data/candles.json
    python scripts/build_candles.py --csv old.csv --out /tmp/c.json   # against another panel
"""
import argparse
import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "aix_daily.csv"
CANDLES = ROOT / "data" / "candles.json"
WINDOW = 90  # sessions the chart draws per line


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def bars_for(rows, window=WINDOW):
    """The last `window` sessions that printed a full bar, oldest first."""
    bars = []
    for row in sorted(rows, key=lambda r: r["date"]):
        o, h, l, c = (number(row.get(k)) for k in ("open", "high", "low", "close"))
        if None in (o, h, l, c):
            continue  # a bar needs all four prices
        volume = number(row.get("volume")) or 0.0
        bars.append([row["date"], o, h, l, c, volume])
    return bars[-window:]


def build(rows, template):
    """Rebuild every line the chart already carries, in the order it carries them."""
    by_code = {}
    for row in rows:
        by_code.setdefault(row["code"], []).append(row)
    lines = {}
    for code, spec in template.items():
        bars = bars_for(by_code.get(code, []))
        if bars:
            lines[code] = {"name": spec.get("name", code), "bars": bars}
    return {"lines": lines}


def render(payload):
    return json.dumps(payload, ensure_ascii=False)


def compare(expected, actual):
    if expected == actual:
        return []
    a, b = expected.splitlines() or [expected], actual.splitlines() or [actual]
    for i in range(max(len(a), len(b))):
        want = a[i] if i < len(a) else "<missing>"
        got = b[i] if i < len(b) else "<missing>"
        if want != got:
            return [f"first difference at line {i + 1}"]
    return ["differs"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=pathlib.Path, default=CSV_PATH)
    ap.add_argument("--out", type=pathlib.Path, default=CANDLES)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    committed = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else {"lines": {}}
    template = committed.get("lines") or {}
    rows = read_csv(args.csv)
    payload = build(rows, template)
    text = render(payload)

    newest = max((b[0] for line in payload["lines"].values() for b in line["bars"]), default="")
    oldest = min((b[0] for line in payload["lines"].values() for b in line["bars"]), default="")
    total = sum(len(line["bars"]) for line in payload["lines"].values())

    if args.check:
        problems = compare(text, args.out.read_text(encoding="utf-8"))
        if problems:
            print(f"{args.out.name} does not match the CSV: {problems[0]}")
            return 1
        print(f"{args.out.name} matches the CSV: {len(payload['lines'])} lines, {total} bars")
        return 0

    args.out.write_text(text, encoding="utf-8")
    print(f"{args.out.name} rebuilt: {len(payload['lines'])} lines, {total} bars, "
          f"{oldest} to {newest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
