"""What it checks: Native Land's territories pass through the API unchanged,
  with the key kept secret and nothing stored.
Tests: backend/api/native_land.py via GET /api/native-land/territories
Test data: a fake Native Land made in this file (no network requests).
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_native_land.py

test_native_land.py

Tests for GET /api/native-land/territories (native_land.py), with a fake
Native Land in place of urllib's urlopen, so no test makes a network
request. They check that the key is sent but never sent back or logged,
that Native Land's answer is passed on byte for byte, the 503 without a
key, the 502s when Native Land fails, and that nothing is written to disk
or kept between requests.
"""

import io
import json
import logging
import os
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient

from api import native_land
from api.main import create_app
from api.native_land import (BC_BOX, NATIVE_LAND_URL, NOT_SET_UP_MESSAGE, TIMEOUT_SECONDS,
                             fetch_territories)
from api.settings import Settings, load_settings

ROUTE = "/api/native-land/territories"

# A made-up key, long and odd enough that it cannot turn up by chance.
FAKE_KEY = "test-key-9f3b7c1e-NOT-REAL"

# Two made-up territories as Native Land sends them (a list of features),
# written with odd spacing, key order and many decimals, so any change on
# the way through (re-encoding, rounding, sorting) would show.
FAKE_ANSWER = (
    b'[{"type":"Feature","properties":{"Name":"Test Nation \xc3\x81","ID":1,'
    b'"Slug":"test-nation","color":"#A1B2C3","description":"https://native-land.ca/maps/territories/test-nation"},'
    b'"geometry":{"type":"Polygon","coordinates":[[[-123.123456789,49.1],[-122.0,49.1],'
    b'[-122.0,50.0],[-123.123456789,49.1]]]}},\n'
    b' {"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": [[[[-130,55],[-129,55],[-129,56],[-130,55]]]]},'
    b' "properties": {"Name": "Second", "color": "#123456"}}]'
)


class FakeResponse(io.BytesIO):
    """A fake answer from Native Land: its bytes, read like a real one."""


class FakeNativeLand:
    """Stands in for urllib.request.urlopen. Records every request it is
    given and answers with body, or raises error when one is given."""

    def __init__(self, body=FAKE_ANSWER, error=None):
        self.body = body
        self.error = error
        self.requests = []

    def __call__(self, request, timeout=None):
        """Record the request and its timeout, then answer or fail."""
        self.requests.append({"request": request, "timeout": timeout})
        if self.error is not None:
            raise self.error
        return FakeResponse(self.body)


def make_client(data_dir, key=FAKE_KEY):
    """A test client on the test data, with key as the Native Land key."""
    return TestClient(create_app(Settings(data_dir=data_dir, sensitive_max_res=None,
                                          native_land_api_key=key)))


@pytest.fixture
def fake(monkeypatch):
    """A working fake Native Land, put in place of urlopen for the test."""
    fake_native_land = FakeNativeLand()
    monkeypatch.setattr(urllib.request, "urlopen", fake_native_land)
    return fake_native_land


@pytest.fixture
def nl_client(data_dir, fake):
    """A client whose server has a key, talking to the fake Native Land."""
    with make_client(data_dir) as client:
        yield client


def files_under(folder):
    """Every file under folder, as paths relative to it, with their sizes
    and change times, to tell whether anything was written."""
    found = {}
    for root, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(root, name)
            stat = os.stat(path)
            found[os.path.relpath(path, folder)] = (stat.st_size, stat.st_mtime_ns)
    return found


def all_responses_text(response):
    """The answer's body and headers as one text, to search for the key."""
    return response.text + " " + json.dumps(dict(response.headers))


# --- The key ---------------------------------------------------------------------------------


