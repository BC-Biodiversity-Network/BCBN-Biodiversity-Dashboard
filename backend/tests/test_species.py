"""What it checks: The species card gets the right names, statuses, photo,
  records and datasets, old species keys included.
Tests: backend/api/species.py via GET /api/species/{key}
Test data: conftest.py (a tiny copy of the API's data files in a temporary
  folder).
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_species.py

Tests for GET /api/species/{key}. The client fixture and the test species
are in conftest.py."""

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.settings import Settings
from conftest import BCSEE_WITH_NO_STATUS_SQL, CARD_SQL, write_test_data

BCSEE_SOURCE = {
    "status_source": "BC Species and Ecosystems Explorer (BCSEE)",
    "status_source_date": "2026-05-05",
    "status_pulled_on": "2026-09-26",
}


def test_card_name_and_counts(client):
    """The name block is the Catalogue of Life's, with its source and
    release for the label, and the counts are the card's own."""
    card = client.get("/api/species/AAAA").json()
    assert card["specieskey"] == "AAAA"
    assert card["requested_key"] == "AAAA"
    assert card["merged_from"] is None
    assert card["name"] == {
        "col_name": "Turdus migratorius",
        "col_authorship": "Linnaeus, 1766",
        "scientificname": "Turdus migratorius Linnaeus, 1766",
        "name_source": "Catalogue of Life, via GBIF",
        "col_release": "COL26.6 XR (ChecklistBank 315557)",
        "merged_names": [],
    }
    assert card["records"] == {
        "record_count": 5, "records_no_year": 2, "first_year": 2020,
        "last_year": 2020, "n_datasets": 1, "merged_keys": [],
        "merged_record_count": 0,
    }
    assert card["taxonomy"]["order"] == "Passeriformes"
    assert card["top_datasets"] == [
        {"datasetkey": "d1", "title": "Test dataset", "records": 5}]


def test_subgenus_name_is_returned_as_stored(client):
    """A name with a subgenus in brackets is not changed; whether the title
    shows the subgenus is up to the page."""
    card = client.get("/api/species/CCCC").json()
    assert card["name"]["col_name"] == "Bombus (Pyrobombus) vosnesenskii"


def test_bcsee_listed_species(client):
    """A species with a shown status: every status entry carries the BCSEE
    source and dates, and the English name says it comes from BCSEE."""
    card = client.get("/api/species/AAAA").json()
    assert card["english_name"] == "American Robin"
    assert card["english_name_source"] == "BC Species and Ecosystems Explorer (BCSEE)"

    bcsee = card["bcsee"]
    assert bcsee["state"] == "listed"
    assert bcsee["statuses"] == ["Yellow"]
    for field, value in BCSEE_SOURCE.items():
        assert bcsee[field] == value
    assert bcsee["entries"] == [{
        "status": "Yellow",
        "scientific_label": "Turdus migratorius",
        "scientific_label_source": "GBIF",
        "common_label": "American Robin",
        # The test BCSEE file is in the older shape, without the level.
        "classification_level": None,
        "is_species_level": True,
        "is_gbif_synonym": False,
        "element_codes": ["ABPBJ20170"],
        # Nor the federal fields, which are then null.
        "cosewic": None, "cosewic_date": None, "sara_schedule": None,
        "sara_status": None, "sara_date": None,
        **BCSEE_SOURCE,
    }]


def test_species_not_in_the_bcsee_file_is_unknown(client):
    """The current BCSEE file leaves out species without a shown status,
    so a species missing from it may still be in BCSEE: the state is
    unknown, not "not in BCSEE". The source and dates are still there."""
    bcsee = client.get("/api/species/BBBB").json()["bcsee"]
    assert bcsee["state"] == "unknown"
    assert bcsee["statuses"] == []
    assert bcsee["entries"] == []
    for field, value in BCSEE_SOURCE.items():
        assert bcsee[field] == value


def test_not_in_bcsee_and_no_status_are_different(tmp_path):
    """Once the BCSEE file also lists species without a shown status, a
    species with no row is "not in BCSEE", and one whose entries have no
    shown status is "in BCSEE but no status"."""
    write_test_data(tmp_path, bcsee_sql=BCSEE_WITH_NO_STATUS_SQL)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        not_in = client.get("/api/species/BBBB").json()
        assert not_in["bcsee"]["state"] == "not_in_bcsee"
        assert not_in["english_name"] is None

        no_status = client.get("/api/species/CCCC").json()
        assert no_status["bcsee"]["state"] == "in_bcsee_no_status"
        assert no_status["bcsee"]["statuses"] == []
        assert no_status["bcsee"]["entries"][0]["status"] == "Not Reviewed"
        assert no_status["english_name"] == "Yellow-faced Bumble Bee"

        # A listed species is still listed.
        assert client.get("/api/species/AAAA").json()["bcsee"]["state"] == "listed"


