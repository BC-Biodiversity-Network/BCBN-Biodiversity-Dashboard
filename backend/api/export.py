"""
export.py

The CSV downloads, for reading search results into R (asked for by Diane
and Evan at the November 4, 2026 meeting):

    GET /api/export/datasets      the Datasets search results
    GET /api/export/ranks/{rank}  the species list of a rank card
    GET /api/export/hexes/{cell}  the species list of a hexagon's panel
    GET /api/export/area          the species list of the hexagons under a box
                                  (area.py)

Each takes the same options as its list (minus paging) and gives every row
that passes them, in the order the list shows. The rows come from the very
code the lists use (datasets.dataset_request and ordered_datasets,
ranks.rank_card and cells.cell_species with no page limit), so a download
always holds exactly what the list holds, the species sensitive.py hides
left out the same way, and a bad request gets the same answer.

What comes from the sources, as it is, and for the species lists one
number BCBN works out: each species' record count, the same number the list
shows (asked for by Evan on 2026-11-10). Nothing else BCBN computes (years,
first and last records, and so on) goes in a file.

    Datasets (11 columns): title, abstract, subjects, creators, published,
        catalogue, doi, link, licence, harvested_via, also_listed_in.
        title, abstract and
        subjects as the page shows them: for Lunaris as harvested (public,
        and Lunaris shows them too; Evan, 2026-11-10; the harvest took out
        HTML tags and extra spaces), for DataONE with BCBN's clean-up of
        formatting marks and garbled characters (markup_clean.py; the
        original text stays in our data); the subjects joined with " | "
        (see joined_values); creators joined with "; "; the issued date as
        stored, or for a DataONE record with none but an added_to_dataone
        day, "added to DataONE YYYY-MM-DD" (the words first, so no program
        reading dates takes it for a publication date; Lucia, 2026-11-30;
        see published_value), the catalogue: the
        repository name the page shows (source_name), as this column has
        always held, the DOI when the record's link is a DOI (never another
        kind of id), and the link the page uses: the original catalogue's
        page, or for a DataONE record with no other page its DataONE page
        (Lucia's choice of columns, 2026-11-10). Then the licence the dataset's detail page shows, by
        the page's own rule (dataset_licences.py): the record's own
        licences, or when it has none, the ones BCBN found when checking the
        original catalogue in November 2026 (also for the few datasets on
        the hand-decided list, whose own licence is set aside); access
        rights left out; each
        in full as plain text, with its link in brackets; several joined
        with " | " (asked for by Reyna at the steering committee on
        2026-11-13, Evan agreeing). Then harvested_via (Lunaris or
        DataONE), and also_listed_in: the dataset's other copies as "Also
        listed in" on its page gives them, "Borealis (via DataONE): <link>",
        several joined with " | ", empty when there are none (Lucia,
        2026-11-30; see copy_text). Nothing else BCBN or its models made
        (the BC class, the organisms, looked-up places, hand decisions,
        checked access) goes in.
    Species lists (5 columns): specieskey, scientific_name, english_name,
        bcsee_status, records: the card's Catalogue of Life name (no
        authorship), the English name the card shows, the BC statuses the
        list chips show (Red, Blue, Yellow, Exotic) joined with "; ", and
        the species' GBIF records as the list counts them (in BC for a
        rank, in the hexagon or the box's hexagons, for the years asked
        for; merged keys included, as on the maps). Line 2 of the header
        says what records means and names the GBIF download's date.
    Hexagon species list (6 columns): the same 5 and gbif_link, the GBIF
        search the hexagon panel links to for that species, hexagon and
        years (gbif_links.py).
    Area species list (7 columns): the same 5, taxon_key (the species'
        GBIF taxon keys, its card key and every key merged into it, joined
        with " | ") and gbif_link, the GBIF search for that species inside
        the area's shapes (area.py). For an area too detailed to repeat its
        outline on every row (csv_link_once in area.py: the file would be
        over about 50 MB), gbif_link is left empty and the header gives the
        area's own GBIF link once, with how to use taxon_key with it
        (AREA_LINK_ONCE_LINES), so that file has more than 4 header lines.

The file: UTF-8 text with a byte order mark (BOM, three bytes) at the very
start, so Excel on Windows reads it as UTF-8 and shows accented letters
correctly; standard CSV quoting (a value holding a comma, a quote mark or a
line break is put in quotes, a quote mark inside written twice); lines
ending in CR LF. After the BOM it starts with exactly 4 lines, each one
CSV field in double quotes (a quote mark inside written twice) starting
with "# ", so a spreadsheet such as Excel shows each line whole in column A
rather than split at its commas: what the file is and the export date (Vancouver time),
how the list was made (only the options used), the sources, and how to read
it in R. When the hexagons of a hexagon or area download touch a First
Nations reserve, line 2 ends with a reminder naming the reserves
(RESERVE_NOTE, at most RESERVE_NOTE_MAX_NAMES names, then how many more;
see reserves.py); it stays on line 2. Then the column names
and the rows. Anything a visitor typed that
goes into those 4 lines has its line breaks turned into spaces, so it can
never add a line. The BOM sits at the start of the first of those lines,
which read.csv(file, skip = 4) skips, so R (and Python, skipping 4 lines
the same way) reads the column names and rows without it. The file name
holds only letters, digits, "-" and "_".
"""

