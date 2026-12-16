"""
What it does: Searches, filters and sorts the datasets, and gives one in
  full.
Where you see it: Datasets page, the list, its filters and a dataset's
  details; GET /api/datasets, GET /api/datasets/{id}, GET /api/dataset?id=
  and GET /api/export/datasets.
Used by: main.py, export.py and its tests.
Details: below.

Datasets for GET /api/datasets (the list: keyword search, sort, filters,
paging, and the counts the filter options need) and GET /api/datasets/{id}
or GET /api/dataset?id= (one dataset with its fields, including its
location).

The data is datasets.parquet, written by pipeline/build_api_datasets.py:
the Lunaris datasets (pipeline/lunaris/export_lunaris_datasets.py) and the
DataONE datasets (pipeline/dataone/export_dataone_datasets.py), one row per
copy group that filter 3 placed in BC (frontend_group bc_data) or left for
review (pending), catalogue saying which. The DataONE records that are
copies of a Lunaris dataset are among that dataset's other_copies, with
catalogue "DataONE". We do not host the data; each dataset has a link
(link_type "doi" or "url" to the original site, or "dataone_page" to its
DataONE page for a DataONE record with no other page).

Fields left out of every answer (HIDDEN_DATASET_COLUMNS): the harvested
text (*_harvested, kept in the file for checking), markup_cleaned,
copy_rule, access_restricted and access_restricted_source.

Keyword search: the query and the text are written the same way as in
the species search (the search_norm macro of search.py: lower case, no
accents, punctuation turned into spaces). Every word of the query must
start a word somewhere in the title, the abstract or the subjects, so
"eagle" finds "eagles" and "Bald Eagle" but not "beagle".

Sort (sort): relevance (datasets with every word in the title first, then
the most recently issued; only with a search, and the default then),
newest (the default without a search), oldest, or title (A to Z, ignoring
case and accents). Datasets with no issued date go last; ties are broken
by id, so paging is stable. The title sort puts the titles whose first
character is a letter first, A to Z; then those starting with a digit, by
that number (2 before 10), then A to Z; then the rest (a title in Chinese),
A to Z. Any opening bracket or quote mark at the start is skipped first, so
"[City of Surrey]. ..." sorts under C. A to Z is by the title written the
search way, so punctuation inside a title counts as a gap.

Filters, each also in the counts:
  catalogue, final_class, frontend_group
            the repository, class and front end group; each can be given
            more than once (?catalogue=a&catalogue=b) and a dataset
            matching any of the values passes. A repository is a source id
            (datadryad.org, KNB), or the one several sources of the two
            catalogues are counted under (dataset_repositories.csv next to
            this file: DataONE's Dryad with Lunaris's Dryad, and so on).
            frontend_group defaults to bc_data, so pending datasets only
            show when asked for.
  year_from, year_to
            the year of the issued date (when the record was published,
            not when the data were collected), either end open. Datasets
            with no issued date are left out only when one is given.
  organism  a name that must start a word of one of the organism names
            stored for the dataset (both filter 2 runs), written the
            search way; several words must follow each other in one name.
  access    open, restricted or none (no access information). A Lunaris
            dataset: what the original catalogue said when BCBN checked it
            (dataset_source_checks.parquet, November 2026; every value but
            open counts as restricted), else the record's own access right
            (info:eu-repo/semantics/openAccess or restrictedAccess); every
            Lunaris dataset had one on 2026-11-30. A DataONE dataset: none
            (DataONE gives no access field like Lunaris's), so it counts
            under none (Lucia, 2026-11-30); see dataone_access_values for
            adding open or restricted values later. Ticking all three gives
            every dataset.
  mappable  true for only the datasets the map can draw something for
            (the export's mappable column).
  species   a species key: only the datasets with a name linked to that
            species (dataset_species_links.parquet). A key merged into a
            card stands for the card's key. The answer names the species
            (filters.species), so the page can show which one it is.

Links between datasets and species (dataset_species_links.parquet, written
by pipeline/build_api_datasets.py from the Lunaris links of
pipeline/lunaris/export_dataset_species_links.py and the DataONE links):
one row per dataset and organism name, as written in the record, with the
species only when the name links to one (matched exactly, or by a confirmed
row of the hand-checked name list). The dataset endpoint lists the linked
species, each with the names as written that link to it, and the other
names the record gives (other_organisms), so no name is hidden. It also
gives what the source check found for the dataset (source_check, written
by pipeline/lunaris/export_dataset_source_checks.py), or null when the
dataset was not checked; the check covered Lunaris datasets only, so a
DataONE dataset always has null.

The counts for the filter options (options in the response) follow the
search: each filter's counts use the query and the other filters, but not
its own, so ticking one catalogue still shows how many the others have.

The CSV download of the list (export.py) checks its request with the same
dataset_request and reads its rows with the same ordered_datasets, with no
page limit, so it holds exactly the datasets of the list, in its order.

Plain SQL only, so this runs on the cluster's DuckDB 0.10.3.
"""