def test_merged_key_gives_the_kept_card(client):
    """An old key that was merged gives the kept key's card and says which
    key was asked for."""
    response = client.get("/api/species/OLD1")
    assert response.status_code == 200
    card = response.json()
    assert card["specieskey"] == "BBBB"
    assert card["requested_key"] == "OLD1"
    assert card["merged_from"] == "OLD1"
    assert card["records"]["merged_keys"] == ["OLD1"]
    assert card["records"]["merged_record_count"] == 1


def test_unknown_key_is_404(client):
    """A key that is neither a card nor a merged key gives 404 with a
    message naming the key."""
    response = client.get("/api/species/NOPE")
    assert response.status_code == 404
    assert "'NOPE'" in response.json()["detail"]


def test_bcsee_only_species_is_404(client):
    """A species BCSEE lists but with no records in BC has no card."""
    assert client.get("/api/species/ZZZZ").status_code == 404


def test_inaturalist_image_uses_medium_size(client):
    """An iNaturalist photo is returned at medium size, with its full
    credit: creator, licence label and link, and the link to the original."""
    assert client.get("/api/species/AAAA").json()["image"] == {
        "url": "https://inaturalist-open-data.s3.amazonaws.com/photos/1/medium.jpg",
        "page_url": "https://www.inaturalist.org/photos/1",
        "creator": "A. Person",
        "rightsholder": "A. Person",
        "license_code": "CC_BY_4_0",
        "license_label": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "no_derivatives": False,
    }


def test_image_without_creator_is_not_returned(client):
    """An image with no creator cannot be credited, so there is none."""
    assert client.get("/api/species/CCCC").json()["image"] is None


def test_card_without_image(client):
    """A card with no image at all has image null."""
    assert client.get("/api/species/BBBB").json()["image"] is None


def test_nd_image_is_flagged_and_not_resized(client):
    """An ND image from another site keeps its own URL and is flagged, so
    the page never crops it."""
    image = client.get("/api/species/DDDD").json()["image"]
    assert image["url"] == "https://images.example.org/carex/original.jpg"
    assert image["license_label"] == "CC BY-NC-ND 4.0"
    assert image["no_derivatives"] is True


def test_extent_is_the_cards_own(client):
    """The extent box is the card's own; nothing is coarsened."""
    assert client.get("/api/species/AAAA").json()["extent"] == {
        "min_lat": 49.1, "max_lat": 49.2, "min_lon": -123.2, "max_lon": -123.1,
    }


def test_listed_species_keeps_its_no_status_entries(tmp_path):
    """A Yellow species with a Not Reviewed subspecies stays listed, its
    statuses hold only Yellow, and each entry keeps its own BCSEE value."""
    subspecies = """{'status': 'Not Reviewed', 'scientific_label': 'Turdus migratorius caurinus',
                     'name_source': 'BCSEE', 'common_label': '',
                     'is_species_level': false, 'is_gbif_synonym': false,
                     'matched_species_keys': ['AAAA'], 'element_codes': ['ABPBJ2017X']}"""
    bcsee_sql = (f"SELECT * REPLACE (CASE WHEN gbif_species_key = 'AAAA' "
                 f"THEN list_append(entries, {subspecies}) ELSE entries END AS entries) "
                 f"FROM ({BCSEE_WITH_NO_STATUS_SQL})")
    write_test_data(tmp_path, bcsee_sql=bcsee_sql)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        bcsee = client.get("/api/species/AAAA").json()["bcsee"]
    assert bcsee["state"] == "listed"
    assert bcsee["statuses"] == ["Yellow"]
    assert [e["status"] for e in bcsee["entries"]] == ["Yellow", "Not Reviewed"]
    assert all(e["status_source_date"] == "2026-05-05" for e in bcsee["entries"])


def test_bcsee_entry_level_is_passed_on(tmp_path):
    """BCSEE's own level for each entry reaches the card, so the page can
    tell a separate BCSEE species from a subspecies."""
    # Adds the level to the test entries: Species for species-level ones.
    bcsee = f"""SELECT * REPLACE (list_transform(entries, e -> struct_insert(e,
                 classification_level := CASE WHEN e.is_species_level THEN 'Species'
                                              ELSE 'Subspecies' END)) AS entries)
                FROM ({BCSEE_WITH_NO_STATUS_SQL})"""
    write_test_data(tmp_path, bcsee_sql=bcsee)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        entries = client.get("/api/species/CCCC").json()["bcsee"]["entries"]
    assert [e["classification_level"] for e in entries] == ["Species"]


