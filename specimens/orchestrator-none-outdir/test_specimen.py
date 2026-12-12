import os
import tempfile
import unittest
from pathlib import Path

from module import run_show


class TestOrchestratorNoneOutdir(unittest.TestCase):
    def test_none_out_dir_uses_a_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            os.chdir(tmp)
            try:
                report = run_show("demo", out_dir=None)
            finally:
                os.chdir(previous)
            self.assertTrue(Path(report).is_file())

    def test_explicit_out_dir_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_show("demo", out_dir=tmp)
            self.assertEqual(Path(report), Path(tmp) / "demo.txt")
            self.assertTrue(Path(report).is_file())


if __name__ == "__main__":
    unittest.main()
