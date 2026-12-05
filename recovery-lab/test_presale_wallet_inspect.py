#!/usr/bin/env python3
"""Offline unit tests for presale_wallet_inspect.py."""
import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).with_name("presale_wallet_inspect.py")
SPEC = importlib.util.spec_from_file_location("presale_wallet_inspect", MODULE)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class WalletFormatTests(unittest.TestCase):
    def test_legacy_presale_wallet(self):
        result = MOD.describe({"encseed": "REDACTED", "ethaddr": "0xabc", "salt": "REDACTED"})
        self.assertEqual(result["format"], "legacy_ethereum_presale_wallet_candidate")
        self.assertNotIn("encseed", result)
        self.assertNotIn("salt", result)

    def test_geth_keystore(self):
        result = MOD.describe({
            "version": 3,
            "address": "abc",
            "crypto": {
                "kdf": "scrypt",
                "kdfparams": {"dklen": 32, "n": 262144, "r": 8, "p": 1, "salt": "SECRET"},
                "cipher": "aes-128-ctr",
                "ciphertext": "SECRET"
            }
        })
        self.assertEqual(result["format"], "web3_secret_storage_v3_or_compatible")
        self.assertEqual(result["kdf"], "scrypt")
        self.assertNotIn("salt", result["kdf_parameters"])
        self.assertNotIn("ciphertext", str(result))

    def test_unknown_json(self):
        result = MOD.describe({"hello": "world"})
        self.assertEqual(result["format"], "unrecognized_or_incomplete")

    def test_non_object_rejected(self):
        with self.assertRaises(ValueError):
            MOD.describe(["not", "an", "object"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
