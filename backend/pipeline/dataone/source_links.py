"""
What it does: Picks which link the Datasets page gives a DataONE record:
  its DOI, a page at the original source, or its DataONE page.
When to run: Never run on its own; used by export_dataone_datasets.py
  (D9), pipeline/build_api_datasets.py and
  exploration/dataone/check_source_links.py.
Where it runs: either.
Input: none (the record's id, seriesId and webUrl come from the caller).
Output: none; it returns the link and its link_type.
Rules:
  1. A DOI in the id or seriesId: https://doi.org/<DOI> ("doi").
  2. A tDAR id that writes its DOI with ":": that DOI ("doi"), for the
     link only.
  3. Else a landing page on the repository's own site, then any other
     landing page ("url"), from webUrl, then seriesId, then id.
  4. Else the record's DataONE page ("dataone_page"); a file download,
     metadata document or data service is never a "url" link.
Details: below.

Which link the Datasets page gives a DataONE record (Lucia's rules of
2026-11-30, from the read-only check exploration/dataone/check_source_links.py,
which uses the same functions):

  1. a DOI in the id or seriesId (copy_groups.main_doi): https://doi.org/<DOI>,
     link_type "doi";
  2. a tDAR record whose id holds a DOI written with ":" instead of "/"
     ("doi:10.6067:XCV80V8FSZ_meta$v=1475610000352"): that ":" made "/" again
     and the "_meta$v=..." part dropped (tdar_doi), link_type "doi". Only
     for the link: the copy groups never see it;
  3. a web page at the original source, picked from the record's stored
     links (pick_link), exactly as stored (http or https as it is),
     link_type "url", the same meaning as for Lunaris;
  4. otherwise (only a metadata XML file, a data service address, or no
     link at all) the record's DataONE page, link_type "dataone_page".
A DOI found only in webUrl is not used for the copy groups.

Where a record's source links are (source_links): webUrl; seriesId when it
is a web address; the id when it is a web address (EDI and LTER: the PASTA
address of the metadata document).

What kind a link is (kind_of), the first rule that holds:
  file_download      an ftp:// address, or a path ending in a file
                     extension (FILE_EXTENSIONS);
  metadata_document  a PASTA metadata address (/package/metadata/eml/);
  data_service       an API or service address (/api/, thredds, erddap,
                     OGC services, opendap);
  resolver           doi.org, dx.doi.org or hdl.handle.net;
  landing_page       any other http or https address;
  other              anything else.

The pick (pick_link): (1) a landing page or resolver on the repository's
own site (OWN_SITES and OWN_PREFIXES), not a site home page; (2) any other
landing page or resolver that is not a site home page; (3) a file
download, metadata document or data service; (4) nothing. Within a step,
webUrl comes first, then seriesId, then id, in their stored order. Only
steps 1 and 2 give a link_type "url" link; step 3 is not a page.
"""

import re
from urllib.parse import quote, urlsplit

DATAONE_VIEW = "https://search.dataone.org/view/"
DOI_LINK = "https://doi.org/"

FILE_EXTENSIONS = {"zip", "csv", "nc", "xml", "txt", "tif", "tiff", "tar", "gz", "tgz", "xlsx", "xls", "json",
                   "shp", "kmz", "kml", "dat", "hdf", "h5", "pdf", "doc", "docx", "rar", "7z", "e00", "dbf", "asc"}
SERVICE = re.compile(r"/api/|thredds|erddap|[?&]service=|/wms|/wfs|opendap|/geoserver/", re.I)
RESOLVERS = {"doi.org", "dx.doi.org", "hdl.handle.net"}
METADATA = re.compile(r"/package/metadata/eml/", re.I)
# Each repository's own sites (host endings), from the repository names and
# the addresses seen in the records.
OWN_SITES = {
    "OBIS": ["obis.org"], "USGS_SDC": ["usgs.gov", "sciencebase.gov"], "EDI": ["edirepository.org", "lternet.edu"],
    "LTER": ["lternet.edu", "edirepository.org"], "BCODMO": ["bco-dmo.org"], "ORNLDAAC": ["ornl.gov"],
    "KNB": ["ecoinformatics.org", "knb.ecoinformatics.org"], "NCEI": ["noaa.gov"], "BOREALIS": ["borealisdata.ca"],
    "TDAR": ["tdar.org"], "HYDROSHARE": ["hydroshare.org"], "ESA": ["esapubs.org", "ecoinformatics.org"],
    "ARCTIC": ["arcticdata.io"], "FEMC": ["uvm.edu", "vmc.uvm.edu", "femc.uvm.edu"], "TFRI": ["tfri.gov.tw"],
    "OBIS_SEAMAP": ["seamap.env.duke.edu"], "GOA": ["gulfofalaska.net", "aoos.org"], "ISRIC": ["isric.org"],
    "METAGRIL": [],
}
# A resolver address counts as the repository's own when its DOI or handle prefix is the repository's.
OWN_PREFIXES = {"BOREALIS": ["hdl.handle.net/10864/", "doi.org/10.5683/"], "USGS_SDC": ["doi.org/10.5066/"],
                "ORNLDAAC": ["doi.org/10.3334/"], "EDI": ["doi.org/10.6073/"], "LTER": ["doi.org/10.6073/"]}