def test_the_key_is_sent_to_native_land_in_the_post_body(nl_client, fake):
    """One POST to Native Land's address, the key and the request in its
    JSON body, not in the address."""
    response = nl_client.get(ROUTE)
    assert response.status_code == 200
    assert len(fake.requests) == 1
    request = fake.requests[0]["request"]
    assert request.full_url == NATIVE_LAND_URL
    assert request.get_method() == "POST"
    assert FAKE_KEY not in request.full_url
    sent = json.loads(request.data)
    assert sent == {"maps": "territories", "key": FAKE_KEY, "polygon_geojson": BC_BOX}


def test_the_request_names_the_site_as_its_user_agent(nl_client, fake):
    """The request to Native Land carries exactly the site's User-Agent, not
    Python's default one, which Native Land refuses with 403. The address,
    body and other headers stay as they were."""
    nl_client.get(ROUTE)
    request = fake.requests[0]["request"]
    assert request.get_header("User-agent") == (
        "BCBN-Dashboard (BC Biodiversity Network, UBC; bcbn@biodiversity.ubc.ca)")
    assert request.get_header("User-agent") == native_land.USER_AGENT
    assert request.full_url == NATIVE_LAND_URL
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("Accept") == "application/json"
    assert FAKE_KEY not in request.get_header("User-agent")


def test_the_key_is_never_sent_back(nl_client):
    """Neither the answer's body nor its headers hold the key."""
    response = nl_client.get(ROUTE)
    assert FAKE_KEY not in all_responses_text(response)


@pytest.mark.parametrize("error", [
    urllib.error.HTTPError(NATIVE_LAND_URL, 403, f"Forbidden: bad key {FAKE_KEY}", {},
                           io.BytesIO(f"bad key {FAKE_KEY}".encode())),
    urllib.error.URLError(f"failed for {FAKE_KEY}"),
    ConnectionResetError(f"reset {FAKE_KEY}"),
])
def test_the_key_is_not_in_an_error_answer_or_the_log(data_dir, monkeypatch, caplog, error):
    """When Native Land fails with an error whose text holds the key, the
    502 answer and the log hold neither the key nor that text."""
    monkeypatch.setattr(urllib.request, "urlopen", FakeNativeLand(error=error))
    caplog.set_level(logging.DEBUG)
    with make_client(data_dir) as client:
        response = client.get(ROUTE)
    assert response.status_code == 502
    assert FAKE_KEY not in all_responses_text(response)
    assert FAKE_KEY not in caplog.text


def test_an_answer_holding_the_key_is_not_passed_on(data_dir, monkeypatch, caplog):
    """If Native Land's answer ever repeated the key, it is refused (502)
    rather than sent to the browser."""
    body = json.dumps([{"type": "Feature", "properties": {"Name": FAKE_KEY}, "geometry": None}]).encode()
    monkeypatch.setattr(urllib.request, "urlopen", FakeNativeLand(body=body))
    caplog.set_level(logging.DEBUG)
    with make_client(data_dir) as client:
        response = client.get(ROUTE)
    assert response.status_code == 502
    assert FAKE_KEY not in all_responses_text(response)
    assert FAKE_KEY not in caplog.text


def test_the_settings_never_print_the_key():
    """Printing the settings (as a log or an error might) leaves the key out."""
    settings = Settings(native_land_api_key=FAKE_KEY)
    assert FAKE_KEY not in repr(settings)
    assert FAKE_KEY not in str(settings)


def test_the_key_is_read_from_native_land_api_key():
    """The key comes from NATIVE_LAND_API_KEY, with spaces taken off its
    ends; missing or empty gives None."""
    assert load_settings({"NATIVE_LAND_API_KEY": f"  {FAKE_KEY}\n"}).native_land_api_key == FAKE_KEY
    assert load_settings({}).native_land_api_key is None
    assert load_settings({"NATIVE_LAND_API_KEY": "   "}).native_land_api_key is None


# --- Passed on unchanged ---------------------------------------------------------------------


def test_the_answer_is_passed_on_byte_for_byte(nl_client):
    """The body is exactly Native Land's bytes: same geometry, names,
    colours, spacing and decimals, as JSON."""
    response = nl_client.get(ROUTE)
    assert response.status_code == 200
    assert response.content == FAKE_ANSWER
    assert response.headers["content-type"] == "application/json"


