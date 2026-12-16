"""
What it does: Gets Native Land's territories for the map, keeping the
  server's key secret.
Where you see it: Species map, the "Indigenous territories" switch and
  layer; GET /api/native-land/territories.
Used by: main.py and its tests.
Details: below.

The map's "Indigenous territories (Native Land)" layer: GET
/api/native-land/territories asks Native Land Digital (native-land.ca) for
the territories that touch BC and passes their answer straight on to the
browser, unchanged.

Why it goes through our server: Native Land's API needs a key, and the key
must never be in the website, where anyone could copy it. It lives only in
the server's environment (NATIVE_LAND_API_KEY, see settings.py), is sent to
Native Land in the body of a POST (so it is never in an address that a log
could record), and is never logged, never put in an error message and never
sent back to the browser.

Why nothing is stored: Native Land's terms of use (read Dec 15, 2026)
forbid storing or distributing their data without permission and altering
the boundaries. So every request asks Native Land afresh; the answer is
never written to disk and never kept in memory between requests (no
cache), and it is passed on byte for byte: no simplifying, no editing of
geometry or names. (Evan agreed to this set-up on Dec 15, 2026.)

Native Land's request by area (from their API docs, read Dec 15, 2026):
    POST https://native-land.ca/api/index.php
    with the JSON body {"maps": "territories", "key": ...,
                        "polygon_geojson": <a FeatureCollection>}
They ask not to send very detailed polygons; BC_BOX below is a plain box
around BC (see there for why).

Their answer (a test of Dec 15, 2026, about 495 KB) is a JSON list of 140
GeoJSON Features, each a Polygon with the properties Name, ID, Slug,
description and color. looks_like_geojson accepts it as it is.
"""

import json
import logging
import time
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

# Native Land's "territories by area" address.
NATIVE_LAND_URL = "https://native-land.ca/api/index.php"

# The User-Agent header sent to Native Land, naming the site and a contact.
# Native Land's firewall refuses Python's default one ("Python-urllib/3.x")
# with 403 Forbidden; the same request with this one gets 200 (found by
# hand with curl, Dec 15, 2026).
USER_AGENT = "BCBN-Dashboard (BC Biodiversity Network, UBC; bcbn@biodiversity.ubc.ca)"

# How long Native Land has to send its whole answer, in seconds.
TIMEOUT_SECONDS = 20

# How much of the answer is read at a time, in bytes, so the time limit can
# be checked while a large answer arrives.
READ_CHUNK_BYTES = 64 * 1024

# The area sent to Native Land: a simple box around BC, from longitude
# -139.1 (west) to -114.0 (east) and latitude 48.2 (south) to 60.0 (north),
# as a GeoJSON FeatureCollection holding one Polygon, corners in the order
# south-west, south-east, north-east, north-west, then south-west again to
# close it. Chosen because Native Land answered HTTP 500 for our earlier
# hand-drawn 19-point outline of BC (sent as a bare Polygon) and 200 for
# this box (tested by hand, Dec 15, 2026). A box also brings in territories
# just across BC's borders (in Alaska, Yukon, Alberta and Washington),
# which is fine: many territories cross the border, and Native Land sends
# each territory whole, never cut to the box.
BC_BOX = {
    "type": "FeatureCollection",
    "features": [{
        "type": "Feature",
        "properties": {},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-139.1, 48.2],   # south-west
                [-114.0, 48.2],   # south-east
                [-114.0, 60.0],   # north-east
                [-139.1, 60.0],   # north-west
                [-139.1, 48.2],   # back to the south-west, closing the box
            ]],
        },
    }],
}

# What the browser is told when something goes wrong. None of them holds the
# key or anything Native Land sent.
NOT_SET_UP_MESSAGE = "Native Land layer is not set up on this server"
TIMEOUT_MESSAGE = "Native Land did not answer in time. Please try again later."
UNREACHABLE_MESSAGE = "Native Land could not be reached. Please try again later."
REFUSED_MESSAGE = "Native Land answered with an error (HTTP {status}). Please try again later."
NOT_GEOJSON_MESSAGE = "Native Land's answer was not the expected map data. Please try again later."


