"""Cover and ISBN lookup tests against mocked endpoints (no library login)."""

# test_api sets up the package so it can be imported without Home Assistant
from test_api import Library, api_module

DEFAULT_IMAGE_URL = api_module.DEFAULT_IMAGE_URL
SEARCH_URLS = api_module.SEARCH_URLS
NO_COVER = {"data": {"manifestations": [None]}}


def cover(url):
    return {"data": {"manifestations": [{"cover": {"large": {"url": url}}}]}}


class FakeResponse:
    def __init__(self, url, status_code, body):
        self.status_code = status_code
        self.request = type("Request", (), {"url": url})()
        self.text = str(body)
        self._body = body

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    async def post(self, url, **_):
        self.calls += 1
        return FakeResponse(url, *self.reply(url.split("/")[-2], self.calls))


def make_library(reply):
    library = Library("greve", "user", "pin", None)
    library.user_token = library.library_token = "token"
    library.session = FakeSession(reply)
    return library


async def test_cover_found_only_on_fbs_soeg():
    library = make_library(
        lambda profile, _: (200, cover("fbs") if profile == "fbs-soeg" else NO_COVER)
    )
    assert await library.get_image_cover("pid") == "fbs"


async def test_no_cover_anywhere_returns_default_without_logging(caplog):
    library = make_library(lambda *_: (200, NO_COVER))
    assert await library.get_image_cover("pid") == DEFAULT_IMAGE_URL
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


async def test_first_url_wins_when_several_match():
    library = make_library(lambda profile, _: (200, cover(profile)))
    assert await library.get_image_cover("pid") == "fbcms-soeg"


async def test_reauthenticates_when_every_endpoint_returns_401():
    library = make_library(
        lambda _, call: (
            (401, {}) if call <= len(SEARCH_URLS) else (200, cover("after"))
        )
    )
    logins = []

    async def authenticate():
        logins.append(True)

    library.authenticate = authenticate
    assert await library.get_image_cover("pid") == "after"
    assert len(logins) == 1


async def test_isbn_found_only_on_fbs_soeg():
    works = [{"manifestations": {"bestRepresentation": {"pid": "123"}}}]

    def reply(profile, _):
        found = works if profile == "fbs-soeg" else []
        return 200, {"data": {"complexSearch": {"works": found}}}

    assert await make_library(reply).convert_isbn_to_pid("978") == "123"
