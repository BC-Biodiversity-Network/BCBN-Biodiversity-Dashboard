# Lunaris source check

The check of each shown Lunaris dataset against its original catalogue
(access, embargo, licence, link, still there, title, date), done on 2 and
3 November 2026. Step L10 (`../export_dataset_source_checks.py`) turns its
table and Lucia's hand checks into the site's
`data/api/dataset_source_checks.parquet`.

**About this copy (2026-12-17).** The scripts and this README were copied
from `lunaris_source_check_2026-11/` in Lucia's Results folder. The README
below is the original `README.txt`, word for word, except for paths: the
datasets file is now `backend/data/lunaris_export/lunaris_datasets.parquet`,
the run commands are given from `backend/`, and the contact in the
November User-Agent is left out. Changed in the scripts: each has the
pipeline header; the datasets file, the User-Agent, the hand checks and
the folders come from `lunaris_settings.py` (`--set`, `--help`); the
compare script writes to `--out` (it wrote next to itself) and stops
before writing over its files unless `--replace`. A new run sends the
project's `USER_AGENT`.

In git, in this folder:

| File | What it is |
|---|---|
| `source_check_common.py` | Shared code: the datasets, the requests each one needs, the cache, the helpers. |
| `source_check_fetch.py` | Asks the catalogues, DataCite and doi.org, and caches every raw answer. The only script here that sends web requests. |
| `source_check_compare.py` | Compares the cached answers with the harvest; writes `source_check_table.csv`, `not_checked.csv` (read by L10), and the lists and report. No requests. |
| `hand_check_2026-11-02.csv` | Lucia's hand checks (147 rows): the datasets the API check could not reach or read. Read by L10 and the compare script (`SOURCE_CHECK_HAND_FILE` in `lunaris_settings.py`). |
| `README_hand_check.txt` | Lucia's notes on the first 24 hand checks (2026-11-02). |

Still only in the Results folder (`RESULTS_DIR/SOURCE_CHECK_DIR`): the
November run's `source_check_table.csv` (3.7 MB, read by L10),
`not_checked.csv` (read by L10), `raw_cache/` (107 MB of raw answers),
`report.txt`, `report_details.txt`, the lists, the `followup_files_before_*`
and `stage2_files_before_followup` folders, and the one-off scripts
`source_check_canwin_ids.py`, `source_check_canwin_54.py` and
`source_check_alberta_parks.py` with what they wrote (CanWIN id shapes, and
the CanWIN-copy and Alberta-parks review tables behind filter 3 hand
decisions; a new source check does not need them).

A new source check (for a new harvest): give it a new folder, so the
November answers are not reused, and the new dates for L10:

    cd backend
    python pipeline/lunaris/source_check/source_check_fetch.py --set RESULTS_DIR=<folder> \
        --set SOURCE_CHECK_DIR=lunaris_source_check_YYYY-MM --site <host> --limit 3   # try one site first
    python pipeline/lunaris/source_check/source_check_fetch.py --set RESULTS_DIR=<folder> \
        --set SOURCE_CHECK_DIR=lunaris_source_check_YYYY-MM
    python pipeline/lunaris/source_check/source_check_compare.py --set RESULTS_DIR=<folder> \
        --set SOURCE_CHECK_DIR=lunaris_source_check_YYYY-MM

Then check the hand list (`pages_to_check_by_hand.txt`), add the new hand
checks to a new hand check file (`--set SOURCE_CHECK_HAND_FILE=...`), and
run L10 with the same `--set` values and `SOURCE_CHECK_DATE` /
`SOURCE_CHECK_HAND_DATE`.

## The original README.txt

