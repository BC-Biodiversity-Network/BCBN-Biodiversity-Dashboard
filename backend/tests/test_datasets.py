"""What it checks: The Datasets list and detail search, sort, filter, page and
  find datasets correctly, and a bad dataset file stops the API.
Tests: backend/api/datasets.py via GET /api/datasets, GET /api/datasets/{id}
  and GET /api/dataset?id=
Test data: conftest.py (a tiny copy of the API's data files in a temporary
  folder).
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_datasets.py

Tests for the dataset endpoints (api/datasets.py), Lunaris and DataONE
datasets together: the list's keyword search, sort, filters, paging and
option counts, the detail by id (including another copy's id, an id with a
slash, and ids given as ?id= with "//" or braces), the fields left out, the
access of DataONE datasets, the repositories of the Catalogue filter, the
errors, and the start-up checks on the dataset file. The test datasets are
described at the top of conftest.py."""

import pytest

from fastapi.testclient import TestClient

import api.datasets
from api.datasets import PREVIEW_LENGTH, preview
from api.db import DataFilesError, open_data
from api.main import create_app
from api.settings import Settings
from conftest import DATASETS_INFO, DATASETS_SQL, LINKS_SQL, LUNARIS_SQL, write_test_data

EAGLE_NESTS = "oai:catalogue.data.gov.bc.ca:eagle-nests"
SALMON = "oai:catalogue.hakai.org:salmon"
FOREST = "oai:catalogue.data.gov.bc.ca:forest-plots"
BEAGLE = "oai:canwin-datahub.ad.umanitoba.ca:beagle"
GOLDEN = "oai:datadryad.org:doi:10.5061/dryad.golden"
COPY = "oai:open.canada.ca:eagle-copy"
# The DataONE datasets (all pending) and the DataONE copy of SALMON.
KELP = "sha256:kelp"
STREAM = "https://pasta.lternet.edu/package/metadata/eml/edi/1014/1"
OCEAN = "{0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}"
WILLOW = "sha256:willow"
SALMON_COPY = "sha256:salmon-copy"


def ids(response):
    """The ids of a list response's results, in order."""
    return [result["id"] for result in response.json()["results"]]


def ids_of(body):
    """The ids of a list response body's results, in order."""
    return [result["id"] for result in body["results"]]


def counts(response, name):
    """One filter's option counts from a list response, as {value: count}."""
    return {option["value"]: option["count"] for option in response.json()["options"][name]}


# --- The list --------------------------------------------------------------

def test_the_default_list_is_bc_data_newest_first(client):
    """With no query or filter, only bc_data datasets, the most recently issued first."""
    response = client.get("/api/datasets")
    assert response.status_code == 200
    assert ids(response) == [SALMON, EAGLE_NESTS, FOREST]
    body = response.json()
    assert (body["total"], body["pages"], body["page"], body["filters"]["frontend_group"]) == (3, 1, 1, ["bc_data"])


def test_a_keyword_searches_title_abstract_and_subjects(client):
    """eagle is in a title, an abstract ("eagles") and a subject; the title match comes first."""
    assert ids(client.get("/api/datasets", params={"q": "eagle"})) == [EAGLE_NESTS, SALMON, FOREST]


def test_a_keyword_must_start_a_word(client):
    """eagle does not find Beagle, even among pending datasets."""
    response = client.get("/api/datasets", params={"q": "eagle", "frontend_group": ["bc_data", "pending"]})
    assert BEAGLE not in ids(response) and GOLDEN in ids(response)


def test_every_word_must_match_and_case_and_accents_do_not_matter(client):
    """Two words must both be found; letter case and accents are ignored."""
    assert ids(client.get("/api/datasets", params={"q": "BALD Éagle"})) == [EAGLE_NESTS]
    assert ids(client.get("/api/datasets", params={"q": "eagle trees"})) == []


def test_filters_take_several_values(client):
    """A dataset matching any value of a filter passes; the filters combine."""
    response = client.get("/api/datasets", params={"final_class": ["bc_only", "canada_incl_bc"]})
    assert ids(response) == [SALMON, EAGLE_NESTS]
    response = client.get("/api/datasets", params={"catalogue": "catalogue.data.gov.bc.ca",
                                                   "final_class": "bc_and_outside_canada"})
    assert ids(response) == [FOREST]
    response = client.get("/api/datasets", params={"frontend_group": "pending"})
    assert ids(response) == [GOLDEN, BEAGLE, KELP, OCEAN, STREAM, WILLOW]


