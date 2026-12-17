"""What it does: Writes a tiny made-up copy of the API's eight data files to a
  temporary folder and gives tests an API client on it (fixtures data_dir,
  settings, client); points every test at an empty licence hand-decided list.
Used by: test_area.py, test_area_multi.py, test_area_species.py, test_cells.py,
  test_dataset_licences.py, test_dataset_species_links.py, test_datasets.py,
  test_export.py, test_hexes.py, test_meta.py, test_native_land.py,
  test_overview.py, test_rank_search.py, test_ranks.py, test_reserves.py,
  test_search.py, test_species.py, test_species_list.py, test_startup_checks.py
  (and pytest itself, for the empty licence list in every test)

conftest.py

Shared test set-up: writes a tiny copy of the API's eight data files into a
temporary folder, so the tests never need the real (large, uncommitted)
data.

The test data:
    species AAAA  Turdus migratorius, 5 records (2 of them with no year),
                  with a BCSEE status
    species BBBB  Salix scouleriana, 3 records at one point, with old key
                  OLD1 merged into it, no image, not in the BCSEE file
    species CCCC  Bombus (Pyrobombus) vosnesenskii, a name with a
                  subgenus; its image has no creator, so it is not shown
    species DDDD  Carex test, with an ND-licensed image from a site other
                  than iNaturalist
    BCSEE row ZZZZ  a status for a species with no records in BC, so no
                    card (it must not be counted)
    Lunaris datasets (LUNARIS_SQL; DATASETS_SQL is these and the DataONE ones)
        oai:catalogue.data.gov.bc.ca:eagle-nests
                    bc_data, bc_only, "eagle" in the title, a box (BC's
                    rectangle), issued 2020, a licence and open access;
                    another copy oai:open.canada.ca:eagle-copy
        oai:catalogue.hakai.org:salmon
                    bc_data, canada_incl_bc, "eagles" in the abstract, a
                    point, issued 2022, restricted access; a DataONE record
                    is another copy of it (sha256:salmon-copy, linked to its
                    DataONE page)
        oai:catalogue.data.gov.bc.ca:forest-plots
                    bc_data, bc_and_outside_canada, "Eagle habitat" as a
                    subject, no location, no issued date, no rights entry
        oai:canwin-datahub.ad.umanitoba.ca:beagle
                    pending, all_canada, "Beagle" (not eagle) in the title,
                    a looked-up place, issued 2019, open access
        oai:datadryad.org:doi:10.5061/dryad.golden
                    pending, global, "eagle" in the title, an id with a
                    slash, issued 2021, open access
    DataONE datasets (DATAONE_SQL), all pending, none mappable, none with
    an access value
        sha256:kelp   "Kelp canopy surveys", issued 2018, a link to the
                    source's page (url), text repaired, 2 boxes not listed,
                    another DataONE copy (lod:kelp-old); its hidden columns
                    (title_harvested, access_restricted, ...) are filled
        https://pasta.lternet.edu/package/metadata/eml/edi/1014/1
                    an id with "//", no issued date, linked to its DataONE
                    page (dataone_page)
        {0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}
                    an id with braces (NCEI), issued 2010
        sha256:willow  Dryad (counted with Lunaris's datadryad.org in the
                    Catalogue filter), no issued date but added to DataONE
                    on 2021-03-02, a DOI link, "Salix scouleriana" linked
                    to BBBB
    Only datasets with a location are mappable.
    Links between datasets and species (LINKS_SQL)
        AAAA (Turdus migratorius, "American Robin")
                    eagle-nests ("Turdus migratorius" and "T.
                    migratorius"), salmon ("american robins", from the
                    hand-checked list), golden (pending): 2 bc_data
                    datasets, 3 in all
        BBBB (Salix scouleriana, no English name)
                    forest-plots ("Scouler's willow"), golden (pending)
        CCCC, DDDD  no datasets
        Names that do not link: "bald eagle" (eagle-nests), "salmon"
        (salmon), "golden eagle" (golden).
    The source check (SOURCE_CHECKS_SQL)
        eagle-nests  open, as the record says; its licence agrees
        salmon       open (the record says restricted), with a licence
                     the record does not have
        forest-plots no longer on the catalogue; access not checked
        golden       downloadable by government users only (the record says
                     open), so restricted for the Access filter
        beagle       not checked

BCSEE_WITH_NO_STATUS_SQL is the BCSEE file as it would be if it also
listed species whose BCSEE entries have no shown status: it adds CCCC,
Not Reviewed.
"""