```text
Lunaris source check, November 2026
====================================

What this is
------------
A check of the 3,610 Lunaris datasets the BCBN site shows (bc_data and
pending, from backend/data/lunaris_export/lunaris_datasets.parquet) against their
source catalogues, using each platform's own public API. For each dataset
it compares the harvested value with the source value for:
  access     who can download the data
  embargo    any embargo, and when it ends
  licence    the data licence
  link       whether the DOI or landing page link still works
  exists     whether the dataset is still there (not deleted, withdrawn,
             deaccessioned or made private)
  title      as a check that it is the same dataset
  date       the publication date, same reason
and gives a match / mismatch / unknown flag for each. DataCite (for every
DOI) is a second source, in its own columns.

Nothing on the website was changed. No data files were downloaded: only
metadata records and, for some landing pages, a HEAD request (headers
only, no page body).

Written: 2026-11-02 (rules written before the run; the run date is in
report.txt).


Files
-----
README.md                   this file
report.txt                  the short report, written from the results
report_details.txt          the counts by platform and field, and the
                            mismatches grouped by catalogue with up to 5
                            examples each (written by the compare script)
source_check_table.csv      one row per dataset (the columns are below)
not_checked.csv             every dataset that could not be checked, with
                            the reason
pages_to_check_by_hand.txt  the 24 datasets left for a check by hand
                            (Polar Data Catalogue, Abacus, cIRcle)
canwin_ids.txt              CanWIN follow-up, step 1: what the CanWIN ids
                            look like and which have an open.canada.ca
                            copy (our own data only)
canwin_not_found.txt        CanWIN follow-up, step 3: the CanWIN datasets
                            still not checked, with title and link,
                            grouped by what their ids look like
source_check_common.py      shared code: reading the datasets, the jobs,
                            the rules below
source_check_fetch.py       fetches the API answers (with the pace and
                            stop rules below) and caches each raw answer
source_check_compare.py     reads the cached answers and writes the table
                            and the report
source_check_canwin_ids.py  writes canwin_ids.txt (no web requests)
raw_cache/                  the raw API answers (see below)
stage2_files_before_followup/
                            the stage 2 files as they were before the
                            CanWIN follow-up, unchanged

The raw API answers are in raw_cache/: one JSON file per request (the
method, URL, time, status, final URL, content type, rate-limit headers
and body), in one folder per site, plus _fetch_log.txt (every fetch run)
and _stopped_sites.json. They were first cached in the scratchpad of the
Claude session that ran this and copied here unchanged after the CanWIN
follow-up. No credentials are in them: the requests used no key or
login.

To run again (from backend/, with the BCBN-Dashboard Python; <Results> is
the folder that holds lunaris_source_check_2026-11/):
    python pipeline/lunaris/source_check/source_check_fetch.py --set RESULTS_DIR=<Results>
    python pipeline/lunaris/source_check/source_check_compare.py --set RESULTS_DIR=<Results> --out <another folder>
    python <Results>/lunaris_source_check_2026-11/source_check_canwin_ids.py
The fetch step skips every request already in the cache, so with
raw_cache/ as it is it makes no request at all.


How requests are made
---------------------
- User-Agent on every request:
    BCBN-source-check/1.0 (BC Biodiversity Network, UBC; [email removed])
- One queue per site, one request at a time per site. At most 1 request
  per second per site; Zenodo and Dryad at most 1 every 2 seconds (their
  limits for users without an account).
- A 429 (too many requests): wait as long as the site asks (Retry-After)
  or 60 seconds, then go at half the speed. A third 429 stops that site.
- An error (5xx, timeout, connection refused): wait 10 seconds and halve
  the speed. Five errors in a row stop that site. A failed request is not
  retried in the same run.
- An answer that should be JSON but is not (for example a bot check page)
  counts as an error. If it happens on one of a site's first 3 requests,
  the site is stopped at once.
- CanWIN and CIOOS: package_show only, metadata only (no data files, no
  DataStore, no ERDDAP, no web pages, no HEAD requests). 3 datasets
  first; if any of those answers is a 403, a bot check, or anything that
  is not normal CKAN JSON, the site is stopped completely and every one
  of its datasets is listed as blocked. CIOOS is only ever asked on
  catalogue.cioos.ca; no other domain is used.
  Added after the 3-request trial, before the full run: CanWIN's 3 trial
  answers were normal CKAN JSON but all "Not found" (404) for ids taken
  from its own dataset links. So for CanWIN and CIOOS, if the first 20
  answers are all "Not found", the site is stopped and its datasets are
  listed as "not found by the API" rather than as deleted.
- FRDR and DataStream: DataCite and doi.org only. Nothing is ever sent to
  frdr-dfdr.ca or datastream.org.
- Polar Data Catalogue, Abacus and cIRcle: not checked (see
  pages_to_check_by_hand.txt).


What each platform is asked
---------------------------
Borealis (23 Dataverse collections)
  GET https://borealisdata.ca/api/datasets/:persistentId/versions/:latest-published
      ?persistentId=doi:<DOI>&includeDeaccessioned=true
Dryad
  GET https://datadryad.org/api/v2/datasets/<doi:DOI, URL-encoded>
Zenodo
  GET https://zenodo.org/api/records/<N>   (from 10.5281/zenodo.N)
PANGAEA
  GET https://doi.pangaea.de/<DOI>?format=metadata_datacite4
BC Data Catalogue, Open Canada, Hakai, CanWIN, CIOOS (CKAN)
  GET <catalogue>/api/3/action/package_show?id=<name or id from the link>
City of Vancouver (Opendatasoft)
  GET https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets/<id>
ArcGIS (14 city portals and Data MB)
  GET https://www.arcgis.com/sharing/rest/content/items/<item id>?f=json
DataCite (every DOI, second source; the only source for FRDR, DataStream)
  GET https://api.datacite.org/dois/<DOI>
doi.org (every DOI: does it still resolve)
  GET https://doi.org/api/handles/<DOI>
Landing pages (BC Data Catalogue, Open Canada, Hakai, City of Vancouver,
ArcGIS item pages): one HEAD request each, following redirects.


The harvested values
--------------------
From lunaris_datasets.parquet, as the site shows them:
  access    open or restricted, from the record's DataCite access code
            (info:eu-repo/semantics/openAccess or restrictedAccess; every
            shown record has exactly one)
  embargo   the harvest has no embargo field: only the access code
  licence   every rights entry that is not an access code, name and URI
            as harvested; a name that is exactly "None" with no URI is no
            licence, as on the site
  link      the link the site shows (a DOI or a landing page)
  title     the title as harvested
  date      the DataCite Issued date (YYYY-MM-DD), shown on the site as
            "Published"


Rules: access
-------------
Each source answer is put in one of these access values:
  open                 anyone can get the data
  some files locked    some files open, some need a login or a request
  restricted           the data need a login, a request or approval
  request only         the record says to ask for the data
  embargoed            under an embargo that has not ended
  not downloadable     the catalogue says the data cannot be downloaded
  no files             the record holds no data files
  withdrawn            deaccessioned, deleted or hidden
  unknown              the source does not say

Per platform:
  Borealis   withdrawn if the version is DEACCESSIONED; no files if the
             version lists no files; embargoed if any file has an
             embargo whose dateAvailable is after the run date (and all
             files are embargoed or restricted); some files locked if
             some files are restricted (or embargoed) and some are not;
             restricted if every file is restricted; otherwise open.
  Dryad      open for a published, public dataset (Dryad datasets are
             downloadable by anyone on its site); embargoed if
             curationStatus says Embargoed; withdrawn if it says
             Withdrawn; a 404 gives unknown (Dryad hides datasets that
             are not public).
  Zenodo     access_right open = open; embargoed = embargoed (with
             embargo_date); restricted = request only; closed =
             restricted.
  PANGAEA    from the DataCite rights entries in its metadata, as for
             DataCite below; otherwise unknown.
  BC Data Catalogue
             download_audience Public = open; Not downloadable = not
             downloadable; Government, Government and Business BCeID or
             Named users = restricted (login needed); anything else
             unknown.
  Open Canada
             restrictions "unrestricted" = open; any other value =
             restricted; missing = unknown.
  Hakai      no access field: request only if the description says the
             data must be requested ("request" together with "form" or
             "permission"); otherwise unknown.
  CanWIN, CIOOS
             any field whose name holds "access" or "embargo" is read:
             an embargo date after the run date = embargoed; an access
             value with "open" or "public" = open; with "restricted",
             "request" or "private" = restricted; otherwise unknown. The
             fields actually found are named in report.txt.
  City of Vancouver
             open if the dataset answers and data_visible is true;
             a 404 = withdrawn or not public (unknown access).
  ArcGIS     access "public" = open; "org", "shared" or "private" =
             restricted; an error answer = unknown (the item is gone or
             private).
  DataCite   (second source) an access entry in rightsList:
             openAccess = open; restrictedAccess, closedAccess or
             metadataOnlyAccess = restricted; embargoedAccess or a
             dateType Available after the run date = embargoed; none =
             unknown.

Flag:
  harvested open:       match if the source says open; mismatch for any
                        other value except unknown and withdrawn.
  harvested restricted: match if the source says some files locked,
                        restricted, request only, embargoed, not
                        downloadable or no files; mismatch if it says open.
  unknown or withdrawn source value: unknown (a withdrawn dataset shows
                        up under exists instead).


Rules: embargo
--------------
The source embargo is "none", "until <date>" (active), "ended <date>"
(the end date is before the run date) or "unknown" (the platform has no
embargo field: Dryad gives status only, the CKAN catalogues except
possibly CanWIN, Vancouver, ArcGIS).
Flag:
  match     an active embargo and the harvest says restricted; or no
            embargo and the harvest's access matches
  mismatch  an active embargo and the harvest says open; or an ended
            embargo, the data now open, and the harvest still says
            restricted
  unknown   the platform cannot say
  none      no embargo and nothing to compare (counted as match in the
            report)


Rules: licence
--------------
Both sides are first put in a licence family where possible:
  CC0, CC PDM (public domain mark), CC BY, CC BY-SA, CC BY-ND, CC BY-NC,
  CC BY-NC-SA, CC BY-NC-ND (with the version, such as 4.0, when given),
  ODC-By, ODbL, PDDL, OGL-BC, OGL-Canada, OGL-<place> (a city or other
  government's Open Government Licence, by place name), Access Only
  (BC Data Catalogue), custom terms (Borealis datasets with their own
  terms of use and no licence).
A family is found from the name, the URL or the identifier (for example
"CC-BY 4.0", "Creative Commons Attribution 4.0 International",
https://creativecommons.org/licenses/by/4.0/ and cc-by-4.0 are all
CC BY 4.0).
Flag:
  match     same family, and the same version or a version on one side
            only; or no licence on both sides; or, for text no family
            fits, the same text once written the search way (lower case,
            no accents, punctuation as spaces)
  mismatch  different families; the same family with different
            versions; a licence on one side only
  unknown   the source does not give a licence the rules can read (for
            example ArcGIS free text no family fits), or was not asked


Rules: link
-----------
  DOI links      doi.org handle API: responseCode 1 = works; 100 (handle
                 not found) = broken.
  Landing pages  HEAD, following redirects: a final status under 400 =
                 works; 404 or 410 = broken; anything else = unknown.
  CanWIN, CIOOS  not tested (no web page requests): unknown.
Flag: works = match, broken = mismatch, otherwise unknown.
A DOI that works can still lead to a tombstone page; that shows up under
exists.


Rules: exists
-------------
  yes        the API returns the record (Borealis RELEASED, Zenodo 200,
             CKAN success, ArcGIS item, Vancouver 200, Dryad 200,
             DataCite state findable)
  no         404 or 410; Borealis DEACCESSIONED; CKAN 403 (deleted or
             private, which CKAN does not tell apart) or state deleted;
             CKAN or BC publish_state ARCHIVED; ArcGIS "does not exist or
             is inaccessible"; DataCite 404 (the DOI is no longer
             findable)
  unknown    not asked, blocked or an error
Flag: yes = match, no = mismatch, unknown = unknown.


Rules: title
------------
Both titles written the search way (lower case, no accents, punctuation
and HTML tags as spaces, single spaces). Equal = match; otherwise
mismatch, with title_similarity (0 to 1, from Python's difflib) so a small
difference can be told from a different dataset. No source title =
unknown.


Rules: date
-----------
The harvested Issued date (YYYY-MM-DD) is compared with every date the
source gives that could be the publication date:
  Borealis     dataset publicationDate, version releaseTime, citation
               distributionDate
  Dryad        publicationDate
  Zenodo       publication_date, created
  PANGAEA      DataCite dates and publicationYear
  BC Data Catalogue  record_publish_date, metadata_created, the dates list
  Open Canada  date_published, metadata_created
  Hakai, CanWIN, CIOOS  metadata_created and any date field holding
               "publi" or "issued"
  Vancouver    metas.default.modified, data_processed, metadata_processed
  ArcGIS       created, modified (UTC)
  DataCite     the dates list (all types), publicationYear, published
Flag: match if the harvested date equals any of them (same day; or same
year where the source gives a year only), naming which one matched in
date_matched_on; mismatch if the source gives dates and none is equal;
unknown if it gives none.


Changes to the rules after a first look at the answers
--------------------------------------------------------
Made after the comparison was tried on the first answers (about a fifth
of the run) and before the final comparison, because the first rules
misread these cases. No rule was changed to hide a finding.
  1. Titles: CKAN catalogues that keep a title in two languages (CIOOS
     gives the French title first) are also compared with every title in
     title_translated; the title matches if any of them is equal.
  2. Licences: a licence entry with neither a name nor a URI is no
     licence (it was read as an empty text licence).
  3. Licences: line breaks inside a name no longer stop a family from
     being found ("Open Government Licence - Squamish").
  4. Licences: a family for the Statistics Canada Open Licence (English
     or French).
  5. Licences: two entries also match when they share a licence link
     (written without http, www. or a trailing slash), or, when no family
     fits, when the first 80 characters of their text are the same once
     written the search way (HTML tags removed, so a link split between
     the name and the URI reads as its words).
  6. Borealis datasets with their own terms of use: the terms text is
     kept as the source licence, so it can be compared with the harvested
     text (it was replaced by the words "custom terms").
  7. CKAN catalogues: a licence title of "None" or "License not
     specified" with no link is no licence, as the harvest's "None" is.
After the final run, report.txt became a short written summary, and the
script's own counts and grouped mismatches went to report_details.txt.


The table: source_check_table.csv
---------------------------------
One row per dataset, in the order of lunaris_datasets.parquet:
  id, title, catalogue, frontend_group, platform, link
  checked_with        which API answered (or why not checked)
  for each field (access, embargo, licence, link, exists, title, date):
    harvested_<field>, source_<field>, <field>_flag
  title_similarity, date_matched_on
  datacite_state, datacite_access, datacite_licence, datacite_title,
  datacite_date and datacite_<field>_flag for access, licence, exists,
  title, date (every DOI)
  note                anything worth knowing (files locked of all, the
                      access field used, the error met)


Follow-up: CanWIN datasets checked on open.canada.ca (2026-11-02)
=================================================================
Why. Stage 2 stopped CanWIN after 23 requests, because its API answered
"Not found" for every id. Opening one CanWIN link by hand
(.../data/dataset/01e01816-9f08-49eb-a5ac-7480195d90d4) led to the Open
Government Portal page of the same record, with Record ID
01e01816-9f08-49eb-a5ac-7480195d90d4. So at least some CanWIN records are
copies of open.canada.ca records.

Rules, written before the follow-up run:
- Step 1 uses only our own data, no web: source_check_canwin_ids.py reads
  lunaris_datasets.parquet and the 2026-10-20 harvest, and writes
  canwin_ids.txt (what the CanWIN ids look like, and which already have
  an open.canada.ca copy).
- CanWIN is not contacted at all, not even for a HEAD request.
- A CanWIN dataset whose record id (the part after
  "oai:canwin-datahub.ad.umanitoba.ca:") is a UUID gets two requests to
  open.canada.ca, the Open Government Portal, whose terms allow API use:
    GET  https://open.canada.ca/data/en/api/3/action/package_show?id=<UUID>
    HEAD https://open.canada.ca/data/en/dataset/<UUID>
  Same User-Agent, same pace (at most 1 request per second) and the same
  slow-down and stop rules as in stage 2 (see "How requests are made").
- The answer is read with the Open Canada rules above (access from
  restrictions; licence; title, also against title_translated;
  date_published and metadata_created).
- exists: a normal answer is "yes" (found on open.canada.ca); a 403 or a
  deleted record is "no", as for Open Canada. A "Not found" (404) is not
  read as "deleted": the dataset may still be on CanWIN, which is not
  asked. It is listed as "not found on open.canada.ca", with the datasets
  that could not be checked.
- link: the link the site shows is the CanWIN page, which is not
  requested, so link_flag stays unknown. source_link says whether the
  open.canada.ca page of the same id works.
- A CanWIN dataset whose record id is not a UUID gets no request. It is
  listed as "CanWIN's own id (not an open.canada.ca id)".
- checked_with names open.canada.ca, so these rows can be told apart from
  the Open Canada datasets themselves.
- canwin_not_found.txt lists every CanWIN dataset still not checked, with
  title and link, grouped by what its id looks like.
- The stage 2 files as they were before this follow-up are kept, unchanged,
  in stage2_files_before_followup/.

Done as written. The follow-up made 2,156 requests to open.canada.ca
(1,078 package_show and 1,078 HEAD, the first 3 as a trial), all
answered, no errors and no rate limits; none to CanWIN. The results are
in report.txt ("Follow-up: CanWIN") and in source_check_table.csv, where
checked_with is "open.canada.ca CKAN package_show (same id as the CanWIN
copy)". All rows of the other catalogues are unchanged from stage 2.


Second follow-up: the 88 CanWIN datasets with name ids, on CanWIN's own API
==========================================================================
Why. The 88 CanWIN datasets whose record id is a name (for example
2022-national-lake-blitz) are not copies of open.canada.ca records, so the
first follow-up could not check them. CanWIN documents its CKAN API
(https://canwin-public-rtd.readthedocs.io/en/latest/ckan_api_intro/), at
https://canwin-datahub.ad.umanitoba.ca/data/api/3/action/, and its stage 2
answers were normal CKAN JSON.

Rules, written before the run:
- Only these 88 datasets are asked of CanWIN. The 1,078 CanWIN copies of
  open.canada.ca records stay checked on open.canada.ca.
- Requests, metadata only (no data files, no DataStore, no HEAD or other
  request to CanWIN's web pages):
    GET .../data/api/3/action/package_show?id=<name id>
  and, only when that answer is "Not found" (404), a second fetch run asks
    GET .../data/api/3/action/package_show?id=<the UUID in the dataset's link>
- Same User-Agent; at most 1 request per second; the same slow-down and
  stop rules as in stage 2. CanWIN stays a careful site: 3 requests first;
  any answer that is a 403, a bot check or anything that is not normal
  CKAN JSON (status 200 or 404 with a "success" key) stops the site at
  once, and every one of the 88 is then listed as blocked, with nothing
  read from its answers. The stage 2 rule also stays: if the first 20
  answers of a run are all "Not found", the site is stopped.
- The answer read is the first that is found (the name, else the link
  UUID). If both say "Not found", the dataset is listed as "not found by
  CanWIN's API" with the datasets not checked, not as deleted (stage 2
  showed CanWIN's API saying "Not found" for records whose pages work).
- Comparison, as in stage 2 for CanWIN:
    access   any field (at the top of the record or in extras) whose name
             holds "access", "embargo", "terms" or "restrict" is read and
             named in the note. An embargo date after the run date =
             embargoed; a value with "open" or "public" = open; with
             "restricted", "request" or "private" = restricted; otherwise
             unknown. If the record is private, access is restricted.
    embargo  from those embargo dates: until <date>, ended <date>, none if
             the record has an embargo field with no date, unknown if it
             has no embargo field
    licence  license_title and license_url, with the stage 2 licence rules
    exists   found and state active = yes; state deleted or private = no
    title    title (and title_translated if present)
    date     metadata_created and any date field holding "publi" or
             "issued"
    link     not tested (no web page requests): unknown
- checked_with says "CanWIN CKAN package_show (name id)" or "(link UUID)".
- The files changed are kept first, unchanged, in
  followup_files_before_canwin_api/ (with raw_cache/_fetch_log.txt and
  _stopped_sites.json as they were). New answers are only added to
  raw_cache/; no answer in it is replaced.
- The CanWIN stop entry of stage 2 is removed from
  raw_cache/_stopped_sites.json when a later run asks CanWIN and does not
  stop it (the stage 2 stop stays in _fetch_log.txt and in the copy
  above).

Changed after the trial, before the full run:
  The trial asked 6 name ids and 5 link UUIDs (12 requests, all normal
  CKAN JSON). One was found (aafc-crop-map); every other answer was "Not
  found" for both ids. The found record showed that CanWIN keeps its own
  DataCite-like fields, so two rules above would misread it:
  1. Licence: CKAN's license_title is "None" on CanWIN; the licence is in
     Rights, rightsURI and rightsIdentifier. So the licence read is
     license_title and license_url when given, else Rights with
     rightsURI (and rightsIdentifier, an SPDX id such as
     OGL-Canada-2.0, kept in the note).
  2. Access: accessTerms and useTerms are CanWIN's general statements
     (for example "most are licensed under the Creative Commons
     Attribution 4.0 International (CC BY 4.0) Public License"), so the
     word "public" in them says nothing about one dataset. They are kept
     in the note but not read. Access is instead: embargoed if
     embargoDate is after the run date; restricted if the record is
     private; no files if it has no resources; otherwise open (a public,
     active CKAN record whose resources anyone can open). licenceType
     (for example "Open") is kept in the note.
  3. Date: also compared with the record's Date field (with its
     dateType) and PublicationYear.
  The "20 Not found in a row from the start" stop rule stays.

Done as written. 32 requests to CanWIN in all (26 name ids, 6 link
UUIDs), every answer normal CKAN JSON: 1 found (aafc-crop-map), 31 "Not
found". The full run stopped by the "20 Not found in a row" rule, so 62
name ids were never asked; that stop was not overridden. Results:
report.txt ("Second follow-up") and canwin_not_found.txt.


canwin_54_for_review.csv (2026-11-02, written by source_check_canwin_54.py)
=============================================================================
One row per copy group where the site shows a CanWIN copy because the
open.canada.ca record with the same id (its twin) is in the group but in a
worse front end group: 54 groups. Our own data only, no web requests. The
previous README is in followup_files_before_canwin_54/.
Where each column comes from:
  group_id, group_frontend_group, shown_canwin_id, open_canada_twin_id
      the copy group (dup_group_id in the filter 3 union table), its
      current front end group and the shown id (lunaris_datasets.parquet),
      and the twin's id (other_copies)
  title, abstract, subjects, places, boxes, points
      the open.canada.ca twin, exactly as in the 2026-10-20 harvest
      (lunaris_full_harvest.parquet); lists as JSON text
  title_differs, abstract_differs, canwin_title_if_different,
  canwin_abstract_if_different, canwin_subjects
      the CanWIN copy compared with the twin, same harvest (no title or
      abstract differs in any of the 54; every CanWIN copy has no
      subjects)
  canwin_<field>, open_canada_<field>
      each copy's row of the filter 3 union table (filter3_merged.csv),
      as stored: final_class, frontend_group, decided_by ("rule" for step
      1's rules, "llm", "hand"), note, the step 1 fields (rule_*,
      box_class, box_share, rule_text_bc, bc_only_catalogue), the pass 1
      places, the LLM's answer fields (in_bc, other_canada,
      outside_canada, canada_wide, global, in_bc_used, llm_class, reason,
      evidence) and the evidence check fields (evidence_items,
      evidence_found, evidence_check, evidence_not_found,
      consistency_flags, box_rule_filled, box_shares, llm_error,
      attempts), and filter2_keep_source


Hand decisions for the 54 CanWIN groups, and the switch to open.canada.ca (2026-11-02)
=====================================================================================
hand_decisions_copies/ holds copies, made 2026-11-02, of the repo files
backend/pipeline/lunaris/filter2_hand_decisions.csv and
backend/pipeline/lunaris/filter3_hand_decisions.csv. They are copies only:
the repo files are the official ones, and these copies are refreshed
whenever those change, so the two always stay the same.
  filter2_hand_decisions.csv  43 rows added (kept no): every copy in the 21
      groups found not to be biodiversity data; a quote_from_record column
      was added (empty for the 4 earlier rows)
  filter3_hand_decisions.csv  new: one row per group for the other 33
      groups (18 all_canada, 5 elsewhere, 10 as they were), each applied to
      its whole copy group by build_filter3_union.py
  Both carry decided_by "Claude's reading, approved by Lucia, 2026-11-02",
  with the reason and quote copied unchanged from canwin_54_claude_review.csv.

The site's datasets file was then exported again with the narrow twin rule
(a CanWIN copy gives way to the open.canada.ca record of the same id in the
same front end group), and the source check was compared again from
raw_cache/ with no new requests. The files as they were before are in
followup_files_before_switch/. One change to source_check_compare.py: a
dataset whose request was never made is now listed as "not fetched (no new
requests were made for the 2026-11-02 update)" instead of under "error".
canwin_ids.txt, canwin_54_for_review.csv and the earlier report sections
describe the site before this update and were left as they were.

Plant Hardiness Zones (2026-11-02, after the switch): the open.canada.ca
record the site now shows for this group (db9b4130-8893-11e0-9b96-
6cf049291510) was asked with the same rules (package_show and a HEAD of its
page, 2 requests, same User-Agent and pace). The files as they were before
are in followup_files_before_plant_hardiness/.


alberta_parks_for_review.csv (2026-11-02, written by source_check_alberta_parks.py)
====================================================================================
Every shown bc_data dataset whose title, abstract, subjects or place names
mention Jasper, Banff, Waterton or Elk Island (national parks in Alberta),
or whose LLM reason says one of them is in British Columbia: 14 datasets.
Yoho, Kootenay, Glacier and Mount Revelstoke national parks (in BC) do not
count on their own; the two "Aquatic-Water Connectivity" rows (Glacier,
Mount Revelstoke) are here because they also name Banff and Waterton. Our
own data only, no web requests. The previous README is in
followup_files_before_alberta_parks/.
Columns: the same as canwin_54_for_review.csv (see above for where each
comes from), after four that say why the row is here:
  shown_id, shown_catalogue  the dataset the site shows now
  matched_parks              the Alberta park names found in the text
  reason_says_park_in_bc     yes when the shown copy's LLM reason says one of
                             them is in British Columbia
For the 11 open.canada.ca datasets the canwin_ and open_canada_ columns are
the CanWIN copy and the open.canada.ca record (now the one shown), and the
text is the open.canada.ca record's. The 3 Dryad datasets have no copies:
the text and the canwin_ columns (the first copy) are the Dryad record's,
group_id is empty, and the open_canada_ columns (the second copy) are empty.

Alberta parks decisions (2026-11-02): the 14 rows of
alberta_parks_claude_review.csv were added to
backend/pipeline/lunaris/filter3_hand_decisions.csv (now 47 rows), and
hand_decisions_copies/filter3_hand_decisions.csv was copied again, so it is
the same as the repo file. The site's files were rebuilt and the source
check compared again from raw_cache/ (no requests). The files as they were
before are in followup_files_before_parks_decisions/.

PANGAEA (2026-11-03): the 8 PANGAEA datasets were added to the top of
pages_to_check_by_hand.txt, to check by hand (PANGAEA's metadata gives no
access, and Lunaris marks every PANGAEA record restricted). Only that file
was written again (by write_hand_list in source_check_compare.py, which now
lists PANGAEA first); every other result is as before. The previous files
are in followup_files_before_pangaea_list/.


Columbia Basin Water Hub (2026-11-03)
=====================================
The 87 CanWIN datasets with name ids (canwin_not_found.txt: 62 never asked
of CanWIN's API, 25 asked and not found) are copies of Columbia Basin Water
Hub records (data.cbwaterhub.ca, run by Living Lakes Canada on CKAN):
- Lucia opened the CanWIN link of "Hunter Siding - Tributary Monitoring
  Program" and it redirected to
  https://data.cbwaterhub.ca/dataset/hunter-siding-tributary-monitoring-program,
  whose name is the CanWIN record id.
- The record contents fit: all 87 are local Columbia Basin monitoring and
  reports (invasive mussel monitoring by the Columbia Shuswap and East
  Kootenay invasive species societies, foreshore inventory mapping, the
  Slocan Lake tributary monitoring program, Living Lakes Canada's National
  Lake Blitz and others), their creators are CKAN user names, and 2 name
  the Columbia Basin Water Hub. None is in Lunaris under another catalogue.

They are not checked by script. The Water Hub's Terms of Use (version 1.3,
18 October 2023, https://data.cbwaterhub.ca/ColumbiaBasinWaterHubTermsofUse.pdf)
say, in section 2.7:
    "In addition to other prohibitions as set forth in the Terms of
    Service, a user is prohibited from using the site or its content:"
and item 2.7.9 reads:
    "to spam, phish, pharm, pretext, spider, crawl, or scrape;"
Section 2.7.11 prohibits circumventing the site's security features, and the
site is behind a bot check (Anubis). So no request is made to
data.cbwaterhub.ca. Lucia checks the 87 by hand instead, in
hand_check_2026-11-02.csv, from the list in cbwh_pages_to_check.txt.

Showing their metadata on the site is fine: section 5.3 says "Metadata will
be freely accessible without any conditions".

(The quotes are from Lucia's copy of the PDF; the bot check stopped our
tools from opening it.)

Files changed: README.txt and report.txt (this section), canwin_not_found.txt
(the reason at the top) and pages_to_check_by_hand.txt (the 87, under
"Columbia Basin Water Hub copies"). Both lists are written by
source_check_compare.py, whose list functions now add these; only the two
lists were written again, every other result is as before. The previous
files are in followup_files_before_cbwh_note/.
The full text of section 2.7 and item 2.7.9 was added the same day, from
Lucia's copy of the PDF; README.txt and report.txt as they were before that
are in followup_files_before_279_text/.


Hand checks of the Water Hub copies and PANGAEA (2026-11-03)
============================================================
Lucia checked two more groups by hand on 3 November 2026. Her rows are in
hand_check_2026-11-02.csv (now 147 rows). These are her own checks; no
script made a request to data.cbwaterhub.ca or to PANGAEA.

- Columbia Basin Water Hub: 87 rows, catalogue "CanWIN (own datasets)".
  record_id is the CanWIN name id, so the dataset is
  oai:canwin-datahub.ad.umanitoba.ca:<record_id>. All 87 are open (the page
  opened without logging in), the licence matches Lunaris (55 CC-BY-SA-4.0,
  29 CC-BY-NC-SA-4.0, 2 CC0 1.0, 1 Amended CC-BY-SA-4.0), the title matches
  and the page still exists. Dates match by year only: the page shows only
  the upload year.
- PANGAEA: 8 rows, record_id doi:10.1594/pangaea.<n>, so the dataset is
  oai:pangaea.de:10.1594/pangaea.<n>. All 8 are open (no login, a Download
  Data link, no embargo notice) and all are Creative Commons Attribution 4.0
  International (CC-BY-4.0), while Lunaris says restricted with no licence.

On the site: backend/pipeline/lunaris/export_dataset_source_checks.py now
knows both catalogue labels and uses these rows like the FRDR hand checks,
dated 3 November 2026. The catalogue checked for the CanWIN rows is the
Columbia Basin Water Hub (the original), not CanWIN. The 87 count as checked
and agree with Lunaris, so nothing visible changes for them. The 8 PANGAEA
datasets show "Open access (checked by BCBN)" and the checked licence, and
no longer show the PANGAEA note. The site's dataset_source_checks.parquet
now has a row for all 3,578 shown datasets (3,391 with a checked access),
and access differs from Lunaris for 299 (291 before, plus the 8 PANGAEA).

source_check_compare.py was not run again (it would compare embargo dates
against today). No datasets are left to check by hand:
pages_to_check_by_hand.txt says so and lists the hand-checked groups. A
rerun keeps it that way, because the list writer (write_hand_list) skips
every dataset with a row in hand_check_2026-11-02.csv. The previous
README.txt, report.txt and pages_to_check_by_hand.txt are in
followup_files_before_hand_pangaea_cbwh/, and the list and the script as
they were before the list writer change in
followup_files_before_hand_list_done/.


One date on the site (2026-11-03)
=================================
The site now shows every check date as "as of 3 November 2026" (the checks
were done on 2 and 3 November and finished on 3 November). The stored data
keeps each row's real date: 2026-11-02 for the API checks and the 24 Polar,
Abacus and cIRcle hand checks, 2026-11-03 for the FRDR (Lucia's notes say
2026-11-03), Water Hub and PANGAEA hand checks. The FRDR rows were stored as
2026-11-02 before; pages_to_check_by_hand.txt now gives FRDR as 3 November.
The previous README.txt, report.txt, pages_to_check_by_hand.txt and
source_check_compare.py are in followup_files_before_one_date/.
```