import csv
from pathlib import Path

from api import dataset_licences
from api.db import (DATASET_DEFAULT_FRONTEND_GROUPS, DATASET_FINAL_CLASSES, DATASET_FRONTEND_GROUPS,
                    LUNARIS_CATALOGUE, SOURCE_ACCESS_OPEN, DataFilesError, sql_text)
from api.search import MIN_QUERY_LENGTH, QueryTooShort, normalise
from api.species import resolve_key, species_labels, without_subgenus

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# The values the filters take (db.py checks every dataset has one of them
# when the API starts), and the front end group shown when none is asked for.
FRONTEND_GROUPS = DATASET_FRONTEND_GROUPS
FINAL_CLASSES = DATASET_FINAL_CLASSES
DEFAULT_FRONTEND_GROUPS = DATASET_DEFAULT_FRONTEND_GROUPS

# The orders the list can be sorted in, and the access rights a record can
# give, with the DataCite rights URI of each.
SORTS = ["relevance", "newest", "oldest", "title"]
ACCESS_URIS = {
    "open": "info:eu-repo/semantics/openAccess",
    "restricted": "info:eu-repo/semantics/restrictedAccess",
}
# The access values a record can have (from its rights, the source check or
# dataone_access_values), and the filter's values: those, then NO_ACCESS for
# a dataset with none (every DataONE dataset for now).
RECORD_ACCESS_VALUES = list(ACCESS_URIS)
NO_ACCESS = "none"
ACCESS_VALUES = RECORD_ACCESS_VALUES + [NO_ACCESS]
# The source check's access values that count as open for the filter.
CHECKED_OPEN = ", ".join(sql_text(value) for value, is_open in SOURCE_ACCESS_OPEN.items() if is_open)

# How long the abstract preview in the list is, at most, in characters.
PREVIEW_LENGTH = 300

# The columns of datasets.parquet no answer returns (see the top of this
# file), besides every column whose name ends in HARVESTED_SUFFIX.
HIDDEN_DATASET_COLUMNS = {"markup_cleaned", "copy_rule", "access_restricted", "access_restricted_source"}
HARVESTED_SUFFIX = "_harvested"

# The repositories of the Catalogue filter: a source counted under another
# repository, or given another name (see the top of this file). Tracked by
# git, next to this file; a test can point this elsewhere.
REPOSITORIES_FILE = Path(__file__).resolve().parent / "dataset_repositories.csv"
REPOSITORY_COLUMNS = ["catalogue", "source", "repository", "repository_name", "note"]


def dataone_access_values():
    """
    Return the access values of DataONE datasets, as {dataset id: "open" or
    "restricted"}: none for now. DataONE gives no access field like
    Lunaris's, and whether to add any (for example from a small
    hand-checked list) is still being decided with Evan. To add some later,
    return them here, for example read from a CSV next to this file; each
    value must be one of RECORD_ACCESS_VALUES (a dataset left out counts as
    NO_ACCESS). prepare_datasets puts them in the
    dataone_access table that DATASET_INDEX_SQL reads, so nothing else needs
    to change (the Access filter and its counts then include them).
    """
    return {}

