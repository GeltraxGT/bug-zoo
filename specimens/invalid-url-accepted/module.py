# Minimal recreation: shorten() accepts anything, valid URL or not.
import hashlib


class UrlShortener:
    def __init__(self):
        self._urls = {}

    def shorten(self, url):
        code = hashlib.sha256(str(url).encode()).hexdigest()[:8]
        self._urls[code] = url
        return code

    def resolve(self, code):
        return self._urls.get(code)
