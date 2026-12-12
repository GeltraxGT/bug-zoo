"""Core tests for zoo.specimens, zoo.harness, and zoo.agents.

Fixture specimens are miniature buggy modules built in temp dirs, each
with a failing unittest — the same shape real specimens ship in.
"""

import json
import tempfile
import unittest
from pathlib import Path

from zoo.agents import AGENTS
from zoo.harness import attempt_cure, reproduce, try_agents
from zoo.specimens import build_index, load_specimens, validate_specimen


def make_specimen(parent, specimen_id, module_src, test_src, **meta_overrides):
    specimen_dir = Path(parent) / specimen_id
    specimen_dir.mkdir(parents=True)
    metadata = {
        "id": specimen_id,
        "species": "Fixture Bug",
        "habitat": "test fixture",
        "symptoms": "it is broken",
        "provenance": {
            "project": "GeltraxGT/bug-zoo",
            "reference": "tests/test_core.py fixture",
            "note": "Minimal recreation, written for this test.",
        },
        "status": "uncured",
        "diagnosis": "The fixture module contains a deliberate bug.",
        "cure_history": [],
    }
    metadata.update(meta_overrides)
    (specimen_dir / "specimen.json").write_text(json.dumps(metadata), encoding="utf-8")
    (specimen_dir / "module.py").write_text(module_src, encoding="utf-8")
    (specimen_dir / "test_specimen.py").write_text(test_src, encoding="utf-8")
    return specimen_dir


IDENTITY_MODULE = '''\
class Shortener:
    def __init__(self):
        self._urls = {}

    def shorten(self, url):
        code = str(len(url) % 1000).zfill(3)
        self._urls[code] = url
        return code

    def resolve(self, code):
        return self._urls.get(code)
'''

IDENTITY_TEST = '''\
import unittest

from module import Shortener


class TestShortener(unittest.TestCase):
    def test_same_length_urls_get_distinct_codes(self):
        shortener = Shortener()
        first = shortener.shorten("https://example.com/aaaa")
        second = shortener.shorten("https://example.com/bbbb")
        self.assertNotEqual(first, second)
        self.assertEqual(shortener.resolve(first), "https://example.com/aaaa")
        self.assertEqual(shortener.resolve(second), "https://example.com/bbbb")
'''

MISSING_KEY_MODULE = '''\
class Shortener:
    def __init__(self):
        self._urls = {}

    def shorten(self, url):
        code = "code%d" % len(self._urls)
        self._urls[code] = url
        return code

    def resolve(self, code):
        return self._urls[code]
'''

MISSING_KEY_TEST = '''\
import unittest

from module import Shortener


class TestResolve(unittest.TestCase):
    def test_unknown_code_resolves_to_none(self):
        self.assertIsNone(Shortener().resolve("nope"))

    def test_known_code_round_trips(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        self.assertEqual(shortener.resolve(code), "https://example.com")
'''

URL_VALIDATION_MODULE = '''\
class Shortener:
    def __init__(self):
        self._urls = {}

    def shorten(self, url):
        code = "code%d" % len(self._urls)
        self._urls[code] = url
        return code

    def resolve(self, code):
        return self._urls.get(code)
'''

URL_VALIDATION_TEST = '''\
import unittest

from module import Shortener


class TestShortenValidation(unittest.TestCase):
    def test_rejects_non_http_urls(self):
        shortener = Shortener()
        with self.assertRaises(ValueError):
            shortener.shorten("notaurl")
        with self.assertRaises(ValueError):
            shortener.shorten("ftp://example.com/file")

    def test_accepts_http_urls(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        self.assertEqual(shortener.resolve(code), "https://example.com")
'''

PIPE_MODULE = '''\
def render_row(row):
    return "| " + " | ".join(str(c) for c in row) + " |"
'''

PIPE_TEST = '''\
import unittest

from module import render_row


class TestRenderRow(unittest.TestCase):
    def test_pipe_in_cell_is_escaped(self):
        self.assertEqual(render_row(["name", "a|b"]), "| name | a\\\\|b |")

    def test_plain_row_unchanged(self):
        self.assertEqual(render_row(["a", "b"]), "| a | b |")
'''

