"""HUD physical inspection scores (REAC / NSPIRE) for HAPster: map/reac.js.

Input: HUD's "Physical Inspection Scores by State" workbook, hud.gov/stat/mfh/inspection-scores
  https://www.hud.gov/sites/default/files/Housing/documents/MF-Inspection-Report.xls
  One row per HUD multifamily property with its last three released inspections (score, release date). Scores before
  the NSPIRE standard (October 2023) carry a letter: a = no health-and-safety deficiencies, b = health-and-safety
  deficiencies, c = at least one life-threatening deficiency. NSPIRE scores carry no letter.

Output: map/reac.js = window.HAP_REAC = { meta, R: { "<HUD property id>": [[score, letter, "YYYY-MM-DD"], ...] } },
  latest first. Rerunnable; replaces the file.

Usage: python tools/build_reac.py <MF-Inspection-Report.xls> --asof YYYY-MM-DD   (--asof = "as of" date on HUD's page)
"""
import argparse
import datetime as dt
import json
import pathlib
import re

import xlrd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = "https://www.hud.gov/sites/default/files/Housing/documents/MF-Inspection-Report.xls"
PAGE = "https://www.hud.gov/stat/mfh/inspection-scores"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xls")
    ap.add_argument("--asof", required=True)
    a = ap.parse_args()
    wb = xlrd.open_workbook(a.xls)
    sh = wb.sheets()[0]
    hdr = [str(sh.cell_value(0, c)).strip() for c in range(sh.ncols)]
    col = {h: i for i, h in enumerate(hdr)}
    R, n_scores, letters, latest_dates = {}, 0, {"a": 0, "b": 0, "c": 0}, []
    for r in range(1, sh.nrows):
        pid = sh.cell_value(r, col["REMS Property Id"])
        if pid in ("", None):
            continue
        pid = str(int(pid))
        rows = []
        for k in (1, 2, 3):
            s = str(sh.cell_value(r, col[f"Inspection Score{k}"])).strip()
            d = sh.cell_value(r, col[f"Release Date {k}"])
            if not s or s == "0.0":
                continue
            m = re.match(r"^(\d+)(?:\.0)?([abc])?\*?$", s)
            if not m:
                continue
            score, letter = int(m.group(1)), m.group(2) or ""
            try:
                date = xlrd.xldate_as_datetime(float(d), wb.datemode).date().isoformat() if d not in ("", None) else None
            except (ValueError, TypeError):
                date = None
            rows.append([score, letter, date])
            n_scores += 1
            if letter:
                letters[letter] += 1
        if not rows:
            continue
        rows.sort(key=lambda x: x[2] or "", reverse=True)
        R[pid] = rows
        if rows[0][2]:
            latest_dates.append(rows[0][2])
    out = {"meta": {"asof": a.asof, "built": dt.date.today().isoformat(), "source": SRC, "page": PAGE, "properties": len(R),
                    "scores": n_scores, "letters": letters, "latest_from": min(latest_dates), "latest_to": max(latest_dates),
                    "nspire_from": "2023-10-01",
                    "note": "HUD multifamily physical inspection scores, last three released inspections per property. "
                            "Letters a/b/c on pre-NSPIRE scores: no health-and-safety deficiencies / some / at least one life-threatening."},
           "R": R}
    dest = ROOT / "map" / "reac.js"
    dest.write_text("window.HAP_REAC=" + json.dumps(out, separators=(",", ":")) + ";", encoding="utf-8")
    print(f"{dest}: {len(R):,} properties, {n_scores:,} scores, latest {out['meta']['latest_from']}..{out['meta']['latest_to']}, "
          f"{dest.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