def test_option_counts_leave_out_their_own_filter(client):
    """Ticking one catalogue still counts the others; class counts follow the catalogue."""
    response = client.get("/api/datasets", params={"catalogue": "catalogue.hakai.org"})
    assert counts(response, "catalogue") == {"catalogue.data.gov.bc.ca": 2, "catalogue.hakai.org": 1}
    assert counts(response, "final_class") == {"bc_only": 0, "canada_incl_bc": 1, "bc_and_outside_canada": 0,
                                               "all_canada": 0, "global": 0}
    assert counts(response, "frontend_group") == {"bc_data": 1, "pending": 0}
    names = {o["value"]: o["name"] for o in response.json()["options"]["catalogue"]}
    assert names["catalogue.data.gov.bc.ca"] == "BC Data Catalogue"


def test_option_counts_follow_the_query(client):
    """With a query, the counts are of the datasets the query finds."""
    response = client.get("/api/datasets", params={"q": "eagle"})
    assert counts(response, "frontend_group") == {"bc_data": 3, "pending": 1}
    assert list(counts(response, "final_class")) == ["bc_only", "canada_incl_bc", "bc_and_outside_canada",
                                                     "all_canada", "global"]


def test_a_selected_catalogue_with_no_match_is_still_listed(client):
    """A selected catalogue stays in the options with count 0 and its name."""
    response = client.get("/api/datasets", params={"catalogue": "datadryad.org"})
    assert response.json()["total"] == 0
    option = [o for o in response.json()["options"]["catalogue"] if o["value"] == "datadryad.org"]
    assert option == [{"value": "datadryad.org", "count": 0, "name": "Dryad"}]


def test_paging(client):
    """Pages hold page_size results; a page past the end is empty but keeps the total."""
    response = client.get("/api/datasets", params={"page_size": 2, "page": 2})
    assert ids(response) == [FOREST]
    assert (response.json()["total"], response.json()["pages"]) == (3, 2)
    response = client.get("/api/datasets", params={"page_size": 2, "page": 5})
    assert ids(response) == [] and response.json()["total"] == 3


def test_a_result_has_the_list_fields_and_a_preview(client):
    """Results carry what a list needs, with the abstract as a preview."""
    result = client.get("/api/datasets", params={"q": "bald"}).json()["results"][0]
    assert result["abstract_preview"] == "Nest locations of Haliaeetus leucocephalus on the coast."
    assert "abstract" not in result and "boxes" not in result
    assert (result["source_name"], result["link_type"], result["location_type"], result["copy_count"]) == (
        "BC Data Catalogue", "url", "box", 2)
    assert [licence["name"] for licence in result["licences"]] == ["Open Government Licence - British Columbia", None]
    assert "box_matches_bc_rectangle" not in result


def test_preview_cuts_at_a_space():
    """A long abstract is cut at a space before PREVIEW_LENGTH, with ..."""
    text = "word " * 100
    cut = preview(text)
    assert cut.endswith("...") and len(cut) <= PREVIEW_LENGTH + 3 and not cut[:-3].endswith(" ")
    assert preview("short") == "short" and preview(None) is None


@pytest.mark.parametrize("params, message", [
    ({"q": "e"}, "at least 2 letters"),
    ({"final_class": "elsewhere"}, "Unknown final_class 'elsewhere'"),
    ({"frontend_group": "dropped"}, "Unknown frontend_group 'dropped'"),
    ({"catalogue": "nowhere.example"}, "use a value from options.catalogue"),
])
def test_bad_requests_give_400(client, params, message):
    """A too-short query or an unknown filter value gives 400 with a clear message."""
    response = client.get("/api/datasets", params=params)
    assert response.status_code == 400 and message in response.json()["detail"]


def test_a_page_size_over_the_limit_is_refused(client):
    """page_size is at most MAX_PAGE_SIZE, page at least 1."""
    assert client.get("/api/datasets", params={"page_size": 101}).status_code == 422
    assert client.get("/api/datasets", params={"page": 0}).status_code == 422


def test_a_blank_query_lists_everything(client):
    """q given but empty is the same as no query."""
    assert ids(client.get("/api/datasets", params={"q": " "})) == [SALMON, EAGLE_NESTS, FOREST]


