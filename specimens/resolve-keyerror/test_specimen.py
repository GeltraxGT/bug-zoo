import unittest

from module import UrlShortener


class TestResolveKeyError(unittest.TestCase):
    def test_unknown_code_resolves_to_none(self):
        self.assertIsNone(UrlShortener().resolve("no-such-code"))

    def test_known_code_still_resolves(self):
        shortener = UrlShortener()
        code = shortener.shorten("https://example.com/page")
        self.assertEqual(
            shortener.resolve(code), "https://example.com/page"
        )


if __name__ == "__main__":
    unittest.main()
