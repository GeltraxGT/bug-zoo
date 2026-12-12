import unittest

from module import UrlShortener


class TestInvalidUrlAccepted(unittest.TestCase):
    def test_non_http_scheme_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid"):
            UrlShortener().shorten("ftp://x")

    def test_bare_word_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid"):
            UrlShortener().shorten("notaurl")

    def test_empty_string_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid"):
            UrlShortener().shorten("")

    def test_valid_http_and_https_accepted(self):
        shortener = UrlShortener()
        for url in ("http://example.com", "https://example.com/page"):
            code = shortener.shorten(url)
            self.assertEqual(shortener.resolve(code), url)


if __name__ == "__main__":
    unittest.main()