import json

import duckdb
import pytest
from fastapi.testclient import TestClient

import api.dataset_licences
from api.main import create_app
from api.settings import Settings

# The card table. Every column the API reads is here, with the types the
# pipeline writes.
CARD_SQL = """
    -- Written as 49.1, the coordinates would be DECIMAL; the real file has
    -- DOUBLE.
    SELECT * REPLACE (min_lat::DOUBLE AS min_lat, max_lat::DOUBLE AS max_lat,
                      min_lon::DOUBLE AS min_lon, max_lon::DOUBLE AS max_lon),
           -- No card has a merged key under another name; tests that need
           -- one replace this column.
           NULL::STRUCT("key" VARCHAR, name VARCHAR, authorship VARCHAR)[] AS merged_names
    FROM (VALUES
        ('AAAA', 'Turdus migratorius Linnaeus, 1766', 'Turdus migratorius',
         'Linnaeus, 1766', 'Catalogue of Life, via GBIF',
         'COL26.6 XR (ChecklistBank 315557)', 'Turdus migratorius',
         'Animalia', 'Chordata', 'Aves', 'Passeriformes', 'Turdidae', 'Turdus',
         5::BIGINT, 2::BIGINT, 2020, 2020, 1, 49.1, 49.2, -123.2, -123.1,
         'https://inaturalist-open-data.s3.amazonaws.com/photos/1/original.jpg',
         'https://www.inaturalist.org/photos/1', 'A. Person', 'A. Person',
         'CC_BY_4_0', 2, 'test', 'AAAA',
         [{'datasetkey': 'd1', 'title': 'Test dataset', 'records': 5::BIGINT}],
         NULL::VARCHAR[], 0::BIGINT),
        ('BBBB', 'Salix scouleriana Barratt ex Hook.', 'Salix scouleriana',
         'Barratt ex Hook.', 'Catalogue of Life, via GBIF',
         'COL26.6 XR (ChecklistBank 315557)', 'Salix scouleriana',
         'Plantae', 'Tracheophyta', 'Magnoliopsida', 'Malpighiales', 'Salicaceae',
         'Salix', 3::BIGINT, 0::BIGINT, 2019, 2019, 1, 50.0, 50.0, -122.0, -122.0,
         NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
         [{'datasetkey': 'd1', 'title': 'Test dataset', 'records': 3::BIGINT}],
         ['OLD1'], 1::BIGINT),
        ('CCCC', 'Bombus (Pyrobombus) vosnesenskii Radoszkowski, 1862',
         'Bombus (Pyrobombus) vosnesenskii', 'Radoszkowski, 1862',
         'Catalogue of Life, via GBIF', 'COL26.6 XR (ChecklistBank 315557)',
         'Bombus vosnesenskii', 'Animalia', 'Arthropoda', 'Insecta',
         'Hymenoptera', 'Apidae', 'Bombus', 1::BIGINT, 0::BIGINT, 2021, 2021, 1,
         49.3, 49.3, -123.0, -123.0,
         'https://caos.boldsystems.org/api/objects/x.jpg', 'https://portal.boldsystems.org/record/X',
         NULL, NULL, 'CC_BY_NC_SA_4_0', 6, 'media', 'CCCC',
         [{'datasetkey': 'd1', 'title': 'Test dataset', 'records': 1::BIGINT}],
         NULL::VARCHAR[], 0::BIGINT),
        ('DDDD', 'Carex test L.', 'Carex test', 'L.',
         'Catalogue of Life, via GBIF', 'COL26.6 XR (ChecklistBank 315557)',
         'Carex test', 'Plantae', 'Tracheophyta', 'Liliopsida', 'Poales',
         'Cyperaceae', 'Carex', 1::BIGINT, 0::BIGINT, 2018, 2018, 1,
         54.0, 54.0, -128.0, -128.0,
         'https://images.example.org/carex/original.jpg', 'https://herbarium.example.org/specimen/9',
         'B. Collector', 'Example Herbarium', 'CC_BY_NC_ND_4_0', 7, 'media', 'DDDD',
         [{'datasetkey': 'd2', 'title': 'Herbarium', 'records': 1::BIGINT}],
         NULL::VARCHAR[], 0::BIGINT)
    ) AS t(specieskey, scientificname, col_name, col_authorship, name_source,
           col_release, species, kingdom, phylum, class, "order", family, genus,
           record_count, records_no_year, first_year, last_year, n_datasets,
           min_lat, max_lat, min_lon, max_lon,
           image_identifier, image_references, image_creator, image_rightsholder,
           image_license_code, image_license_rank, image_license_source,
           image_specieskey, top_datasets, merged_keys, merged_record_count)
"""

