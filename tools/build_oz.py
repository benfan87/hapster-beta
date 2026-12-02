#!/usr/bin/env python3
"""Build the HAPster Qualified Opportunity Zone point flags.

Sources:
  * Treasury/CDFI Fund's 2018 designated QOZ workbook (updated 2018-12-14).
  * Census TIGER/Line 2010 state tract shapefiles. Opportunity Zone designations
    retain the tract boundaries in effect when they were designated.

Usage (from the repository root):
    python3 tools/build_oz.py [--cache-dir ../hud_src/oz] [--output map/oz.js]

Inputs are HAPster's ``screener/hud_all.js`` and ``screener/lihtc.js``. Downloads
are cached under ``../hud_src/oz``. The output is compact JavaScript:
``window.HAP_OZ={meta,hud,lihtc};``, where ``hud`` and ``lihtc`` map each
included HUD property ID / LIHTC ID to its 11-digit 2010 tract GEOID. If one
LIHTC ID appears at multiple included locations, its value is an array of
GEOIDs instead. The tool
also rewrites ``<cache-dir>/NOTES.md`` with source and coverage statistics.

Requires Python 3, openpyxl, pyshp, numpy, and shapely 2.x.
"""

import argparse
import datetime as dt
import io
import json
import os
from pathlib import Path
import urllib.request
import zipfile

import numpy as np
import openpyxl
import shapefile
from shapely import STRtree, points
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[1]
QOZ_URL = "https://www.cdfifund.gov/system/files/documents/designated-qozs.12.14.18.xlsx"
TIGER_BASE = "https://www2.census.gov/geo/tiger/TIGER2010/TRACT/2010/"
IRS_NOTICE_2018 = "https://www.irs.gov/pub/irs-drop/n-18-48.pdf"
IRS_NOTICE_2019 = "https://www.irs.gov/pub/irs-drop/n-19-42.pdf"
UA = "HAPster public-data builder (https://github.com/)"
# Bedford city reverted to town status in 2013. Census retained the tract's
# geometry but changed its identifier from 51515050100 to 51019050100. The
# CDFI workbook uses the newer ID; TIGER 2010 necessarily uses the old one.
TIGER2010_ALIASES = {"51019050100": "51515050100"}


def fetch(url: str, dest: Path, minimum: int = 1000) -> None:
    """Download *url* atomically unless a plausible cached copy exists."""
    if dest.exists() and dest.stat().st_size >= minimum:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    print("downloading", url, flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=600) as response, part.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
        if part.stat().st_size < minimum:
            raise RuntimeError(f"download too small: {part.stat().st_size} bytes")
        os.replace(part, dest)
    finally:
        if part.exists():
            part.unlink()


def read_js(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1 :].rstrip().rstrip(";"))


def designated_geoids(workbook: Path) -> list[str]:
    wb = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    ws = wb.active
    header_row = None
    header_number = None
    for row_number, row in enumerate(ws.iter_rows(values_only=True), 1):
        vals = [str(v).strip() if v is not None else "" for v in row]
        if "Census Tract Number" in vals:
            header_row = vals
            header_number = row_number
            break
    if not header_row:
        raise RuntimeError("CDFI workbook has no 'Census Tract Number' header")
    tract_col = header_row.index("Census Tract Number")
    out = set()
    for row in ws.iter_rows(min_row=header_number + 1, values_only=True):
        value = row[tract_col] if tract_col < len(row) else None
        if value is None:
            continue
        if isinstance(value, (int, float)):
            geoid = str(int(value)).zfill(11)
        else:
            geoid = "".join(c for c in str(value) if c.isdigit()).zfill(11)
        if len(geoid) != 11:
            raise RuntimeError(f"unexpected tract GEOID {value!r}")
        out.add(geoid)
    if len(out) < 8000:
        raise RuntimeError(f"only {len(out)} QOZ tracts read; source format may have changed")
    return sorted(out)


