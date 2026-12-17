Hand check of 24 datasets, 2026-11-02 (Lucia, with Claude)

These are the datasets the API check could not reach:
- Polar Data Catalogue (7): its terms say formal authorization is needed
  for automated use, so Lucia read each metadata record in her browser.
- Abacus (9): UBC only; its terms ban automated access. Lucia logged in
  with her UBC account and exported the Dataverse JSON of each dataset.
- cIRcle (8): Lucia exported each record's JSON from UBC Open Collections
  and opened each page in a private window (not logged in).

Results
- Licence: all 24 match the harvest.
- Still exists: all 24.
- Access: 19 of 24 are wrong in the harvest.
  - Polar Data Catalogue: 5 match (Public). 2 are wrong: the harvest
    says open, the record says "Access Constraints: Limited"
    (doi_id 10192 and 12131).
  - Abacus: all 9 wrong. The harvest says open, but the site only opens
    for UBC users (Lucia had to log in; a private window could not open
    the link at all). Inside Abacus no file is restricted.
  - cIRcle: all 8 wrong. The harvest says restricted, but each page
    opens without logging in and Open Collections has the full text.

Other notes (for follow-up)
- Filter 2 junk: Census of Agriculture 1971, 1981, 2001, 2006; National
  Longitudinal Survey of Children and Youth cycles 1 and 2; Surrey LiDAR
  and hillshade; cannabis microbiome thesis; maybe the Tsilhqot'in
  adaptation record (borderline). The Survey on the Importance of Wildlife
  1987 is borderline; other years of that series are not in the shown set.
- Filter 3: Polar 11464 (Arctic char) has study sites all outside BC.
- Possible duplicate: CARMA Network record in Polar (11407) and Borealis
  (doi:10.5683/SP3/F1SERJ).
- Indigenous data examples: Polar 11748 (Tla-o-qui-aht), Polar 11749
  (Tsilhqot'in National Government, Elder interviews), cIRcle 2429/95614
  (syilx territory).
- cIRcle records are theses, not datasets.
- Some Polar records have a DOI (10.5443/...) that could replace the
  search-page link; not all do.
- Surrey's Open Government Licence 2.0 full text seen in Abacus, so the
  licence table entry for Surrey no longer needs its asterisk.
- PDC Terms of Use v2.1: metadata may be used freely for noncommercial
  purposes.

Harvested licence values for the Abacus rows are marked "(to fill)";
CC can fill them from the export.