WORD_CHUNK_MODULE = '''\
def chunk_text(text, size):
    return [text[i:i + size] for i in range(0, len(text), size)]
'''

WORD_CHUNK_TEST = '''\
import unittest

from module import chunk_text


class TestChunkText(unittest.TestCase):
    def test_words_are_not_split(self):
        chunks = chunk_text("the quick brown fox jumps", 10)
        self.assertTrue(all(len(chunk) <= 10 for chunk in chunks))
        self.assertEqual(" ".join(chunks), "the quick brown fox jumps")

    def test_long_word_gets_own_chunk(self):
        self.assertEqual(
            chunk_text("a extraordinarily long", 5),
            ["a", "extraordinarily", "long"],
        )

    def test_empty_text(self):
        self.assertEqual(chunk_text("", 5), [])
'''

OVERLAP_MODULE = '''\
def chunk_text(text, size, overlap=0):
    return [text[i:i + size] for i in range(0, len(text), size)]
'''

OVERLAP_TEST = '''\
import unittest

from module import chunk_text


class TestChunkOverlap(unittest.TestCase):
    def test_overlap_is_honoured(self):
        self.assertEqual(
            chunk_text("abcdefghij", 4, overlap=2),
            ["abcd", "cdef", "efgh", "ghij", "ij"],
        )

    def test_no_overlap_by_default(self):
        self.assertEqual(
            chunk_text("abcdefghij", 4), ["abcd", "efgh", "ij"]
        )
'''

INCURABLE_MODULE = '''\
def add(a, b):
    return a - b
'''

INCURABLE_TEST = '''\
import unittest

from module import add


class TestAdd(unittest.TestCase):
    def test_adds(self):
        self.assertEqual(add(2, 3), 5)
'''

PASSING_MODULE = '''\
def add(a, b):
    return a + b
'''


class FixtureTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)