import csv
import io
import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

from api.area import area_species
from api.cells import cards_gbif_keys, cell_species
from api.dataset_licences import shown_licences
from api.datasets import dataset_request, ordered_datasets
import h3

from api.gbif_links import gbif_cell_search_url, to_fixed
from api.ranks import rank_card

# The export date is the date in Vancouver.
VANCOUVER = ZoneInfo("America/Vancouver")

# The byte order mark that starts every file, so Excel knows it is UTF-8.
BOM = "\ufeff"

# How many "# " lines come before the column names, and the last of them.
# Every file has 4, except an area's that is too detailed to repeat its
# GBIF link on every row (see AREA_LINK_ONCE_LINES); its last line then says
# how many to skip.
HEADER_LINE_COUNT = 4


def r_line(count):
    """Return the last header line of a file with count header lines: how to
    read it in R, skipping them all."""
    return f"To read in R: read.csv(file, skip = {count})"


R_LINE = r_line(HEADER_LINE_COUNT)

# The header lines an area CSV gets, after its source line, when each row
# has the species' GBIF taxon keys instead of a link (csv_link_once in
# area.py). {link} is the area's own GBIF link, for every species. GBIF's
# search page takes a species as taxonKey (the parameter our own links use).
AREA_LINK_ONCE_LINES = [
    "GBIF link for this whole area: {link}",
    "This area is too detailed to repeat its outline on every row, so each row has the species' GBIF taxon_key "
    "instead of a link.",
    "To see one species in this area on GBIF:",
    "1. Open the link above.",
    '2. Choose the species under "Scientific name" in GBIF\'s filters, or add &taxonKey= and the row\'s taxon_key '
    "to the end of the link (once for each key, when the row has several).",
]

# The columns of each file.
# The Datasets file keeps its first 9 columns, by name and place, as they
# were before DataONE (catalogue still holds the repository name), so a
# reader of the old file is not affected; harvested_via (Lunaris or
# DataONE) comes next, then also_listed_in, the other copies (Lucia,
# 2026-11-30): new columns only ever go at the end.
DATASET_COLUMNS = ["title", "abstract", "subjects", "creators", "published", "catalogue", "doi", "link", "licence",
                   "harvested_via", "also_listed_in"]
SPECIES_COLUMNS = ["specieskey", "scientific_name", "english_name", "bcsee_status", "records"]
HEXAGON_COLUMNS = SPECIES_COLUMNS + ["gbif_link"]
AREA_COLUMNS = SPECIES_COLUMNS + ["taxon_key", "gbif_link"]

# What each dataset row is read from (d is datasets, s is dataset_search,
# whose checked_licences are the source check's): the id, then the values
# dataset_row takes, in its order.
DATASET_SQL_COLUMNS = ("d.id, d.title, d.abstract, d.subjects, d.creators, d.issued, d.added_to_dataone, "
                       "d.catalogue, d.source_name, d.link, d.link_type, d.licences, s.checked_licences, "
                       "d.other_copies")


