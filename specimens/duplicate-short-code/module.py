# Minimal recreation: short code derived from URL length, so
# same-length URLs collide and overwrite each other.


class UrlShortener:
    def __init__(self):
        self._urls = {}

    def shorten(self, url):
        code = str(len(url) % 100000).zfill(5)
        self._urls[code] = url
        return code

    def resolve(self, code):
        return self._urls.get(code)