def lunaris_links():
    """Return the test species links of the Lunaris datasets only, for test data with only LUNARIS_SQL."""
    return f"SELECT * FROM ({LINKS_SQL}) WHERE dataset_id LIKE 'oai:%'"


# --- Sort --------------------------------------------------------------------

BOTH = {"frontend_group": ["bc_data", "pending"]}


def test_the_default_sort_is_newest_without_a_search_and_relevance_with_one(client):
    """Without q the newest first (no issued date last); with q the title matches first."""
    body = client.get("/api/datasets").json()
    assert (body["sort"], ids_of(body)) == ("newest", [SALMON, EAGLE_NESTS, FOREST])
    body = client.get("/api/datasets", params={"q": "eagle"}).json()
    assert (body["sort"], ids_of(body)) == ("relevance", [EAGLE_NESTS, SALMON, FOREST])


@pytest.mark.parametrize("sort, expected", [
    ("newest", [SALMON, GOLDEN, EAGLE_NESTS, BEAGLE, KELP, OCEAN, STREAM, FOREST, WILLOW]),
    ("oldest", [OCEAN, KELP, BEAGLE, EAGLE_NESTS, GOLDEN, SALMON, STREAM, FOREST, WILLOW]),
    ("title", [EAGLE_NESTS, BEAGLE, FOREST, GOLDEN, KELP, OCEAN, SALMON, STREAM, WILLOW]),
])
def test_each_sort(client, sort, expected):
    """Newest and oldest by the issued date, no date always last (in id order: a DataONE record with
    added_to_dataone but no issued date too); title A to Z ignoring case; both catalogues in one list."""
    assert ids(client.get("/api/datasets", params={**BOTH, "sort": sort})) == expected


def test_a_search_can_be_sorted_another_way(client):
    """With q, newest first instead of the title matches first."""
    assert ids(client.get("/api/datasets", params={"q": "eagle", "sort": "newest"})) == [SALMON, EAGLE_NESTS, FOREST]


@pytest.mark.parametrize("titles, expected", [
    ({"eagle-nests": "10 Lakes", "salmon": "2 Lakes", "forest-plots": "[Draft] Alpha", "beagle": "école",
      "golden": "Zebra"},
     [FOREST, BEAGLE, GOLDEN, SALMON, EAGLE_NESTS]),
    ({"eagle-nests": "007 Bond", "salmon": "7 Alpha", "forest-plots": "(Old) beta", "beagle": "Ångström",
      "golden": "12345678901234567890 big"},
     [BEAGLE, FOREST, EAGLE_NESTS, SALMON, GOLDEN]),
    ({"eagle-nests": '"Quoted" title', "salmon": "* Star list", "forest-plots": "( 2019 ) Survey",
      "beagle": "关于 lakes", "golden": "‘Alpha’"},
     [GOLDEN, EAGLE_NESTS, FOREST, BEAGLE, SALMON]),
])
def test_the_title_sort_puts_letters_then_numbers_then_the_rest(tmp_path, titles, expected):
    """A letter first (accents and case ignored), then a digit in number order (leading zeros and any
    length of number too, then A to Z), then anything else. An opening "[", "(" or quote mark is
    skipped first, so "[Draft] Alpha" sorts under D and "( 2019 ) Survey" with the numbers."""
    cases = " ".join(f"WHEN id LIKE '%{end}' THEN '{title}'" for end, title in titles.items())
    write_test_data(tmp_path, datasets_sql=f"SELECT * REPLACE (CASE {cases} END AS title) FROM ({LUNARIS_SQL})",
                    links_sql=lunaris_links())
    with TestClient(create_app(Settings(data_dir=tmp_path))) as titled:
        assert ids(titled.get("/api/datasets", params={**BOTH, "sort": "title"})) == expected


def test_ties_are_broken_by_id(tmp_path):
    """Datasets with the same issued date and title come in id order, so paging is stable."""
    write_test_data(tmp_path, datasets_sql=f"SELECT * REPLACE ('2020-01-01' AS issued, 'Same' AS title) "
                                           f"FROM ({LUNARIS_SQL})", links_sql=lunaris_links())
    with TestClient(create_app(Settings(data_dir=tmp_path))) as same:
        for sort in ["newest", "oldest", "title"]:
            assert ids(same.get("/api/datasets", params={**BOTH, "sort": sort})) == sorted(
                [SALMON, GOLDEN, EAGLE_NESTS, BEAGLE, FOREST])


