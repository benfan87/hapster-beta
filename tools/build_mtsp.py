"""Build map/mtsp.js (public) from HUD's Multifamily Tax Subsidy Project (MTSP) income limits.

Usage: python -I tools/build_mtsp.py PATH/TO/MTSP-Data-FY26.xlsx

The workbook is HUD User's MTSP data file (https://www.huduser.gov/portal/datasets/mtsp.html), one row per county or
New England town with hud_area_name, Lim60_26p1..p8 (60% income limits by household size), HERA_Lim_type26 and
Lim60_HERA_26p1..p8 (the HERA Special 60% limits, for projects placed in service by 12/31/2008 in those areas).

Maximum LIHTC gross rent = 30% of the 60% income limit / 12, at the imputed household size of 1 person for a studio and
1.5 per bedroom otherwise (a half person takes the average of the two limits), rounded down to the dollar. Gross rent
includes the utility allowance.

The map finds a building's HUD area through its ZIP in screener/safmr.js, so the output is aligned to that file's area
list: window.HAP_MTSP = {meta, M: [[60% max rent 0-5BR] or null per SAFMR area], H: {area index: [HERA Special 60%
max rent 0-5BR]}, HC: {"ST|county": [HERA 0-5BR]} for the few areas whose HERA limits differ by county}.
Public HUD data only.
"""
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "map" / "mtsp.js"
SAFMR = ROOT / "screener" / "safmr.js"
PERSONS = [1, 1.5, 3, 4.5, 6, 7.5]  # 0BR..5BR


def limit_at(lims, n):
    """Income limit for n persons (n may be x.5); above 8 persons HUD adds 8% of the 4-person limit per person."""
    def whole(k):
        return lims[k - 1] if k <= 8 else lims[7] + (k - 8) * 0.08 * lims[3]
    return whole(int(n)) if n == int(n) else (whole(math.floor(n)) + whole(math.ceil(n))) / 2


def rents(lims):
    if not lims or not all(lims):
        return None
    return [math.floor(limit_at(lims, n) * 0.30 / 12) for n in PERSONS]


def area_key(name):
    """Name match across HUD files: case, spacing, punctuation and accents ignored."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower().encode("ascii", "ignore").decode())


SUFFIX = re.compile(r"(hudmetrofmrarea|hudnonmetrofmrarea|msa)$")


def find_area(by_area, name):
    """Exact key, else the same name with another HUD suffix, else HUD's file's 64-character cut of the name."""
    k = area_key(name)
    if k in by_area:
        return by_area[k]
    core = SUFFIX.sub("", k)
    hits = [a for kk, a in by_area.items() if SUFFIX.sub("", kk) == core]
    hits = hits or [a for kk, a in by_area.items() if len(kk) >= 40 and k.startswith(kk)]
    return hits[0] if len(hits) == 1 else None


def county_key(st, name):
    n = re.sub(r"\s+(county|parish|borough|census area|city and borough|municipality|municipio)$", "", (name or "").strip(), flags=re.I)
    return f"{st}|{n.lower()}"


def main(path):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    it = ws.iter_rows(values_only=True)
    head = [str(h or "").strip().lower() for h in next(it)]
    ix = {h: i for i, h in enumerate(head)}
    yr = next(h for h in head if h.startswith("median"))[-2:]
    col = lambda r, k: r[ix[k]]  # noqa: E731
    by_area = {}  # area key -> {"reg": rents, "hera": {county key: rents}}
    rows = 0
    for r in it:
        if not r or not col(r, "stusps"):
            continue
        rows += 1
        st, an = col(r, "stusps"), col(r, "hud_area_name")
        reg = rents([float(col(r, f"lim60_{yr}p{i}") or 0) for i in range(1, 9)])
        hera = None
        if str(col(r, f"hera_lim_type{yr}") or "").lower().startswith("special"):
            hera = rents([float(col(r, f"lim60_hera_{yr}p{i}") or 0) for i in range(1, 9)])
        a = by_area.setdefault(area_key(an), {"name": an, "reg": reg, "hera": {}})
        a["hera"].setdefault(county_key(st, col(r, "county_name")), set()).add(json.dumps(hera))
    s = SAFMR.read_text(encoding="utf-8")
    areas = json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))["A"]
    M, H, HC, miss = [], {}, {}, []
    for i, name in enumerate(areas):
        a = find_area(by_area, name)
        if not a:
            miss.append(name)
            M.append(None)
            continue
        M.append(a["reg"])
        # HERA Special by county; a county whose towns disagree (New England) gets none
        cty = {k: json.loads(next(iter(v))) for k, v in a["hera"].items() if len(v) == 1}
        vals = {json.dumps(v) for v in cty.values()}
        if len(vals) == 1 and len(cty) == len(a["hera"]):
            if cty and next(iter(cty.values())):
                H[i] = next(iter(cty.values()))
        else:
            HC.update({k: v for k, v in cty.items() if v})
    meta = {"built": date.today().isoformat(), "fy": f"20{yr}", "rows": rows, "areas": len(areas),
            "matched": len(areas) - len(miss), "hera_areas": len(H), "unmatched": miss[:40],
            "source": f"HUD Multifamily Tax Subsidy Project income limits, FY20{yr}; 60% max gross rent = 30% of the "
                      "60% limit / 12 at 1.5 persons per bedroom (1 for a studio)"}
    OUT.write_text("window.HAP_MTSP=" + json.dumps({"meta": meta, "M": M, "H": H, "HC": HC}, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    print(f"wrote {OUT} ({rows} rows; {meta['matched']}/{len(areas)} SAFMR areas matched, {len(H)} with HERA Special, "
          f"{len(HC)} county overrides)")
    if miss:
        print("unmatched:", miss[:15])


if __name__ == "__main__":
    main(sys.argv[1])
