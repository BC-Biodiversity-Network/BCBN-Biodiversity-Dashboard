"""
What it does: Works out each DataONE record's licence class from its
  licence fields (and, for records with an original document, its
  licence text).
When to run: Never run on its own; used by export_dataone_datasets.py
  (D9).
Where it runs: the Mac.
Input:
  - The record's licenseName, licenseDescription and licenseUrl, from
    the caller.
  - originals/index.csv and the saved documents in
    data/dataone/harvest_2026_11_18/originals/. Written by
    fetch_multibox_documents.py (D3).
Output: none; it returns the class and the rule that gave it.
Rules:
  1. Each value: placeholder; the licences it names; "similar to" a
     licence is unsure; two different licences is unsure; one licence;
     a CC licence with no version is unsure; not public is access
     restricted; "public" alone is a placeholder; a link naming no
     licence, or terms of use, is custom terms; else unsure (V1 to V11).
  2. Each record: a real licence beats a placeholder; two different real
     ones is a conflict; any unsure value makes it unsure; else access
     restricted, custom terms, placeholder, none (R1 to R6).
  3. Only a licenseDescription value sets access_restricted.
Details: below.

The licence classes of DataONE records, for the export
(export_dataone_datasets.py).

The rules are the ones of the read-only licence check of 2026-11-25
(exploration/dataone/check_licences.py), copied here so the pipeline does
not import from exploration/; that script stays as it was, so its saved
results can be made again. Its results on the 5,071 shown records:
CC0 2,546, CC BY 3.0 1,087, CC BY 4.0 584, custom terms 388, none 286,
placeholder 37, access restricted 28, unsure 25; conflict 0; the access
restricted flag on 28 records.

Where the licence text comes from
  - the three licence fields of DataONE's search index, as harvested:
    licenseName, licenseDescription and licenseUrl;
  - for records with a saved original document (records with more than
    one box, fetched by fetch_multibox_documents.py), the licence elements
    of that document (ORIGINAL_TEXT). Only 6 EDI records get a licence
    this way (from EML intellectualRights).
  The check also read 2 saved Dryad JSON-LD documents of a test under
  Results/; those are not pipeline data and are not read here.

How one raw value is mapped (map_value); the first rule that holds wins
  V1 placeholder     the whole value, lower case with only letters and digits
                     kept, is in PLACEHOLDERS ("copyright", "restricted", ...).
  V2 licence names   every licence the value names is collected (Creative
                     Commons links and codes, SPDX ids, CC words with a
                     version, CC0 words, public domain words, the Open
                     Government Licence - Canada, Open Data Commons links).
  V3 unsure          the value says its terms are "similar to" a licence.
  V4 unsure          the value names two or more different licences.
  V5 that licence    the value names exactly one licence.
  V6 unsure          a CC licence with no version, or CC0's waiver words with
                     no licence name.
  V7 access restr.   the value says the data are not public or must be
                     requested (RESTRICTED).
  V8 placeholder     a short value that only says "public" or "no
                     restrictions" and names no licence.
  V9 custom terms    a link that names no licence.
  V10 custom terms   text with terms of use (cite, credit, permission, ...).
  V11 unsure         nothing above holds.

One licence per record (decide), in this order
  R1 a real licence beats a placeholder; R2 two different real licences is
  a conflict; R3 a licenseDescription value that says the data are not
  public or must be requested sets access_restricted (other fields never
  do); R4 any unsure value makes the record unsure; R5 one real licence;
  R6 else access restricted, else custom terms, else placeholder, else none.
"""

import gzip
import html
import os
import re

import pandas as pd
from lxml import etree

INDEX_FIELDS = ["licenseName", "licenseDescription", "licenseUrl"]

# Original-document elements whose text is licence text.
ORIGINAL_TEXT = re.compile(r"^(intellectualRights|licensed|useLimitation|otherConstraints|useConstraints|"
                           r"accessConstraints|MD_LegalConstraints|MD_Constraints)$")

# Values that are not a licence (V1), compared with only letters and digits kept, lower case.
PLACEHOLDERS = {"copyright", "otherrestrictions", "restricted", "other", "license", "licence", "none",
                "unknown", "na", "notspecified", "notapplicable", "accessconstraints", "uselimitation",
                "intellectualpropertyrights", "copyrightotherrestrictions", "rights"}
# Short values that only say the data are public or unrestricted (V8).
PUBLIC_ONLY = re.compile(r"^(access ?level:? ?public|public|no restrictions?\.?|unrestricted\.?|"
                         r"none\.?|data (is|are) public(al)?ly available\.?|publicly available\.?|open access\.?)$")
