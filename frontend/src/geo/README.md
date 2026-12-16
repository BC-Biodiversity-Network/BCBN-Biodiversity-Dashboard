# Geography files for the front end

## bc_boundary_gbif.wkt

BC's boundary as one polygon (266 points). It is the exact shape our GBIF
download used, so the website's GBIF links match our numbers.

**Do not edit `bc_boundary_gbif.wkt` by hand.** The GBIF links must use
the same shape as the download. If that file changes at all,
`frontend/tests/gbifLinks.test.js` fails. (This README can be edited
freely.)

### What uses it

- `../gbifLinks.js`: the species card's link "See this species' BC records
  on GBIF" sends this shape to GBIF.
- `../bcOutline.js`: the Native Land layer uses it to keep only the
  territories that touch BC, and to fade the map outside BC.

### Where it comes from

- Made by `backend/pipeline/gbif/make_gbif_boundary.py`: the BC
  government's ABMS boundary, pushed out 2 km and simplified.
- Sent to GBIF with `request_gbif_download.py --wkt` for download
  0009771-260928105237408 (DOI 10.15468/dl.ge9ypx, 4 October 2026).
- Copied here unchanged. Its SHA-1 fingerprint (a code that changes if
  even one character changes) is
  `07b56f163b7ada86023a415c9d007bbb4cfff125`;
  `frontend/tests/gbifLinks.test.js` checks it.

### If the boundary ever changes

1. Make the new file with `make_gbif_boundary.py` and use it for the new
   GBIF download.
2. Copy it here, replacing `bc_boundary_gbif.wkt`.
3. Put its new SHA-1 in `frontend/tests/gbifLinks.test.js` and update this
   README.

### Good to know

- WKT ("well-known text") is a plain-text way to write a shape as a list
  of longitude and latitude points. This one is 5,533 characters, with its
  points in counter-clockwise order.
- GBIF's own record of the download rounds 4 of the points by about 1 m;
  this file is what we sent.
- The shape is too long for a GBIF API web address (about 3,500
  characters allowed), but www.gbif.org opens the link (tested with
  Sockeye Salmon: 170,767 records).
- This folder is called geo/, not data/, because .gitignore leaves out
  every folder named data.