#!/usr/bin/env python3
"""Offline tests for the long-running supervisor; no real wallet data is used."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).with_name("continuous_worker.py")
SPEC = importlib.util.spec_from_file_location("continuous_worker", MODULE)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class SupervisorTests(unittest.TestCase):
    def test_state_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            expected = {"wallet": {"status": "NO_MATCH"}}
            MOD.save_state(path, expected)
            self.assertEqual(MOD.read_state(path), expected)

    def test_fingerprint_changes_when_candidate_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            wallet = Path(tmp) / "wallet.json"
            candidates = Path(tmp) / "candidates.txt"
            wallet.write_text('{"fake": true}')
            candidates.write_text("candidate-one\n")
            first = MOD.fingerprint([wallet, candidates])
            candidates.write_text("candidate-two\n")
            second = MOD.fingerprint([wallet, candidates])
            self.assertNotEqual(first, second)

    def test_empty_input_reports_waiting_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            MOD.scan_once(root / "wallets", root / "missing.txt",
                          root / "out", root / "state.json")
            self.assertFalse((root / "state.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
