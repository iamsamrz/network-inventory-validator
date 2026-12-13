import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InventoryCLITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.inventory = Path(directory.name) / "inventory.csv"

    def run_cli(self, *paths):
        return subprocess.run(
            [sys.executable, str(ROOT / "validate_inventory.py"), *paths],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def check_csv(self, contents, status, message):
        self.inventory.write_bytes(contents.encode("utf-8"))
        result = self.run_cli(str(self.inventory))
        self.assertEqual(result.returncode, status, result.stderr)
        if status == 0:
            self.assertEqual(result.stdout.splitlines(), [message])
            self.assertEqual(result.stderr, "")
        else:
            self.assertEqual(result.stdout, "")
            self.assertIn(message, result.stderr)
        return result

    def test_valid_example(self):
        result = self.run_cli(str(ROOT / "examples" / "valid.csv"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["Inventory passed validation."])
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