# --- Filters ---------------------------------------------------------------

def test_published_years_leave_out_datasets_with_no_date_only_when_set(client):
    """year_from and year_to are inclusive, either end open; no issued date only counts with no range."""
    assert ids(client.get("/api/datasets", params={"year_from": 2020})) == [SALMON, EAGLE_NESTS]
    assert ids(client.get("/api/datasets", params={"year_to": 2020})) == [EAGLE_NESTS]
    assert ids(client.get("/api/datasets", params={"year_from": 2020, "year_to": 2020})) == [EAGLE_NESTS]
    published = client.get("/api/datasets", params={"year_from": 2021}).json()["options"]["published"]
    assert published == {"years": [{"year": 2020, "count": 1}, {"year": 2022, "count": 1}], "no_date": 1,
                         "all_years": {"first": 2020, "last": 2022}}


def test_all_years_ignore_the_query_and_filters_but_follow_the_front_end_groups(client):
    """The placeholders' range is every dataset the page can show: bc_data only, or with pending too."""
    narrowed = {"q": "eagle", "catalogue": ["catalogue.data.gov.bc.ca"], "year_from": 2020, "year_to": 2020}
    for params, expected in [({}, {"first": 2020, "last": 2022}), (narrowed, {"first": 2020, "last": 2022}),
                             (BOTH, {"first": 2010, "last": 2022}), ({**BOTH, **narrowed}, {"first": 2010, "last": 2022})]:
        answer = client.get("/api/datasets", params=params).json()
        assert answer["options"]["published"]["all_years"] == expected
    assert ids(client.get("/api/datasets", params=narrowed)) == [EAGLE_NESTS]


@pytest.mark.parametrize("organism, expected", [
    ("eagle", [GOLDEN, EAGLE_NESTS]),
    ("LEUCO", [EAGLE_NESTS]),
    ("Golden Eagle", [GOLDEN]),
    ("cephalus", []),
    ("eagle aquila", []),
])
def test_organism_names_match_the_start_of_words(client, organism, expected):
    """Case-insensitive, from the start of a word, the words following each other in one name."""
    assert ids(client.get("/api/datasets", params={**BOTH, "organism": organism})) == expected


def test_access_filter_and_counts(client):
    """
    The source check's access where there is one (any value but open is
    restricted), else the record's: salmon (restricted in the record) was
    found open, golden (open in the record) government only; a dataset with
    neither (forest-plots, made up: every real Lunaris dataset has one) has
    no access information, as every DataONE dataset.
    """
    assert ids(client.get("/api/datasets", params={"access": "open"})) == [SALMON, EAGLE_NESTS]
    response = client.get("/api/datasets", params={**BOTH, "access": "restricted"})
    assert ids(response) == [GOLDEN]
    assert counts(response, "access") == {"open": 3, "restricted": 1, "none": 5}
    assert counts(client.get("/api/datasets"), "access") == {"open": 2, "restricted": 0, "none": 1}


def test_only_datasets_the_map_can_draw(client):
    """mappable keeps the datasets with something to draw; the count leaves out its own filter."""
    response = client.get("/api/datasets", params={"mappable": "true"})
    assert ids(response) == [SALMON, EAGLE_NESTS]
    assert response.json()["options"]["location"] == [{"value": "mappable", "count": 2}]
    assert client.get("/api/datasets", params=BOTH).json()["options"]["location"][0]["count"] == 3


def test_filters_combine_and_are_echoed(client):
    """Every filter together, and the response says which were used."""
    body = client.get("/api/datasets", params={**BOTH, "organism": "eagle", "access": "open", "mappable": "true",
                                                "year_from": 2015, "sort": "oldest"}).json()
    assert ids_of(body) == [EAGLE_NESTS]
    assert body["filters"] == {"catalogue": [], "final_class": [], "frontend_group": ["bc_data", "pending"],
                               "year_from": 2015, "year_to": None, "organism": "eagle", "access": ["open"],
                               "mappable": True, "species": None}


