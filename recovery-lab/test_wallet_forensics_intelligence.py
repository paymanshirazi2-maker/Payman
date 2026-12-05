import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from wallet_forensics_intelligence import ForensicScan, inspect_wallet


def presale(address="1" * 40, encseed="00" * 32):
    return json.dumps({"ethaddr": address, "encseed": encseed}).encode()


def keystore(address="2" * 40):
    obj = {
        "version": 3,
        "address": address,
        "crypto": {
            "cipher": "aes-128-ctr",
            "ciphertext": "ab" * 32,
            "cipherparams": {"iv": "11" * 16},
            "kdf": "pbkdf2",
            "kdfparams": {"c": 1024, "dklen": 32, "prf": "hmac-sha256", "salt": "22" * 16},
            "mac": "33" * 32,
        },
    }
    return json.dumps(obj).encode()


class ForensicIntelligenceTests(unittest.TestCase):
    def test_presale_shape_detected_without_exporting_secrets(self):
        hit = inspect_wallet(presale(), "backup.json")
        self.assertEqual(hit["format"], "ethereum-presale")
        self.assertEqual(hit["structural_status"], "valid_shape")
        self.assertNotIn("encseed", json.dumps(hit))

    def test_keystore_v3_shape_detected(self):
        hit = inspect_wallet(keystore(), "UTC--wallet")
        self.assertEqual(hit["format"], "ethereum-keystore-v3")
        self.assertEqual(hit["structural_status"], "valid_shape")

    def test_malformed_keystore_flagged(self):
        obj = json.loads(keystore())
        obj["crypto"]["mac"] = "bad"
        hit = inspect_wallet(json.dumps(obj).encode(), "bad.json")
        self.assertEqual(hit["structural_status"], "needs_review")
        self.assertIn("mac_missing_or_wrong_length", hit["findings"])

    def test_nested_zip_and_duplicate_hash_correlation(self):
        wallet = presale()
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("wallet.json", wallet)
        outer = io.BytesIO()
        with zipfile.ZipFile(outer, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("nested.zip", inner.getvalue())
            z.writestr("copy.json", wallet)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "backup.zip"
            path.write_bytes(outer.getvalue())
            scanner = ForensicScan()
            scanner.scan([path])
            report = scanner.build_report([path])
        self.assertEqual(report["statistics"]["wallet_artifacts"], 2)
        self.assertEqual(report["statistics"]["duplicate_groups"], 1)
        self.assertEqual(report["statistics"]["address_clusters"], 1)
        self.assertTrue(any("nested.zip!/" in a["source"] for a in report["artifacts"]))

    def test_unrelated_json_is_ignored(self):
        self.assertIsNone(inspect_wallet(b'{"hello":"world"}', "ordinary.json"))

    def test_report_contains_no_wallet_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wallet.json"
            path.write_bytes(presale())
            scanner = ForensicScan()
            scanner.scan([path])
            encoded = json.dumps(scanner.build_report([path]))
        self.assertNotIn("encseed", encoded)
        self.assertNotIn('"crypto"', encoded)
        self.assertNotIn("private_key", encoded)


if __name__ == "__main__":
    unittest.main()