# Records per species, year and hexagon: 10 records, 2 with no year.
HEX_SQL = """
    SELECT * FROM (VALUES
        ('AAAA', 2020, '842800bffffffff', '852800b3fffffff', '862800b37ffffff',
         '872800b30ffffff', 3::BIGINT),
        ('AAAA', NULL, '842800bffffffff', '852800b3fffffff', '862800b37ffffff',
         '872800b30ffffff', 2::BIGINT),
        ('BBBB', 2019, '8428c9bffffffff', '8528c9b7fffffff', '8628c9b47ffffff',
         '8728c9b40ffffff', 3::BIGINT),
        ('CCCC', 2021, '842800bffffffff', '852800b3fffffff', '862800b37ffffff',
         '872800b30ffffff', 1::BIGINT),
        ('DDDD', 2018, '8428c9bffffffff', '8528c9b7fffffff', '8628c9b47ffffff',
         '8728c9b40ffffff', 1::BIGINT)
    ) AS t(specieskey, year, h3_r4, h3_r5, h3_r6, h3_r7, occurrences)
"""

# BCSEE statuses: one for a species with a card, one for a species without.
BCSEE_SQL = """
    SELECT * FROM (VALUES
        ('AAAA', 'Turdus migratorius', 'Yellow: Turdus migratorius [American Robin]',
         false, false, ['Yellow'], ['ABPBJ20170'],
         [{'status': 'Yellow', 'scientific_label': 'Turdus migratorius',
           'name_source': 'GBIF', 'common_label': 'American Robin',
           'is_species_level': true, 'is_gbif_synonym': false,
           'matched_species_keys': ['AAAA'], 'element_codes': ['ABPBJ20170']}],
         ['AAAA'], 'BC Species and Ecosystems Explorer (BCSEE)',
         '2026-05-05', '2026-09-26'),
        ('ZZZZ', 'Nowhere inbc', 'Red: Nowhere inbc [Absent Thing]',
         false, false, ['Red'], ['XXXXX00000'],
         [{'status': 'Red', 'scientific_label': 'Nowhere inbc',
           'name_source': 'GBIF', 'common_label': 'Absent Thing',
           'is_species_level': true, 'is_gbif_synonym': false,
           'matched_species_keys': ['ZZZZ'], 'element_codes': ['XXXXX00000']}],
         ['ZZZZ'], 'BC Species and Ecosystems Explorer (BCSEE)',
         '2026-05-05', '2026-09-26')
    ) AS t(gbif_species_key, species_name, status_display, has_multiple,
           has_separate_bcsee_species, statuses, element_codes, entries,
           matched_species_keys, status_source, status_source_date,
           status_pulled_on)
"""

# The BCSEE file as it would be if it also listed species with no shown
# status: CCCC is in BCSEE, but only as Not Reviewed.
BCSEE_WITH_NO_STATUS_SQL = f"""
    {BCSEE_SQL}
    UNION ALL
    SELECT 'CCCC', 'Bombus vosnesenskii', 'Not Reviewed: Bombus vosnesenskii',
           false, false, []::VARCHAR[], ['IIHYM24000'],
           [{{'status': 'Not Reviewed', 'scientific_label': 'Bombus vosnesenskii',
              'name_source': 'GBIF', 'common_label': 'Yellow-faced Bumble Bee',
              'is_species_level': true, 'is_gbif_synonym': false,
              'matched_species_keys': ['CCCC'], 'element_codes': ['IIHYM24000']}}],
           ['CCCC'], 'BC Species and Ecosystems Explorer (BCSEE)',
           '2026-05-05', '2026-09-26'
"""

