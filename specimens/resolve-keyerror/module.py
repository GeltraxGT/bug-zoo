# Minimal recreation: resolve() raises KeyError for unknown codes.
import hashlib


class UrlShortener:
    def __init__(self):
        self._urls = {}

    def shorten(self, url):
        if not isinstance(url, str) or not url.startswith(
            ("http://", "https://")
        ):
            raise ValueError(f"invalid url: {url!r}")
        code = hashlib.sha256(url.encode()).hexdigest()[:8]
        self._urls[code] = url
        return code

    def resolve(self, code):
        return self._urls[code]