# A tDAR id holding a DOI written with ":" between prefix and suffix, then
# "_meta" and a version stamp: "doi:10.6067:XCV80V8FSZ_meta$v=1475610000352".
TDAR = "TDAR"
TDAR_DOI = re.compile(r"^doi:(10\.\d{4,9}):([A-Za-z0-9.]+)(?:_meta(?:\$v=\d+)?)?$")


# --- Links of one record -----------------------------------------------------------

def values(value):
    """Return a stored field as a list of non-empty texts."""
    if value is None or (isinstance(value, float) and value != value):
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value if v is not None and str(v).strip()]


def is_address(text):
    """Return True if a text is a web or ftp address (starts with http://, https:// or ftp://)."""
    return bool(re.match(r"^(https?|ftp)://", text.strip(), re.I))


def source_links(record):
    """Return a record's source links as [(field, address)], each address once: webUrl, then seriesId and id when they are addresses."""
    found = [("webUrl", v.strip()) for v in values(record.get("webUrl"))]
    found += [("seriesId", v.strip()) for v in values(record.get("seriesId")) if is_address(v)]
    found += [("id", record["id"].strip())] if is_address(record["id"]) else []
    seen, kept = set(), []
    for field, link in found:
        if link not in seen:
            seen.add(link)
            kept.append((field, link))
    return kept


def host_of(link):
    """Return the host of an address in lower case, without "www.", or '' when there is none."""
    host = (urlsplit(link).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def kind_of(link):
    """Return the kind of one link (see the rules at the top of this file)."""
    parts = urlsplit(link)
    scheme = parts.scheme.lower()
    if scheme == "ftp":
        return "file_download"
    if scheme not in ("http", "https"):
        return "other"
    last = parts.path.rstrip("/").rsplit("/", 1)[-1].lower()
    extension = last.rsplit(".", 1)[-1] if "." in last else ""
    if extension in FILE_EXTENSIONS:
        return "file_download"
    if METADATA.search(link):
        return "metadata_document"
    if SERVICE.search(link):
        return "data_service"
    if host_of(link) in RESOLVERS:
        return "resolver"
    return "landing_page"


def is_home_page(link):
    """Return True for a site's home page: an address with no path (or only "/") and no query."""
    parts = urlsplit(link)
    return parts.path.strip("/") == "" and not parts.query


def is_own_site(link, datasource):
    """Return True if a link is on the repository's own site (OWN_SITES), or a resolver with the repository's own prefix (OWN_PREFIXES)."""
    host = host_of(link)
    if any(host == site or host.endswith("." + site) for site in OWN_SITES.get(datasource, [])):
        return True
    bare = re.sub(r"^https?://(dx\.)?", "", link, flags=re.I).lower()
    return any(bare.startswith(prefix) for prefix in OWN_PREFIXES.get(datasource, []))


def looks_broken(link):
    """Return why a link looks broken ('' when it does not): a space, a doubled slash in the path, no host, or an ending in "=" or "?"."""
    parts = urlsplit(link)
    reasons = []
    if re.search(r"\s", link):
        reasons.append("space in the address")
    if "//" in parts.path:
        reasons.append("doubled slash in the path")
    if parts.scheme.lower() in ("http", "https", "ftp") and not parts.hostname:
        reasons.append("no host")
    if link.endswith(("=", "?")):
        reasons.append("ends with = or ?")
    return "; ".join(reasons)


def pick_link(links, datasource):
    """
    Return (address, kind, step) of the link the rule picks for one record,
    from [(field, address)] in their order (see the rule at the top), or
    ('', 'nothing', 4) when there is none.
    """
    pageish = [(link, kind_of(link)) for _f, link in links if kind_of(link) in ("landing_page", "resolver")]
    for link, kind in pageish:
        if is_own_site(link, datasource) and not is_home_page(link):
            return link, kind, 1
    for link, kind in pageish:
        if not is_home_page(link):
            return link, kind, 2
    for _f, link in links:
        if kind_of(link) in ("file_download", "metadata_document", "data_service"):
            return link, kind_of(link), 3
    return "", "nothing", 4


# --- The link the page gives -----------------------------------------------------------

def dataone_page(record_id):
    """Return a record's DataONE page: https://search.dataone.org/view/ and the URL-encoded id."""
    return DATAONE_VIEW + quote(record_id, safe="")


def tdar_doi(record_id, datasource):
    """
    Return the DOI hidden in a tDAR id written with ":" instead of "/"
    ("doi:10.6067:XCV80V8FSZ_meta$v=..." gives "10.6067/XCV80V8FSZ"), or ''
    for any other record. Only the ":" between prefix and suffix is changed
    and the "_meta$v=..." part dropped.
    """
    if datasource != TDAR:
        return ""
    match = TDAR_DOI.match(str(record_id))
    return f"{match.group(1)}/{match.group(2)}" if match else ""


def record_link(record):
    """
    Return (link, link_type, rule) for one record, a dict with id,
    datasource, doi (copy_groups.main_doi: a DOI in the id or seriesId),
    seriesId and webUrl: rule 1 to 4 at the top of this file.
    """
    if record.get("doi"):
        return DOI_LINK + record["doi"], "doi", 1
    hidden = tdar_doi(record["id"], record["datasource"])
    if hidden:
        return DOI_LINK + hidden, "doi", 2
    link, _kind, step = pick_link(source_links(record), record["datasource"])
    if step in (1, 2):
        return link, "url", 3
    return dataone_page(record["id"]), "dataone_page", 4
