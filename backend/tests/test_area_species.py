"""What it checks: One species in an area gives the right records, years and
  GBIF link.
Tests: backend/api/area.py via GET /api/area?species=
Test data: conftest.py (a tiny copy of the API's data files in a temporary
  folder).
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_area_species.py

Tests for one species in an area: GET /api/area?species= (area.py,
area_asked_species). The client and the test data are in conftest.py:
hexagon A (872800b30ffffff) holds AAAA (the robin: 3 records from 2020 and
2 with no year) and CCCC (1 record from 2021); hexagon B (8728c9b40ffffff)
holds BBBB (3 records from 2019, old key OLD1 merged into it) and DDDD (1
record from 2018). The test data's years run from 2018 to 2021."""

from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

import api.area
from api.gbif_links import gbif_box_search_url, ring_wkt
from api.main import create_app
from api.settings import Settings
from conftest import write_test_data

# A box over both hexagons at resolution 4, and a small box over hexagon A
# alone at resolution 7 (as in test_area.py).
BOTH = {"west": -131.0, "south": 39.5, "east": -124.5, "north": 49.5, "res": 4}
NEAR_A = {"west": -125.25, "south": 39.78, "east": -125.15, "north": 39.85, "res": 7}

# The area's own fields, the same with or without a species.
AREA_FIELDS = ["box", "res", "box_area_km2", "minimum_area_km2", "hexagon_count", "shape_count", "shapes",
               "area_gbif_link", "year_from", "year_to", "years_counted", "reserve_names"]

# The whole answer without a species, in order, as before species= was taken.
ANSWER_WITHOUT_SPECIES = AREA_FIELDS[:8] + ["csv_link_once"] + AREA_FIELDS[8:] + [
    "records", "species", "records_no_year_left_out", "records_outside_years", "q", "status", "sort", "matching",
    "status_counts", "offset", "limit", "english_name_source", "results", "rank", "sensitive_max_res"]


