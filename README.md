# HAPster: HUD and LIHTC map

**HAPster** (`index.html`, code in `map/`) is the site's one public map: every located HUD multifamily property and every
LIHTC project, with HUD / LIHTC / 2027 QCT / DDA layer toggles, search, an area radius with a Nearby list, an In-view list,
filters and CSV export. Each HUD property shows its current contract gross rent as **% of FY2027 FMR** and **% of FY2027
SAFMR** (unit-weighted across bedroom sizes), plus 150% of the SAFMR. A "Columns" menu adds the less-used columns. The
property panel opens with a short rents-vs-FMR table; contracts with every rent line, owner and management contacts, FHA
financing and matched LIHTC records sit in collapsible sections, loaded per state on demand.

It replaced the separate contract rent map on 2026-12-01. That map is kept, unlinked, at `classic.html`; `lihtc.html`,
`map/` and `all.html` redirect to the root and keep any `#sel=<id>` link.

Data files HAPster loads (all public HUD data):
- `screener/hud_all.js`, `screener/lihtc.js`, `screener/zones.js`: `python tools/build_screener_layers.py`
- `screener/safmr.js` (FY2027/FY2026 SAFMR by ZIP and FY2027 area FMR): `python -I tools/build_safmr.py WORKBOOK.xlsx`
- `map/rents.js` and `map/detail/<ST>.js` (split from `assets/hud_data.js`): `python -I tools/build_map_detail.py`,
  re-run after any rebuild of `assets/hud_data.js`.

### Place layers

`map/oz.js` flags HUD properties and LIHTC projects inside the Treasury/CDFI 2018 Qualified Opportunity Zones and stores
the 2010 tract GEOID. Refresh it with `python3 tools/build_oz.py`; the designated-tract workbook and Census TIGER/Line
2010 tract files are cached in `../hud_src/oz/`, whose `NOTES.md` records coverage and caveats.

`map/flood.js` stores the FEMA NFHL layer-28 flood-zone code and Special Flood Hazard Area flag at every HUD/LIHTC point.
Refresh or resume it with `python3 tools/build_flood.py` (optionally `--max-new N` for a bounded run). Successful point
answers are committed individually to `../hud_src/flood/nfhl_points.sqlite3`; coverage and service caveats are recorded in
that directory's `NOTES.md`.

`map/usda.js` contains USDA Rural Development Section 515 and Section 538 properties, including unmatched RD points, and
address/name/distance links to HAPster HUD and LIHTC IDs. Section 515 maturity and prepayment fields come from USDA's MFH
Program Exit publication; unpublished 538 values stay null. Refresh it with `python3 tools/build_usda.py`; source files,
Census batch-geocoder answers, match counts and caveats are kept in `../hud_src/usda/`.

### Debt layers

**Ginnie Mae multifamily debt:** `python3 tools/build_ginnie.py --input mfplmon4_YYYYMM.zip` builds `map/ginnie.js`
from Ginnie Mae's latest monthly Multifamily Pool and Loan Portfolio Disclosure and joins FHA case numbers to HUD
properties through `assets/hud_data.js`. The builder caches the ZIP under `../hud_src/ginnie/`. Ginnie currently requires
a login for the production ZIP, so download it through the official Disclosure Data Download page before refreshing.

**Terminated FHA multifamily mortgages:** `python3 tools/build_fha_terminations.py` downloads HUD's monthly FHA-BF90
termination and active-portfolio workbooks into `../hud_src/fha_terminations/` and writes `map/fha_terminations.js`, keeping
2018 onward. Rows are linked to a located HAPster property by FHA number where possible, otherwise only by an exact,
unique property-name/city/state/ZIP identity; all unmatched terminated loans remain in the file's `U` array.

**Fannie Mae DUS Disclose (local only):** Fannie's terms restrict DUS Disclose data to internal use absent a separate
agreement, so `map/fannie.js` is gitignored and must not be published. After downloading the latest Monthly Ongoing CSV
through the registered DUS UI, run `python3 tools/build_fannie.py --ongoing FILE`; add one or more `--issuance FILE` inputs
to carry at-issuance affordability fields where available. Inputs are cached under `../hud_src/fannie/`. The output keeps
unmatched loans and labels conservative HUD/LIHTC address-name matches as high or medium confidence.

