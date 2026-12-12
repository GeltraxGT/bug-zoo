"""UI contract tests for the Bug Zoo web page (Slice B, issue #2).

Stdlib unittest only, no browser: these assert the static contract of
web/index.html + web/zoo.css + web/zoo.js — local assets only, the index
fetch path, loading/empty/error states, status filters, HTML escaping,
keyboard/ARIA affordances, and reduced-motion support. They deliberately
avoid pinning exact marketing copy where a structural check will do.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HTML_PATH = WEB / "index.html"
CSS_PATH = WEB / "zoo.css"
JS_PATH = WEB / "zoo.js"


def read(path):
    return path.read_text(encoding="utf-8")


class WebAssetsExistTest(unittest.TestCase):
    def test_web_files_exist_and_are_nonempty(self):
        for path in (HTML_PATH, CSS_PATH, JS_PATH):
            self.assertTrue(path.is_file(), f"missing {path}")
            self.assertGreater(path.stat().st_size, 200, f"suspiciously small {path}")

    def test_html_links_local_assets_only(self):
        html = read(HTML_PATH)
        self.assertIn('href="zoo.css"', html)
        self.assertIn('src="zoo.js"', html)
        self.assertIn("defer", html)

    def test_no_external_resources_anywhere(self):
        for path in (HTML_PATH, CSS_PATH, JS_PATH):
            text = read(path)
            lowered = text.lower()
            self.assertNotIn("http://", lowered, path.name)
            self.assertNotIn("https://", lowered, path.name)
            self.assertNotIn("//cdn", lowered, path.name)
            self.assertNotIn("@import", lowered, path.name)
            # No protocol-relative or absolute asset references.
            self.assertIsNone(
                re.search(r'(?:src|href)\s*=\s*["\']//', text), path.name
            )
            self.assertIsNone(
                re.search(r"url\(\s*['\"]?(?:https?:)?//", lowered), path.name
            )


class IndexLoadingContractTest(unittest.TestCase):
    def test_fetches_specimen_index_relative_path(self):
        js = read(JS_PATH)
        self.assertIn("../specimens/index.json", js)
        self.assertIn("fetch(", js)

    def test_loader_accepts_list_and_wrapped_index(self):
        js = read(JS_PATH)
        # Canonical form: a JSON list.
        self.assertIn("Array.isArray(data)", js)
        # Wrapped form: {"count": n, "specimens": [...]} from build_index.
        self.assertIn("data.specimens", js)

    def test_loading_skeleton_present_in_static_html(self):
        html = read(HTML_PATH)
        self.assertIn("skeleton", html)
        self.assertIn('aria-busy="true"', html)
        # Header copy renders before any JS runs: never a blank screen.
        self.assertIn("<h1>", html)

    def test_empty_and_error_states_with_retry(self):
        js = read(JS_PATH)
        self.assertIn("state-empty", js)
        self.assertIn("state-empty-filter", js)
        self.assertIn("state-error", js)
        self.assertIn("Retry", js)
        # Error state explains the file:// limitation / serving over HTTP.
        self.assertIn("http.server", js)

    def test_noscript_fallback(self):
        self.assertIn("<noscript>", read(HTML_PATH))


class SpecimenCardContractTest(unittest.TestCase):
    def test_all_specimen_fields_rendered(self):
        js = read(JS_PATH)
        for field in (
            "species",
            "habitat",
            "symptoms",
            "diagnosis",
            "provenance",
            "cure_history",
            "reproduces",
        ):
            self.assertIn(field, js, field)
        for prov_field in ("project", "reference", "note"):
            self.assertIn(prov_field, js, prov_field)
        for cure_field in ("agent", "date", "result", "summary", "run"):
            self.assertIn(cure_field, js, cure_field)

    def test_status_badges_have_icon_and_text(self):
        js = read(JS_PATH)
        for status, label in (
            ("cured", "Cured"),
            ("uncured", "Uncured"),
            ("cured-by-hand", "Cured by hand"),
        ):
            self.assertIn(status, js)
            self.assertIn(label, js)
        # Badge carries an icon glyph alongside the text label.
        self.assertIn("icon", js)
        self.assertIn("badge", js)

    def test_empty_cure_history_copy(self):
        self.assertIn("No cure attempts recorded yet.", read(JS_PATH))

    def test_honest_header_copy(self):
        html = read(HTML_PATH).lower()
        self.assertIn("real bugs", html)
        self.assertIn("no llm", html)
        self.assertIn("uncured", html)


class EscapingContractTest(unittest.TestCase):
    def test_escape_function_defined_and_covers_dangerous_chars(self):
        js = read(JS_PATH)
        self.assertIn("function escapeHtml", js)
        for entity in ("&amp;", "&lt;", "&gt;", "&quot;"):
            self.assertIn(entity, js)

    def test_escape_function_actually_used_for_specimen_text(self):
        js = read(JS_PATH)
        # Definition plus many call sites: every interpolated field.
        self.assertGreaterEqual(js.count("escapeHtml("), 10)

    def test_no_raw_template_interpolation_of_specimen_fields(self):
        js = read(JS_PATH)
        # Guard against `${specimen...}` / `${s....}` style unescaped sinks.
        self.assertIsNone(re.search(r"\$\{\s*(?:s|specimen|e|prov)\.", js))


class FilterAndSearchContractTest(unittest.TestCase):
    def test_status_filter_buttons(self):
        html = read(HTML_PATH)
        for value in ("all", "cured", "uncured", "cured-by-hand"):
            self.assertIn(f'data-filter="{value}"', html)
        # Real buttons, keyboard operable, pressed state exposed.
        self.assertIn('type="button"', html)
        self.assertIn("aria-pressed", html)
        self.assertIn('role="group"', html)

    def test_search_input_labelled(self):
        html = read(HTML_PATH)
        self.assertIn('type="search"', html)
        self.assertIn('for="search"', html)
        self.assertIn('id="search"', html)

    def test_search_covers_species_habitat_symptoms_id(self):
        js = read(JS_PATH)
        search_block = re.search(
            r"function matchesQuery.*?\n\}", js, flags=re.DOTALL
        )
        self.assertIsNotNone(search_block)
        for field in ("id", "species", "habitat", "symptoms"):
            self.assertIn(field, search_block.group(0), field)

    def test_counts_and_results_line(self):
        html = read(HTML_PATH)
        js = read(JS_PATH)
        for element_id in (
            "count-total",
            "count-cured",
            "count-uncured",
            "count-cured-by-hand",
            "count-reproduces",
            "results-line",
        ):
            self.assertIn(f'id="{element_id}"', html)
        self.assertIn("textContent", js)  # counts set safely, not via HTML


class AccessibilityContractTest(unittest.TestCase):
    def test_aria_live_results_and_landmarks(self):
        html = read(HTML_PATH)
        self.assertIn('aria-live="polite"', html)
        self.assertIn("<main", html)
        self.assertIn("<header", html)
        self.assertIn("<footer", html)
        self.assertIn('lang="en"', html)
        self.assertIn('name="viewport"', html)

    def test_focus_visible_style(self):
        self.assertIn(":focus-visible", read(CSS_PATH))

    def test_prefers_reduced_motion_respected(self):
        css = read(CSS_PATH)
        self.assertIn("prefers-reduced-motion: reduce", css)
        # Motion (skeleton pulse) is opt-in under no-preference only.
        self.assertIn("prefers-reduced-motion: no-preference", css)

    def test_responsive_grid(self):
        css = read(CSS_PATH)
        self.assertIn("grid-template-columns", css)
        self.assertIn("@media", css)


if __name__ == "__main__":
    unittest.main()