def datasets_source_line(info):
    """
    Return header line 3 of the Datasets file: where the text comes from
    and what was done to it, with each catalogue's harvest date from
    datasets_info.json (info: {catalogue: {"harvest_date": ...}}, read when
    the API starts), and where the licence comes from.

    Lunaris: what our harvest did (checked against the raw XML on
    2026-11-10: HTML tags taken out of 762 abstracts and 14 titles, runs of
    spaces and line breaks made one space in abstracts, titles and 38
    subject lists, one description kept per record). DataONE: BCBN's
    clean-up of formatting marks (HTML tags and entities, language tags,
    escaped quotes, Markdown) and garbled characters (markup_clean.py and
    text_repair.py), the original text kept in our data. The licence is the
    detail page's (dataset_licences.py; the export takes HTML tags out of
    licences, as the page does): the record's own, or for Lunaris the one
    the November 2026 source check found where the record has none or was
    wrong ("or was wrong" covers the few datasets on the hand-decided
    list). That check covered the Lunaris datasets only.
    """
    # Since 2026-11-30 it also says what published holds for a DataONE record
    # with no publication date, and what also_listed_in holds.
    lunaris, dataone = info["Lunaris"]["harvest_date"], info["DataONE"]["harvest_date"]
    return (f"Source: Lunaris dataset records from our harvest of {lunaris} (HTML tags removed from titles and "
            "abstracts, extra spaces from titles, abstracts and subjects; one description per record) and DataONE "
            f"dataset records from our harvest of {dataone} (BCBN removed formatting marks and repaired garbled "
            "characters; the original text is kept in our data); harvested_via says which; catalogue is the "
            "repository; licence: from the record, "
            "or for Lunaris records from the original catalogue where the record has none or was wrong, "
            "checked against each original catalogue by BCBN in November 2026 (HTML tags removed); "
            "each row links to the original catalogue, or for a DataONE record with no other page to its "
            "DataONE page; published: the record's publication date, or for a DataONE record without one "
            "\"added to DataONE\" and the day it was added to DataONE, which is not a publication date; "
            "also_listed_in: the dataset's other copies, each as repository (via catalogue): link, joined "
            "with \" | \"")


# How the subjects and licence columns join several values. A value never
# holds the whole separator, so a cell can always be split again on it:
# joined_values writes " | " inside a value as " / " (one DataONE subject on
# 2026-11-30: "intertidal zone | flore côtière"). A "|" without the spaces
# around it (ORNL DAAC writes some keyword lists as "A|B|C") stays as it is,
# since splitting on " | " leaves it alone.
LIST_SEPARATOR = " | "
INNER_SEPARATOR = " / "

# A link the Datasets page follows (isWebLink in datasetText.js), and the
# start of a DOI written as a link (the export's link for a DOI record).
WEB_LINK = re.compile(r"^https?://[^\s'\"<>]+$", re.IGNORECASE)
DOI_LINK = "https://doi.org/"

# Every character Python or R could take as the end of a line.
LINE_BREAKS = re.compile(r"[\r\n\v\f\x1c-\x1e\x85  ]+")

# How the header names each option, as the pages word them.
DATASET_GROUP_LABELS = {"bc_data": "BC data", "pending": "May include BC"}
DATASET_SORT_LABELS = {"relevance": "relevance", "newest": "newest first", "oldest": "oldest first",
                       "title": "title A to Z"}
ACCESS_LABELS = {"open": "open access", "restricted": "restricted access", "none": "no access information"}
STATUS_LABELS = {"red": "Red", "blue": "Blue", "yellow": "Yellow", "exotic": "Exotic", "none": "no status"}
SPECIES_SORT_LABELS = {"most_records": "most records first", "fewest_records": "fewest records first",
                       "scientific": "scientific name A to Z", "english": "English name A to Z"}

# How long a part of a file name made from a search can be.
FILE_PART_LENGTH = 40

