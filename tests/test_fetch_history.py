"""A backfill must fill gaps and never invent or drop a line."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_history as fh


def csv_row(date, code="KEGC", issuer="KEGOC JSC", isin="KZ1C00000959",
            instrument="Ordinary shares", currency="KZT"):
    return {"date": date, "code": code, "isin": isin, "issuer": issuer,
            "instrument": instrument, "currency": currency, "asset_class": "EQTY",
            "open": "1500.0", "high": "1510.0", "low": "1490.0", "close": "1500.0",
            "vwap": "1500.0", "volume": "1000.0", "value": "1500000.0"}


def exchange_record(code="KEGC", stamp="2026-12-10T00:00:00Z", close=1556):
    return {"timeStampPri": stamp, "secCode": code, "currency": "KZT",
            "assetClass": "EQTY", "open": 1555, "highPrice": 1558, "lowPrice": 1555,
            "closingPrice": close, "averageWeightedPrice": 1555.83,
            "volume": 10669, "value": 16599191.11}


EXISTING = [csv_row("2026-12-09")]


class MapSessionTest(unittest.TestCase):
    def test_only_lines_already_in_the_panel_come_through(self):
        rows = fh.map_session([exchange_record("KEGC"), exchange_record("AAPL.100")],
                              fh.universe(EXISTING))
        self.assertEqual([r["code"] for r in rows], ["KEGC"])

    def test_curated_metadata_is_kept_rather_than_re_derived(self):
        rows = fh.map_session([exchange_record()], fh.universe(EXISTING))
        self.assertEqual(rows[0]["issuer"], "KEGOC JSC")
        self.assertEqual(rows[0]["isin"], "KZ1C00000959")
        self.assertEqual(rows[0]["instrument"], "Ordinary shares")

    def test_whole_numbers_stay_floats_like_the_rest_of_the_file(self):
        rows = fh.map_session([exchange_record()], fh.universe(EXISTING))
        self.assertEqual(rows[0]["volume"], 10669.0)
        self.assertEqual(rows[0]["close"], 1556.0)
        self.assertIsInstance(rows[0]["value"], float)

    def test_a_missing_price_stays_empty_rather_than_zero(self):
        rows = fh.map_session([exchange_record(close=None)], fh.universe(EXISTING))
        self.assertEqual(rows[0]["close"], "")

    def test_the_date_comes_from_the_exchange_timestamp(self):
        rows = fh.map_session([exchange_record()], fh.universe(EXISTING))
        self.assertEqual(rows[0]["date"], "2026-12-10")


class CollectTest(unittest.TestCase):
    def test_only_settled_sessions_after_the_panel_are_taken(self):
        sessions = fh.collect(EXISTING, ["2026-12-08", "2026-12-09", "2026-12-10"],
                              fetch=lambda d: [exchange_record()])
        self.assertEqual([d for d, _ in sessions], ["2026-12-10"])

    def test_since_and_until_narrow_the_window(self):
        dates = ["2026-12-10", "2026-12-11", "2026-12-12"]
        sessions = fh.collect(EXISTING, dates, since="2026-12-10", until="2026-12-11",
                              fetch=lambda d: [exchange_record()])
        self.assertEqual([d for d, _ in sessions], ["2026-12-11"])

    def test_a_session_missing_a_panel_line_aborts_the_run(self):
        with self.assertRaises(ValueError):
            fh.collect(EXISTING, ["2026-12-10"], fetch=lambda d: [])

    def test_the_error_names_the_line_that_is_missing(self):
        with self.assertRaises(ValueError) as ctx:
            fh.collect(EXISTING, ["2026-12-10"], fetch=lambda d: [])
        self.assertIn("KEGC", str(ctx.exception))

    def test_a_complete_session_is_accepted(self):
        sessions = fh.collect(EXISTING, ["2026-12-10"], fetch=lambda d: [exchange_record()])
        self.assertEqual(len(sessions[0][1]), 1)


class NumberTest(unittest.TestCase):
    def test_empty_values_survive_as_empty(self):
        self.assertEqual(fh.as_number(None), "")
        self.assertEqual(fh.as_number(""), "")

    def test_text_passes_through(self):
        self.assertEqual(fh.as_number("n/a"), "n/a")


if __name__ == "__main__":
    unittest.main()