def area(client, **params):
    """Ask /api/area and return the JSON, checking it worked."""
    response = client.get("/api/area", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def asked(client, **params):
    """Ask /api/area for one species and return species_asked_for."""
    return area(client, **params)["species_asked_for"]


def box_of(params):
    """The box of a request as (west, south, east, north)."""
    return tuple(params[edge] for edge in ("west", "south", "east", "north"))


def test_without_a_species_the_answer_is_as_before(client):
    """No species=, or an empty one (as for a hexagon): the same fields, in
    the same order, with the list and no species_asked_for."""
    for params in (BOTH, {**BOTH, "species": ""}):
        answer = area(client, **params)
        assert list(answer) == ANSWER_WITHOUT_SPECIES
        assert [row["specieskey"] for row in answer["results"]] == ["AAAA", "BBBB", "CCCC", "DDDD"]


def test_with_a_species_the_area_and_that_species_alone(client):
    """species= keeps the area's own fields as they are without it, gives
    no list, and gives the species' names, statuses and records in the
    area: every record with no year range, the ones with no year included."""
    plain = area(client, **BOTH)
    answer = area(client, **BOTH, species="AAAA")
    assert list(answer) == AREA_FIELDS + ["species_asked_for"]
    assert {field: answer[field] for field in AREA_FIELDS} == {field: plain[field] for field in AREA_FIELDS}
    robin = answer["species_asked_for"]
    assert robin == {
        "specieskey": "AAAA", "requested_key": "AAAA", "merged_from": None,
        "col_name": "Turdus migratorius", "name_source": "Catalogue of Life, via GBIF",
        "english_name": "American Robin", "statuses": ["Yellow"],
        "records": 5, "hexagons_with_records": 1,
        "records_per_year": [{"year": 2020, "records": 3}], "first_year": 2020, "last_year": 2020,
        "records_no_year": 2, "gbif_keys": ["AAAA"], "gbif_link": robin["gbif_link"],
    }


def test_the_names_are_the_hexagons(client):
    """The species' names and statuses read as the hexagon endpoint gives
    them for the same species."""
    hexagon = client.get("/api/hexes/872800b30ffffff", params={"species": "AAAA"}).json()["species_asked_for"]
    robin = asked(client, **NEAR_A, species="AAAA")
    for field in ("specieskey", "requested_key", "merged_from", "col_name", "name_source", "english_name",
                  "statuses", "records", "records_per_year", "first_year", "last_year", "records_no_year",
                  "gbif_keys"):
        assert robin[field] == hexagon[field], field


def test_a_year_range_counts_only_those_years_and_says_what_it_left_out(client):
    """With a year range the records count only those years; the records
    with no year and those outside the range are given, named as on the
    species card."""
    robin = asked(client, **BOTH, species="AAAA", year_from=2020, year_to=2021)
    assert (robin["records"], robin["hexagons_with_records"]) == (3, 1)
    assert robin["records_per_year"] == [{"year": 2020, "records": 3}]
    assert (robin["records_no_year"], robin["records_no_year_left_out"], robin["records_outside_years"]) == (2, 2, 0)
    willow = asked(client, **BOTH, species="BBBB", year_from=2020)
    assert (willow["records"], willow["hexagons_with_records"], willow["first_year"], willow["last_year"]) == (
        0, 0, None, None)
    assert willow["records_per_year"] == []
    assert (willow["records_no_year_left_out"], willow["records_outside_years"]) == (0, 3)
    assert area(client, **BOTH, species="BBBB", year_from=2020)["years_counted"] == [2020, 2021]


def test_no_year_range_gives_no_left_out_fields(client):
    """With no year range nothing is left out, so those two fields are not
    there, as on the species card."""
    robin = asked(client, **BOTH, species="AAAA")
    assert "records_no_year_left_out" not in robin and "records_outside_years" not in robin


def test_a_species_with_no_records_in_the_area(client):
    """A species with records elsewhere but none in the area: zeros and no
    years, and still its names and GBIF link."""
    willow = asked(client, **NEAR_A, species="BBBB")
    assert (willow["records"], willow["hexagons_with_records"], willow["records_no_year"]) == (0, 0, 0)
    assert (willow["records_per_year"], willow["first_year"], willow["last_year"]) == ([], None, None)
    assert willow["col_name"] == "Salix scouleriana"
    assert willow["gbif_keys"] == ["BBBB", "OLD1"]


def test_an_old_merged_key_gives_the_kept_species(client):
    """An old merged key gives the kept key's records, with merged_from,
    and the GBIF keys of both."""
    willow = asked(client, **BOTH, species="OLD1")
    assert (willow["specieskey"], willow["requested_key"], willow["merged_from"]) == ("BBBB", "OLD1", "OLD1")
    assert (willow["records"], willow["gbif_keys"]) == (3, ["BBBB", "OLD1"])


def test_hexagons_with_records_counts_each_hexagon_once(tmp_path):
    """The robin in both hexagons (2 records in 2019 in A; 4 in 2019, 1 in
    2020 and 1 with no year in B): 2 hexagons with no year range and for
    2019 alone, 1 from 2020 on (B), and the per-year counts add up across
    them."""
    a = "'842800bffffffff', '852800b3fffffff', '862800b37ffffff', '872800b30ffffff'"
    b = "'8428c9bffffffff', '8528c9b7fffffff', '8628c9b47ffffff', '8728c9b40ffffff'"
    rows = [("2019", a, 2), ("2020", b, 1), ("NULL", b, 1), ("2019", b, 4)]
    hex_sql = "SELECT * FROM (VALUES " + ", ".join(
        f"('AAAA', {year}, {cells}, {count}::BIGINT)" for year, cells, count in rows) + \
        ") AS t(specieskey, year, h3_r4, h3_r5, h3_r6, h3_r7, occurrences)"
    write_test_data(tmp_path, hex_sql=hex_sql)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        every = asked(client, **BOTH, species="AAAA")
        assert (every["records"], every["hexagons_with_records"]) == (8, 2)
        assert every["records_per_year"] == [{"year": 2019, "records": 6}, {"year": 2020, "records": 1}]
        assert asked(client, **BOTH, species="AAAA", year_from=2019, year_to=2019)["hexagons_with_records"] == 2
        later = asked(client, **BOTH, species="AAAA", year_from=2020)
        assert (later["records"], later["hexagons_with_records"], later["records_outside_years"]) == (1, 1, 6)


def test_the_gbif_link_has_the_keys_the_shapes_and_the_years(client):
    """The link searches the species' keys (its own and every merged one)
    inside the area's shapes, one geometry per shape, for the years: for
    one box exactly the box's own search."""
    willow = asked(client, **BOTH, species="OLD1", year_from=2019, year_to=2020)
    assert willow["gbif_link"] == gbif_box_search_url(["BBBB", "OLD1"], box_of(BOTH), (2019, 2020))
    query = parse_qs(urlsplit(willow["gbif_link"]).query)
    assert query["taxonKey"] == ["BBBB", "OLD1"]
    assert query["year"] == ["2019,2020"]
    assert query["occurrenceStatus"] == ["PRESENT"]
    # Two shapes, a box and a triangle: two geometries, in order, no years.
    text = "b:-131,39.5,-124.5,49.5;p:-126,40,-125,40,-125.5,41"
    robin = asked(client, area=text, res=4, species="AAAA")
    query = parse_qs(urlsplit(robin["gbif_link"]).query)
    assert query["geometry"] == [
        ring_wkt([(-131, 39.5), (-124.5, 39.5), (-124.5, 49.5), (-131, 49.5)]),
        ring_wkt([(-126, 40), (-125, 40), (-125.5, 41)])]
    assert query["taxonKey"] == ["AAAA"] and "year" not in query


def test_a_hidden_species_keeps_its_names_and_nothing_else(client, monkeypatch):
    """A stand-in rule hides the robin finer than resolution 5: in a box at
    7 its names stay and every number, its keys and its link are null, with
    or without years; at 4 it is shown."""
    def stand_in_rule(settings, res):
        """Hide AAAA finer than resolution 5."""
        return frozenset({"AAAA"}) if res > 5 else frozenset()

    monkeypatch.setattr(api.area, "hidden_species", stand_in_rule)
    hidden = asked(client, **NEAR_A, species="AAAA")
    assert hidden["col_name"] == "Turdus migratorius" and hidden["statuses"] == ["Yellow"]
    numbers = ("records", "hexagons_with_records", "records_per_year", "first_year", "last_year",
               "records_no_year", "gbif_keys", "gbif_link")
    assert all(hidden[field] is None for field in numbers)
    ranged = asked(client, **NEAR_A, species="AAAA", year_from=2020)
    assert all(ranged[field] is None for field in numbers + ("records_no_year_left_out", "records_outside_years"))
    assert asked(client, **BOTH, species="AAAA")["records"] == 5


@pytest.mark.parametrize("changes, message", [
    ({"q": "robin"}, "give a species or a name filter (q), not both."),
    ({"status": "Yellow"}, "give a species or a status filter (status), not both."),
    ({"sort": "name"}, "give a species or an order (sort), not both."),
    ({"rank": "kingdom", "kingdom": "Animalia"}, "give a species or a rank, not both."),
])
def test_a_species_with_the_lists_options_is_refused(client, changes, message):
    """The list's options and a rank have no list to apply to: 400, worded
    as the hexagon's refusal of a species with a rank."""
    response = client.get("/api/area", params={**BOTH, "species": "AAAA", **changes})
    assert response.status_code == 400
    assert response.json()["detail"] == message


def test_the_hexagons_refusal_reads_the_same(client):
    """The hexagon's own words for a species with a rank, which the area's
    copy."""
    response = client.get("/api/hexes/872800b30ffffff", params={"species": "AAAA", "rank": "kingdom",
                                                                "kingdom": "Animalia"})
    assert response.json()["detail"] == "give a species or a rank, not both."


@pytest.mark.parametrize("key", ["NOPE", "ZZZZ"])
def test_an_unknown_species_gives_the_hexagons_404(client, key):
    """A key with no card (unknown, or in BCSEE only): 404 with the same
    message as a hexagon gives."""
    response = client.get("/api/area", params={**BOTH, "species": key})
    hexagon = client.get("/api/hexes/872800b30ffffff", params={"species": key})
    assert response.status_code == hexagon.status_code == 404
    assert response.json()["detail"] == hexagon.json()["detail"]


@pytest.mark.parametrize("species", ["AAAA", ""])
def test_the_area_download_still_refuses_a_species(client, species):
    """There is no CSV for one species in an area: the download refuses
    species=, even empty, as before."""
    response = client.get("/api/export/area", params={**BOTH, "species": species})
    assert response.status_code == 400
    assert "does not take species=" in response.json()["detail"]


def test_a_bad_area_is_refused_before_the_species_is_looked_at(client):
    """A bad area gives the area's own 400, species or not."""
    response = client.get("/api/area", params={**BOTH, "res": 3, "species": "AAAA"})
    assert response.status_code == 400
    assert "res must be one of 4, 5, 6, 7" in response.json()["detail"]