# The reserve reminder added to the end of header line 2 of a hexagon or
# area download when its hexagons touch a First Nations reserve
# (reserves.py). {names} is every reserve name, joined with ", ". The same
# words as the panels' reminder (ReserveReminder in
# frontend/src/HexagonPanel.jsx), then where to read more. Placeholder
# wording (Evan, 2026-11-10) for the steering committee: it asks users to
# think about how the data were collected and about Indigenous data
# governance, and does not send them to contact a Nation.
RESERVE_NOTE = (" This area includes First Nations reserve land ({names}). Some of these records may have been "
                "collected on reserve land. Consider how the data were collected, and follow Indigenous data "
                "governance principles such as OCAP and CARE. See the Indigenous data sovereignty page of the "
                "site.")

# The most reserve names the note lists. Past this, the note gives the first
# ones (in the same sorted order) and then how many more there are. The API
# answers (reserve_names) always hold every name.
RESERVE_NOTE_MAX_NAMES = 10


def export_date(now=None):
    """Return the export date, YYYY-MM-DD, in Vancouver time (now is a
    datetime with a time zone, for the tests; the clock otherwise)."""
    return (now or datetime.now(VANCOUVER)).astimezone(VANCOUVER).date().isoformat()


def one_line(text):
    """Return text for a header line: every line break turned into a space,
    runs of spaces made one, and the ends trimmed."""
    return " ".join(LINE_BREAKS.sub(" ", str(text)).split())


def quoted(text):
    """Return a visitor's words for a header line, in quote marks."""
    return f'"{one_line(text)}"'


def file_part(text):
    """Return text as a safe part of a file name: accents dropped, every run
    of other characters made one "-", at most FILE_PART_LENGTH long."""
    plain = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-")[:FILE_PART_LENGTH].strip("-")


def file_name(kind, parts, date):
    """Return a file name such as bcbn_species_Chordata_2000-2020_2026-11-09.csv
    from the kind of list, the parts that say which one (empty ones are left
    out), and the export date."""
    named = [part for part in (file_part(part) for part in parts if part) if part]
    return "_".join(["bcbn", kind, *named, date]) + ".csv"


def csv_text(header_lines, columns, rows):
    """Return the whole file: the header lines (4, or more for a detailed
    area), each starting with "# ", the last saying how many to skip in R,
    then the column names, and the rows, with standard CSV quoting. None is
    written as an empty value. Each header line is one quoted CSV field,
    so a spreadsheet shows the whole sentence in its first column instead
    of cutting it at every comma."""
    lines = [one_line(line) for line in header_lines]
    if len(lines) < HEADER_LINE_COUNT or lines[-1] != r_line(len(lines)):
        raise ValueError(f"a download has at least {HEADER_LINE_COUNT} header lines, the last saying how many to "
                         f"skip; got {len(lines)}")
    buffer = io.StringIO(newline="")
    # The header lines: always in double quotes, any quote mark inside
    # written twice, by the csv module's own quoting. one_line has already
    # taken out every line break, so each stays one line of the file.
    header_writer = csv.writer(buffer, lineterminator="\r\n", quoting=csv.QUOTE_ALL)
    for line in lines:
        header_writer.writerow([f"# {line}"])
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    return buffer.getvalue()


def csv_file(text):
    """Return the bytes of a download: the byte order mark, then the file's
    text (csv_text), all in UTF-8. The BOM goes in front of the first "# "
    line, so the file still has exactly 4 header lines."""
    return (BOM + text).encode("utf-8")


def or_list(values):
    """Return values joined for a header line: "a", "a or b", "a, b or c"."""
    values = [one_line(value) for value in values]
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + " or " + values[-1]


def years_text(word, year_from, year_to):
    """Return how a header line names a year range, either end open, or
    None when there is none: "published 2010 to 2020"."""
    if year_from is not None and year_to is not None:
        return f"{word} {year_from} to {year_to}"
    if year_from is not None:
        return f"{word} {year_from} or later"
    if year_to is not None:
        return f"{word} {year_to} or earlier"
    return None


# --- Datasets ------------------------------------------------------------------