# The types of the Lunaris datasets' nested columns, as the export writes them.
BOX_TYPE = "STRUCT(w DOUBLE, e DOUBLE, s DOUBLE, n DOUBLE)"
POINT_TYPE = "STRUCT(lat DOUBLE, lon DOUBLE)"
CANDIDATE_FIELDS = ("geonames_id BIGINT, geonames_name VARCHAR, feature_class VARCHAR, "
                    "feature_code VARCHAR, country_code VARCHAR, admin1_name VARCHAR, latitude DOUBLE, "
                    "longitude DOUBLE, kind VARCHAR")
PLACE_TYPE = (f"STRUCT(name VARCHAR, as_written VARCHAR, role VARCHAR, looked_up VARCHAR, "
              f"category VARCHAR, {CANDIDATE_FIELDS}, any_candidate_in_bc BOOLEAN, choice VARCHAR, "
              f"large_area BOOLEAN, top_candidate STRUCT({CANDIDATE_FIELDS}))")
COPY_TYPE = ("STRUCT(id VARCHAR, source VARCHAR, source_name VARCHAR, link VARCHAR, link_type VARCHAR, "
             "catalogue VARCHAR)")
LICENCE_TYPE = "STRUCT(name VARCHAR, uri VARCHAR)"

# The columns of datasets.parquet that only DataONE rows fill, null on the
# Lunaris rows, with the types build_api_datasets.py writes: the ones the API
# returns, then the ones it leaves out.
LUNARIS_NULLS = f"""
    'Lunaris' AS catalogue, NULL::VARCHAR AS added_to_dataone, NULL::BOOLEAN AS text_repaired,
    NULL::VARCHAR AS licence_class, NULL::BIGINT AS boxes_not_listed,
    NULL::{"STRUCT(w DOUBLE, e DOUBLE, s DOUBLE, n DOUBLE)"} AS boxes_not_listed_extent,
    NULL::VARCHAR AS title_harvested, NULL::VARCHAR AS abstract_harvested, NULL::BOOLEAN AS markup_cleaned,
    NULL::VARCHAR AS copy_rule, NULL::BOOLEAN AS access_restricted, NULL::VARCHAR AS access_restricted_source
"""

