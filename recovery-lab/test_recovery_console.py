import os
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import recovery_console


class RecoveryConsoleTests(unittest.TestCase):
    def test_setup_creates_private_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wallet = root / "wallet-backups"
            candidates = root / "password-candidates.txt"
            output = root / "recovered"
            args = Namespace(wallet_dir=wallet, candidates=candidates, output_dir=output)
            self.assertEqual(recovery_console.setup(args), 0)
            self.assertTrue(wallet.is_dir())
            self.assertTrue(output.is_dir())
            self.assertTrue(candidates.is_file())
            if os.name == "posix":
                self.assertEqual(wallet.stat().st_mode & 0o777, 0o700)
                self.assertEqual(output.stat().st_mode & 0o777, 0o700)
                self.assertEqual(candidates.stat().st_mode & 0o777, 0o600)

    def test_setup_does_not_overwrite_existing_candidates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wallet = root / "wallets"
            candidates = root / "candidates.txt"
            output = root / "out"
            candidates.write_text("owner-remembered-candidate\n", encoding="utf-8")
            args = Namespace(wallet_dir=wallet, candidates=candidates, output_dir=output)
            recovery_console.setup(args)
            self.assertEqual(candidates.read_text(encoding="utf-8"),
                             "owner-remembered-candidate\n")

    def test_setup_rejects_candidate_symlink(self):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks unavailable")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "target.txt"
            target.write_text("do not touch", encoding="utf-8")
            link = root / "candidate-link.txt"
            try:
                link.symlink_to(target)
            except OSError:
                self.skipTest("symlink creation not permitted")
            args = Namespace(wallet_dir=root / "wallets", candidates=link,
                             output_dir=root / "out")
            with self.assertRaises(ValueError):
                recovery_console.setup(args)
            self.assertEqual(target.read_text(encoding="utf-8"), "do not touch")

    def test_parser_exposes_safe_commands(self):
        parser = recovery_console.build_parser()
        args = parser.parse_args(["once"])
        self.assertEqual(args.command, "once")
        self.assertEqual(args.interval, 60)

    def test_parser_exposes_evidence_commands(self):
        parser = recovery_console.build_parser()
        args = parser.parse_args(["evidence", "backup-folder"])
        self.assertEqual(args.command, "evidence")
        self.assertEqual(str(args.paths[0]), "backup-folder")
        verify = parser.parse_args(["verify-evidence", "evidence-output/evidence-ledger.json"])
        self.assertEqual(verify.command, "verify-evidence")

    def test_parser_exposes_public_history_command(self):
        parser = recovery_console.build_parser()
        args = parser.parse_args(["history", "--max-pages", "5"])
        self.assertEqual(args.command, "history")
        self.assertEqual(args.max_pages, 5)
        self.assertEqual(args.address, "0x2B6eD29A95753C3Ad948348e3e7b1A251080Ffb9")


if __name__ == "__main__":
    unittest.main()
