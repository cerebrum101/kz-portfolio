"""The refresh job must never damage the dataset it is extending."""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

import refresh_quotes as rq


def row(date, code="KEGC", close="1500.0"):
    return {"date": date, "code": code, "isin": "KZ1C00000959", "issuer": "KEGOC",
            "instrument": "Ordinary shares", "currency": "KZT", "asset_class": "EQTY",
            "open": "1490.0", "high": "1510.0", "low": "1485.0", "close": close,
            "vwap": "1500.0", "volume": "1000", "value": "1500000"}


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.existing = [rq.normalise(row("2026-12-08")), rq.normalise(row("2026-12-09"))]

    def test_a_line_the_panel_does_not_carry_is_left_out(self):
        added = rq.merge(self.existing, [row("2026-12-10"), row("2026-12-10", "SOG")])
        self.assertEqual([r["code"] for r in added], ["KEGC"])
        self.assertEqual(rq.skipped_codes(self.existing, [row("2026-12-10", "SOG")]), ["SOG"])

    def test_only_later_sessions_are_added(self):
        added = rq.merge(self.existing, [row("2026-12-09"), row("2026-12-10")])
        self.assertEqual([r["date"] for r in added], ["2026-12-10"])

    def test_duplicate_date_and_code_is_not_added_twice(self):
        added = rq.merge(self.existing, [row("2026-12-10"), row("2026-12-10")])
        self.assertEqual(len(added), 1)

    def test_two_lines_on_the_same_day_both_land(self):
        existing = self.existing + [rq.normalise(row("2026-12-09", "HSBK"))]
        added = rq.merge(existing, [row("2026-12-10", "KEGC"), row("2026-12-10", "HSBK")])
        self.assertEqual(len(added), 2)

    def test_malformed_date_is_rejected(self):
        with self.assertRaises(ValueError):
            rq.merge(self.existing, [row("10/12/2026")])

    def test_row_without_a_code_is_rejected(self):
        with self.assertRaises(ValueError):
            rq.merge(self.existing, [row("2026-12-10", code="")])

    def test_empty_fetch_is_rejected(self):
        with self.assertRaises(ValueError):
            rq.merge(self.existing, [])


class WriteTest(unittest.TestCase):
    def test_write_is_sorted_and_keeps_the_header(self):
        rows = [rq.normalise(row("2026-12-10")), rq.normalise(row("2026-12-08"))]
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "quotes.csv"
            rq.write_csv(rows, path)
            text = path.read_text()
        self.assertTrue(text.startswith("date,code,isin"))
        self.assertLess(text.index("2026-12-08"), text.index("2026-12-10"))

    def test_the_file_keeps_unix_line_endings(self):
        # a CRLF rewrite would make every scheduled commit a whole-file diff
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "quotes.csv"
            rq.write_csv([rq.normalise(row("2026-12-10"))], path)
            self.assertNotIn("\r", path.read_bytes().decode())

    def test_data_end_is_stamped_in_place(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "data.js"
            path.write_text('window.KZ = {"meta": {"data_end": "2026-12-09", "periods": 18}, "ic": {}};')
            old = rq.stamp_data_end("2026-12-10", path)
            self.assertEqual(old, "2026-12-09")
            self.assertIn('"data_end": "2026-12-10"', path.read_text())


if __name__ == "__main__":
    unittest.main()


class AixAdapterTest(unittest.TestCase):
    def record(self, stamp="2026-12-31T18:05:00+05:00", code="KAP"):
        return {"secCode": code, "isin": "KZ1C00001619", "issuer": "Kazatomprom",
                "instrument": "Ordinary shares", "currency": "KZT", "assetClass": "EQTY",
                "open": 25885, "highPrice": 25890, "lowPrice": 25825, "lastTrade": 25825,
                "averageWeightedPrice": 25866.76, "volume": 131, "value": 3388545, "timestamp": stamp}

    def test_exchange_record_maps_onto_the_csv_columns(self):
        rows = rq.map_aix([self.record()])
        self.assertEqual(rows[0]["date"], "2026-12-31")
        self.assertEqual(rows[0]["code"], "KAP")
        self.assertEqual(rows[0]["close"], 25825)
        self.assertEqual(rows[0]["vwap"], 25866.76)
        self.assertEqual(rows[0]["high"], 25890)
        normalised = rq.normalise(rows[0])
        self.assertEqual(set(normalised), set(rq.COLUMNS))

    def test_record_without_a_timestamp_is_dropped(self):
        self.assertEqual(rq.map_aix([{"secCode": "KAP"}]), [])

    def test_a_session_still_trading_is_not_written(self):
        self.assertFalse(rq.session_closed(rq.map_aix([self.record("2026-12-31T12:25:00+05:00")])))
        self.assertTrue(rq.session_closed(rq.map_aix([self.record("2026-12-31T18:05:00+05:00")])))