# The Lunaris datasets (see the top of this file). Every column the API
# reads is here, with the types the export writes.
LUNARIS_SQL = f"""
    SELECT id, title, abstract, subjects,
           CASE WHEN id LIKE '%eagle-nests' THEN ['SBOT Requests', ' Blackburn, Ian ', 'SBOT Requests']
                WHEN id LIKE '%forest-plots' THEN []::VARCHAR[]
                ELSE ['A. Researcher'] END AS creators,
           'A publisher' AS publisher, []::VARCHAR[] AS places,
           issued, source, source_name, link, link_type,
           CASE WHEN id LIKE '%eagle-nests'
                THEN [{{'name': 'Open Government Licence - British Columbia',
                        'uri': 'https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc'}},
                      {{'name': NULL, 'uri': 'info:eu-repo/semantics/openAccess'}}]::{LICENCE_TYPE}[]
                WHEN id LIKE '%salmon'
                THEN [{{'name': NULL, 'uri': 'info:eu-repo/semantics/restrictedAccess'}}]::{LICENCE_TYPE}[]
                WHEN id LIKE '%forest-plots' THEN []::{LICENCE_TYPE}[]
                ELSE [{{'name': NULL, 'uri': 'info:eu-repo/semantics/openAccess'}}]::{LICENCE_TYPE}[]
                END AS licences,
           final_class, frontend_group, location_type, location_source,
           CASE WHEN location_type = 'box'
                THEN [{{'w': -139.5, 'e': -113.5, 's': 48.0, 'n': 60.0}}]::{BOX_TYPE}[]
                ELSE []::{BOX_TYPE}[] END AS boxes,
           CASE WHEN location_type = 'point'
                THEN [{{'lat': 51.6, 'lon': -128.1}}]::{POINT_TYPE}[]
                ELSE []::{POINT_TYPE}[] END AS points,
           CASE WHEN location_type = 'looked_up_place'
                THEN [{{'name': 'Winnipeg', 'as_written': 'Winnipeg', 'role': 'study_location',
                        'looked_up': 'Winnipeg', 'category': 'outside_bc_only',
                        'geonames_id': 6183235, 'geonames_name': 'Winnipeg', 'feature_class': 'P',
                        'feature_code': 'PPLA', 'country_code': 'CA', 'admin1_name': 'Manitoba',
                        'latitude': 49.88, 'longitude': -97.15, 'kind': 'outside_bc',
                        'any_candidate_in_bc': false, 'choice': 'top', 'large_area': false,
                        'top_candidate': {{'geonames_id': 6183235, 'geonames_name': 'Winnipeg',
                                           'feature_class': 'P', 'feature_code': 'PPLA',
                                           'country_code': 'CA', 'admin1_name': 'Manitoba',
                                           'latitude': 49.88, 'longitude': -97.15,
                                           'kind': 'outside_bc'}}}}]::{PLACE_TYPE}[]
                ELSE []::{PLACE_TYPE}[] END AS looked_up_places,
           false AS box_swapped, false AS box_zero_width, false AS box_most_of_world,
           location_type = 'box' AS box_matches_bc_rectangle, false AS box_matches_canada_extent,
           CASE WHEN location_type = 'box' THEN [191]::BIGINT[] ELSE []::BIGINT[] END AS box_shared_by,
           location_type <> 'none' AS mappable,
           organisms AS organisms_4b, organisms AS organisms_35b,
           organism_level AS organism_level_4b, organism_level AS organism_level_35b,
           organisms, organism_level,
           CASE WHEN id LIKE '%eagle-nests' OR id LIKE '%salmon' THEN 2 ELSE 1 END::BIGINT AS copy_count,
           CASE WHEN id LIKE '%eagle-nests'
                THEN [{{'id': 'oai:open.canada.ca:eagle-copy', 'source': 'open.canada.ca',
                        'source_name': 'Open Government Portal (Government of Canada)',
                        'link': 'https://open.canada.ca/data/en/dataset/eagle-copy', 'link_type': 'url',
                        'catalogue': 'Lunaris'}}]::{COPY_TYPE}[]
                WHEN id LIKE '%salmon'
                THEN [{{'id': 'sha256:salmon-copy', 'source': 'BOREALIS', 'source_name': 'Borealis',
                        'link': 'https://search.dataone.org/view/sha256%3Asalmon-copy',
                        'link_type': 'dataone_page', 'catalogue': 'DataONE'}}]::{COPY_TYPE}[]
                ELSE []::{COPY_TYPE}[] END AS other_copies,
           {LUNARIS_NULLS}
    FROM (VALUES
        ('oai:catalogue.data.gov.bc.ca:eagle-nests', 'Bald Eagle nest survey',
         'Nest locations of Haliaeetus leucocephalus on the coast.', ['Birds', 'Raptors'],
         '2020-05-01', 'catalogue.data.gov.bc.ca', 'BC Data Catalogue',
         'https://catalogue.data.gov.bc.ca/dataset/eagle-nests', 'url', 'bc_only', 'bc_data',
         'box', 'harvested', ['bald eagle', 'Haliaeetus leucocephalus'], 'species'),
        ('oai:catalogue.hakai.org:salmon', 'Salmon counts in Hakai Pass',
         'Counts of salmon, and of the eagles feeding on them.', []::VARCHAR[],
         '2022-07-15', 'catalogue.hakai.org', 'Hakai Institute', 'https://doi.org/10.1/salmon',
         'doi', 'canada_incl_bc', 'bc_data', 'point', 'harvested', ['salmon'], 'group'),
        ('oai:catalogue.data.gov.bc.ca:forest-plots', 'Forest plots',
         'Tree measurements in permanent plots.', ['Eagle habitat', 'Forests'],
         NULL, 'catalogue.data.gov.bc.ca', 'BC Data Catalogue',
         'https://catalogue.data.gov.bc.ca/dataset/forest-plots', 'url', 'bc_and_outside_canada',
         'bc_data', 'none', '', []::VARCHAR[], 'none'),
        ('oai:canwin-datahub.ad.umanitoba.ca:beagle', 'Beagle Channel water chemistry',
         'Water samples near Winnipeg.', []::VARCHAR[], '2019-01-01',
         'canwin-datahub.ad.umanitoba.ca', 'Canadian Watershed Information Network (CanWIN)',
         'https://canwin-datahub.ad.umanitoba.ca/data/dataset/beagle', 'url', 'all_canada',
         'pending', 'looked_up_place', 'our_geonames_lookup', []::VARCHAR[], 'none'),
        ('oai:datadryad.org:doi:10.5061/dryad.golden', 'Golden eagle tracking worldwide',
         'GPS tracks of Aquila chrysaetos.', ['Movement'], '2021-11-30', 'datadryad.org', 'Dryad',
         'https://doi.org/10.5061/dryad.golden', 'doi', 'global', 'pending', 'none', '',
         ['golden eagle', 'Aquila chrysaetos'], 'species')
    ) AS t(id, title, abstract, subjects, issued, source, source_name, link, link_type,
           final_class, frontend_group, location_type, location_source, organisms, organism_level)
"""