def dataset_doi(link, link_type):
    """Return the DOI of a dataset whose identifier is a DOI (the export
    wrote it as https://doi.org/<DOI>), else None."""
    if link_type == "doi" and link and link.startswith(DOI_LINK):
        return link[len(DOI_LINK):]
    return None


def joined_values(values):
    """Return a list of values as one cell, joined with LIST_SEPARATOR, or
    None for none. A value that holds the whole separator has it written as
    INNER_SEPARATOR, so the cell can always be split back on LIST_SEPARATOR."""
    values = [value.replace(LIST_SEPARATOR, INNER_SEPARATOR) for value in (values or [])]
    return LIST_SEPARATOR.join(values) or None


# What the published column holds for a DataONE record with no publication
# date but the day it was added to DataONE: these words, then the day.
ADDED_TO_DATAONE_WORDS = "added to DataONE"


def published_value(issued, added_to_dataone):
    """Return the published cell: the issued date as stored when there is
    one; else, for a DataONE record with an added_to_dataone day,
    "added to DataONE YYYY-MM-DD", the words first so a program reading
    dates can never take it for a publication date; else empty."""
    if issued:
        return issued
    return f"{ADDED_TO_DATAONE_WORDS} {added_to_dataone}" if added_to_dataone else issued


def copy_text(copy):
    """Return one other copy as "Also listed in" on the dataset's page names
    it, with the link the page follows written out: "Borealis (via DataONE):
    https://search.dataone.org/view/...". A copy with no link the page
    follows is just "Borealis (via DataONE)". (repositoryLabel in
    frontend/src/datasetText.js names it the same way.)"""
    name = f"{copy['source_name']} (via {copy['catalogue']})"
    return f"{name}: {copy['link']}" if WEB_LINK.match(copy.get("link") or "") else name


def dataset_row(title, abstract, subjects, creators, issued, added_to_dataone, catalogue, source_name, link,
                link_type, licences, checked_licences, other_copies, record_licence_set_aside=False):
    """Return one dataset's row: the 11 columns of DATASET_COLUMNS (see the
    top of this file), from the values DATASET_SQL_COLUMNS reads after the
    id. published is published_value(issued, added_to_dataone). catalogue
    is the data's catalogue ("Lunaris" or "DataONE"), written in the
    harvested_via column; source_name, the repository, is written in the
    catalogue column, as before DataONE. also_listed_in is the other copies,
    each written by copy_text, in the order the page lists them, joined
    with " | ". Text is written as stored, never shortened; the licence is
    the one the detail page shows (dataset_licences.shown_licences),
    record_licence_set_aside being true for a dataset on the hand-decided
    list."""
    return [title, abstract, joined_values(subjects), "; ".join(creators or []),
            published_value(issued, added_to_dataone), source_name,
            dataset_doi(link, link_type), link if WEB_LINK.match(link or "") else None,
            joined_values(shown_licences(licences, checked_licences, record_licence_set_aside)), catalogue,
            joined_values([copy_text(copy) for copy in other_copies or []])]


def datasets_search_line(data, request):
    """Return the header line saying how the datasets list was made: the
    search words, each filter used, and the order."""
    filters = request["filters"]
    parts = [f"words {quoted(request['query'])}" if request["words"] else "no search words"]
    groups = [DATASET_GROUP_LABELS.get(group, group) for group in filters["frontend_group"]]
    parts.append(groups[0] + " only" if len(groups) == 1 else " and ".join(groups))
    if filters["catalogue"]:
        parts.append("catalogue " + or_list(data.dataset_catalogues.get(value, value)
                                            for value in filters["catalogue"]))
    if filters["final_class"]:
        parts.append("location class " + or_list(filters["final_class"]))
    published = years_text("published", filters["year_from"], filters["year_to"])
    if published:
        parts.append(published)
    if request["organism"]:
        parts.append(f"organism {quoted(request['organism'])}")
    if filters["access"]:
        parts.append(or_list(ACCESS_LABELS[value] for value in filters["access"]) + " only")
    if filters["mappable"]:
        parts.append("only datasets that can be shown on the map")
    species = request["species_asked"]
    if species:
        english = f", {species['english_name']}" if species["english_name"] else ""
        parts.append(f"linked to species {species['col_name']} (key {species['specieskey']}{english})")
    parts.append("sorted by " + DATASET_SORT_LABELS[request["sort"]])
    return "Search: " + "; ".join(one_line(part) for part in parts)


