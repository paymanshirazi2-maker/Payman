#!/usr/bin/env python3
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).with_name("wallet_inventory.py")
SPEC = importlib.util.spec_from_file_location("wallet_inventory", MODULE)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class InventoryTests(unittest.TestCase):
    def test_detects_legacy_wallet_without_printing_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "backup.json").write_text(json.dumps({
                "encseed": "deadbeef", "ethaddr": "a" * 40, "salt": "private"
            }))
            result = MOD.inventory(root)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["format"], "legacy_ethereum_presale_wallet_candidate")
            self.assertNotIn("encseed", str(result))

    def test_ignores_non_json_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes.txt").write_text("not a wallet")
            self.assertEqual(MOD.inventory(root), [])

    def test_rejects_non_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                MOD.inventory(Path(tmp) / "missing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