# What each dataset is searched and filtered on, worked out once when the
# API starts: the title alone (for ranking and the title sort) and the
# title, abstract and subjects together (for finding), written the search
# way; the year of the issued date (never added_to_dataone); the access (a
# Lunaris dataset: what the source check found, as open or restricted, else
# the record's access right; a DataONE dataset: its value in the
# dataone_access table; NO_ACCESS when there is none, which is every DataONE
# dataset for now); the licences the source check found,
# for the list (Lunaris datasets only); and the repository of the Catalogue
# filter (dataset_repositories). For the title
# sort, also what the title starts with, once any "[", "(" or quote marks
# (and spaces) at its start are skipped (title_group: 0 a letter, after
# removing any accent; 1 a digit; 2 anything else) and, for a digit, the
# number it starts with, without leading zeros (title_number; '' for
# none), compared by length and then as text, so any length of number
# sorts in number order.
DATASET_INDEX_SQL = f"""
    CREATE TABLE dataset_search AS
    SELECT d.id,
           ' ' || search_norm(d.title) AS title_norm,
           CASE WHEN regexp_matches(lower(strip_accents(left(d.title_start, 1))), '^[a-z]') THEN 0
                WHEN regexp_matches(d.title_start, '^[0-9]') THEN 1
                ELSE 2 END AS title_group,
           ltrim(regexp_extract(d.title_start, '^[0-9]+'), '0') AS title_number,
           ' ' || search_norm(concat_ws(' ', d.title, d.abstract,
                                        list_aggregate(d.subjects, 'string_agg', ' '))) AS text_norm,
           TRY_CAST(substr(NULLIF(d.issued, ''), 1, 4) AS INTEGER) AS year,
           CASE WHEN d.catalogue = '{LUNARIS_CATALOGUE}'
                THEN CASE WHEN c.access IS NOT NULL
                          THEN CASE WHEN c.access IN ({CHECKED_OPEN}) THEN 'open' ELSE 'restricted' END
                          ELSE coalesce(a.access, '{NO_ACCESS}') END
                ELSE coalesce(x.access, '{NO_ACCESS}') END AS access,
           c.licences AS checked_licences,
           r.repository
    FROM (
        SELECT *, regexp_replace(trim(coalesce(title, '')), '^[[("''“”‘’«»„ ]+', '') AS title_start
        FROM datasets
    ) AS d
    LEFT JOIN (
        SELECT id,
               CASE WHEN bool_or(rights.uri = '{ACCESS_URIS["open"]}') THEN 'open'
                    WHEN bool_or(rights.uri = '{ACCESS_URIS["restricted"]}') THEN 'restricted' END AS access
        FROM (SELECT id, unnest(licences) AS rights FROM datasets)
        GROUP BY id
    ) AS a USING (id)
    LEFT JOIN dataset_source_checks AS c ON c.dataset_id = d.id AND d.catalogue = '{LUNARIS_CATALOGUE}'
    LEFT JOIN dataone_access AS x ON x.id = d.id AND d.catalogue <> '{LUNARIS_CATALOGUE}'
    LEFT JOIN dataset_repositories AS r ON r.catalogue = d.catalogue AND r.source = d.source
"""

# One row per organism name of each dataset, written the search way, so a
# search for a name never runs across two names.
DATASET_ORGANISMS_SQL = """
    CREATE TABLE dataset_organism_names AS
    SELECT id, ' ' || search_norm(name) AS name_norm
    FROM (SELECT id, unnest(organisms) AS name FROM datasets)
"""

# The fields each result in the list has (the detail endpoint has them all
# but HIDDEN_DATASET_COLUMNS). licences are as harvested: a name can be
# long, and some catalogues put HTML in it, so the front end must show it as
# plain text. catalogue says which catalogue a dataset comes from; the
# DataONE fields (added_to_dataone, text_repaired, licence_class,
# boxes_not_listed, boxes_not_listed_extent) are null for a Lunaris
# dataset. Each result also has checked_licences, the licences the source
# check found (null when it found none or did not check), so the list can
# name one where the record has none, and record_licence_set_aside (see
# licence_set_aside).
LIST_FIELDS = ["id", "title", "abstract", "subjects", "publisher", "issued", "catalogue", "source", "source_name",
               "link", "link_type", "licences", "final_class", "frontend_group", "location_type",
               "organism_level", "organisms", "mappable", "copy_count", "other_copies", "added_to_dataone",
               "text_repaired", "licence_class", "boxes_not_listed", "boxes_not_listed_extent"]

# How each sort orders the list; {in_title} is the condition that every
# search word is in the title. Every order ends with the id, so it is stable.
ORDER_BY = {
    "relevance": "CASE WHEN {in_title} THEN 0 ELSE 1 END, NULLIF(d.issued, '') DESC NULLS LAST, d.id",
    "newest": "NULLIF(d.issued, '') DESC NULLS LAST, d.id",
    "oldest": "NULLIF(d.issued, '') ASC NULLS LAST, d.id",
    "title": "s.title_group, length(s.title_number), s.title_number, s.title_norm, d.id",
}

# The tables every list query reads.
FROM_DATASETS = "datasets AS d JOIN dataset_search AS s USING (id)"