def export_datasets(data, date, query=None, catalogue=None, final_class=None, frontend_group=None,
                    sort=None, year_from=None, year_to=None, organism=None, access=None, mappable=False,
                    species=None):
    """Return (file name, CSV text) of every dataset the Datasets list keeps
    for these options, in its order. Raises what list_datasets raises for a
    bad request, since the request is checked by the same code."""
    cursor = data.cursor()
    request = dataset_request(data, cursor, query, catalogue, final_class, frontend_group, sort,
                              year_from, year_to, organism, access, mappable, species)
    rows = [dataset_row(*values, record_licence_set_aside=dataset_id in data.licence_decisions)
            for dataset_id, *values in ordered_datasets(cursor, request, DATASET_SQL_COLUMNS)]
    header = [f"BCBN Datasets search results, exported {date}",
              datasets_search_line(data, request),
              datasets_source_line(data.datasets_info),
              R_LINE]
    name = file_name("datasets", [" ".join(request["words"])], date)
    return name, csv_text(header, DATASET_COLUMNS, rows)


# --- Species lists ---------------------------------------------------------------


def species_row(result, records):
    """Return one species' 5 columns from a list result (species_list.py)
    and its record count as the list shows it (records)."""
    return [result["specieskey"], result["col_name"], result["english_name"],
            "; ".join(result["statuses"]) or None, records]


def download_date(meta):
    """Return the GBIF download's date, YYYY-MM-DD: the date of its
    timestamp in /api/meta in UTC, the date GBIF cites it by and the
    species card shows ("GBIF.org (4 October 2026)")."""
    return meta["gbif_download"]["date"][:10]


def records_column_text(meta, where):
    """Return the end of header line 2 saying what the records column
    holds, without adding a line: GBIF records counted by BCBN from the GBIF
    download of its date, where (for example "for this list's area and
    years")."""
    return f"records: GBIF records counted by BCBN from the GBIF download of {download_date(meta)}, {where}"


def species_source_line(meta):
    """Return the header line naming the sources of a species list: the GBIF
    download, the Catalogue of Life release and the BCSEE export."""
    download, statuses = meta["gbif_download"], meta["statuses"]
    return ("Source: GBIF occurrence download " + (download.get("doi_url") or download.get("doi") or "")
            + f"; names: Catalogue of Life {meta['names']['col_release']}"
            + f"; English names and BC status: {statuses['status_source']}, provincial export of "
            + f"{statuses['status_source_date']}, accessed {statuses['status_pulled_on']}")


def path_text(path):
    """Return a rank's path for a header line: "kingdom Animalia > phylum
    Chordata", a missing rank written as "(missing)"."""
    return " > ".join(f"{step['rank']} {step['name'] or '(missing)'}" for step in path)


def species_options_text(answer):
    """Return the parts of a header line for a species list's own options
    (years, name filter, BC status, order) from the list's answer."""
    parts = []
    if answer["years_counted"]:
        parts.append(years_text("records from", *answer["years_counted"]))
    if answer["q"] is not None and answer["q"].strip():
        parts.append(f"names matching {quoted(answer['q'])}")
    if answer["status"]:
        parts.append("BC status " + or_list(STATUS_LABELS[status] for status in answer["status"]))
    parts.append("sorted by " + SPECIES_SORT_LABELS[answer["sort"]])
    return parts


def years_part(answer):
    """Return the years of a list for its file name ("2000-2020"), or None."""
    return "-".join(str(year) for year in answer["years_counted"]) if answer["years_counted"] else None