# The DataONE datasets (see the top of this file), with the columns of the
# Lunaris rows and the DataONE ones.
DATAONE_SQL = f"""
    SELECT id, title, abstract, subjects, creators, NULL::VARCHAR AS publisher, places, issued, source,
           source_name, link, link_type, licences, final_class, 'pending' AS frontend_group,
           'none' AS location_type, '' AS location_source, []::{BOX_TYPE}[] AS boxes,
           []::{POINT_TYPE}[] AS points, []::{PLACE_TYPE}[] AS looked_up_places,
           false AS box_swapped, false AS box_zero_width, false AS box_most_of_world,
           false AS box_matches_bc_rectangle, false AS box_matches_canada_extent, []::BIGINT[] AS box_shared_by,
           false AS mappable, organisms AS organisms_4b, organisms AS organisms_35b,
           organism_level AS organism_level_4b, organism_level AS organism_level_35b, organisms, organism_level,
           (1 + len(other_copies))::BIGINT AS copy_count, other_copies,
           'DataONE' AS catalogue, added_to_dataone, text_repaired, licence_class, boxes_not_listed,
           boxes_not_listed_extent, title || '@en' AS title_harvested, abstract AS abstract_harvested,
           text_repaired AS markup_cleaned, '' AS copy_rule, access_restricted,
           CASE WHEN access_restricted THEN 'our_reading' ELSE '' END AS access_restricted_source
    FROM (VALUES
        ('sha256:kelp', 'Kelp canopy surveys in Barkley Sound', 'Canopy area of Macrocystis pyrifera.',
         ['Kelp', 'Canopy'], ['K. Diver'], ['Barkley Sound'], '2018-06-01', 'BCODMO',
         'Biological and Chemical Oceanography Data Management Office (BCO-DMO)',
         'http://lod.bco-dmo.org/id/dataset/1', 'url',
         [{{'name': NULL, 'uri': 'https://creativecommons.org/licenses/by/4.0/'}}]::{LICENCE_TYPE}[], 'global',
         ['kelp'], 'group',
         [{{'id': 'lod:kelp-old', 'source': 'BCODMO',
            'source_name': 'Biological and Chemical Oceanography Data Management Office (BCO-DMO)',
            'link': 'https://search.dataone.org/view/lod%3Akelp-old', 'link_type': 'dataone_page',
            'catalogue': 'DataONE'}}]::{COPY_TYPE}[],
         NULL, true, 'CC BY 4.0', 2::BIGINT, {{'w': -150.0, 'e': -119.0, 's': 34.0, 'n': 61.0}}::{BOX_TYPE}, true),
        ('https://pasta.lternet.edu/package/metadata/eml/edi/1014/1', 'Stream invertebrates of the Fraser basin',
         'Benthic invertebrate counts.', []::VARCHAR[], ['L. Stream'], []::VARCHAR[], '', 'EDI',
         'Environmental Data Initiative',
         'https://search.dataone.org/view/https%3A%2F%2Fpasta.lternet.edu%2Fpackage%2Fmetadata%2Feml%2Fedi%2F1014%2F1',
         'dataone_page', []::{LICENCE_TYPE}[], 'all_canada', ['mayflies'], 'group', []::{COPY_TYPE}[],
         NULL, false, 'none', 0::BIGINT, NULL::{BOX_TYPE}, false),
        ('{{0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}}', 'Ocean temperature profiles off Vancouver Island',
         'Temperature and salinity casts.', ['Oceanography'], ['NOAA'], []::VARCHAR[], '2010-03-03', 'NCEI',
         'NOAA NCEI Environmental Data Archive', 'https://www.ncei.noaa.gov/archive/accession/0000001', 'url',
         []::{LICENCE_TYPE}[], 'global', []::VARCHAR[], 'none', []::{COPY_TYPE}[],
         NULL, false, 'none', 0::BIGINT, NULL::{BOX_TYPE}, false),
        ('sha256:willow', 'Willow leaf traits', 'Leaf traits of Salix scouleriana.', ['Leaves'], ['W. Botanist'],
         []::VARCHAR[], '', 'DRYAD', 'Dryad Digital Repository', 'https://doi.org/10.5061/dryad.willow', 'doi',
         [{{'name': 'CC0 1.0 Universal (CC0 1.0) Public Domain Dedication', 'uri': NULL}}]::{LICENCE_TYPE}[],
         'global', ['Salix scouleriana'], 'species', []::{COPY_TYPE}[],
         '2021-03-02', false, 'CC0', 0::BIGINT, NULL::{BOX_TYPE}, false)
    ) AS t(id, title, abstract, subjects, creators, places, issued, source, source_name, link, link_type, licences,
           final_class, organisms, organism_level, other_copies, added_to_dataone, text_repaired, licence_class,
           boxes_not_listed, boxes_not_listed_extent, access_restricted)
"""