class DatasetsRequestError(ValueError):
    """A filter value the datasets do not have, or a sort or filter that
    cannot be used."""


def read_repositories(path=None):
    """
    Read the repository list (REPOSITORIES_FILE, see the top of this file)
    and return its rows as dicts. Raises ValueError when its columns are
    not REPOSITORY_COLUMNS, a row has no catalogue, source, repository or
    repository_name, or a catalogue and source are listed twice.
    """
    path = Path(path or REPOSITORIES_FILE)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != REPOSITORY_COLUMNS:
            raise ValueError(f"{path.name}: the columns must be {', '.join(REPOSITORY_COLUMNS)}")
        rows, seen = [], set()
        for line, row in enumerate(reader, start=2):
            if any(not (row[column] or "").strip() for column in REPOSITORY_COLUMNS[:4]):
                raise ValueError(f"{path.name}, line {line}: catalogue, source, repository and repository_name "
                                 "need a value")
            key = (row["catalogue"], row["source"])
            if key in seen:
                raise ValueError(f"{path.name}, line {line}: {row['catalogue']} {row['source']} is listed twice")
            seen.add(key)
            rows.append(row)
    return rows


def build_repositories(con, rows):
    """
    Make the dataset_repositories table: for every catalogue and source of
    the datasets, the repository the Catalogue filter counts it under and
    its name (the repository list's row when there is one, else the source
    itself and its source_name). Rows of the list for a source the data
    does not have are left unused. Returns the problems (a list of text): a
    source with two names in the data, or a repository given two names.
    """
    con.execute("CREATE TABLE repository_list (catalogue VARCHAR, source VARCHAR, repository VARCHAR, "
                "repository_name VARCHAR)")
    if rows:
        con.executemany("INSERT INTO repository_list VALUES (?, ?, ?, ?)",
                        [[r["catalogue"], r["source"], r["repository"], r["repository_name"]] for r in rows])
    problems = [f"datasets.parquet gives {catalogue} source {source} more than one source_name"
                for catalogue, source in con.execute(
                    """SELECT catalogue, source FROM datasets GROUP BY catalogue, source
                       HAVING count(DISTINCT source_name) > 1 ORDER BY 1, 2""").fetchall()]
    con.execute("""
        CREATE TABLE dataset_repositories AS
        SELECT p.catalogue, p.source, coalesce(m.repository, p.source) AS repository,
               coalesce(m.repository_name, p.source_name) AS repository_name
        FROM (SELECT catalogue, source, min(source_name) AS source_name FROM datasets GROUP BY catalogue, source) AS p
        LEFT JOIN repository_list AS m ON m.catalogue = p.catalogue AND m.source = p.source""")
    problems += [f"repository {repository} has more than one name ({names}); give its sources one name in "
                 f"{REPOSITORIES_FILE.name}"
                 for repository, names in con.execute(
                     """SELECT repository, string_agg(DISTINCT repository_name, ' / ') FROM dataset_repositories
                        GROUP BY repository HAVING count(DISTINCT repository_name) > 1 ORDER BY 1""").fetchall()]
    return problems


def build_dataone_access(con, values):
    """Make the dataone_access table DATASET_INDEX_SQL reads, from
    {dataset id: access} (dataone_access_values). Raises DataFilesError
    for a value that is not one of RECORD_ACCESS_VALUES (open or
    restricted)."""
    wrong = sorted(dataset_id for dataset_id, access in values.items() if access not in RECORD_ACCESS_VALUES)
    if wrong:
        raise DataFilesError(f"The API cannot start; DataONE access values must be one of {', '.join(RECORD_ACCESS_VALUES)}: "
                             + ", ".join(wrong[:10]))
    con.execute("CREATE TABLE dataone_access (id VARCHAR, access VARCHAR)")
    if values:
        con.executemany("INSERT INTO dataone_access VALUES (?, ?)", [[i, a] for i, a in sorted(values.items())])


def shown_columns(con):
    """Return the columns of datasets.parquet the detail returns: every one
    but HIDDEN_DATASET_COLUMNS and the *_harvested ones."""
    names = [row[0] for row in con.execute("DESCRIBE datasets").fetchall()]
    return [name for name in names if name not in HIDDEN_DATASET_COLUMNS and not name.endswith(HARVESTED_SUFFIX)]


