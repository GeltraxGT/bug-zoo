"""The eight shipped specimens: valid, reproducing, honestly curable.

Six specimens are cured by exactly their matching programmatic agent;
the other two (orchestrator-none-outdir, table-alignment-ignored) are
honestly uncured — no agent may cure them.  Results are computed once
in setUpClass because every check runs specimen tests in subprocesses.
"""

import json
import unittest
from pathlib import Path

from zoo.harness import reproduce, try_agents
from zoo.specimens import build_index, load_specimens, validate_specimen

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_IDS = [
    "chunker-mid-word",
    "chunker-overlap-ignored",
    "duplicate-short-code",
    "invalid-url-accepted",
    "markdown-pipe-breaks-table",
    "orchestrator-none-outdir",
    "resolve-keyerror",
    "table-alignment-ignored",
]

CURABLE = {
    "chunker-mid-word": "word-boundary-chunk",
    "chunker-overlap-ignored": "overlap-honour",
    "duplicate-short-code": "identity-hash",
    "invalid-url-accepted": "url-validation",
    "markdown-pipe-breaks-table": "pipe-escape",
    "resolve-keyerror": "missing-key-guard",
}

UNCURABLE = {"orchestrator-none-outdir", "table-alignment-ignored"}


class TestSpecimens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specimens = load_specimens(ROOT)
        cls.reproduces = {
            specimen.id: reproduce(specimen.path).reproduced
            for specimen in cls.specimens
        }
        cls.cures = {
            specimen.id: try_agents(specimen.path)
            for specimen in cls.specimens
        }

    def test_all_specimens_validate_clean(self):
        for specimen in self.specimens:
            with self.subTest(specimen=specimen.id):
                self.assertEqual(validate_specimen(specimen.path), [])

    def test_load_specimens_finds_eight_sorted(self):
        self.assertEqual([s.id for s in self.specimens], EXPECTED_IDS)

    def test_every_specimen_reproduces(self):
        for specimen_id, reproduced in self.reproduces.items():
            with self.subTest(specimen=specimen_id):
                self.assertTrue(reproduced)

    def test_exactly_the_six_named_specimens_are_cured(self):
        cured = {
            specimen_id: result.agent
            for specimen_id, result in self.cures.items()
            if result is not None and result.cured
        }
        self.assertEqual(cured, CURABLE)

    def test_uncured_specimens_are_cured_by_no_agent(self):
        for specimen_id in UNCURABLE:
            with self.subTest(specimen=specimen_id):
                self.assertIsNone(self.cures[specimen_id])

    def test_index_is_a_list_with_verified_reproduces_flags(self):
        entries = build_index(ROOT)["specimens"]
        self.assertIsInstance(entries, list)
        self.assertEqual([entry["id"] for entry in entries], EXPECTED_IDS)
        for entry in entries:
            with self.subTest(specimen=entry["id"]):
                self.assertTrue(entry["reproduces"])
        json.dumps(entries)  # must be JSON-serialisable

    def test_generated_index_file_is_a_list_when_present(self):
        index_path = ROOT / "specimens" / "index.json"
        if not index_path.is_file():
            self.skipTest("specimens/index.json not generated yet")
        entries = json.loads(index_path.read_text(encoding="utf-8"))
        self.assertIsInstance(entries, list)
        self.assertEqual(
            sorted(entry["id"] for entry in entries), EXPECTED_IDS
        )
        for entry in entries:
            with self.subTest(specimen=entry["id"]):
                self.assertTrue(entry["reproduces"])


if __name__ == "__main__":
    unittest.main()
