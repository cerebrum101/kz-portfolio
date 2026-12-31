"""The chart is the panel's arithmetic, so it must match the panel."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_candles as bc


def row(date, code="KEGC", open_="100.0", high="110.0", low="90.0", close="105.0", volume="1000"):
    return {"date": date, "code": code, "isin": "", "issuer": "", "instrument": "",
            "currency": "KZT", "asset_class": "EQTY", "open": open_, "high": high,
            "low": low, "close": close, "vwap": "", "volume": volume, "value": ""}


class BarsTest(unittest.TestCase):
    def test_a_bar_needs_all_four_prices(self):
        rows = [row("2026-12-01"), row("2026-12-02", open_=""), row("2026-12-03")]
        bars = bc.bars_for(rows)
        self.assertEqual([b[0] for b in bars], ["2026-12-01", "2026-12-03"])

    def test_bars_are_oldest_first_and_carry_six_fields(self):
        bars = bc.bars_for([row("2026-12-02"), row("2026-12-01")])
        self.assertEqual([b[0] for b in bars], ["2026-12-01", "2026-12-02"])
        self.assertEqual(len(bars[0]), 6)

    def test_the_window_keeps_the_newest_sessions(self):
        rows = [row(f"2026-12-{d:02d}") for d in range(1, 21)]
        bars = bc.bars_for(rows, window=5)
        self.assertEqual([b[0] for b in bars], [f"2026-12-{d:02d}" for d in range(16, 21)])

    def test_a_missing_volume_becomes_zero(self):
        bars = bc.bars_for([row("2026-12-01", volume="")])
        self.assertEqual(bars[0][5], 0.0)


class BuildTest(unittest.TestCase):
    def test_only_lines_the_chart_already_carries_are_rebuilt(self):
        template = {"KEGC": {"name": "KEGOC", "bars": []}}
        payload = bc.build([row("2026-12-01"), row("2026-12-01", code="OTHER")], template)
        self.assertEqual(list(payload["lines"]), ["KEGC"])

    def test_the_charts_own_name_is_kept(self):
        payload = bc.build([row("2026-12-01")], {"KEGC": {"name": "KEGOC", "bars": []}})
        self.assertEqual(payload["lines"]["KEGC"]["name"], "KEGOC")


class CommittedFileTest(unittest.TestCase):
    def test_the_committed_chart_matches_the_committed_csv(self):
        rows = bc.read_csv(ROOT / "data" / "aix_daily.csv")
        committed = json.loads((ROOT / "data" / "candles.json").read_text(encoding="utf-8"))
        payload = bc.build(rows, committed["lines"])
        self.assertEqual(bc.render(payload), bc.render(committed))


if __name__ == "__main__":
    unittest.main()
