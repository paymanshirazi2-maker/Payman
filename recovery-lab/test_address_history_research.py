import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import json

import address_history_research as mod


class HistoryResearchTests(unittest.TestCase):
    def test_address_validation(self):
        self.assertEqual(mod.valid_address(mod.TARGET_DEFAULT), mod.TARGET_DEFAULT)
        with self.assertRaises(ValueError):
            mod.valid_address("0x1234")
        with self.assertRaises(ValueError):
            mod.valid_address("0x" + "z" * 40)

    def test_normalize_preserves_hash_and_timestamp(self):
        row = {"hash": "0xabc", "timeStamp": "1700000000", "blockNumber": "100",
               "from": "0x" + "1" * 40, "to": "0x" + "2" * 40, "value": "42"}
        tx = mod.normalize("txlist", row)
        self.assertEqual(tx["hash"], "0xabc")
        self.assertEqual(tx["block"], 100)
        self.assertTrue(tx["utc"].startswith("2023-11-14"))

    def test_report_deduplicates_hash_count_and_sorts(self):
        address = mod.TARGET_DEFAULT
        rows = {
            "txlist": [
                {"hash": "0x2", "timeStamp": "1700000100", "blockNumber": "20",
                 "from": address, "to": "0x" + "a" * 40, "value": "1"},
                {"hash": "0x1", "timeStamp": "1700000000", "blockNumber": "10",
                 "from": "0x" + "b" * 40, "to": address, "value": "2"},
            ],
            "txlistinternal": [
                {"hash": "0x2", "timeStamp": "1700000100", "blockNumber": "20",
                 "from": address, "to": "0x" + "a" * 40, "value": "3"},
            ],
            "tokentx": [], "tokennfttx": [],
        }
        report = mod.build_report(address, rows)
        self.assertEqual(report["coverage"]["records_total"], 3)
        self.assertEqual(report["coverage"]["unique_transaction_hashes"], 2)
        self.assertEqual(report["transactions"][0]["block"], 10)
        self.assertEqual(report["coverage"]["first_block"], 10)
        self.assertEqual(report["coverage"]["last_block"], 20)

    def test_empty_result_response(self):
        with patch.object(mod.urllib.request, "urlopen") as mocked:
            class Response:
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def read(self): return b'{"status":"0","message":"No transactions found","result":""}'
            mocked.return_value = Response()
            self.assertEqual(mod.request_page("https://example.test/api", "x", "txlist",
                                              mod.TARGET_DEFAULT, 1, 100), [])

    def test_output_files(self):
        report = mod.build_report(mod.TARGET_DEFAULT,
                                  {k: [] for k in mod.KINDS})
        with tempfile.TemporaryDirectory() as tmp:
            j, c, m = (Path(tmp) / x for x in ("r.json", "r.csv", "r.md"))
            mod.write_outputs(report, j, c, m)
            self.assertEqual(json.loads(j.read_text())["address"], mod.TARGET_DEFAULT)
            self.assertIn("kind", c.read_text())
            self.assertIn("Limitations", m.read_text())


if __name__ == "__main__":
    unittest.main()
