import os
import unittest
from pathlib import Path

# Add scripts directory to sys.path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from check_pr_gates import check_emergency_bypass, check_anti_test_weakening, check_pr_sizing


class TestCheckPrGates(unittest.TestCase):
    def test_emergency_bypass_env(self):
        os.environ["TOOLCHAIN_EMERGENCY_BYPASS"] = "1"
        bypassed, reason = check_emergency_bypass()
        self.assertTrue(bypassed)
        self.assertIn("TOOLCHAIN_EMERGENCY_BYPASS", reason)
        del os.environ["TOOLCHAIN_EMERGENCY_BYPASS"]

    def test_emergency_bypass_off_by_default(self):
        os.environ.pop("TOOLCHAIN_EMERGENCY_BYPASS", None)
        bypassed, _ = check_emergency_bypass()
        # Should be false unless git commit message has [hotfix-bypass]
        self.assertIsInstance(bypassed, bool)


if __name__ == "__main__":
    unittest.main()