The rest of this file describes how `assets/hud_data.js` (the classic map's data, and the source of `map/rents.js` and
`map/detail/`) is built.

**Data:** HUD Multifamily Assistance & Section 8 Contracts, contract renewal, contract rent / utility allowance and
property files (HUD publication of 2026-10-06, downloaded 2026-10-27), joined on HUD property ID and contract number.
Coordinates come from HUD's *Multifamily Properties - Assisted* GIS layer; properties it does not locate are placed at
their Census ZIP (ZCTA) centroid and flagged approximate.

**Rents & UAs:** per-bedroom contract rents, utility allowances and FMRs come from HUD's *Contracts with Rent amt and
Utility Allowance amt* file (https://www.hud.gov/hud-partners/multifamily-preservation). Refresh them with
`python tools/merge_rent_ua.py <contractsrentutilityamt.xlsx> --asof YYYY-MM-DD` (needs `openpyxl`; downloads the file
if the path does not exist). It rewrites `assets/hud_data.js` in place, replacing the rent lines of every contract in
HUD's file and keeping verified-document lines.

**Rents:** *Reported* amounts are HUD contract rents and utility allowances. *Estimates* are gross rents only
(assistance-file bedroom FMR x HUD contract rent-to-FMR %), applied to every bedroom size; no contract rent is
estimated when the utility allowance is unknown. A static snapshot, for screening only: HUD contract rents and FMRs
are not market rents or rent comparability study conclusions. Verify before relying on any figure.

**Financing, LIHTC and 2027 QCT/DDA** (run from the repo root, in this order, after `merge_rent_ua.py`):

1. `python tools/merge_fha.py <folder> --loans-asof YYYY-MM-DD`: FHA loans (Section of the Act, endorsement, maturity, rate,
   balance, TC/TE flags) from HUD's active insured-mortgage file, linked through the active-portfolio FHA tab; ownership dates.
2. `python tools/fetch_lihtc_hud.py hud_lihtc.json`: HUD LIHTC database (HUD eGIS layer, all records).
3. State housing-agency award / property lists (the newer allocations HUD's database lacks):
   - `python tools/parse_az_lihtc.py LIHTCandBond-Projects.xlsx az_lihtc.json --published YYYY-MM`: Arizona ADOH award list
     (download it in a normal browser; the site has a bot check).
   - Spreadsheet and map-layer sources: download each `url` in `tools/state_lihtc_sources.json` into
     `hud_src/lihtc/states/<file>`. PDF and irregular sources: `python tools/state_pdf/<st>.py --out ../hud_src/lihtc/states/extracted`
     (see `tools/state_pdf/README.md`).
   - `python tools/parse_state_lihtc.py tools/state_lihtc_sources.json --src-dir ../hud_src/lihtc/states --out-dir ../hud_src/lihtc/states`
     writes `<st>_lihtc.json` per state.
   - `python tools/geocode_lihtc.py ../hud_src/lihtc/az/az_lihtc.json ../hud_src/lihtc/states/*_lihtc.json`: Census Bureau
     batch geocoder for rows with a street address but no coordinates (cached; reruns only send new addresses).
4. `python tools/match_lihtc.py hud_lihtc.json az_lihtc.json states/*_lihtc.json matches.json`, then `python tools/merge_lihtc.py matches.json`.
5. `python tools/build_qct_dda.py 2027` (writes `assets/qct_dda_2027.js` and a property flag file), then
   `python tools/merge_zones.py property_qct_dda_2027.json --year 2027`.
6. `python tools/merge_owners.py <folder>`: owner entity, management agent and their HUD contacts from the MF Assistance &
   Section 8 property file, plus owner groups (likely sponsor: shared organization email domain, else mailing address).
7. `python tools/build_lihtc_all.py hud_lihtc.json az_lihtc.json states/*_lihtc.json matches.json`: the full version's data file
   (`assets/lihtc_all.js`). Every LIHTC record not matched to a HUD property (high/medium tier), grouped into projects by
   address and name, tagged with the 2027 QCT/DDA. Open the site with `?all` (or `all.html`) to load it.

LIHTC records have no HUD property ID, so they are matched by address, location and name, with a confidence label.
Treat the target screen as a shortlist to verify, not a conclusion.