def test_a_feature_collection_is_passed_on_too(data_dir, monkeypatch):
    """If Native Land sends a FeatureCollection instead of a list, that is
    passed on unchanged as well."""
    body = b'{"type":"FeatureCollection","features":[]}'
    monkeypatch.setattr(urllib.request, "urlopen", FakeNativeLand(body=body))
    with make_client(data_dir) as client:
        response = client.get(ROUTE)
    assert response.status_code == 200
    assert response.content == body


def test_the_answer_is_marked_not_to_be_stored(nl_client):
    """Cache-Control: no-store, so neither the browser nor anything between
    saves a copy."""
    assert nl_client.get(ROUTE).headers["cache-control"] == "no-store"


def test_the_body_is_exactly_the_shape_that_worked_by_hand():
    """The body is, byte for byte, the one Lucia's curl test sent with a 200
    answer (Dec 15, 2026), with the key in its place: maps, key, then a
    FeatureCollection holding one Feature whose Polygon is the box west
    -139.1, east -114.0, south 48.2, north 60.0, corners south-west,
    south-east, north-east, north-west, south-west."""
    expected = ('{"maps":"territories","key":"KEY","polygon_geojson":{"type":"FeatureCollection",'
                '"features":[{"type":"Feature","properties":{},"geometry":{"type":"Polygon",'
                '"coordinates":[[[-139.1,48.2],[-114.0,48.2],[-114.0,60.0],[-139.1,60.0],[-139.1,48.2]]]}}]}}')
    assert native_land.request_body("KEY") == expected.encode("utf-8")
    assert json.loads(native_land.request_body(FAKE_KEY))["key"] == FAKE_KEY


# Native Land's answer in the shape of Lucia's test (Dec 15, 2026): a list of
# Features, each a Polygon with Name, ID, Slug, description and color, with
# made-up values.
REAL_SHAPE_ANSWER = json.dumps([
    {"type": "Feature",
     "properties": {"Name": f"Territory {n}", "ID": n, "Slug": f"territory-{n}",
                    "description": f"https://native-land.ca/maps/territories/territory-{n}", "color": "#AABBCC"},
     "geometry": {"type": "Polygon",
                  "coordinates": [[[-130 + n, 50], [-129 + n, 50], [-129 + n, 51], [-130 + n, 50]]]}}
    for n in range(140)
]).encode("utf-8")


def test_an_answer_shaped_like_the_real_one_is_passed_on(data_dir, monkeypatch):
    """A list of 140 Polygon Features with Native Land's five properties is
    accepted and passed on byte for byte."""
    monkeypatch.setattr(urllib.request, "urlopen", FakeNativeLand(body=REAL_SHAPE_ANSWER))
    with make_client(data_dir) as client:
        response = client.get(ROUTE)
    assert response.status_code == 200
    assert response.content == REAL_SHAPE_ANSWER
    assert len(response.json()) == 140


# --- Errors ----------------------------------------------------------------------------------


@pytest.mark.parametrize("key", [None, ""])
def test_no_key_gives_503_and_asks_nothing(data_dir, fake, key):
    """Without a key: 503 with the plain message, and Native Land is not
    asked at all."""
    with make_client(data_dir, key=key) as client:
        response = client.get(ROUTE)
    assert response.status_code == 503
    assert response.json() == {"detail": NOT_SET_UP_MESSAGE}
    assert NOT_SET_UP_MESSAGE == "Native Land layer is not set up on this server"
    assert fake.requests == []