@pytest.mark.parametrize("params, message", [
    ({"sort": "relevance"}, "sort=relevance needs a search"),
    ({"sort": "random"}, "Unknown sort 'random'"),
    ({"year_from": 2022, "year_to": 2020}, "year_from (2022) is after year_to (2020)"),
    ({"access": "closed"}, "Unknown access 'closed'"),
    ({"organism": "e"}, "organism search needs at least 2 letters"),
])
def test_bad_sort_and_filters_give_400(client, params, message):
    """A sort or filter that cannot be used gives 400 with a clear message."""
    response = client.get("/api/datasets", params=params)
    assert response.status_code == 400 and message in response.json()["detail"]


# --- The detail ------------------------------------------------------------

def test_the_detail_has_every_field(client):
    """Every column of the file, the location included, and requested_copy None."""
    body = client.get(f"/api/datasets/{EAGLE_NESTS}").json()
    assert body["boxes"] == [{"w": -139.5, "e": -113.5, "s": 48.0, "n": 60.0}]
    assert (body["box_matches_bc_rectangle"], body["box_matches_canada_extent"], body["box_shared_by"]) == (
        True, False, [191])
    assert body["licences"][1] == {"name": None, "uri": "info:eu-repo/semantics/openAccess"}
    assert body["organisms"] == ["bald eagle", "Haliaeetus leucocephalus"]
    # The creators as harvested: order, spaces and repeats kept.
    assert body["creators"] == ["SBOT Requests", " Blackburn, Ian ", "SBOT Requests"]
    assert body["publisher"] == "A publisher"
    assert body["other_copies"][0]["id"] == COPY and body["requested_copy"] is None
    assert {"abstract", "looked_up_places", "box_swapped", "organism_level_35b", "location_source"} <= set(body)


def test_an_id_with_a_slash_is_found(client):
    """Dryad ids hold a slash; the whole rest of the path is the id."""
    response = client.get(f"/api/datasets/{GOLDEN}")
    assert response.status_code == 200 and response.json()["id"] == GOLDEN


def test_a_looked_up_place_comes_with_its_coordinates(client):
    """A dataset placed by our lookup has the place's name and coordinates."""
    body = client.get(f"/api/datasets/{BEAGLE}").json()
    assert (body["location_type"], body["location_source"]) == ("looked_up_place", "our_geonames_lookup")
    assert body["looked_up_places"][0]["geonames_name"] == "Winnipeg"


def test_each_list_item_has_the_checked_licences(client):
    """The licences the source check found, or None for a dataset it did not check."""
    results = {r["id"]: r for r in client.get("/api/datasets", params=BOTH).json()["results"]}
    assert results[SALMON]["checked_licences"] == [
        {"name": "CC-BY 4.0", "uri": "https://creativecommons.org/licenses/by/4.0/"}]
    assert results[BEAGLE]["checked_licences"] is None and results[FOREST]["checked_licences"] is None


def test_the_detail_gives_what_the_source_check_found(client):
    """Every column of the source check but the id, or None for a dataset that was not checked."""
    assert client.get(f"/api/datasets/{SALMON}").json()["source_check"] == {
        "catalogue_checked": "Hakai Institute", "checked_on": "2026-11-02", "checked_how": "source API",
        "access": "open", "access_until": None, "access_note": None, "access_matches_record": False,
        "licences": [{"name": "CC-BY 4.0", "uri": "https://creativecommons.org/licenses/by/4.0/"}],
        "removed": False}
    forest = client.get(f"/api/datasets/{FOREST}").json()["source_check"]
    assert (forest["removed"], forest["access"], forest["licences"]) == (True, None, None)
    assert client.get(f"/api/datasets/{BEAGLE}").json()["source_check"] is None
    # A link to another copy gives the shown dataset's check.
    assert client.get(f"/api/datasets/{COPY}").json()["source_check"]["access_note"] == "download_audience Public"


def test_another_copy_gives_the_shown_dataset(client):
    """The id of another copy gives the copy shown, with requested_copy set."""
    body = client.get(f"/api/datasets/{COPY}").json()
    assert (body["id"], body["requested_copy"]) == (EAGLE_NESTS, COPY)


def test_an_unknown_id_gives_404(client):
    """An id that is neither a dataset nor another copy gives 404."""
    assert client.get("/api/datasets/oai:nowhere:1").status_code == 404


# --- Start-up checks -------------------------------------------------------

def refused(tmp_path, datasets_sql, match):
    """Write test data with this dataset file and check the API refuses it with match."""
    write_test_data(tmp_path, datasets_sql=datasets_sql)
    with pytest.raises(DataFilesError, match=match):
        open_data(Settings(data_dir=tmp_path))