def load_designated_shapes(cache_dir: Path, geoids: list[str]):
    wanted = set(geoids)
    geometry_to_designated = {TIGER2010_ALIASES.get(geoid, geoid): geoid for geoid in geoids}
    wanted_geometry = set(geometry_to_designated)
    geometries, ids = [], []
    by_state = {}
    for geoid in geoids:
        by_state.setdefault(geoid[:2], set()).add(geoid)
    for n, statefp in enumerate(sorted(by_state), 1):
        filename = f"tl_2010_{statefp}_tract10.zip"
        path = cache_dir / "tiger2010" / filename
        fetch(TIGER_BASE + filename, path, minimum=5000)
        with zipfile.ZipFile(path) as archive:
            stem = filename[:-4]
            reader = shapefile.Reader(
                shp=io.BytesIO(archive.read(stem + ".shp")),
                shx=io.BytesIO(archive.read(stem + ".shx")),
                dbf=io.BytesIO(archive.read(stem + ".dbf")),
            )
            for item in reader.iterShapeRecords():
                record = item.record.as_dict()
                geoid = str(record.get("GEOID10") or "")
                if geoid in wanted_geometry:
                    geometries.append(shape(item.shape.__geo_interface__))
                    ids.append(geometry_to_designated[geoid])
        print(f"tract shapes {n}/{len(by_state)}: {statefp} ({len(ids)} loaded)", flush=True)
    missing = sorted(wanted - set(ids))
    if missing:
        raise RuntimeError(f"{len(missing)} designated tracts lack TIGER geometry: {missing[:10]}")
    return geometries, ids


def tag(rows, geometries, geoids):
    """Return ID -> GEOID for point rows ``(id, lat, lon, approximate)``."""
    if not rows:
        return {}, {"tested": 0, "matched": 0, "matched_points": 0, "multi_geoid_ids": 0,
                    "approx_tested": 0, "approx_matched": 0}
    coords = np.asarray([(row[2], row[1]) for row in rows], dtype=float)
    point_geometries = points(coords)
    tree = STRtree(geometries)
    point_i, tract_i = tree.query(point_geometries, predicate="intersects")
    tract_for_point = {}
    for pi, ti in zip(point_i.tolist(), tract_i.tolist()):
        geoid = geoids[ti]
        # A point exactly on a tract boundary can intersect two tracts. Keep a
        # deterministic answer rather than relying on STRtree iteration order.
        if pi not in tract_for_point or geoid < tract_for_point[pi]:
            tract_for_point[pi] = geoid
    by_id = {}
    for i, geoid in tract_for_point.items():
        by_id.setdefault(str(rows[i][0]), set()).add(geoid)
    out = {key: (sorted(value)[0] if len(value) == 1 else sorted(value)) for key, value in by_id.items()}
    approx = {i for i, row in enumerate(rows) if row[3]}
    return out, {
        "tested": len(rows),
        "matched": len(out),
        "matched_points": len(tract_for_point),
        "multi_geoid_ids": sum(isinstance(value, list) for value in out.values()),
        "approx_tested": len(approx),
        "approx_matched": sum(i in approx for i in tract_for_point),
    }


