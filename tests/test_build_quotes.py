"""The board snapshot must be the exchange's numbers, in the page's shape."""
import datetime as dt
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_quotes as bq

RECORD = {
    "secCode": "KAP", "shortName": "KAP", "issuer": "Kazatomprom", "currency": "KZT",
    "state": "Active", "securityGroup": "EQTY", "lastTrade": 25830, "previousClose": 25690,
    "percentChange": 0.54, "bidPrice": 25600, "bidQty": 98, "offerPrice": 26215,
    "offerQty": 50, "volume": 661, "value": 17269575, "numberOfTrades": 24, "open": 25885,
    "highPrice": 26225, "lowPrice": 25825, "averageWeightedPrice": 26126.44,
    "timestamp": "2026-12-31T19:07:53+05:00",
}


class MapRowTest(unittest.TestCase):
    def test_every_field_the_page_reads_is_carried(self):
        row = bq.map_row(RECORD)
        self.assertEqual(row["code"], "KAP")
        self.assertEqual(row["last"], 25830)
        self.assertEqual(row["prev_close"], 25690)
        self.assertEqual(row["bid"], 25600)
        self.assertEqual(row["offer"], 26215)
        self.assertEqual(row["turnover"], 17269575)
        self.assertEqual(row["trades"], 24)
        self.assertEqual(row["last_trade_at"], "2026-12-31T19:07:53+05:00")

    def test_the_row_has_exactly_the_page_s_keys(self):
        self.assertEqual(list(bq.map_row(RECORD)), [
            "code", "name", "issuer", "currency", "state", "last", "prev_close",
            "change_pct", "bid", "bid_qty", "offer", "offer_qty", "volume", "turnover",
            "trades", "open", "high", "low", "vwap", "last_trade_at"])


class BuildTest(unittest.TestCase):
    def test_lines_are_ordered_by_turnover_then_code(self):
        quiet = dict(RECORD, secCode="ALMS", value=None)
        payload = bq.build([quiet, RECORD], dt.datetime(2026, 12, 31, 18, 0, tzinfo=bq.ALMATY))
        self.assertEqual([r["code"] for r in payload["rows"]], ["KAP", "ALMS"])

    def test_only_equity_lines_are_carried(self):
        bond = dict(RECORD, secCode="NOTE", securityGroup="DEBT", assetClass="DEBT")
        payload = bq.build([RECORD, bond], dt.datetime(2026, 12, 31, 18, 0, tzinfo=bq.ALMATY))
        self.assertEqual([r["code"] for r in payload["rows"]], ["KAP"])

    def test_the_snapshot_says_when_it_was_taken(self):
        payload = bq.build([RECORD], dt.datetime(2026, 12, 31, 18, 0, 12, 500, tzinfo=bq.ALMATY))
        self.assertEqual(payload["snapshot_at"], "2026-12-31T18:00:12+05:00")


class RenderTest(unittest.TestCase):
    def test_the_file_keeps_the_shape_it_was_authored_in(self):
        text = bq.render(bq.build([RECORD], dt.datetime(2026, 12, 31, 18, 0, tzinfo=bq.ALMATY)))
        self.assertTrue(text.startswith('{\n "snapshot_at": '))
        self.assertTrue(text.endswith("}\n"))
        self.assertEqual(json.loads(text)["rows"][0]["code"], "KAP")


class LastSessionTest(unittest.TestCase):
    def test_the_numbers_and_the_label_come_from_the_same_session(self):
        # A holiday leaves the board serving the previous session, so the
        # snapshot must date itself from its newest trade, not from the clock.
        payload = bq.build([RECORD], dt.datetime(2027, 1, 1, 18, 0, tzinfo=bq.ALMATY))
        self.assertEqual(payload["session"]["last_session"], "2026-12-31")
        self.assertEqual(payload["session"]["last_trade_at"], RECORD["timestamp"])

    def test_without_a_trade_it_falls_back_to_the_panel_then_the_clock(self):
        quiet = dict(RECORD, timestamp=None)
        payload = bq.build([quiet], dt.datetime(2027, 1, 4, 18, 0, tzinfo=bq.ALMATY),
                           panel_session="2026-12-31")
        self.assertEqual(payload["session"]["last_session"], "2026-12-31")
        self.assertIsNone(payload["session"]["last_trade_at"])
        payload = bq.build([quiet], dt.datetime(2027, 1, 4, 18, 0, tzinfo=bq.ALMATY))
        self.assertEqual(payload["session"]["last_session"], "2027-01-04")

    def test_the_committed_panel_is_read(self):
        self.assertRegex(bq.panel_last_session(), r"^\d{4}-\d{2}-\d{2}$")


class SessionStatusTest(unittest.TestCase):
    def at(self, *args):
        return dt.datetime(*args, tzinfo=bq.ALMATY)

    def test_open_during_the_session(self):
        self.assertEqual(bq.session_status(self.at(2026, 12, 31, 12, 0)), "open")

    def test_closed_after_the_close(self):
        self.assertEqual(bq.session_status(self.at(2026, 12, 31, 17, 6)), "closed")

    def test_closed_before_the_open(self):
        self.assertEqual(bq.session_status(self.at(2026, 12, 31, 9, 0)), "closed")

    def test_closed_at_the_weekend(self):
        self.assertEqual(bq.session_status(self.at(2027, 1, 2, 12, 0)), "closed")


class CommittedFileTest(unittest.TestCase):
    def test_the_committed_snapshot_has_the_shape_the_page_reads(self):
        import json
        payload = json.loads((ROOT / "data" / "quotes.json").read_text(encoding="utf-8"))
        self.assertEqual(set(payload), {"snapshot_at", "source", "session", "rows"})
        self.assertEqual(set(payload["session"]), {"status", "hours", "last_trade_at", "last_session"})
        self.assertTrue(payload["rows"])
        self.assertEqual(list(payload["rows"][0]), list(bq.map_row(RECORD)))


if __name__ == "__main__":
    unittest.main()
