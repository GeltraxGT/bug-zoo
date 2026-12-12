"""CLI behaviour, exercised against temp copies of real specimens.

Cure tests never touch the shipped specimens: each test copies one
specimen into a temporary zoo root (specimens/ + runs/ created by the
CLI) and points --root at it.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from zoo.cli import main

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(list(argv))
    return code, stdout.getvalue(), stderr.getvalue()


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def copy_specimen(self, specimen_id):
        destination = self.root / "specimens" / specimen_id
        shutil.copytree(
            ROOT / "specimens" / specimen_id,
            destination,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        return destination

    def read_metadata(self, specimen_dir):
        return json.loads(
            (specimen_dir / "specimen.json").read_text(encoding="utf-8")
        )


class TestListAndReproduce(CliTestCase):
    def test_list_exit_0_contains_id_status_species(self):
        self.copy_specimen("resolve-keyerror")
        code, out, _ = run_cli("--root", str(self.root), "list")
        self.assertEqual(code, 0)
        self.assertIn("resolve-keyerror", out)
        self.assertIn("STATUS", out)
        self.assertIn("KeyError Ambush", out)

    def test_reproduce_exit_0_when_bug_reproduces(self):
        self.copy_specimen("resolve-keyerror")
        code, out, _ = run_cli(
            "--root", str(self.root), "reproduce", "resolve-keyerror"
        )
        self.assertEqual(code, 0)
        self.assertIn("reproduces", out)

    def test_reproduce_unknown_id_exit_1(self):
        self.copy_specimen("resolve-keyerror")
        code, _, err = run_cli(
            "--root", str(self.root), "reproduce", "no-such-specimen"
        )
        self.assertEqual(code, 1)
        self.assertIn("no-such-specimen", err)

    def test_reproduce_already_passing_specimen_exit_2(self):
        specimen_dir = self.root / "specimens" / "already-fixed"
        specimen_dir.mkdir(parents=True)
        (specimen_dir / "specimen.json").write_text(
            json.dumps(
                {
                    "id": "already-fixed",
                    "species": "Fixture",
                    "habitat": "tests",
                    "symptoms": "none; tests already pass",
                    "provenance": {
                        "project": "test fixture",
                        "reference": "tests/test_cli.py",
                        "note": "Constructed fixture, not a real specimen.",
                    },
                    "status": "uncured",
                    "diagnosis": "No bug; used to check exit code 2.",
                    "cure_history": [],
                }
            ),
            encoding="utf-8",
        )
        (specimen_dir / "module.py").write_text(
            "def answer():\n    return 42\n", encoding="utf-8"
        )
        (specimen_dir / "test_specimen.py").write_text(
            "import unittest\n\n"
            "from module import answer\n\n\n"
            "class TestAnswer(unittest.TestCase):\n"
            "    def test_answer(self):\n"
            "        self.assertEqual(answer(), 42)\n",
            encoding="utf-8",
        )
        code, out, _ = run_cli(
            "--root", str(self.root), "reproduce", "already-fixed"
        )
        self.assertEqual(code, 2)
        self.assertIn("does not reproduce", out)


class TestCure(CliTestCase):
    def test_cure_curable_specimen(self):
        specimen_dir = self.copy_specimen("resolve-keyerror")
        module_before = (specimen_dir / "module.py").read_bytes()
        history_before = len(self.read_metadata(specimen_dir)["cure_history"])

        code, out, _ = run_cli(
            "--root", str(self.root), "cure", "resolve-keyerror"
        )

        self.assertEqual(code, 0)
        self.assertIn("cured by missing-key-guard", out)

        metadata = self.read_metadata(specimen_dir)
        self.assertEqual(metadata["status"], "cured")
        self.assertEqual(len(metadata["cure_history"]), history_before + 1)
        history = metadata["cure_history"][-1]
        self.assertEqual(history["agent"], "missing-key-guard")
        self.assertEqual(history["result"], "cured")

        run_path = self.root / history["run"]
        self.assertTrue(run_path.is_file())
        record = json.loads(run_path.read_text(encoding="utf-8"))
        self.assertEqual(record["specimen_id"], "resolve-keyerror")
        self.assertEqual(record["result"], "cured")
        self.assertEqual(record["agent"], "missing-key-guard")
        self.assertIn(".get(", record["diff"])
        self.assertTrue(record["output"])
        # Registry order: identity-hash gives up, missing-key-guard cures.
        self.assertEqual(
            [attempt["agent"] for attempt in record["attempts"]],
            ["identity-hash", "missing-key-guard"],
        )
        self.assertFalse(record["attempts"][0]["patched"])
        self.assertTrue(record["attempts"][1]["cured"])

        index = json.loads(
            (self.root / "specimens" / "index.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertIsInstance(index, list)
        self.assertEqual(len(index), 1)
        self.assertEqual(index[0]["id"], "resolve-keyerror")
        self.assertEqual(index[0]["status"], "cured")
        self.assertTrue(index[0]["reproduces"])

        # The shipped module stays buggy.
        self.assertEqual(
            (specimen_dir / "module.py").read_bytes(), module_before
        )

    def test_cure_uncured_specimen_exit_2(self):
        specimen_dir = self.copy_specimen("table-alignment-ignored")
        module_before = (specimen_dir / "module.py").read_bytes()
        history_before = len(self.read_metadata(specimen_dir)["cure_history"])

        code, out, _ = run_cli(
            "--root", str(self.root), "cure", "table-alignment-ignored"
        )

        self.assertEqual(code, 2)
        self.assertIn("no agent could cure", out)

        metadata = self.read_metadata(specimen_dir)
        self.assertEqual(metadata["status"], "uncured")
        self.assertEqual(len(metadata["cure_history"]), history_before + 1)
        history = metadata["cure_history"][-1]
        self.assertEqual(history["agent"], "all-agents")
        self.assertEqual(history["result"], "failed")

        run_path = self.root / history["run"]
        self.assertTrue(run_path.is_file())
        record = json.loads(run_path.read_text(encoding="utf-8"))
        self.assertEqual(record["specimen_id"], "table-alignment-ignored")
        self.assertEqual(record["result"], "failed")
        self.assertIsNone(record["agent"])
        self.assertEqual(len(record["attempts"]), 6)
        self.assertTrue(
            all(not attempt["cured"] for attempt in record["attempts"])
        )

        index = json.loads(
            (self.root / "specimens" / "index.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertIsInstance(index, list)
        self.assertTrue(index[0]["reproduces"])
        self.assertEqual(
            (specimen_dir / "module.py").read_bytes(), module_before
        )

    def test_cure_unknown_id_exit_1(self):
        self.copy_specimen("resolve-keyerror")
        code, _, err = run_cli(
            "--root", str(self.root), "cure", "no-such-specimen"
        )
        self.assertEqual(code, 1)
        self.assertIn("no-such-specimen", err)
        self.assertFalse((self.root / "runs").exists())


class TestIndexAndWrappers(CliTestCase):
    def test_index_command_regenerates_list_and_prints_count(self):
        self.copy_specimen("resolve-keyerror")
        code, out, _ = run_cli("--root", str(self.root), "index")
        self.assertEqual(code, 0)
        self.assertIn("1", out)
        index = json.loads(
            (self.root / "specimens" / "index.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertIsInstance(index, list)
        self.assertEqual(index[0]["id"], "resolve-keyerror")
        self.assertTrue(index[0]["reproduces"])

    def test_bin_zoo_is_executable_and_lists(self):
        self.copy_specimen("resolve-keyerror")
        bin_zoo = ROOT / "bin" / "zoo"
        self.assertTrue(os.access(bin_zoo, os.X_OK))
        proc = subprocess.run(
            [str(bin_zoo), "--root", str(self.root), "list"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("resolve-keyerror", proc.stdout)

    def test_python_m_zoo_is_equivalent(self):
        self.copy_specimen("resolve-keyerror")
        proc = subprocess.run(
            [sys.executable, "-m", "zoo", "--root", str(self.root), "list"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("resolve-keyerror", proc.stdout)


if __name__ == "__main__":
    unittest.main()