# Text saying the data are not public or must be requested (V7 and the access_restricted flag).
RESTRICTED = re.compile(
    r"\bnot public\b|not (currently )?(available|accessible) (for|to the|to) public|"
    r"not (publicly|openly) available|can be requested|must be requested|\b(up)?on request\b|"
    r"request access|contact [^.]{0,80}\b(for|to (request|obtain|get)) (access|the data|these data)|"
    r"\b(usage|use|access)( is| are)? restricted to\b|strict sharing rules|(only )?available only to|only available to|members only|"
    r"closed access")
# Words that make a text terms of use (V10).
TERMS = re.compile(r"\bcit(e|ed|ing|ation)\b|acknowledg|\bcredit|permission|commercial|warrant|liabilit|"
                   r"disclaim|responsib|intellectual property|\bnorms\b|terms|conditions|reproduc|distribut|"
                   r"publication|co-?author|copyright|\brights?\b|licen[cs]|(not|never) to be used|may not be used")

CC_NAMES = {"by": "CC BY", "by-sa": "CC BY-SA", "by-nc": "CC BY-NC", "by-nd": "CC BY-ND",
            "by-nc-sa": "CC BY-NC-SA", "by-nc-nd": "CC BY-NC-ND"}
# Classes that are not a real licence.
NOT_REAL = {"custom terms", "access restricted", "placeholder", "unsure", "none"}


# --- Small helpers ------------------------------------------------------------

def as_list(value):
    """Return a harvested field as a list of its non-empty values, each exactly as harvested."""
    if value is None or (isinstance(value, float) and value != value):
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value if v is not None and str(v).strip()]


def plain(text):
    """Return text with HTML entities undone (repeatedly, for &amp;amp;...), lower case, spaces collapsed."""
    for _ in range(8):
        undone = html.unescape(text)
        if undone == text:
            break
        text = undone
    return re.sub(r"\s+", " ", text).strip().lower()


def squashed(text):
    """Return plain(text) with only letters, digits and dots kept, for values written without spaces."""
    return re.sub(r"[^a-z0-9.]", "", plain(text))


# --- Mapping one raw value --------------------------------------------------------

def cc_class(code, version):
    """Return the class name of a Creative Commons code (by, by-nc-sa, ...) and version."""
    return f"{CC_NAMES[code]} {version}"


def code_from_parts(nc, extra):
    """Return the CC code from its NonCommercial part and its ShareAlike / NoDerivs part."""
    code = "by" + ("-nc" if nc else "")
    if extra:
        code += "-sa" if extra.startswith("s") else "-nd"
    return code


def licences_named(value):
    """
    Return (licences, versionless): the set of licence classes the value names
    (rule V2), and whether it names a CC licence without a version.
    """
    text, sq = plain(value), squashed(value)
    found, versionless = set(), False
    # Creative Commons and SPDX links.
    for code, version in re.findall(r"creativecommons\.org/licen[cs]es/(by(?:-nc)?(?:-sa|-nd)?)/(\d\.\d)", text):
        found.add(cc_class(code, version))
    if re.search(r"creativecommons\.org/(publicdomain/zero|share-your-work/public-domain/cc0)", text):
        found.add("CC0")
    if re.search(r"creativecommons\.org/publicdomain/mark", text):
        found.add("public domain (not CC0)")
    # CC codes, with or without separators (CC BY-NC 4.0, CC-BY-4.0, CCBY-NC-SA3.0, spdx CC-BY-SA-4.0).
    for nc, extra, version in re.findall(r"ccby(nc)?(sa|nd)?(\d\.\d)", sq):
        found.add(cc_class(code_from_parts(nc, extra), version))
    if re.search(r"ccby(nc)?(sa|nd)?(?!\d\.\d)", sq):
        versionless = True
    # CC words with a version close after them.
    words = r"creativecommons(?:licen[cs]e)?(?:by)?attribution(noncommercial)?(sharealike|noderivs|noderivatives)?"
    for match in re.finditer(words, sq):
        after = re.search(r"(\d\.\d)", sq[match.end():match.end() + 24])
        if after:
            found.add(cc_class(code_from_parts(match.group(1), match.group(2)), after.group(1)))
        else:
            versionless = True
    # CC0 words.
    if re.search(r"cc0|cczero|creativecommonszero|creativecommonsuniversal1.0publicdomain", sq):
        found.add("CC0")
    # Public domain words, only when no CC0 is named.
    if "CC0" not in found and re.search(r"public ?domain", text):
        found.add("public domain (not CC0)")
    # Open Data Commons licences.
    for code, version in re.findall(r"opendatacommons\.org/licen[cs]es/(by|odbl|pddl)/(\d\.\d)", text):
        found.add({"by": "ODC-By", "odbl": "ODbL", "pddl": "ODC PDDL"}[code] + " " + version)
    # Open Government Licence - Canada.
    if re.search(r"open[- ]government[- ]licen[cs]e[- ]+canada", text):
        version = re.search(r"open[- ]government[- ]licen[cs]e[- ]+canada[^0-9]{0,12}(\d\.\d)", text)
        found.add("Open Government Licence - Canada" + (f" {version.group(1)}" if version else " (no version)"))
    return found, versionless