def test_a_repeated_id_is_refused(tmp_path):
    """Two rows with one id would give two answers."""
    refused(tmp_path, f"{DATASETS_SQL} UNION ALL SELECT * FROM ({DATASETS_SQL}) WHERE id LIKE '%salmon'",
            "1 repeated id")


def test_a_copy_id_that_is_also_shown_is_refused(tmp_path):
    """A copy id that is also a dataset's id would give two answers."""
    sql = f"SELECT * REPLACE (CASE WHEN id = '{SALMON}' THEN '{COPY}' ELSE id END AS id) FROM ({DATASETS_SQL})"
    refused(tmp_path, sql, "copy ids are also shown as datasets: " + COPY)


def test_an_unknown_frontend_group_is_refused(tmp_path):
    """A dropped dataset in the file means the export went wrong."""
    sql = f"SELECT * REPLACE ('dropped' AS frontend_group) FROM ({DATASETS_SQL})"
    refused(tmp_path, sql, "frontend_group value.*dropped")


def test_a_missing_dataset_file_is_named(tmp_path):
    """Without the dataset file, the API says which file is missing."""
    write_test_data(tmp_path)
    (tmp_path / "datasets.parquet").unlink()
    with pytest.raises(DataFilesError, match="datasets.parquet is missing"):
        open_data(Settings(data_dir=tmp_path))


# --- DataONE datasets ------------------------------------------------------------

def test_list_results_have_the_catalogue_and_dataone_fields(client):
    """Each result says its catalogue and has the DataONE fields (null for Lunaris) and its other copies in
    full; the harvested text and the other build columns are never in the list."""
    results = {r["id"]: r for r in client.get("/api/datasets", params=BOTH).json()["results"]}
    kelp, salmon = results[KELP], results[SALMON]
    assert (kelp["catalogue"], kelp["source_name"], kelp["link_type"], kelp["text_repaired"], kelp["licence_class"],
            kelp["boxes_not_listed"]) == ("DataONE", "Biological and Chemical Oceanography Data Management Office "
                                          "(BCO-DMO)", "url", True, "CC BY 4.0", 2)
    assert kelp["boxes_not_listed_extent"] == {"w": -150.0, "e": -119.0, "s": 34.0, "n": 61.0}
    assert kelp["other_copies"] == [{"id": "lod:kelp-old", "source": "BCODMO",
                                     "source_name": "Biological and Chemical Oceanography Data Management Office "
                                                    "(BCO-DMO)", "link": "https://search.dataone.org/view/lod%3Akelp-old",
                                     "link_type": "dataone_page", "catalogue": "DataONE"}]
    assert results[WILLOW]["added_to_dataone"] == "2021-03-02" and results[STREAM]["link_type"] == "dataone_page"
    assert (salmon["catalogue"], salmon["added_to_dataone"], salmon["text_repaired"]) == ("Lunaris", None, None)
    assert [(c["id"], c["catalogue"], c["link_type"]) for c in salmon["other_copies"]] == [
        (SALMON_COPY, "DataONE", "dataone_page")]
    for left_out in ("title_harvested", "abstract_harvested", "markup_cleaned", "copy_rule", "access_restricted",
                     "access_restricted_source"):
        assert left_out not in kelp


def test_the_detail_of_a_dataone_dataset_leaves_out_the_build_columns_and_has_no_source_check(client):
    """A DataONE dataset has its own fields, no source check (the check covered Lunaris only), and none of the
    harvested text or the other build columns."""
    body = client.get(f"/api/datasets/{KELP}").json()
    assert (body["catalogue"], body["link"], body["source_check"], body["requested_copy"]) == (
        "DataONE", "http://lod.bco-dmo.org/id/dataset/1", None, None)
    assert body["text_repaired"] is True and body["boxes_not_listed"] == 2
    for left_out in ("title_harvested", "abstract_harvested", "markup_cleaned", "copy_rule", "access_restricted",
                     "access_restricted_source"):
        assert left_out not in body
    assert client.get(f"/api/datasets/{SALMON}").json()["source_check"]["catalogue_checked"] == "Hakai Institute"