def prepare_datasets(data):
    """
    Build what the dataset endpoints need, once, when the API starts (after
    prepare_search, which makes the search_norm macro): the repositories of
    the Catalogue filter and the DataONE access values (both read by the
    search index), the dataset_search and dataset_organism_names tables, a
    lookup from each other copy's id to the id shown for its group (so a
    link to any copy finds the dataset, a DataONE copy of a Lunaris dataset
    too), the readable name of each repository, the columns the detail
    returns, and the hand-decided list of datasets whose own licence is set
    aside (dataset_licences.py). Raises DataFilesError when the repository
    list or the licence list is unreadable or does not fit the data, so the
    API does not start.
    """
    con = data.connection
    try:
        repositories = read_repositories()
    except (OSError, ValueError) as error:
        raise DataFilesError(f"The API cannot start; the repository list cannot be read: {error}") from error
    problems = build_repositories(con, repositories)
    if problems:
        raise DataFilesError("The API cannot start; problems with the repositories:\n  - " + "\n  - ".join(problems))
    build_dataone_access(con, dataone_access_values())
    con.execute(DATASET_INDEX_SQL)
    con.execute(DATASET_ORGANISMS_SQL)
    data.dataset_copies = dict(con.execute(
        "SELECT c.id, d.id FROM (SELECT id, unnest(other_copies) AS c FROM datasets) AS d").fetchall())
    data.dataset_catalogues = dict(con.execute(
        "SELECT DISTINCT repository, repository_name FROM dataset_repositories ORDER BY repository").fetchall())
    data.dataset_columns = shown_columns(con)
    try:
        decisions = dataset_licences.read_hand_decisions()
    except (OSError, ValueError) as error:
        raise DataFilesError(f"The API cannot start; the licence hand decisions cannot be read: {error}") from error
    problems = dataset_licences.hand_decision_problems(con.cursor(), decisions)
    if problems:
        raise DataFilesError("The API cannot start; problems with the licence hand decisions:\n  - "
                             + "\n  - ".join(problems))
    data.licence_decisions = decisions


def licence_set_aside(data, dataset_id):
    """Return why a dataset's own licence is set aside (the reason from the
    hand-decided list, which the page shows), or None for every dataset not
    on the list."""
    decision = data.licence_decisions.get(dataset_id)
    return decision["reason"] if decision else None


def check_values(name, given, allowed, hint=None):
    """Raise DatasetsRequestError if any value given is not one of allowed.
    The message lists the allowed values, or gives hint instead when there
    are too many to list."""
    unknown = [value for value in given if value not in allowed]
    if unknown:
        raise DatasetsRequestError(
            f"Unknown {name} {', '.join(repr(v) for v in unknown)}; "
            + (hint or f"it can be one of: {', '.join(allowed)}."))


def build_conditions(words, organism, filters):
    """
    Return the conditions of a list request, by name, each as (SQL,
    parameters): the search words ("query"), the organism phrase
    ("organism"), and each filter in filters (a dict from name to its
    value; empty values are left out; species is a card key). The words
    and the phrase only hold letters, digits and single spaces once
    written the search way, so they are safe inside LIKE patterns.
    """
    conditions = {}
    if words:
        conditions["query"] = (" AND ".join(["s.text_norm LIKE '% ' || ? || '%'"] * len(words)), list(words))
    if organism:
        conditions["organism"] = (
            "d.id IN (SELECT id FROM dataset_organism_names WHERE name_norm LIKE '% ' || ? || '%')", [organism])
    for name, column in (("catalogue", "s.repository"), ("final_class", "d.final_class"),
                         ("frontend_group", "d.frontend_group"), ("access", "s.access")):
        if filters.get(name):
            conditions[name] = (f"list_contains(CAST(? AS VARCHAR[]), {column})", [filters[name]])
    year_from, year_to = filters.get("year_from"), filters.get("year_to")
    if year_from is not None or year_to is not None:
        conditions["published"] = ("s.year BETWEEN ? AND ?",
                                   [year_from if year_from is not None else -1,
                                    year_to if year_to is not None else 99999])
    if filters.get("mappable"):
        conditions["mappable"] = ("d.mappable", [])
    if filters.get("species"):
        conditions["species"] = (
            "d.id IN (SELECT dataset_id FROM dataset_species_links WHERE specieskey = ?)", [filters["species"]])
    return conditions