# The five federal fields on every test entry, as the current BCSEE file has
# them: AAAA (Yellow) with COSEWIC and SARA, its added subspecies with a
# combined COSEWIC value only, and CCCC on SARA Schedule 3 with no status
# (as in BCSEE); ZZZZ has none.
FEDERAL_SQL = f"""
    SELECT * REPLACE (list_transform(entries, e -> struct_insert(e,
        cosewic := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN 'Endangered'
                                           WHEN 'ABPBJ2017X' THEN 'Endangered / Threatened'
                                           WHEN 'IIHYM24000' THEN 'Not at Risk' END,
        cosewic_date := CASE WHEN e.element_codes[1] <> 'XXXXX00000' THEN '2014-05-01' END,
        sara_schedule := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN '1'
                                                 WHEN 'IIHYM24000' THEN '3' END,
        sara_status := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN 'Threatened' END::VARCHAR,
        sara_date := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN '2003-06-01'
                                             WHEN 'IIHYM24000' THEN '2005-01-01' END
    )) AS entries)
    FROM (SELECT * REPLACE (CASE WHEN gbif_species_key = 'AAAA' THEN list_append(entries,
            {{'status': 'Blue', 'scientific_label': 'Turdus migratorius caurinus',
              'name_source': 'BCSEE', 'common_label': '', 'is_species_level': false,
              'is_gbif_synonym': false, 'matched_species_keys': ['AAAA'],
              'element_codes': ['ABPBJ2017X']}}) ELSE entries END AS entries)
          FROM ({BCSEE_WITH_NO_STATUS_SQL}))
"""


def federal(entry):
    """The five federal fields of one card entry, in order."""
    return [entry[field] for field in ("cosewic", "cosewic_date", "sara_schedule",
                                       "sara_status", "sara_date")]


def test_federal_status_is_passed_on_word_for_word(tmp_path):
    """Each entry's COSEWIC and SARA values reach the card as the BCSEE
    file has them: both, COSEWIC only (a combined value kept whole), and
    Schedule 3 with no SARA status, which stays null."""
    write_test_data(tmp_path, bcsee_sql=FEDERAL_SQL)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        robin = client.get("/api/species/AAAA").json()["bcsee"]["entries"]
        bee = client.get("/api/species/CCCC").json()["bcsee"]["entries"]
    assert federal(robin[0]) == ["Endangered", "2014-05-01", "1", "Threatened", "2003-06-01"]
    assert federal(robin[1]) == ["Endangered / Threatened", "2014-05-01", None, None, None]
    assert federal(bee[0]) == ["Not at Risk", "2014-05-01", "3", None, "2005-01-01"]
    # The rest of the entry and the block are as before.
    assert [e["status"] for e in robin] == ["Yellow", "Blue"]
    assert robin[0]["status_source_date"] == "2026-05-05"


# BBBB with its merged key OLD1 under another name, as after a synonym merge
# (Accipiter cooperii into Astur cooperii), and CCCC with a merged key whose
# name differs only by the subgenus.
SYNONYM_CARDS = f"""
    SELECT * REPLACE (CASE specieskey
        WHEN 'BBBB' THEN [{{'key': 'OLD1', 'name': 'Salix oldname', 'authorship': '(Hook.) Test'}}]
        WHEN 'CCCC' THEN [{{'key': 'OLD9', 'name': 'Bombus vosnesenskii', 'authorship': ''}}]
        END AS merged_names) FROM ({CARD_SQL})
"""


def test_merged_names_list_only_other_names(tmp_path):
    """A merged key under another name is listed with its own name and
    authorship; a name that differs only by a subgenus is not."""
    write_test_data(tmp_path, card_sql=SYNONYM_CARDS)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        assert client.get("/api/species/BBBB").json()["name"]["merged_names"] == [
            {"key": "OLD1", "col_name": "Salix oldname", "col_authorship": "(Hook.) Test"}]
        assert client.get("/api/species/CCCC").json()["name"]["merged_names"] == []
        assert client.get("/api/species/OLD1").json()["merged_from"] == "OLD1"


# The card and the year range. In the test data (conftest.py) the robin
# AAAA has 3 records from 2020 and 2 with no year; BBBB has 3 records from
# 2019, one of them filed under the old key OLD1. The data's years run from
# 2018 to 2021.

# The fields a card has only when a year range is asked for.
YEAR_FIELDS = {"year_from", "year_to", "years_counted", "all_years"}