class NativeLandNotSetUp(Exception):
    """The server has no Native Land key (NATIVE_LAND_API_KEY is not set)."""


class NativeLandFailed(Exception):
    """Native Land was slow, could not be reached, or sent something other
    than map data. The message is safe to show: it never holds the key."""


def request_body(key):
    """Write the JSON body of the request to Native Land in exactly the shape
    that worked by hand on Dec 15, 2026: the territories map, the key, and
    the box around BC (BC_BOX), in that order, written without spaces."""
    body = {"maps": "territories", "key": key, "polygon_geojson": BC_BOX}
    return json.dumps(body, separators=(",", ":")).encode("utf-8")


def read_within(response, deadline):
    """Read a whole answer from Native Land, a piece at a time, and return
    its bytes. Stops with NativeLandFailed once the clock passes deadline
    (a time.monotonic() value), so a slow trickle cannot hold the request
    open for longer than TIMEOUT_SECONDS in all."""
    pieces = []
    while True:
        if time.monotonic() > deadline:
            raise NativeLandFailed(TIMEOUT_MESSAGE)
        piece = response.read(READ_CHUNK_BYTES)
        if not piece:
            return b"".join(pieces)
        pieces.append(piece)


def looks_like_geojson(body):
    """Whether Native Land's answer is map data: JSON that is either a list
    of features (what their API sends) or a GeoJSON FeatureCollection. Only
    checked, never changed."""
    try:
        parsed = json.loads(body)
    except ValueError:
        return False
    if isinstance(parsed, list):
        return all(isinstance(item, dict) and item.get("type") == "Feature" for item in parsed)
    return isinstance(parsed, dict) and parsed.get("type") == "FeatureCollection"


def fetch_territories(key, urlopen=None):
    """Ask Native Land for the territories that touch BC and return their
    answer's bytes exactly as sent. key is the Native Land API key (None or
    empty when it is not set: NativeLandNotSetUp). Any failure (no answer
    within TIMEOUT_SECONDS, an error status, something that is not map data)
    raises NativeLandFailed with a plain message. urlopen is
    urllib.request.urlopen, looked up at each call so the tests can put a
    fake Native Land in its place and make no network request.
    Nothing is written to disk or kept after the answer is returned (see
    the top of this file for why)."""
    if not key:
        raise NativeLandNotSetUp(NOT_SET_UP_MESSAGE)
    if urlopen is None:
        urlopen = urllib.request.urlopen
    request = urllib.request.Request(
        NATIVE_LAND_URL, data=request_body(key), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT})
    deadline = time.monotonic() + TIMEOUT_SECONDS
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = read_within(response, deadline)
    except urllib.error.HTTPError as error:
        # Only the status is logged and shown: Native Land's error page
        # could repeat what it was sent, key included.
        logger.warning("Native Land answered HTTP %s", error.code)
        raise NativeLandFailed(REFUSED_MESSAGE.format(status=error.code)) from None
    except (urllib.error.URLError, OSError) as error:
        # A time-out while connecting comes wrapped in a URLError; one while
        # reading comes as it is.
        if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
            logger.warning("Native Land did not answer within %s seconds", TIMEOUT_SECONDS)
            raise NativeLandFailed(TIMEOUT_MESSAGE) from None
        # The kind of error only (such as URLError or ConnectionResetError),
        # not its text.
        logger.warning("Native Land could not be reached (%s)", type(error).__name__)
        raise NativeLandFailed(UNREACHABLE_MESSAGE) from None
    if not looks_like_geojson(body):
        logger.warning("Native Land's answer was not GeoJSON (%s bytes)", len(body))
        raise NativeLandFailed(NOT_GEOJSON_MESSAGE)
    # A last guard: an answer that somehow holds the key is never passed on.
    if key.encode("utf-8") in body:
        logger.warning("Native Land's answer held the request's key; not passed on")
        raise NativeLandFailed(NOT_GEOJSON_MESSAGE)
    return body