def where_clause(conditions, leave_out=None):
    """Return (SQL condition, parameters) joining every condition but the
    one named leave_out (for that filter's own counts)."""
    parts, params = ["TRUE"], []
    for name, (sql, values) in conditions.items():
        if name != leave_out:
            parts.append(f"({sql})")
            params.extend(values)
    return " AND ".join(parts), params


def preview(text):
    """Return the start of an abstract for the list: up to PREVIEW_LENGTH
    characters, cut at a space, with "..." when cut."""
    if not text or len(text) <= PREVIEW_LENGTH:
        return text
    cut = text[:PREVIEW_LENGTH].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:.") + "..."


def grouped_counts(cursor, conditions, leave_out, column):
    """Return {value: count} of the datasets matching every condition but
    leave_out, grouped by column."""
    condition, params = where_clause(conditions, leave_out)
    return dict(cursor.execute(
        f"SELECT {column}, count(*) FROM {FROM_DATASETS} WHERE {condition} GROUP BY {column}", params).fetchall())


def option_counts(cursor, conditions, leave_out, column, selected=(), allowed=None, names=None):
    """
    Return the counts for one filter's options: each value with how many
    datasets match the query and the other filters. A value that is
    selected, or in allowed, is listed even when its count is 0; with
    allowed, only those values are listed, in that order. With names (a
    dict from value to readable name), each value also has its name.
    """
    counts = grouped_counts(cursor, conditions, leave_out, column)
    if allowed is not None:
        counts = {value: counts.get(value, 0) for value in allowed}
    for value in selected:
        counts.setdefault(value, 0)
    options = []
    for value, count in counts.items():
        option = {"value": value, "count": count}
        if names is not None:
            option["name"] = names.get(value, value)
        options.append(option)
    if allowed is not None:
        return options
    return sorted(options, key=lambda o: (-o["count"], o.get("name") or o["value"]))


def published_counts(cursor, conditions):
    """
    Return the counts for the Published filter: each issued year with its
    datasets, how many have no issued date, and all_years, the first and
    last issued year of every dataset the page can show (only the front end
    groups asked for count, not the query or the other filters), for the
    year boxes' placeholders.
    """
    counts = grouped_counts(cursor, conditions, "published", "s.year")
    condition, params = where_clause({"frontend_group": conditions["frontend_group"]})
    first, last = cursor.execute(
        f"SELECT min(s.year), max(s.year) FROM {FROM_DATASETS} WHERE {condition}", params).fetchone()
    return {"years": [{"year": year, "count": counts[year]} for year in sorted(y for y in counts if y is not None)],
            "no_date": counts.get(None, 0), "all_years": {"first": first, "last": last}}


def normalised_words(cursor, text, what):
    """Return text written the search way, or None when it is empty; raise
    QueryTooShort when it is too short."""
    if text is None or not text.strip():
        return None
    normalised = normalise(cursor, text)
    if len(normalised.replace(" ", "")) < MIN_QUERY_LENGTH:
        raise QueryTooShort(f"{what} needs at least {MIN_QUERY_LENGTH} letters or digits; got {text!r}.")
    return normalised


def species_filter(data, cursor, key):
    """Return the species a species filter asks for, as {specieskey,
    requested_key, merged_from, col_name, english_name}, or None when key
    is empty. A key merged into a card gives the card. Raises
    DatasetsRequestError for a key with no card."""
    if not key:
        return None
    card_key, merged_from = resolve_key(key, data.merged_keys)
    label = species_labels(cursor, [card_key]).get(card_key)
    if label is None:
        raise DatasetsRequestError(f"Unknown species {key!r}; use the key of a species with a card on the site.")
    return {"specieskey": card_key, "requested_key": key, "merged_from": merged_from, **label}


