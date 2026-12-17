"""
What it does: Repairs broken accents in DataONE text (UTF-8 bytes read
  as Latin-1, such as "Ã©" for "é"), for the Datasets page.
When to run: Never run on its own; used by markup_clean.py (D9).
Where it runs: either.
Input: none (the text comes from the caller).
Output: none; it returns the repaired text, and whether it could be
  fully fixed.
Rules:
  1. A broken run is 2 to 4 characters that, turned back into bytes,
     make one valid UTF-8 character of two or more bytes; only those
     runs are changed.
  2. Up to 3 rounds.
  3. A value still holding a broken run, a control character U+0080 to
     U+009F or U+FFFD "could not be fixed".
Details: below.

Repairs the broken accents in DataONE text, for the Datasets page.

Some DataONE text holds UTF-8 bytes that were read one byte at a time as
Latin-1, so "’" shows as "â\\x80\\x99" and "é" as "Ã©". The check of
2026-11-27 (exploration/dataone/check_dryad_accents_dates.py) traced this
to the Dryad documents stored on DataONE, so it cannot be fixed by
harvesting again. The repair here is the one that check tested: each broken
run of characters is turned back into bytes (Latin-1 encode) and read again
as UTF-8 (decode), piece by piece, so the rest of the text is never touched.
Against Lunaris's copies of the same Dryad records it gave the Lunaris text
for 1,232 of the 1,236 runs it could check, and it failed on 0 Dryad
records.

The functions below are copied from check_dryad_accents_dates.py (the
exploration script stays as it was, so its saved results can be made
again); repair_value and repair_values are new.

What counts as a broken run
  Every character is turned into one byte: a character below U+0100 into
  its own code (the Latin-1 reading), one of the 27 Windows-1252 extra
  characters into its Windows-1252 byte, anything else into "?". A broken
  run is 2 to 4 of these bytes that make one valid UTF-8 character of two
  or more bytes (lead byte C2 to F4, then 1 to 3 bytes 80 to BF). Plain
  ASCII never matches, and real accented text almost never does, because in
  real text an accented letter is not followed by symbols such as © ¨ ¼ or
  by invisible control characters.

What the repair cannot fix
  Text where a byte was lost or replaced on the way (for example a lone
  U+0092, or the replacement character U+FFFD) has nothing left to decode.
  repair_value says a value "could not be fixed" when, after the repair,
  it still holds a broken run, an invisible control character U+0080 to
  U+009F or U+FFFD.
"""

import re

# The 27 Windows-1252 characters that are not in Latin-1, and their bytes.
CP1252_EXTRA = {}
for _byte in range(0x80, 0xA0):
    try:
        CP1252_EXTRA[bytes([_byte]).decode("cp1252")] = _byte
    except UnicodeDecodeError:
        pass

# One UTF-8 character of 2 to 4 bytes, as bytes.
UTF8_MULTI = re.compile(rb"[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3}")
# Signs left after a repair that mean the text is still damaged.
LEFT_DAMAGE = re.compile("[\u0080-\u009f�]")
# At most this many repair rounds (text broken twice needs two).
MAX_ROUNDS = 3


def as_bytes_one_per_char(text):
    """Return text as bytes, one byte per character: Latin-1 code, Windows-1252 byte, or '?' for anything else."""
    out = bytearray()
    for ch in text:
        code = ord(ch)
        if code < 0x100:
            out.append(code)
        elif ch in CP1252_EXTRA:
            out.append(CP1252_EXTRA[ch])
        else:
            out.append(0x3F)
    return bytes(out)


def broken_runs(text):
    """
    Return the broken characters in text, as a list of (start, end, broken
    run, likely correct character, kind). kind is latin1 when the run holds
    an invisible control character U+0080 to U+009F, cp1252 when it holds
    one of the 27 Windows-1252 extra characters, and either when every
    character is in U+00A0 to U+00FF (both readings give the same text).
    """
    found = []
    mapped = as_bytes_one_per_char(text)
    for match in UTF8_MULTI.finditer(mapped):
        try:
            fixed = match.group(0).decode("utf-8")
        except UnicodeDecodeError:
            continue
        run = text[match.start():match.end()]
        if any("\u0080" <= ch <= "\u009f" for ch in run):
            kind = "latin1"
        elif any(ch in CP1252_EXTRA for ch in run):
            kind = "cp1252"
        else:
            kind = "either"
        found.append((match.start(), match.end(), run, fixed, kind))
    return found


def fix_runs(text):
    """
    Return (text, rounds): text with every broken run replaced by its UTF-8
    character, repeated until nothing changes (at most MAX_ROUNDS rounds),
    and the number of rounds that changed something.
    """
    rounds = 0
    for _ in range(MAX_ROUNDS):
        runs = broken_runs(text)
        if not runs:
            break
        rounds += 1
        pieces, last = [], 0
        for start, end, _run, fixed, _kind in runs:
            pieces.append(text[last:start])
            pieces.append(fixed)
            last = end
        pieces.append(text[last:])
        text = "".join(pieces)
    return text, rounds


def repair_value(text):
    """
    Return (repaired text, changed, failed) for one text value.
    changed is True when the repair changed something; failed is True when
    the value had broken runs and the repaired text still shows damage
    (a broken run, U+0080 to U+009F or U+FFFD). A value with no broken run
    comes back as it is (changed and failed both False), even when it holds
    other damage, since there is nothing to repair.
    """
    if not broken_runs(text):
        return text, False, False
    fixed, _rounds = fix_runs(text)
    failed = bool(broken_runs(fixed)) or bool(LEFT_DAMAGE.search(fixed))
    return fixed, fixed != text, failed


def repair_values(values):
    """
    Return (repaired values, changed, failed) for a list of text values,
    each repaired with repair_value: changed is True when any value
    changed, failed when any value could not be fixed. None stays None.
    """
    out, changed, failed = [], False, False
    for value in values:
        if value is None:
            out.append(None)
            continue
        fixed, one_changed, one_failed = repair_value(value)
        out.append(fixed)
        changed = changed or one_changed
        failed = failed or one_failed
    return out, changed, failed