def export_rank(data, date, rank, given, q=None, statuses=None, sort=None, year_from=None, year_to=None):
    """Return (file name, CSV text) of every species on a rank card's list
    for these options, in its order. The list is the card's own (rank_card
    with no page limit), so it raises what the card raises."""
    card = rank_card(data, rank, given, 0, None, q, statuses, sort, year_from, year_to)
    rows = [species_row(member, member["record_count"]) for member in card["members"]]
    parts = [f"species of {card['rank']} {card['name']} ({path_text(card['path'])})",
             *species_options_text(card), records_column_text(data.meta, "in BC, for this list's years")]
    header = [f"BCBN species list for {card['rank']} {card['name']}, exported {date}",
              "List: " + "; ".join(parts), species_source_line(data.meta), R_LINE]
    name = file_name("species", [card["name"], years_part(card)], date)
    return name, csv_text(header, SPECIES_COLUMNS, rows)


def export_hexagon(data, date, cell, q=None, statuses=None, sort=None, year_from=None, year_to=None,
                   rank=None, rank_given=None):
    """Return (file name, CSV text) of every species on a hexagon's list for
    these options, in its order, each with the GBIF search the hexagon panel
    links to for it (its card key and every key merged into it, the
    hexagon, the years counted). The list is the panel's own (cell_species
    with no page limit), so it raises what the panel's list raises."""
    answer = cell_species(data, cell, year_from, year_to, q, None, 0, None, rank, rank_given, statuses, sort)
    years = answer["years_counted"]
    keys = cards_gbif_keys(data.cursor(), [result["specieskey"] for result in answer["results"]])
    rows = [species_row(result, result["records"])
            + [gbif_cell_search_url(keys[result["specieskey"]], answer["cell"], years)]
            for result in answer["results"]]
    parts = [f"species in H3 hexagon {answer['cell']}, a hexagon of about {km2_text(h3.cell_area(answer['cell'], 'km^2'))}"]
    if answer["rank"]:
        label = answer["rank"]
        parts.append(f"only {label['rank']} {label['name']} ({path_text(label['path'])})")
    parts += species_options_text(answer)
    parts.append(records_column_text(data.meta, "for this list's area and years"))
    header = [f"BCBN species list for hexagon {answer['cell']}, exported {date}",
              list_line(parts, answer["reserve_names"]), species_source_line(data.meta), R_LINE]
    name = file_name("species_hexagon",
                     [answer["cell"], answer["rank"]["name"] if answer["rank"] else None, years_part(answer)],
                     date)
    return name, csv_text(header, HEXAGON_COLUMNS, rows)


def reserve_names_text(names):
    """Return the names for the note: every name joined with ", " when
    there are at most RESERVE_NOTE_MAX_NAMES, else the first
    RESERVE_NOTE_MAX_NAMES and then "and 1 more reserve" or "and N more
    reserves"."""
    shown = [one_line(name) for name in names[:RESERVE_NOTE_MAX_NAMES]]
    extra = len(names) - len(shown)
    if extra > 0:
        shown.append(f"and {extra:,} more {'reserve' if extra == 1 else 'reserves'}")
    return ", ".join(shown)


def list_line(parts, names):
    """Return header line 2 of a hexagon or area download: "List: " and
    the parts, then, when names (the reserves its hexagons touch, sorted)
    is not empty, a full stop and RESERVE_NOTE naming them (at most
    RESERVE_NOTE_MAX_NAMES; see reserve_names_text). It stays one line, so
    the file keeps exactly 4 header lines."""
    line = "List: " + "; ".join(parts)
    if names:
        line += "." + RESERVE_NOTE.format(names=reserve_names_text(names))
    return line


def km2_text(value):
    """Write an area for a header line the way the site writes it (km2Text
    in frontend/src/HexagonPanel.jsx): one decimal below 10 km², else the
    nearest km² with commas, halves rounded up ("5.2 km²", "1,504 km²").
    Files name the hexagons' size, never H3's resolution number."""
    if value < 10:
        return f"{to_fixed(value, 1)} km²"
    return f"{int(to_fixed(value, 0)):,} km²"


def degrees(value):
    """Write a box edge for a header line: up to six decimals, no trailing
    zeros ("-120.6", "50")."""
    return format(value, ".6f").rstrip("0").rstrip(".")


# The most shapes header line 2 describes one by one; past this it says how
# many more there are (each is written out in full in the gbif_link
# column), so the line stays readable.
MAX_SHAPES_DESCRIBED = 10