# Every dataset of the test data: the Lunaris ones, then the DataONE ones.
DATASETS_SQL = f"{LUNARIS_SQL} UNION ALL BY NAME {DATAONE_SQL}"

# Each catalogue's harvest date (datasets_info.json).
DATASETS_INFO = {"catalogues": {"Lunaris": {"harvest_date": "2026-10-20", "datasets": 5},
                                "DataONE": {"harvest_date": "2026-11-18", "datasets": 4,
                                            "copies_of_lunaris_datasets": 1}}}

# The links between datasets and species (see the top of this file), with
# the types the export writes.
LINKS_SQL = """
    SELECT dataset_id, position::BIGINT AS position, name_as_written, match_status, specieskey,
           matched_name, matched_field
    FROM (VALUES
        ('oai:catalogue.data.gov.bc.ca:eagle-nests', 0, 'bald eagle', 'unmatched', NULL, NULL, NULL),
        ('oai:catalogue.data.gov.bc.ca:eagle-nests', 1, 'Turdus migratorius', 'scientific', 'AAAA',
         'Turdus migratorius', 'col_name'),
        ('oai:catalogue.data.gov.bc.ca:eagle-nests', 2, 'T. migratorius', 'expanded_abbreviation', 'AAAA',
         'Turdus migratorius', 'col_name'),
        ('oai:catalogue.hakai.org:salmon', 0, 'american robins', 'manual', 'AAAA', 'Turdus migratorius',
         'manual'),
        ('oai:catalogue.hakai.org:salmon', 1, 'salmon', 'group_word', NULL, NULL, NULL),
        ('oai:catalogue.data.gov.bc.ca:forest-plots', 0, 'Scouler''s willow', 'common', 'BBBB',
         'Scouler''s Willow', 'bcsee_entry_english_name'),
        ('oai:datadryad.org:doi:10.5061/dryad.golden', 0, 'golden eagle', 'unmatched', NULL, NULL, NULL),
        ('oai:datadryad.org:doi:10.5061/dryad.golden', 1, 'Turdus migratorius', 'scientific', 'AAAA',
         'Turdus migratorius', 'col_name'),
        ('oai:datadryad.org:doi:10.5061/dryad.golden', 2, 'Salix scouleriana', 'scientific', 'BBBB',
         'Salix scouleriana', 'col_name'),
        ('sha256:kelp', 0, 'kelp', 'group_word', NULL, NULL, NULL),
        ('sha256:willow', 0, 'Salix scouleriana', 'scientific', 'BBBB', 'Salix scouleriana', 'col_name')
    ) AS t(dataset_id, position, name_as_written, match_status, specieskey, matched_name, matched_field)
"""