@pytest.mark.parametrize("dataset_id", [STREAM, OCEAN, KELP, GOLDEN, EAGLE_NESTS])
def test_the_query_form_gives_the_same_answer_as_the_path_form(client, dataset_id):
    """GET /api/dataset?id= takes any id as it is ("//", braces, colons, slashes) and answers as the path form."""
    by_query = client.get("/api/dataset", params={"id": dataset_id})
    assert by_query.status_code == 200 and by_query.json()["id"] == dataset_id
    if "//" not in dataset_id:
        assert client.get(f"/api/datasets/{dataset_id}").json() == by_query.json()


def test_a_dataone_copy_of_a_lunaris_dataset_gives_the_lunaris_dataset(client):
    """Opening the id of a DataONE copy gives the Lunaris dataset it is a copy of, in both forms."""
    for response in (client.get(f"/api/datasets/{SALMON_COPY}"), client.get("/api/dataset", params={"id": SALMON_COPY})):
        assert (response.json()["id"], response.json()["requested_copy"]) == (SALMON, SALMON_COPY)
    assert client.get("/api/dataset", params={"id": "lod:kelp-old"}).json()["id"] == KELP


def test_the_query_form_needs_an_id_and_gives_404_for_an_unknown_one(client):
    """No id is a 422, an unknown one a 404 naming it."""
    assert client.get("/api/dataset").status_code == 422
    response = client.get("/api/dataset", params={"id": "https://example.org//nothing"})
    assert response.status_code == 404 and "https://example.org//nothing" in response.json()["detail"]


def test_dataone_datasets_count_under_no_access_information(client):
    """A DataONE dataset is neither open nor restricted (access_restricted in the file is not used): it is
    under none, "No access information" on the page (Lucia, 2026-11-30)."""
    for access in ("open", "restricted"):
        assert not set(ids(client.get("/api/datasets", params={**BOTH, "access": access}))) & {KELP, STREAM, OCEAN,
                                                                                            WILLOW}
    assert ids(client.get("/api/datasets", params={**BOTH, "access": "none"})) == [KELP, OCEAN, STREAM, FOREST, WILLOW]
    assert counts(client.get("/api/datasets", params=BOTH), "access") == {"open": 3, "restricted": 1, "none": 5}


def test_ticking_every_access_option_gives_every_dataset_and_none_ticked_filters_nothing(client):
    """With no access value the filter does nothing; with all three it keeps every dataset."""
    everything = client.get("/api/datasets", params=BOTH).json()["total"]
    all_three = client.get("/api/datasets", params={**BOTH, "access": ["open", "restricted", "none"]}).json()
    assert everything == all_three["total"] == 9
    assert client.get("/api/datasets", params={**BOTH, "access": "none"}).json()["filters"]["access"] == ["none"]
    assert client.get("/api/datasets", params={"access": "unknown"}).status_code == 400


def test_dataone_access_values_are_one_function_to_fill(settings, monkeypatch):
    """Giving DataONE datasets an access value later only takes dataone_access_values."""
    monkeypatch.setattr(api.datasets, "dataone_access_values", lambda: {KELP: "restricted", WILLOW: "open"})
    with TestClient(create_app(settings)) as filled:
        assert ids(filled.get("/api/datasets", params={**BOTH, "access": "restricted"})) == [GOLDEN, KELP]
        assert WILLOW in ids(filled.get("/api/datasets", params={**BOTH, "access": "open"}))
    monkeypatch.setattr(api.datasets, "dataone_access_values", lambda: {KELP: "maybe"})
    with pytest.raises(DataFilesError, match="DataONE access values must be one of"):
        with TestClient(create_app(settings)):
            pass


def test_the_catalogue_filter_counts_a_repository_of_both_catalogues_once(client):
    """DataONE's Dryad is counted under Lunaris's datadryad.org, named Dryad; a DataONE-only repository has its
    own option."""
    response = client.get("/api/datasets", params={**BOTH, "catalogue": "datadryad.org"})
    assert ids(response) == [GOLDEN, WILLOW]
    names = {o["value"]: (o["name"], o["count"]) for o in response.json()["options"]["catalogue"]}
    assert names["datadryad.org"] == ("Dryad", 2) and names["EDI"] == ("Environmental Data Initiative", 1)
    assert "DRYAD" not in names


def test_published_years_never_use_added_to_dataone(client):
    """A DataONE record with no issued date is left out of a year range, even with added_to_dataone."""
    assert WILLOW not in ids(client.get("/api/datasets", params={**BOTH, "year_from": 2021, "year_to": 2021}))