def test_card_with_no_year_range_is_as_stored(client):
    """With no year range the card is exactly as before: the stored counts
    and none of the year fields."""
    card = client.get("/api/species/AAAA").json()
    assert not YEAR_FIELDS & set(card)
    assert card["records"] == {
        "record_count": 5, "records_no_year": 2, "first_year": 2020,
        "last_year": 2020, "n_datasets": 1, "merged_keys": [],
        "merged_record_count": 0,
    }


def test_year_range_counts_only_those_years(client):
    """With a year range, the record count and the first and last year count
    only those years, records with no year are left out and counted, and
    the card says which years and which numbers stay for all years."""
    card = client.get("/api/species/AAAA", params={"year_from": 2019, "year_to": 2021}).json()
    assert card["year_from"] == 2019 and card["year_to"] == 2021
    assert card["years_counted"] == [2019, 2021]
    assert card["records"]["record_count"] == 3
    assert (card["records"]["first_year"], card["records"]["last_year"]) == (2020, 2020)
    assert card["records"]["records_no_year_left_out"] == 2
    assert card["records"]["records_outside_years"] == 0
    assert card["all_years"] == ["records.n_datasets", "records.merged_record_count", "top_datasets", "extent"]


def test_year_range_with_one_bound(client):
    """One bound alone is filled in from the data's years, as on the map."""
    card = client.get("/api/species/BBBB", params={"year_to": 2019}).json()
    assert (card["year_from"], card["year_to"], card["years_counted"]) == (None, 2019, [2018, 2019])
    assert card["records"]["record_count"] == 3


def test_year_range_with_no_records_of_the_species(client):
    """A range with none of the species' records: no records, no first or
    last year, and the counts say where every record went."""
    card = client.get("/api/species/AAAA", params={"year_from": 2018, "year_to": 2019}).json()
    assert card["records"]["record_count"] == 0
    assert card["records"]["first_year"] is None and card["records"]["last_year"] is None
    assert card["records"]["records_outside_years"] == 3
    assert card["records"]["records_no_year_left_out"] == 2


def test_first_and_last_year_stay_inside_the_range(tmp_path):
    """The first and last year are those of the records inside the range,
    not of all the species' records."""
    cells = "'842800bffffffff', '852800b3fffffff', '862800b37ffffff', '872800b30ffffff'"
    rows = ", ".join(f"('AAAA', {year}, {cells}, {count}::BIGINT)"
                     for year, count in ((2018, 1), (2019, 4), (2020, 2), (2021, 3)))
    write_test_data(tmp_path, hex_sql=f"""
        SELECT * FROM (VALUES {rows}) AS t(specieskey, year, h3_r4, h3_r5, h3_r6, h3_r7, occurrences)
    """)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        card = client.get("/api/species/AAAA", params={"year_from": 2019, "year_to": 2020}).json()
    assert card["records"]["record_count"] == 6
    assert (card["records"]["first_year"], card["records"]["last_year"]) == (2019, 2020)
    assert card["records"]["records_outside_years"] == 4


def test_all_years_numbers_do_not_change_with_a_range(client):
    """The numbers the data has no per-year counts for are the same with
    and without a year range: GBIF datasets, the top datasets, the merged
    keys' records and the extent; so are the name and the rest."""
    plain = client.get("/api/species/OLD1").json()
    ranged = client.get("/api/species/OLD1", params={"year_from": 2020, "year_to": 2021}).json()
    assert ranged["records"]["record_count"] == 0
    for field in ("n_datasets", "merged_keys", "merged_record_count", "records_no_year"):
        assert ranged["records"][field] == plain["records"][field]
    for field in ("top_datasets", "extent", "name", "taxonomy", "bcsee", "image", "mentioned_in_datasets",
                  "merged_from"):
        assert ranged[field] == plain[field]


@pytest.mark.parametrize("params, words", [
    ({"year_from": 2021, "year_to": 2019}, "must not be after year_to"),
    ({"year_from": 1999}, "year_from must be between 2018 and 2021"),
    ({"year_to": 2030}, "year_to must be between 2018 and 2021"),
])
def test_bad_year_range_is_refused(client, params, words):
    """A backwards range or a year outside the data gives 400, with the
    same message as the map's."""
    response = client.get("/api/species/AAAA", params=params)
    assert response.status_code == 400
    assert words in response.json()["detail"]
    hexes = client.get("/api/species/AAAA/hexes", params={"res": 7, **params})
    assert response.json()["detail"] == hexes.json()["detail"]


def test_non_number_year_is_refused(client):
    """A year that is not a whole number is refused, as on the map."""
    assert client.get("/api/species/AAAA", params={"year_from": "2020a"}).status_code == 422
    assert client.get("/api/species/AAAA/hexes", params={"res": 7, "year_from": "2020a"}).status_code == 422