def says_restricted(value):
    """Return True if the value says the data are not public or must be requested (V7, flag R3)."""
    return bool(RESTRICTED.search(plain(value)))


def map_value(value):
    """Return (class, rule) for one raw value, by rules V1 to V11 (see the top of this file)."""
    text = plain(value)
    if re.sub(r"[^a-z0-9]", "", text) in PLACEHOLDERS:
        return "placeholder", "V1 placeholder word"
    found, versionless = licences_named(value)
    if found and re.search(r"similar to", text):
        return "unsure", "V3 says similar to: " + " | ".join(sorted(found))
    if len(found) > 1:
        return "unsure", "V4 names more than one licence: " + " | ".join(sorted(found))
    if len(found) == 1:
        return next(iter(found)), "V5 names one licence"
    if versionless:
        return "unsure", "V6 CC licence without a version"
    if "waived all rights" in text:
        return "unsure", "V6 CC0 waiver words without a licence name"
    if says_restricted(value):
        return "access restricted", "V7 not public or must be requested"
    if len(text) <= 60 and PUBLIC_ONLY.match(text):
        return "placeholder", "V8 only says public or no restrictions"
    if re.match(r"^https?://\S+$", text):
        return "custom terms", "V9 link naming no licence"
    if len(text.split()) >= 3 and TERMS.search(text):
        return "custom terms", "V10 terms of use text"
    return "unsure", "V11 no rule holds"


# --- One record -------------------------------------------------------------------

def decide(values):
    """
    Return (class, rule, access_restricted, conflict) for one record's
    licence values, a list of (field, raw value), by rules R1 to R6.
    """
    classes = [map_value(v)[0] for _f, v in values]
    flag = any(f == "licenseDescription" and says_restricted(v) for f, v in values)
    real = sorted({c for c in classes if c not in NOT_REAL})
    if len(real) > 1:
        return "conflict", "R2 two real licences: " + " | ".join(real), flag, True
    if "unsure" in classes:
        return "unsure", "R4 a value no rule maps", flag, False
    if real:
        rule = "R5 one real licence" + (" (placeholder set aside, R1)" if "placeholder" in classes else "")
        return real[0], rule, flag, False
    for cls in ("access restricted", "custom terms"):
        if cls in classes:
            return cls, "R6 " + cls + (" (placeholder set aside, R1)" if "placeholder" in classes else ""), flag, False
    if classes:
        return "placeholder", "R6 placeholders only", flag, False
    return "none", "R6 no licence value", flag, False


def index_values(record):
    """Return a record's licence values from the three index fields, as [(field, raw value)], in field order."""
    return [(field, value) for field in INDEX_FIELDS for value in as_list(record.get(field))]


# --- Original documents ------------------------------------------------------------

def element_path(element):
    """Return the path of an XML element as local names joined by '/'."""
    names = [etree.QName(a).localname for a in reversed(list(element.iterancestors()))]
    return "/".join(names + [etree.QName(element).localname])


def original_texts(root):
    """
    Return [(element path, raw text)] for the licence elements of one parsed
    original document (ORIGINAL_TEXT): an intellectualRights element as all
    its text; any other licence element as each leaf inside it, its text or
    its code list value.
    """
    texts = []
    for element in root.iter():
        if not isinstance(element.tag, str) or not ORIGINAL_TEXT.match(etree.QName(element).localname):
            continue
        if etree.QName(element).localname == "intellectualRights":
            texts.append((element_path(element), "".join(element.itertext())))
            continue
        for leaf in element.iter():
            if isinstance(leaf.tag, str) and len(leaf) == 0:
                raw = leaf.text if leaf.text and leaf.text.strip() else leaf.get("codeListValue", "")
                if raw.strip():
                    texts.append((element_path(leaf), raw))
    return texts


def read_original_texts(originals_dir, ids):
    """
    Return {record id: [(element path, raw text)]} for the given ids that
    have a saved original document (status 200 in originals/index.csv).
    """
    index = pd.read_csv(os.path.join(originals_dir, "index.csv"), dtype=str)
    index = index[(index["status"] == "200") & index["id"].isin(ids)]
    found = {}
    for record_id, file in zip(index["id"], index["file"]):
        with gzip.open(os.path.join(originals_dir, file)) as handle:
            data = handle.read()
        if not data:
            continue
        texts = original_texts(etree.fromstring(data))
        if texts:
            found[record_id] = texts
    return found