def test_a_dataone_dataset_in_bc_data_counts_on_the_species_card(tmp_path):
    """A DataONE dataset linked to a species counts on its card like a Lunaris one."""
    sql = f"SELECT * REPLACE (CASE WHEN id = '{WILLOW}' THEN 'bc_data' ELSE frontend_group END AS frontend_group) " \
          f"FROM ({DATASETS_SQL})"
    write_test_data(tmp_path, datasets_sql=sql)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as moved:
        assert moved.get("/api/species/BBBB").json()["mentioned_in_datasets"]["count"] == 2
        assert ids(moved.get("/api/datasets", params={"species": "BBBB"})) == [FOREST, WILLOW]


# --- Start-up checks on the DataONE parts --------------------------------------------------------

@pytest.mark.parametrize("sql, match", [
    (f"SELECT * REPLACE (CASE WHEN id = '{KELP}' THEN 'GBIF' ELSE catalogue END AS catalogue) FROM ({DATASETS_SQL})",
     "catalogue value.*GBIF"),
    (f"SELECT * REPLACE (CASE WHEN id = '{KELP}' THEN 'web' ELSE link_type END AS link_type) FROM ({DATASETS_SQL})",
     "link_type value.*web"),
    (f"SELECT * REPLACE ([{{'id': 'x:1', 'source': 's', 'source_name': 'S', 'link': 'https://x.org', "
     f"'link_type': 'page', 'catalogue': 'Lunaris'}}] AS other_copies) FROM ({DATASETS_SQL})",
     "other copies have no id or source, or a catalogue or link type the API does not know: x:1"),
    (f"SELECT * REPLACE (list_transform(other_copies, c -> {{'id': c.id, 'source': c.source, "
     f"'source_name': c.source_name, 'link': c.link}}) AS other_copies) FROM ({DATASETS_SQL})",
     "other_copies entries have no link_type, catalogue"),
])
def test_dataone_values_the_api_does_not_know_are_refused(tmp_path, sql, match):
    """An unknown catalogue or link type, or a copy without the new fields, stops the API."""
    refused(tmp_path, sql, match)


@pytest.mark.parametrize("info, match", [
    ({"catalogues": {"Lunaris": {"harvest_date": "2026-10-20"}}}, "no harvest_date .* for DataONE"),
    ({"catalogues": {"Lunaris": {"harvest_date": "20 October 2026"}, "DataONE": {"harvest_date": "2026-11-18"}}},
     "no harvest_date .* for Lunaris"),
])
def test_datasets_info_needs_both_harvest_dates(tmp_path, info, match):
    """datasets_info.json must give each catalogue's harvest date as YYYY-MM-DD."""
    write_test_data(tmp_path, datasets_info=info)
    with pytest.raises(DataFilesError, match=match):
        open_data(Settings(data_dir=tmp_path))
    write_test_data(tmp_path)
    (tmp_path / "datasets_info.json").unlink()
    with pytest.raises(DataFilesError, match="datasets_info.json is missing"):
        open_data(Settings(data_dir=tmp_path))
    assert DATASETS_INFO["catalogues"]["DataONE"]["harvest_date"] == "2026-11-18"


def test_a_repository_given_two_names_is_refused(settings, tmp_path, monkeypatch):
    """Two sources counted under one repository must share its name, or the API does not start."""
    path = tmp_path / "repositories.csv"
    path.write_text("catalogue,source,repository,repository_name,note\n"
                    "DataONE,DRYAD,datadryad.org,Dryad Digital Repository,\n", encoding="utf-8")
    monkeypatch.setattr(api.datasets, "REPOSITORIES_FILE", path)
    with pytest.raises(DataFilesError, match="repository datadryad.org has more than one name"):
        with TestClient(create_app(settings)):
            pass


def test_the_real_repository_list_reads():
    """The repository list in git has its columns, and maps DataONE's Dryad, PANGAEA and Borealis."""
    rows = {(r["catalogue"], r["source"]): r for r in api.datasets.read_repositories()}
    assert rows[("DataONE", "DRYAD")]["repository"] == "datadryad.org"
    assert rows[("DataONE", "PANGAEA")]["repository"] == "pangaea.de"
    assert rows[("DataONE", "BOREALIS")]["repository_name"] == rows[("Lunaris", "borealisdata.ca")]["repository_name"]
