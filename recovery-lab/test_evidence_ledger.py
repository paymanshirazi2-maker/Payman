import json
import tempfile
import unittest
from pathlib import Path

import evidence_ledger as mod


class EvidenceLedgerTests(unittest.TestCase):
    def test_hash_chain_verifies_and_detects_tampering(self):
        report = {"created_utc": "2026-01-01T00:00:00+00:00", "evidence": [
            {"evidence_id": "sha256:abc", "source": "a.json", "sha256": "a" * 64, "size_bytes": 4},
            {"evidence_id": "sha256:def", "source": "b.json", "sha256": "b" * 64, "size_bytes": 8},
        ]}
        events = mod.ledger_events(report)
        self.assertEqual(mod.verify_ledger(events), (True, "verified_2_events"))
        events[0]["source"] = "tampered"
        ok, reason = mod.verify_ledger(events)
        self.assertFalse(ok)
        self.assertIn("hash_mismatch", reason)

    def test_presale_wallet_metadata_only(self):
        obj = {"ethaddr": "1" * 40, "encseed": "ab" * 64}
        result = mod.classify(json.dumps(obj).encode(), "wallet.json")
        self.assertEqual(result["wallet_format"], "ethereum-presale")
        self.assertEqual(result["public_address"], "0x" + "1" * 40)
        self.assertNotIn("encseed", result)

    def test_keystore_v3_metadata_only(self):
        obj = {"address": "2" * 40, "crypto": {
            "cipher": "aes-128-ctr", "ciphertext": "ab", "kdf": "scrypt",
            "cipherparams": {}, "kdfparams": {}, "mac": "cd"}}
        result = mod.classify(json.dumps(obj).encode(), "UTC-wallet.json")
        self.assertEqual(result["wallet_format"], "ethereum-keystore-v3")
        self.assertNotIn("ciphertext", result)

    def test_scan_records_only_stable_file_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "input"
            root.mkdir()
            item = root / "stable.txt"
            item.write_text("before", encoding="utf-8")
            acq = mod.Acquisition()
            acq.scan([root])
            record = acq.records[0]
            self.assertEqual(record["sha256"], mod.sha256_bytes(b"before"))

    def test_scan_creates_reports_and_hashes_duplicate_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "input"
            root.mkdir()
            (root / "one.txt").write_text("same", encoding="utf-8")
            (root / "two.txt").write_text("same", encoding="utf-8")
            acq = mod.Acquisition()
            acq.scan([root])
            report = acq.report([root])
            self.assertEqual(report["statistics"]["evidence_records"], 2)
            self.assertEqual(report["statistics"]["duplicate_groups"], 1)
            out = Path(tmp) / "out"
            mod.write_outputs(report, out)
            self.assertTrue((out / "evidence-report.json").is_file())
            self.assertTrue((out / "evidence-ledger.json").is_file())
            events = json.loads((out / "evidence-ledger.json").read_text())
            self.assertTrue(mod.verify_ledger(events)[0])


if __name__ == "__main__":
    unittest.main()