def edges_text(bounds):
    """Return a box's edges for a header line: "west -123.3, south 49.1,
    east -122.9, north 49.4" (bounds as shape_bounds gives them)."""
    return (f"west {degrees(bounds['west'])}, south {degrees(bounds['south'])}, "
            f"east {degrees(bounds['east'])}, north {degrees(bounds['north'])}")


def shape_text(summary):
    """Return one shape for a header line, from its summary in the answer
    (shapes_summary in area.py): "a box west ..., south ..., east ...,
    north ..." or "a polygon with 6 points within west ..., ..." (the box
    around it; the polygon itself is in the gbif_link column)."""
    if summary["type"] == "box":
        return f"a box {edges_text(summary['bounds'])}"
    return f"a polygon with {summary['point_count']:,} points within {edges_text(summary['bounds'])}"


def area_text(answer, from_text=True):
    """Return how header line 2 names the area. An old request's box
    (from_text false, and an area of one box): "the box west ..., south
    ..., east ..., north ...", as before shapes came in. Otherwise its one
    shape ("a box ..."), or "2 shapes (1: a box ...; 2: a polygon ...)", at
    most MAX_SHAPES_DESCRIBED of them, then how many more."""
    if not from_text and answer["box"]:
        return f"the box {edges_text(answer['box'])}"
    summaries = answer["shapes"]
    if len(summaries) == 1:
        return shape_text(summaries[0])
    described = [f"{number}: {shape_text(summary)}"
                 for number, summary in enumerate(summaries[:MAX_SHAPES_DESCRIBED], start=1)]
    more = len(summaries) - len(described)
    if more:
        described.append(f"and {more:,} more {'shape' if more == 1 else 'shapes'}, each written out in the "
                         "gbif_link column")
    return f"{len(summaries):,} shapes ({'; '.join(described)})"


def export_area(data, date, shapes, res, q=None, statuses=None, sort=None,
                year_from=None, year_to=None, rank=None, rank_given=None, area_from_text=False):
    """Return (file name, CSV text) of every species in the hexagons under
    an area (shapes, a list of AreaShape) for these options, in the list's
    order, each with its GBIF taxon keys (taxon_key) and its GBIF search
    inside the area for the years counted; for an area too detailed to
    repeat its outline on every row (the answer's csv_link_once), the rows
    have no link and the header gives the area's link once, with how to use
    the keys with it (AREA_LINK_ONCE_LINES), before the line for R.
    area_from_text says the area came as area text, so header line 2
    describes its shapes (area_text); an old request's box keeps its old
    words. The list is the area search's own (area_species with no page
    limit), so it raises what that raises."""
    answer = area_species(data, shapes, res, year_from, year_to, q, 0, None, rank,
                          rank_given, statuses, sort)
    rows = [species_row(result, result["records"]) + [joined_values(result["taxon_keys"]), result["gbif_link"]]
            for result in answer["results"]]
    count = answer["hexagon_count"]
    size = km2_text(h3.average_hexagon_area(answer["res"], "km^2"))
    parts = [f"species in the {count:,} {'hexagon' if count == 1 else 'hexagons'} of about {size} "
             f"{'' if count == 1 else 'each '}that touch {area_text(answer, area_from_text)}"]
    if answer["rank"]:
        label = answer["rank"]
        parts.append(f"only {label['rank']} {label['name']} ({path_text(label['path'])})")
    parts += species_options_text(answer)
    parts.append(records_column_text(data.meta, "for this list's area and years"))
    header = [f"BCBN species list for an area, exported {date}",
              list_line(parts, answer["reserve_names"]), species_source_line(data.meta), R_LINE]
    name = file_name("species_area", [answer["rank"]["name"] if answer["rank"] else None, years_part(answer)], date)
    if answer["csv_link_once"]:
        # The area's link and how to use it, before the line for R, which
        # then counts every header line.
        extra = [line.format(link=answer["area_gbif_link"]) for line in AREA_LINK_ONCE_LINES]
        header[-1:] = extra + [r_line(len(header) + len(extra))]
    return name, csv_text(header, AREA_COLUMNS, rows)