def dataset_request(data, cursor, query=None, catalogue=None, final_class=None, frontend_group=None,
                    sort=None, year_from=None, year_to=None, organism=None, access=None, mappable=False,
                    species=None):
    """
    Check one request for the list of datasets and work out what it asks
    for, so the list (list_datasets) and the CSV download (export.py) keep
    exactly the same datasets in exactly the same order. Returns a dict:
    query (as given), normalised (the query written the search way, or
    None), words, organism (as given, or None when not used), sort (the
    default filled in), filters, species_asked (see species_filter),
    conditions (see build_conditions), and condition, params, order_by and
    order_params, ready for the SQL. Raises QueryTooShort for a query or
    organism with fewer than MIN_QUERY_LENGTH letters or digits, and
    DatasetsRequestError for an unknown value or species, relevance
    without a query, or year_from after year_to.
    """
    frontend_group = frontend_group or list(DEFAULT_FRONTEND_GROUPS)
    check_values("frontend_group", frontend_group, FRONTEND_GROUPS)
    check_values("final_class", final_class or [], FINAL_CLASSES)
    check_values("catalogue", catalogue or [], data.dataset_catalogues,
                 hint="use a value from options.catalogue (a repository such as catalogue.data.gov.bc.ca).")
    check_values("access", access or [], ACCESS_VALUES)
    species_asked = species_filter(data, cursor, species)
    if year_from is not None and year_to is not None and year_from > year_to:
        raise DatasetsRequestError(f"year_from ({year_from}) is after year_to ({year_to}).")

    normalised = normalised_words(cursor, query, "Search")
    words = normalised.split() if normalised else []
    organism_phrase = normalised_words(cursor, organism, "The organism search")
    sort = sort or ("relevance" if words else "newest")
    check_values("sort", [sort], SORTS)
    if sort == "relevance" and not words:
        raise DatasetsRequestError("sort=relevance needs a search (q); use newest, oldest or title.")

    filters = {"catalogue": catalogue or [], "final_class": final_class or [], "frontend_group": frontend_group,
               "access": access or [], "year_from": year_from, "year_to": year_to, "mappable": mappable,
               "species": species_asked["specieskey"] if species_asked else None}
    conditions = build_conditions(words, organism_phrase, filters)
    condition, params = where_clause(conditions)
    # The relevance sort asks again whether every word is in the title.
    in_title = " AND ".join(["s.title_norm LIKE '% ' || ? || '%'"] * len(words)) or "TRUE"
    return {"query": query, "normalised": normalised, "words": words,
            "organism": organism if organism_phrase else None, "sort": sort, "filters": filters,
            "species_asked": species_asked, "conditions": conditions, "condition": condition,
            "params": params, "order_by": ORDER_BY[sort].format(in_title=in_title),
            "order_params": list(words) if sort == "relevance" else []}


def ordered_datasets(cursor, request, columns, limit=None, offset=0):
    """
    Return the rows of the datasets a request keeps (dataset_request), in
    its order: columns is the SQL list of what to read (from d, the
    datasets, and s, dataset_search). With a limit, only that many rows
    from offset on (one page of the list); with none, every row (the CSV
    download).
    """
    page_sql, page_params = ("LIMIT ? OFFSET ?", [limit, offset]) if limit is not None else ("", [])
    return cursor.execute(
        f"""SELECT {columns} FROM {FROM_DATASETS}
            WHERE {request["condition"]}
            ORDER BY {request["order_by"]}
            {page_sql}""",
        request["params"] + request["order_params"] + page_params).fetchall()


def list_datasets(data, query=None, catalogue=None, final_class=None, frontend_group=None,
                  page=1, page_size=DEFAULT_PAGE_SIZE, sort=None, year_from=None, year_to=None,
                  organism=None, access=None, mappable=False, species=None):
    """
    Return one page of datasets matching the query and filters, in the order
    sort asks for (see the top of this file), with the total, the sort and
    filters used and the counts for the filter options. Raises QueryTooShort
    for a query or organism with fewer than MIN_QUERY_LENGTH letters or
    digits, and DatasetsRequestError for an unknown value or species,
    relevance without a query, or year_from after year_to (see
    dataset_request, which checks the request for the CSV download too).
    """
    cursor = data.cursor()
    request = dataset_request(data, cursor, query, catalogue, final_class, frontend_group, sort,
                              year_from, year_to, organism, access, mappable, species)
    normalised, sort, filters = request["normalised"], request["sort"], request["filters"]
    frontend_group, species_asked, conditions = (filters["frontend_group"], request["species_asked"],
                                                 request["conditions"])
    total = cursor.execute(f"SELECT count(*) FROM {FROM_DATASETS} WHERE {request['condition']}",
                           request["params"]).fetchone()[0]

    columns = ", ".join(f"d.{field}" for field in LIST_FIELDS) + ", s.checked_licences"
    rows = ordered_datasets(cursor, request, columns, page_size, (page - 1) * page_size)

    results = []
    for row in rows:
        result = dict(zip(LIST_FIELDS + ["checked_licences"], row))
        result["abstract_preview"] = preview(result.pop("abstract"))
        result["record_licence_set_aside"] = licence_set_aside(data, result["id"])
        results.append(result)

    mappable_count = grouped_counts(cursor, conditions, "mappable", "d.mappable").get(True, 0)
    return {
        "query": query,
        "normalised_query": normalised,
        "sort": sort,
        "filters": {"catalogue": filters["catalogue"], "final_class": filters["final_class"],
                    "frontend_group": frontend_group, "year_from": year_from, "year_to": year_to,
                    "organism": request["organism"], "access": filters["access"],
                    "mappable": bool(mappable), "species": species_asked},
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": -(-total // page_size),
        "results": results,
        "options": {
            "catalogue": option_counts(cursor, conditions, "catalogue", "s.repository", selected=filters["catalogue"],
                                       names=data.dataset_catalogues),
            "final_class": option_counts(cursor, conditions, "final_class", "d.final_class",
                                         allowed=FINAL_CLASSES),
            "frontend_group": option_counts(cursor, conditions, "frontend_group", "d.frontend_group",
                                            allowed=FRONTEND_GROUPS),
            "access": option_counts(cursor, conditions, "access", "s.access", allowed=ACCESS_VALUES),
            "published": published_counts(cursor, conditions),
            "location": [{"value": "mappable", "count": mappable_count}],
        },
    }


