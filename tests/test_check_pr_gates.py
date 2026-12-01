import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Add scripts directory to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from check_pr_gates import (  # noqa: E402
    check_anti_test_weakening,
    check_emergency_bypass,
    check_pr_sizing,
    resolve_base_ref,
)


class TestCheckPrGates(unittest.TestCase):
    def test_emergency_bypass_env(self):
        os.environ["TOOLCHAIN_EMERGENCY_BYPASS"] = "1"
        try:
            bypassed, reason = check_emergency_bypass()
            self.assertTrue(bypassed)
            self.assertIn("TOOLCHAIN_EMERGENCY_BYPASS", reason)
        finally:
            os.environ.pop("TOOLCHAIN_EMERGENCY_BYPASS", None)

    def test_emergency_bypass_off_by_default(self):
        os.environ.pop("TOOLCHAIN_EMERGENCY_BYPASS", None)
        bypassed, _ = check_emergency_bypass()
        self.assertIsInstance(bypassed, bool)


class TestGitDiffGates(unittest.TestCase):
    def setUp(self):
        self.original_cwd = Path.cwd()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)
        self.git("init", "-q")
        self.git("config", "user.email", "tests@example.com")
        self.git("config", "user.name", "Gate Tests")
        (self.repo / "tests").mkdir()
        (self.repo / "tests/test_sample.py").write_text("def test_sample():\n    assert True\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        os.chdir(self.repo)

    def tearDown(self):
        os.chdir(self.original_cwd)
        self.temp_dir.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, text=True, capture_output=True).stdout.strip()

    def test_empty_diff_is_a_valid_zero_change(self):
        passed, changed, _ = check_pr_sizing(self.base, "HEAD", 400)
        self.assertTrue(passed)
        self.assertEqual(changed, 0)

    def test_invalid_diff_ref_raises_instead_of_looking_empty(self):
        with self.assertRaises(RuntimeError):
            check_pr_sizing("missing-base", "HEAD", 400)

    def test_invalid_explicit_base_is_rejected(self):
        with self.assertRaises(ValueError):
            resolve_base_ref("missing-base")

    def test_removed_assertion_fails_gate(self):
        (self.repo / "tests/test_sample.py").write_text("def test_sample():\n    pass\n")
        self.git("commit", "-qam", "weaken test")
        passed, violations = check_anti_test_weakening(self.base, "HEAD")
        self.assertFalse(passed)
        self.assertTrue(any("Net removed assertion" in item for item in violations))


if __name__ == "__main__":
    unittest.main()
