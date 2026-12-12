import unittest

from module import UrlShortener


class TestDuplicateShortCode(unittest.TestCase):
    def test_same_length_different_urls_get_different_codes(self):
        shortener = UrlShortener()
        first = shortener.shorten("https://example.com/aaaa")
        second = shortener.shorten("https://example.com/bbbb")
        self.assertNotEqual(first, second)

    def test_code_is_deterministic(self):
        url = "https://example.com/some/page"
        self.assertEqual(
            UrlShortener().shorten(url), UrlShortener().shorten(url)
        )

    def test_resolve_round_trip(self):
        shortener = UrlShortener()
        urls = ["https://example.com/aaaa", "https://example.com/bbbb"]
        codes = [shortener.shorten(url) for url in urls]
        for code, url in zip(codes, urls):
            self.assertEqual(shortener.resolve(code), url)


if __name__ == "__main__":
    unittest.main()