def linked_species(cursor, dataset_id):
    """
    Return (species, other_organisms) for one dataset, from its organism
    names in dataset_species_links, in the order the record gives them.
    species lists each linked species once: {specieskey, col_name,
    english_name, names_as_written}, names_as_written being each name in
    the record that links to it, with same_as_shown true when, written the
    search way, it is the card's name (also without a subgenus) or its
    English name, so the page need not repeat it. other_organisms are the
    names that do not link, as written.
    """
    rows = cursor.execute(
        """SELECT name_as_written, specieskey FROM dataset_species_links
           WHERE dataset_id = ? ORDER BY position""", [dataset_id]).fetchall()
    labels = species_labels(cursor, {key for _, key in rows if key})
    species, other = {}, []
    for name, key in rows:
        if key is None:
            other.append(name)
            continue
        if key not in species:
            label = labels[key]
            shown = {label["col_name"], without_subgenus(label["col_name"]), label["english_name"]}
            species[key] = {"specieskey": key, **label, "names_as_written": [],
                            "shown_norms": {normalise(cursor, name) for name in shown if name}}
        species[key]["names_as_written"].append(
            {"name": name, "same_as_shown": normalise(cursor, name) in species[key]["shown_norms"]})
    for entry in species.values():
        del entry["shown_norms"]
    return list(species.values()), other


def get_dataset(data, dataset_id):
    """
    Return one dataset with every field but HIDDEN_DATASET_COLUMNS and the
    harvested text (data.dataset_columns), or None for an unknown id. The id
    of another copy of a dataset gives the copy that is shown, with
    requested_copy set to the id asked for (a DataONE copy of a Lunaris
    dataset gives the Lunaris dataset). species and other_organisms are its
    organism names, linked to species or not (linked_species), source_check
    is what the source check found (None when not checked, and always for a
    DataONE dataset, which the check did not cover), and
    record_licence_set_aside why its own licence is not shown (None unless
    it is on the hand-decided list; see licence_set_aside).
    """
    requested_copy = None
    shown_id = data.dataset_copies.get(dataset_id)
    if shown_id is not None:
        requested_copy, dataset_id = dataset_id, shown_id
    cursor = data.cursor()
    columns = ", ".join('"' + name.replace('"', '""') + '"' for name in data.dataset_columns)
    cursor.execute(f"SELECT {columns} FROM datasets WHERE id = ?", [dataset_id])
    row = cursor.fetchone()
    if row is None:
        return None
    dataset = dict(zip([column[0] for column in cursor.description], row))
    dataset["requested_copy"] = requested_copy
    dataset["species"], dataset["other_organisms"] = linked_species(cursor, dataset_id)
    dataset["source_check"] = (source_check(cursor, dataset_id) if dataset["catalogue"] == LUNARIS_CATALOGUE
                               else None)
    dataset["record_licence_set_aside"] = licence_set_aside(data, dataset_id)
    return dataset


def source_check(cursor, dataset_id):
    """Return what the source check found for one dataset (every column but
    the id), or None when it was not checked."""
    cursor.execute("SELECT * EXCLUDE (dataset_id) FROM dataset_source_checks WHERE dataset_id = ?", [dataset_id])
    row = cursor.fetchone()
    if row is None:
        return None
    return dict(zip([column[0] for column in cursor.description], row))
