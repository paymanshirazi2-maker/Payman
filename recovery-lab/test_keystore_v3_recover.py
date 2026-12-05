#!/usr/bin/env python3
"""Tests using the published ethereum.org Web3 v3 PBKDF2 test vector."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).with_name("keystore_v3_recover.py")
SPEC = importlib.util.spec_from_file_location("keystore_v3_recover", MODULE)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

VECTOR = {
    "version": 3,
    "address": "008aeeda4d805471df9b2a5b0f38a0c3bcba786b",
    "crypto": {
        "cipher": "aes-128-ctr",
        "cipherparams": {"iv": "6087dab2f9fdbbfaddc31a909735c1e6"},
        "ciphertext": "5318b4d5bcd28de64ee5559e671353e16f075ecae9f99c7a79a38af5f869aa46",
        "kdf": "pbkdf2",
        "kdfparams": {
            "c": 262144, "dklen": 32, "prf": "hmac-sha256",
            "salt": "ae3cd4e7013836a3df6bd7241b12db061dbe2c6785853cce422d148a624ce0bd"
        },
        "mac": "517ead924a9d0dc3124507e3393d175ce3ff7c1e96529c6c555ce9e51205e9b2"
    }
}


class KeystoreV3Tests(unittest.TestCase):
    def test_published_pbkdf2_vector(self):
        crypto, params, iv, salt, ciphertext, expected = MOD.load_keystore_from_object(VECTOR)
        result = MOD.decrypt_candidate(b"testpassword", crypto, params, iv, salt, ciphertext, expected)
        self.assertIsNotNone(result)
        self.assertEqual(result[1], "008aeeda4d805471df9b2a5b0f38a0c3bcba786b")
        self.assertEqual(result[0].hex(), "7a28b5ba57c53603b0b07b56bba752f7784bf506fa95edc395f5cf6c7514fe9d")

    def test_wrong_password_fails_mac(self):
        crypto, params, iv, salt, ciphertext, expected = MOD.load_keystore_from_object(VECTOR)
        self.assertIsNone(MOD.decrypt_candidate(b"wrong", crypto, params, iv, salt, ciphertext, expected))

    def test_password_unicode_variants_deduplicated(self):
        values = list(MOD.password_variants("cafe"))
        self.assertEqual(len(values), len(set(values)))

    def test_rejects_unsupported_cipher(self):
        bad = json.loads(json.dumps(VECTOR))
        bad["crypto"]["cipher"] = "aes-256-gcm"
        with self.assertRaises(ValueError):
            MOD.load_keystore_from_object(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
