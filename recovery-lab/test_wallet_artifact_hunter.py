import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from wallet_artifact_hunter import classify_json, scan


class WalletArtifactHunterTests(unittest.TestCase):
    def test_presale_detection(self):
        data = json.dumps({"ethaddr": "0xabc", "encseed": "deadbeef"}).encode()
        self.assertEqual(classify_json(data), ("ethereum-presale", "0xabc"))

    def test_v3_detection(self):
        data = json.dumps({
            "address": "abc123",
            "crypto": {
                "cipher": "aes-128-ctr",
                "ciphertext": "00",
                "kdf": "scrypt",
                "cipherparams": {"iv": "00"}
            }
        }).encode()
        self.assertEqual(classify_json(data), ("ethereum-keystore-v3", "abc123"))

    def test_zip_member_detection_without_extraction(self):
        payload = json.dumps({"ethaddr": "0x123", "encseed": "abcd"}).encode()
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "backup.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("old/presale-wallet.json", payload)
            results = scan([Path(tmp)])
            self.assertEqual(len(results), 1)
            self.assertIn("backup.zip!/old/presale-wallet.json", results[0]["location"])

    def test_random_json_is_ignored(self):
        self.assertEqual(classify_json(b'{"hello":"world"}'), (None, None))


if __name__ == "__main__":
    unittest.main()