def write_notes(path: Path, today: str, designation_count: int, hud_stats: dict, lihtc_stats: dict,
                lihtc_source_rows: int) -> None:
    path.write_text(
        f"""# Opportunity Zone layer notes

Generated: {today}

## Sources

- Treasury/CDFI Fund, *Designated Qualified Opportunity Zones*, updated 2018-12-14: {QOZ_URL}
- IRS Notice 2018-48 (official designations): {IRS_NOTICE_2018}
- IRS Notice 2019-42 (two additional Puerto Rico tracts): {IRS_NOTICE_2019}
- U.S. Census Bureau TIGER/Line 2010 state tract shapefiles: {TIGER_BASE}

## Coverage

- Designated 2010 tracts in the CDFI workbook: {designation_count:,}
- HUD points tested: {hud_stats['tested']:,}; in a QOZ: {hud_stats['matched']:,}
- LIHTC points tested: {lihtc_stats['tested']:,}; in a QOZ: {lihtc_stats['matched']:,}
- LIHTC source rows without an ID (not keyable, so not tested): {lihtc_source_rows - lihtc_stats['tested']:,}
- Approximate HUD points tested/matched: {hud_stats['approx_tested']:,} / {hud_stats['approx_matched']:,}
- Approximate LIHTC points tested/matched: {lihtc_stats['approx_tested']:,} / {lihtc_stats['approx_matched']:,}

## Caveats

- This layer implements the 2018 designations requested for HAPster and tests against 2010 tract boundaries. CDFI also published a separate new designation workbook in November 2026; that later vintage is not mixed into this 2010-boundary layer.
- A point is included only when it intersects a designated TIGER/Line tract polygon. There is no nearest-tract fallback.
- Bedford, Virginia tract 51019050100 uses the identical TIGER 2010 geometry stored under its pre-2013 independent-city GEOID, 51515050100; output retains the designated-list GEOID 51019050100.
- Rows flagged approximate in HAPster use a ZIP/area centroid, so their Opportunity Zone result describes that centroid rather than a verified building location.
- `lihtc` is keyed by LIHTC ID. Because a source LIHTC record can be linked to more than one HAPster property point, an ID spanning multiple included tracts has an array of GEOIDs instead of one string ({lihtc_stats['multi_geoid_ids']:,} IDs in this build).
- CDFI says its spreadsheet is a convenience copy; IRS Notices 2018-48 and 2019-42 are the official lists.
""",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, default=ROOT.parent / "hud_src" / "oz")
    parser.add_argument("--output", type=Path, default=ROOT / "map" / "oz.js")
    args = parser.parse_args()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()

    workbook = args.cache_dir / "designated-qozs.12.14.18.xlsx"
    fetch(QOZ_URL, workbook)
    geoids = designated_geoids(workbook)
    print("designated QOZ tracts:", len(geoids), flush=True)
    geometries, shape_ids = load_designated_shapes(args.cache_dir, geoids)

    hud_doc = read_js(ROOT / "screener" / "hud_all.js")
    lihtc_doc = read_js(ROOT / "screener" / "lihtc.js")
    hud_rows = [(r[0], r[1], r[2], bool(r[13])) for r in hud_doc["P"] if r[1] is not None and r[2] is not None]
    lihtc_rows = [(r[14], r[0], r[1], bool(r[10])) for r in lihtc_doc["P"] if r[0] is not None and r[1] is not None and r[14]]
    hud, hud_stats = tag(hud_rows, geometries, shape_ids)
    lihtc, lihtc_stats = tag(lihtc_rows, geometries, shape_ids)

    meta = {
        "built": today,
        "as_of": "2018-12-14",
        "boundary_vintage": 2010,
        "counts": {
            "designated_tracts": len(geoids),
            "hud_tested": hud_stats["tested"],
            "hud_in_oz": hud_stats["matched"],
            "lihtc_tested": lihtc_stats["tested"],
            "lihtc_without_id": len(lihtc_doc["P"]) - lihtc_stats["tested"],
            "lihtc_in_oz": lihtc_stats["matched"],
        },
        "sources": [
            {"name": "Treasury/CDFI designated Qualified Opportunity Zones", "url": QOZ_URL, "as_of": "2018-12-14"},
            {"name": "Census TIGER/Line 2010 census tracts", "url": TIGER_BASE, "vintage": 2010},
            {"name": "IRS Notice 2018-48", "url": IRS_NOTICE_2018},
            {"name": "IRS Notice 2019-42", "url": IRS_NOTICE_2019},
        ],
        "value": "11-digit 2010 census tract GEOID",
    }
    payload = {"meta": meta, "hud": hud, "lihtc": lihtc}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("window.HAP_OZ=" + json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + ";\n", encoding="utf-8")
    write_notes(args.cache_dir / "NOTES.md", today, len(geoids), hud_stats, lihtc_stats, len(lihtc_doc["P"]))
    print(f"wrote {args.output}: {len(hud):,} HUD and {len(lihtc):,} LIHTC points", flush=True)


if __name__ == "__main__":
    main()
