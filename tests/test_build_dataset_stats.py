"""The dataset table must be the CSV's own arithmetic, not a copy that rots."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_dataset_stats as bs


def row(date, code="KEGC", close="1500.0", volume="1000", value="1500000"):
    return {"date": date, "code": code, "isin": "KZ1C00000959", "issuer": "KEGOC JSC",
            "instrument": "Ordinary shares", "currency": "KZT", "asset_class": "EQTY",
            "open": close, "high": close, "low": close, "close": close,
            "vwap": close, "volume": volume, "value": value}


DATES = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]


class LineStatsTest(unittest.TestCase):
    def stats(self, rows):
        return bs.line_stats("KEGC", rows, bs.panel_dates(rows))

    def test_rows_and_bounds_are_the_line_s_own(self):
        rows = [row(DATES[0]), row(DATES[2]), row(DATES[3])]
        stats = self.stats(rows)
        self.assertEqual(stats["rows"], 3)
        self.assertEqual(stats["first"], "2026-12-01")
        self.assertEqual(stats["last"], "2026-12-04")

    def test_traded_share_counts_volume_not_presence(self):
        rows = [row(DATES[0], volume="0"), row(DATES[1]), row(DATES[2]), row(DATES[3], volume="")]
        self.assertEqual(self.stats(rows)["days_traded_pct"], 50.0)

    def test_flat_days_are_measured_over_the_line_s_own_span(self):
        # one printed close: the line's span is that single session, so nothing
        # can have been flat yet
        rows = [row(DATES[0], close="1500.0")]
        stats = self.stats(rows)
        self.assertEqual(stats["rows"], 1)
        self.assertEqual(stats["zero_return_pct"], 0.0)

    def test_flat_share_uses_the_span_as_its_denominator(self):
        # four sessions, three moves between them, all flat: 3/4, not 100%.
        # The shipped table is built this way and the golden test pins it.
        rows = [row(DATES[0]), row(DATES[1]), row(DATES[2]), row(DATES[3])]
        self.assertEqual(self.stats(rows)["zero_return_pct"], 75.0)

    def test_missing_close_does_not_become_a_zero_price(self):
        rows = [row(DATES[0], close="1500.0"), row(DATES[1], close=""),
                row(DATES[2], close="1650.0"), row(DATES[3], close="1650.0")]
        stats = self.stats(rows)
        self.assertEqual(stats["rows"], 4)
        # one real move of +10%, then one flat session on the forward-filled close
        self.assertEqual(stats["zero_return_pct"], 50.0)

    def test_median_value_is_rounded_to_whole_units(self):
        rows = [row(DATES[0], value="12065.8"), row(DATES[1], value="12065.8"),
                row(DATES[2], value="12065.8")]
        self.assertEqual(self.stats(rows)["median_daily_value_kzt"], 12066.0)

    def test_alternating_returns_give_negative_autocorrelation(self):
        closes = ["100.0", "110.0", "100.0", "110.0", "100.0"]
        rows = [row(DATES[0], close=c) for c in closes]
        self.assertLess(self.stats(rows)["first_order_autocorr"], -0.5)


class CompareTest(unittest.TestCase):
    def shipped(self, **over):
        base = {"code": "KEGC", "state": "Active", "rows": 4, "first": "2026-12-01",
                "last": "2026-12-04", "days_traded_pct": 100.0, "zero_return_pct": 75.0,
                "first_order_autocorr": 0.0, "median_daily_value_kzt": 1500000.0}
        base.update(over)
        return [base]

    def test_a_matching_table_has_no_drift(self):
        computed = [bs.line_stats("KEGC", [row(d) for d in DATES], DATES)]
        self.assertEqual(bs.compare(computed, self.shipped()), [])

    def test_a_moved_count_is_reported(self):
        computed = [bs.line_stats("KEGC", [row(d) for d in DATES], DATES)]
        drift = bs.compare(computed, self.shipped(rows=3))
        self.assertIn(("KEGC", "rows", 4, 3), drift)

    def test_autocorrelation_is_allowed_its_published_rounding(self):
        computed = [bs.line_stats("KEGC", [row(d) for d in DATES], DATES)]
        computed[0]["first_order_autocorr"] = -0.029
        self.assertEqual(bs.compare(computed, self.shipped(first_order_autocorr=-0.03)), [])

    def test_a_line_the_table_lost_is_reported(self):
        self.assertTrue(bs.compare([], self.shipped()))


class PageSyncTest(unittest.TestCase):
    PAGE = ("<p>7 security-days across 1 equity lines listed on the Astana "
            "International Exchange, 1 Dec 2026 to 4 Dec 2026.</p>"
            "<tr><td>KEGC</td><td>KEGOC</td><td>KZT</td><td class='n'>3</td>"
            "<td class='n'>50%</td><td class='n'>7.7%</td></tr>")

    def lines(self):
        return [bs.line_stats("KEGC", [row(d) for d in DATES], DATES)]

    def test_counts_and_summary_move_together(self):
        page = bs.sync_page(self.PAGE, self.lines())
        self.assertIn("4 security-days across 1 equity lines", page)
        self.assertIn("1 Dec 2026 to 4 Dec 2026", page)
        self.assertIn("<td class='n'>4</td><td class='n'>100%</td><td class='n'>75.0%</td>", page)

    def test_the_page_s_own_short_name_is_kept(self):
        page = bs.sync_page(self.PAGE, self.lines())
        self.assertIn("<td>KEGOC</td><td>KZT</td>", page)

    def test_a_line_the_table_does_not_carry_is_an_error(self):
        extra = self.lines() + [dict(self.lines()[0], code="HSBK")]
        with self.assertRaises(ValueError):
            bs.sync_page(self.PAGE, extra)


class ShippedFilesTest(unittest.TestCase):
    """The page and data.js in this repo must already be what the CSV implies."""

    def test_data_js_and_index_html_match_the_csv(self):
        rows = bs.read_csv()
        payload = bs.load_data_js()
        shipped = payload["dataset"]["lines"]
        states = {line["code"]: line.get("state", "Active") for line in shipped}
        lines = bs.order_like(bs.build(rows, states), shipped)
        self.assertEqual(bs.compare(lines, shipped), [])
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(bs.sync_page(page, lines), page)
        self.assertEqual(payload["meta"]["data_end"], max(bs.panel_dates(rows)))


if __name__ == "__main__":
    unittest.main()