class TestValidateAndLoad(FixtureTestCase):
    def test_valid_specimen_has_no_errors(self):
        specimen = make_specimen(
            self.root, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        self.assertEqual(validate_specimen(specimen), [])

    def test_missing_file_is_an_error(self):
        specimen = make_specimen(
            self.root, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        (specimen / "module.py").unlink()
        errors = validate_specimen(specimen)
        self.assertTrue(any("module.py" in e for e in errors), errors)

    def test_bad_status_and_id_mismatch_are_errors(self):
        specimen = make_specimen(
            self.root,
            "missing-key",
            MISSING_KEY_MODULE,
            MISSING_KEY_TEST,
            id="something-else",
            status="sort-of-cured",
        )
        errors = validate_specimen(specimen)
        self.assertTrue(any("status" in e for e in errors), errors)
        self.assertTrue(any("does not match" in e for e in errors), errors)

    def test_invalid_json_is_an_error(self):
        specimen = make_specimen(
            self.root, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        (specimen / "specimen.json").write_text("{not json", encoding="utf-8")
        errors = validate_specimen(specimen)
        self.assertTrue(any("JSON" in e for e in errors), errors)

    def test_extra_file_is_an_error(self):
        specimen = make_specimen(
            self.root, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        (specimen / "notes.txt").write_text("hi", encoding="utf-8")
        errors = validate_specimen(specimen)
        self.assertTrue(any("notes.txt" in e for e in errors), errors)

    def test_load_specimens_sorted_from_repo_root_or_specimens_dir(self):
        specimens_dir = self.root / "specimens"
        make_specimen(specimens_dir, "pipe-escape", PIPE_MODULE, PIPE_TEST)
        make_specimen(
            specimens_dir, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        for root in (self.root, specimens_dir):
            loaded = load_specimens(root)
            self.assertEqual([s.id for s in loaded], ["missing-key", "pipe-escape"])
            self.assertEqual(loaded[0].status, "uncured")
            self.assertEqual(loaded[0].path, specimens_dir / "missing-key")
            self.assertEqual(loaded[0].to_dict()["species"], "Fixture Bug")

    def test_load_specimens_rejects_invalid_specimen(self):
        make_specimen(
            self.root / "specimens",
            "missing-key",
            MISSING_KEY_MODULE,
            MISSING_KEY_TEST,
            status="bogus",
        )
        with self.assertRaises(ValueError):
            load_specimens(self.root)

    def test_load_specimens_empty_when_no_specimens_dir(self):
        self.assertEqual(load_specimens(self.root), [])


class TestReproduce(FixtureTestCase):
    def test_failing_tests_reproduce(self):
        specimen = make_specimen(
            self.root, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        result = reproduce(specimen)
        self.assertTrue(result.reproduced)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("KeyError", result.output)

    def test_passing_tests_do_not_reproduce(self):
        specimen = make_specimen(
            self.root, "already-fixed", PASSING_MODULE, INCURABLE_TEST
        )
        result = reproduce(specimen)
        self.assertFalse(result.reproduced)
        self.assertEqual(result.returncode, 0)

    def test_missing_specimen_dir_raises(self):
        with self.assertRaises(FileNotFoundError):
            reproduce(self.root / "nope")


class TestAgentsCureFixtures(FixtureTestCase):
    def assert_cures(self, specimen_id, module_src, test_src, agent_name):
        specimen = make_specimen(self.root, specimen_id, module_src, test_src)
        shipped_before = (specimen / "module.py").read_text(encoding="utf-8")
        result = attempt_cure(specimen, agent_name)
        self.assertTrue(result.cured, result.output)
        self.assertTrue(result.patched)
        self.assertEqual(result.agent, agent_name)
        self.assertIn("--- module.py", result.diff)
        self.assertIn("+++ module.py (patched)", result.diff)
        # The shipped specimen stays buggy; the cure lives in the record.
        self.assertEqual(
            (specimen / "module.py").read_text(encoding="utf-8"), shipped_before
        )
        return result

    def test_identity_hash_cures(self):
        result = self.assert_cures(
            "identity", IDENTITY_MODULE, IDENTITY_TEST, "identity-hash"
        )
        self.assertIn("hashlib.sha256", result.diff)
        self.assertIn("import hashlib", result.diff)

    def test_missing_key_guard_cures(self):
        result = self.assert_cures(
            "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST, "missing-key-guard"
        )
        self.assertIn("self._urls.get(code)", result.diff)

    def test_url_validation_cures(self):
        result = self.assert_cures(
            "url-validation",
            URL_VALIDATION_MODULE,
            URL_VALIDATION_TEST,
            "url-validation",
        )
        self.assertIn("raise ValueError", result.diff)

    def test_pipe_escape_cures(self):
        result = self.assert_cures(
            "pipe-escape", PIPE_MODULE, PIPE_TEST, "pipe-escape"
        )
        self.assertIn('.replace("|", ', result.diff)

    def test_word_boundary_chunk_cures(self):
        self.assert_cures(
            "word-chunk", WORD_CHUNK_MODULE, WORD_CHUNK_TEST, "word-boundary-chunk"
        )

    def test_overlap_honour_cures(self):
        result = self.assert_cures(
            "overlap", OVERLAP_MODULE, OVERLAP_TEST, "overlap-honour"
        )
        self.assertIn("max(1, size - overlap)", result.diff)


class TestAgentPatchUnits(unittest.TestCase):
    def test_registry_has_all_six_agents(self):
        self.assertEqual(
            set(AGENTS),
            {
                "identity-hash",
                "missing-key-guard",
                "url-validation",
                "pipe-escape",
                "word-boundary-chunk",
                "overlap-honour",
            },
        )
        for agent in AGENTS.values():
            self.assertTrue(agent.strategy)

    def test_identity_hash_does_not_duplicate_import(self):
        source = "import hashlib\n\n\ndef code(url):\n    return str(len(url) % 100).zfill(2)\n"
        patched = AGENTS["identity-hash"].patch(source)
        self.assertEqual(patched.count("import hashlib"), 1)
        self.assertIn("hashlib.sha256(str(url).encode())", patched)

    def test_missing_key_guard_is_general(self):
        source = (
            "class Store:\n"
            "    def lookup_code(self, key):\n"
            "        return self._table[key]\n"
        )
        patched = AGENTS["missing-key-guard"].patch(source)
        self.assertIn("return self._table.get(key)", patched)

    def test_missing_key_guard_ignores_list_indexing(self):
        source = "def first(items):\n    return items[0]\n"
        self.assertIsNone(AGENTS["missing-key-guard"].patch(source))

    def test_url_validation_needs_failure_evidence_to_match(self):
        agent = AGENTS["url-validation"]
        self.assertFalse(agent.match(URL_VALIDATION_MODULE, ""))
        self.assertTrue(
            agent.match(URL_VALIDATION_MODULE, "AssertionError: ValueError not raised")
        )

    def test_pipe_escape_handles_map_str(self):
        source = 'def render_row(row):\n    return " | ".join(map(str, row))\n'
        patched = AGENTS["pipe-escape"].patch(source)
        self.assertIn('.replace("|", ', patched)
        compile(patched, "module.py", "exec")

    def test_word_boundary_chunk_as_method(self):
        source = (
            "class Chunker:\n"
            "    def chunk(self, text, size):\n"
            "        return [text[i:i + size] for i in range(0, len(text), size)]\n"
        )
        patched = AGENTS["word-boundary-chunk"].patch(source)
        namespace = {}
        exec(patched, namespace)
        self.assertEqual(
            namespace["Chunker"]().chunk("aa bb cc", 5), ["aa bb", "cc"]
        )


class TestGiveUpAndTryAgents(FixtureTestCase):
    def test_no_agent_cures_incurable_fixture(self):
        specimen = make_specimen(
            self.root, "incurable", INCURABLE_MODULE, INCURABLE_TEST
        )
        for agent in AGENTS.values():
            self.assertIsNone(agent.patch(INCURABLE_MODULE), agent.name)
        self.assertIsNone(try_agents(specimen))

    def test_non_matching_agent_gives_up_without_patching(self):
        specimen = make_specimen(self.root, "pipe-escape", PIPE_MODULE, PIPE_TEST)
        result = attempt_cure(specimen, "missing-key-guard")
        self.assertFalse(result.cured)
        self.assertFalse(result.patched)
        self.assertEqual(result.diff, "")

    def test_try_agents_returns_first_verified_cure(self):
        specimen = make_specimen(
            self.root, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        result = try_agents(specimen)
        self.assertIsNotNone(result)
        self.assertTrue(result.cured)
        self.assertEqual(result.agent, "missing-key-guard")

    def test_try_agents_overlap_beats_word_boundary(self):
        # The overlap fixture also slices, so word-boundary-chunk matches
        # too — but only honouring overlap passes its tests.
        specimen = make_specimen(self.root, "overlap", OVERLAP_MODULE, OVERLAP_TEST)
        result = try_agents(specimen)
        self.assertIsNotNone(result)
        self.assertEqual(result.agent, "overlap-honour")

    def test_attempt_cure_unknown_agent_raises(self):
        specimen = make_specimen(self.root, "pipe-escape", PIPE_MODULE, PIPE_TEST)
        with self.assertRaises(KeyError):
            attempt_cure(specimen, "no-such-agent")

    def test_attempt_cure_on_passing_specimen_reports_nothing_to_cure(self):
        specimen = make_specimen(
            self.root, "already-fixed", PASSING_MODULE, INCURABLE_TEST
        )
        result = attempt_cure(specimen, "identity-hash")
        self.assertFalse(result.cured)
        self.assertFalse(result.patched)
        self.assertIn("does not reproduce", result.summary)


class TestBuildIndex(FixtureTestCase):
    def test_index_shape_and_reproduces_flags(self):
        specimens_dir = self.root / "specimens"
        make_specimen(
            specimens_dir, "missing-key", MISSING_KEY_MODULE, MISSING_KEY_TEST
        )
        make_specimen(specimens_dir, "already-fixed", PASSING_MODULE, INCURABLE_TEST)
        index = build_index(self.root)
        self.assertEqual(index["count"], 2)
        by_id = {entry["id"]: entry for entry in index["specimens"]}
        self.assertTrue(by_id["missing-key"]["reproduces"])
        self.assertFalse(by_id["already-fixed"]["reproduces"])
        for entry in index["specimens"]:
            for key in (
                "id",
                "species",
                "habitat",
                "symptoms",
                "provenance",
                "status",
                "diagnosis",
                "cure_history",
                "reproduces",
            ):
                self.assertIn(key, entry)
        json.dumps(index)  # must be JSON-serialisable


if __name__ == "__main__":
    unittest.main()