# What the source check found (see the top of this file), with the types the
# export writes.
SOURCE_CHECKS_SQL = f"""
    SELECT dataset_id, catalogue_checked, '2026-11-02' AS checked_on, 'source API' AS checked_how, access,
           NULL::VARCHAR AS access_until, access_note, access_matches_record,
           CASE WHEN dataset_id LIKE '%salmon'
                THEN [{{'name': 'CC-BY 4.0', 'uri': 'https://creativecommons.org/licenses/by/4.0/'}}]::{LICENCE_TYPE}[]
                WHEN dataset_id LIKE '%eagle-nests'
                THEN [{{'name': 'Open Government Licence - British Columbia', 'uri': NULL}}]::{LICENCE_TYPE}[]
                ELSE NULL::{LICENCE_TYPE}[] END AS licences,
           removed
    FROM (VALUES
        ('oai:catalogue.data.gov.bc.ca:eagle-nests', 'BC Data Catalogue', 'open', 'download_audience Public',
         true, false),
        ('oai:catalogue.hakai.org:salmon', 'Hakai Institute', 'open', NULL, false, false),
        ('oai:catalogue.data.gov.bc.ca:forest-plots', 'BC Data Catalogue', NULL, NULL, NULL, true),
        ('oai:datadryad.org:doi:10.5061/dryad.golden', 'Dryad', 'government_only', NULL, false, false)
    ) AS t(dataset_id, catalogue_checked, access, access_note, access_matches_record, removed)
"""

DOWNLOAD_INFO = {
    "download_key": "0000000-000000000000000",
    "doi": "10.15468/dl.test",
    "doi_url": "https://doi.org/10.15468/dl.test",
    "doi_source": "gbif_download_api",
    "date": "2026-10-04T03:10:39Z",
}


def write_parquet(query, path):
    """Write the rows of a SQL query to a parquet file."""
    con = duckdb.connect()
    con.execute(f"COPY ({query}) TO '{path}' (FORMAT PARQUET)")
    con.close()


def write_test_data(folder, card_sql=CARD_SQL, hex_sql=HEX_SQL, bcsee_sql=BCSEE_SQL,
                    download_info=DOWNLOAD_INFO, datasets_sql=DATASETS_SQL, links_sql=LINKS_SQL,
                    source_checks_sql=SOURCE_CHECKS_SQL, datasets_info=DATASETS_INFO):
    """Write the eight data files into folder and return folder. A test can
    pass its own version of any one of them to try a broken file."""
    write_parquet(card_sql, folder / "species_card_gbif.parquet")
    write_parquet(datasets_sql, folder / "datasets.parquet")
    with open(folder / "datasets_info.json", "w", encoding="utf-8") as handle:
        json.dump(datasets_info, handle)
    write_parquet(links_sql, folder / "dataset_species_links.parquet")
    write_parquet(source_checks_sql, folder / "dataset_source_checks.parquet")
    write_parquet(hex_sql, folder / "species_hex.parquet")
    write_parquet(bcsee_sql, folder / "bcsee_status_by_gbif_species.parquet")
    with open(folder / "download_info.json", "w", encoding="utf-8") as handle:
        json.dump(download_info, handle)
    return folder


def write_licence_decisions(path, rows=()):
    """Write a licence hand-decided list (the columns of
    api/licence_hand_decisions.csv) to path, with the rows given as
    (dataset_id, title, reason, decided_by), and return path."""
    lines = [",".join(api.dataset_licences.HAND_DECISION_COLUMNS)]
    lines += [",".join('"' + value.replace('"', '""') + '"' for value in row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def no_licence_decisions(tmp_path_factory, monkeypatch):
    """Point the API at an empty licence hand-decided list, since the real
    one (api/licence_hand_decisions.csv) names datasets the test data does
    not have. A test that needs a list writes its own and points
    api.dataset_licences.HAND_DECISIONS_FILE at it."""
    empty = write_licence_decisions(tmp_path_factory.mktemp("licence_decisions") / "none.csv")
    monkeypatch.setattr(api.dataset_licences, "HAND_DECISIONS_FILE", empty)
    return empty


@pytest.fixture
def data_dir(tmp_path):
    """A temporary folder holding the test data files."""
    return write_test_data(tmp_path)


@pytest.fixture
def settings(data_dir):
    """Settings pointing at the test data, with the sensitive setting empty."""
    return Settings(data_dir=data_dir, sensitive_max_res=None)


@pytest.fixture
def client(settings):
    """A test client for the API on the test data. Using it in a with
    block runs the start-up, which opens the data."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
