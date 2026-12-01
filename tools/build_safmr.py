"""Build screener/safmr.js (public) from HUD's Small Area FMR tables.

Usage:
  python -I tools/build_safmr.py WORKBOOK.xlsx [--sheet27 "2027 SAFMRs"] [--sheet26 "2026 SAFMRs"]

Each sheet is HUD's SAFMR table as published: one row per ZIP x HUD FMR area, with
"ZIP Code", "HUD Fair Market Rent Area Name" and "SAFMR 0BR" ... "SAFMR 4BR" columns
(any 90%/110% payment-standard columns are ignored). Pass HUD's own fy20XX_safmrs.xlsx with
--sheet27 set to its first sheet's name, or a workbook that copies those tables onto named sheets.
A ZIP that spans several HUD areas keeps its first row (in HUD's FY2026/FY2027 tables those rows
carry identical rents).

Output: window.RS_SAFMR = {meta, A: [area names], Z: {zip: [area index, fy27 0-4BR..., fy26 0-4BR...]}}.
HAPster (map/map.js) shows the SAFMRs and 150% of them. Public HUD data only.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "screener" / "safmr.js"


def norm(h):
    return re.sub(r"\s+", "", str(h or "").lower())


def read_sheet(ws):
    """{zip: (area name, [0br..4br])} from one HUD SAFMR table."""
    rows = ws.iter_rows(values_only=True)
    for row in rows:
        hs = [norm(c) for c in row]
        if any(h.startswith("zip") for h in hs) and any("safmr0br" in h for h in hs):
            break
    else:
        sys.exit(f"{ws.title}: no header row with ZIP and SAFMR 0BR columns")
    zi = next(i for i, h in enumerate(hs) if h.startswith("zip"))
    ai = next((i for i, h in enumerate(hs) if "areaname" in h), None)
    br = []
    for b in range(5):
        c = [i for i, h in enumerate(hs) if h == f"safmr{b}br"]
        if not c:
            sys.exit(f"{ws.title}: no 'SAFMR {b}BR' column")
        br.append(c[0])
    out = {}
    for row in rows:
        z = row[zi]
        if z is None:
            continue
        z = str(int(z)).zfill(5) if isinstance(z, (int, float)) else str(z).strip().zfill(5)
        if not re.fullmatch(r"\d{5}", z) or z in out:
            continue
        vals = []
        for i in br:
            try:
                vals.append(int(round(float(str(row[i]).replace("$", "").replace(",", "")))))
            except (TypeError, ValueError):
                vals.append(None)
        if any(v is not None for v in vals):
            out[z] = (str(row[ai]).strip() if ai is not None and row[ai] else "", vals)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--sheet27", default="2027 SAFMRs")
    ap.add_argument("--sheet26", default="2026 SAFMRs")
    a = ap.parse_args(argv)
    wb = openpyxl.load_workbook(a.xlsx, read_only=True, data_only=True)
    s27 = read_sheet(wb[a.sheet27])
    s26 = read_sheet(wb[a.sheet26]) if a.sheet26 in wb.sheetnames else {}
    areas, aidx, Z = [], {}, {}
    for z in sorted(set(s27) | set(s26)):
        name, v27 = s27.get(z, ("", [None] * 5))
        name = name or s26.get(z, ("", None))[0]
        if name not in aidx:
            aidx[name] = len(areas)
            areas.append(name)
        Z[z] = [aidx[name], *v27, *s26.get(z, ("", [None] * 5))[1]]
    meta = {"built": date.today().isoformat(), "zips": len(Z), "fy27_zips": len(s27), "fy26_zips": len(s26),
            "source": "HUD Small Area Fair Market Rents, FY2027 (effective 10/1/2026) and FY2026",
            "cols": ["area", "FY27 0BR", "FY27 1BR", "FY27 2BR", "FY27 3BR", "FY27 4BR",
                     "FY26 0BR", "FY26 1BR", "FY26 2BR", "FY26 3BR", "FY26 4BR"]}
    OUT.write_text("window.RS_SAFMR=" + json.dumps({"meta": meta, "A": areas, "Z": Z}, separators=(",", ":"))
                   + ";\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(Z):,} ZIPs: {len(s27):,} FY27, {len(s26):,} FY26; {len(areas)} areas; "
          f"{OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