@pytest.mark.parametrize("error, message", [
    (urllib.error.HTTPError(NATIVE_LAND_URL, 500, "Server Error", {}, io.BytesIO(b"oops")),
     "Native Land answered with an error (HTTP 500). Please try again later."),
    (urllib.error.URLError("Name or service not known"),
     "Native Land could not be reached. Please try again later."),
    (urllib.error.URLError(TimeoutError("timed out")),
     "Native Land did not answer in time. Please try again later."),
    (TimeoutError("The read operation timed out"),
     "Native Land did not answer in time. Please try again later."),
    (ConnectionResetError("Connection reset by peer"),
     "Native Land could not be reached. Please try again later."),
])
def test_native_land_failing_gives_502_with_a_plain_message(data_dir, monkeypatch, error, message):
    """Each way Native Land can fail gives 502 and a plain message."""
    monkeypatch.setattr(urllib.request, "urlopen", FakeNativeLand(error=error))
    with make_client(data_dir) as client:
        response = client.get(ROUTE)
    assert response.status_code == 502
    assert response.json() == {"detail": message}


@pytest.mark.parametrize("body", [
    b"<html>Service unavailable</html>",
    b'{"error": "invalid key"}',
    b"[1, 2]",
    b"",
])
def test_an_answer_that_is_not_map_data_gives_502(data_dir, monkeypatch, body):
    """An HTML page, an error object, or anything other than a list of
    features or a FeatureCollection gives 502, not a broken layer."""
    monkeypatch.setattr(urllib.request, "urlopen", FakeNativeLand(body=body))
    with make_client(data_dir) as client:
        response = client.get(ROUTE)
    assert response.status_code == 502
    assert response.json() == {"detail": "Native Land's answer was not the expected map data. Please try again later."}


def test_the_timeout_is_20_seconds(nl_client, fake):
    """urlopen is given the 20-second limit."""
    nl_client.get(ROUTE)
    assert TIMEOUT_SECONDS == 20
    assert fake.requests[0]["timeout"] == 20


def test_a_slow_trickle_is_stopped_at_the_deadline(monkeypatch):
    """An answer that keeps arriving after the 20 seconds are up is given
    up on (502's time-out message), even if each piece comes in time."""
    clock = iter([0.0, 5.0, 21.0, 22.0, 23.0])
    monkeypatch.setattr(native_land.time, "monotonic", lambda: next(clock))

    class Trickle:
        """An answer that never ends, one byte at a time."""

        def read(self, size):
            """Return one more byte."""
            return b"["

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    with pytest.raises(native_land.NativeLandFailed, match="did not answer in time"):
        fetch_territories(FAKE_KEY, urlopen=lambda request, timeout: Trickle())


# --- Nothing stored ---------------------------------------------------------------------------


def test_nothing_is_written_to_disk(data_dir, fake, tmp_path, monkeypatch):
    """A request writes no file: not in the data folder, not in the folder
    the server runs from, and open() is never called to write."""
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    with make_client(data_dir) as client:
        before = files_under(tmp_path)
        written = []
        real_open = open

        def watching_open(file, mode="r", *args, **kwargs):
            """open(), noting every file opened for writing."""
            if any(flag in mode for flag in "wax+"):
                written.append(file)
            return real_open(file, mode, *args, **kwargs)

        monkeypatch.setattr("builtins.open", watching_open)
        response = client.get(ROUTE)
        monkeypatch.setattr("builtins.open", real_open)
    assert response.status_code == 200
    assert written == []
    assert files_under(tmp_path) == before
    assert files_under(workdir) == {}


def test_nothing_is_kept_between_requests(nl_client, fake):
    """Every request asks Native Land again (no cache), and a later failure
    is not covered up by an earlier answer."""
    assert nl_client.get(ROUTE).status_code == 200
    assert nl_client.get(ROUTE).status_code == 200
    assert len(fake.requests) == 2
    fake.error = urllib.error.URLError("down")
    assert nl_client.get(ROUTE).status_code == 502
    assert len(fake.requests) == 3


def test_the_module_keeps_no_answer():
    """native_land.py holds no place to keep an answer: no module-level
    dict, list or bytes other than its fixed box (BC_BOX)."""
    kept = {name: value for name, value in vars(native_land).items()
            if not name.startswith("_") and isinstance(value, (dict, list, bytes, bytearray))}
    assert set(kept) == {"BC_BOX"}
