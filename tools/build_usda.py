#!/usr/bin/env python3
"""Build the HAPster USDA Rural Development Section 515/538 place layer.

Sources (cached under ``../hud_src/usda``): USDA RD's current MFH Section
515/514 active-project workbook, MFH Program Exit workbook, and Section 538
guaranteed-loan workbook from https://www.sc.egov.usda.gov/data/MFH.html.
Only Section 515 rows are retained from the direct-loan file; Section 514 farm
labor housing is outside this layer. Section 538 loan rows are grouped by the
published GLS project key.

Usage (from the repository root):
    python3 tools/build_usda.py [--cache-dir ../hud_src/usda] [--output map/usda.js]

Missing source coordinates are sent, when the address is usable, to the public
U.S. Census batch geocoder and cached in ``geocode_cache.json``. Properties are
then matched independently to ``screener/hud_all.js`` and
``screener/lihtc.js`` using the address/name/distance tiers in
``tools/match_lihtc.py``. All USDA properties remain in the output, including
unmatched and unlocated records.

Output: ``window.HAP_USDA={meta,cols,P};``. ``P`` is an array of compact rows;
``meta.cols`` documents the columns. Published units, program, Section 515 UPB
maturity, estimated exit, prepayment eligibility/year, source coordinates and
HUD/LIHTC match IDs are retained. No maturity/prepayment value is inferred for
Section 538 because USDA's public 538 file does not publish one.

Requires Python 3, openpyxl and xlrd.
"""

import argparse
import collections
import csv
import datetime as dt
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.request

import openpyxl
import xlrd


ROOT = Path(__file__).resolve().parents[1]
LANDING_URL = "https://www.sc.egov.usda.gov/data/MFH.html"
ACTIVE_URL = "https://www.sc.egov.usda.gov/data/files/MFH_Section_515/ActiveProjects/USDA_RD_MFH_Active_Projects-2026-11-17.xlsx"
EXIT_URL = "https://www.sc.egov.usda.gov/data/files/MFH/USDA_RD_MFH_Program_Exit-2026-09-30.xlsx"
G538_URL = "https://www.sc.egov.usda.gov/data/files/MFH_Section_538/USDA_RD_MFHG_538_2026-11-18.xls"
ACTIVE_NAME = ACTIVE_URL.rsplit("/", 1)[-1]
EXIT_NAME = EXIT_URL.rsplit("/", 1)[-1]
G538_NAME = G538_URL.rsplit("/", 1)[-1]
CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"
UA = "HAPster public-data builder; USDA RD public-data refresh"
STOP = {"APARTMENTS", "APARTMENT", "APTS", "APT", "THE", "AT", "OF", "HOMES", "HOUSING", "VILLAGE",
        "MANOR", "TOWERS", "TOWER", "PLAZA", "COURT", "CT", "ESTATES", "SENIOR", "SENIORS", "II", "III",
        "IV", "I", "PHASE", "LP", "LLC", "INC", "AND", "RESIDENCES", "PLACE", "GARDENS", "HOUSE"}
ABBR = {"STREET": "ST", "AVENUE": "AVE", "AV": "AVE", "ROAD": "RD", "DRIVE": "DR", "BOULEVARD": "BLVD",
        "LANE": "LN", "PLACE": "PL", "COURT": "CT", "PARKWAY": "PKWY", "HIGHWAY": "HWY", "CIRCLE": "CIR",
        "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "TERRACE": "TER", "SQUARE": "SQ"}


def fetch(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 1000:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    print("downloading", url, flush=True)
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(request, timeout=600) as response, part.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
        if part.stat().st_size <= 1000:
            raise RuntimeError(f"download too small: {part.stat().st_size} bytes")
        os.replace(part, dest)
    finally:
        if part.exists():
            part.unlink()


def read_js(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1 :].rstrip().rstrip(";"))


def clean_id(value, width: int) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip().zfill(width)


def property_id(borrower, project, check) -> str:
    return f"{clean_id(borrower, 9)}-{clean_id(project, 2)}-{clean_id(check, 1)}"


def as_date(value):
    if isinstance(value, (dt.datetime, dt.date)):
        return value.date().isoformat() if isinstance(value, dt.datetime) else value.isoformat()
    return None


def as_int(value):
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def zip5(value):
    if value is None or value == "":
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    digits = "".join(c for c in str(value) if c.isdigit())
    return digits.zfill(5)[:5]


def text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def load_xlsx(path: Path):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).active
    iterator = ws.iter_rows(values_only=True)
    headers = [str(value).strip() for value in next(iterator)]
    return headers, list(iterator)


def load_xls(path: Path):
    ws = xlrd.open_workbook(path).sheet_by_index(0)
    headers = [str(value).strip() for value in ws.row_values(0)]
    return headers, [ws.row_values(i) for i in range(1, ws.nrows)]


def geocode_key(record):
    address = text(record["addr"])
    if not re.search(r"\d", address):
        return None
    return "|".join([address.upper(), text(record["city"]).upper(), record["st"].upper(), record["zip"]])


def first_addr(address):
    address = re.split(r"\s*(?:&|;|/|\band\b|\(|,\s*(?=\d))\s*", address, maxsplit=1, flags=re.I)[0]
    return re.sub(r"^(\d+)\s*-\s*\d+\b", r"\1", address).strip()


def run_census_batch(items):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for index, key in items:
        address, city, state, postal = key.split("|")
        writer.writerow([index, first_addr(address), city, state, postal])
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="") as handle:
        handle.write(buffer.getvalue())
        temp_path = handle.name
    try:
        for attempt in range(3):
            process = subprocess.run(
                ["curl", "-sS", "-m", "600", "-F", f"addressFile=@{temp_path}", "-F",
                 "benchmark=Public_AR_Current", CENSUS_URL],
                capture_output=True, text=True, encoding="utf-8",
            )
            if process.returncode == 0 and process.stdout.strip():
                return list(csv.reader(io.StringIO(process.stdout)))
            time.sleep(10 * (attempt + 1))
        raise RuntimeError(f"Census geocoder failed: {process.returncode} {process.stderr[:200]}")
    finally:
        os.unlink(temp_path)


def geocode_missing(records, cache_path: Path):
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    eligible = {key for record in records if record["lat"] is None and (key := geocode_key(record))}
    todo = sorted(eligible - cache.keys())
    print(f"Census geocoder: {len(todo)} new addresses ({len(cache)} cached)", flush=True)
    for start in range(0, len(todo), 1000):
        chunk = list(enumerate(todo[start : start + 1000]))
        got = {}
        for row in run_census_batch(chunk):
            if len(row) >= 6 and row[2] == "Match":
                lon, lat = map(float, row[5].split(","))
                got[int(row[0])] = [round(lat, 6), round(lon, 6), row[3]]
        for index, key in chunk:
            cache[key] = got.get(index)
        temp = cache_path.with_suffix(".tmp")
        temp.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
        os.replace(temp, cache_path)
        print(f"  {start + len(chunk)}/{len(todo)}: {len(got)} matched", flush=True)
    used = 0
    for record in records:
        if record["lat"] is not None:
            continue
        key = geocode_key(record)
        result = cache.get(key) if key else None
        if result:
            record["lat"], record["lon"], record["coord_source"] = result[0], result[1], "census"
            used += 1
    return {"new_addresses": len(todo), "eligible_records": len(eligible), "geocoded_records": used,
            "cache_entries": len(cache)}


def load_515(active_path: Path, exit_path: Path):
    headers, rows = load_xlsx(active_path)
    index = {name: i for i, name in enumerate(headers)}
    exit_headers, exit_rows = load_xlsx(exit_path)
    exit_index = {name: i for i, name in enumerate(exit_headers)}
    exits = {}
    for row in exit_rows:
        key = property_id(row[exit_index["Borrower ID"]], row[exit_index["Project ID"]], row[exit_index["Project Check Digit"]])
        exits[key] = row
    records = {}
    duplicate_rows = 0
    for row in rows:
        if as_int(row[index["Labor_Housing_Type"]]) != 0:
            continue
        rd_id = property_id(row[index["#Borrower_ID"]], row[index["Project_ID"]], row[index["Project_Check_Digit"]])
        if rd_id in records:
            duplicate_rows += 1
            continue
        exit_row = exits.get(rd_id)
        get_exit = lambda name: exit_row[exit_index[name]] if exit_row is not None else None
        lat, lon = row[index["Latitude"]], row[index["Longitude"]]
        lat = round(float(lat), 6) if isinstance(lat, (int, float)) else None
        lon = round(float(lon), 6) if isinstance(lon, (int, float)) else None
        records[rd_id] = {
            "id": rd_id, "lat": lat, "lon": lon, "name": text(row[index["Project_Name"]]),
            "addr": next((text(row[index[name]]) for name in
                          ("Main_Address_Line1", "Main_Address_Line2", "Main_Address_Line3") if text(row[index[name]])), ""),
            "city": text(row[index["City"]]),
            "st": text(row[index["State_Abbreviation"]]).upper(), "zip": zip5(row[index["Zip_Code"]]),
            "units": as_int(row[index["Project_Size"]]), "program": "515",
            "maturity": as_date(get_exit("UPB Maturity")), "estimated_exit": as_date(get_exit("Estimated Property Exit Date")),
            "prepay": get_exit("Prepay Eligible") if isinstance(get_exit("Prepay Eligible"), bool) else None,
            "prepay_year": as_int(get_exit("Prepay Eligible Date Yr")), "coord_source": "usda" if lat is not None else None,
            "loan_count": None, "hud": [], "lihtc": [],
        }
    return list(records.values()), {"source_rows": len(rows), "section_515_rows": sum(as_int(r[index["Labor_Housing_Type"]]) == 0 for r in rows),
                                    "duplicates_removed": duplicate_rows, "exit_rows": len(exit_rows),
                                    "exit_matches": sum(record["maturity"] is not None for record in records.values())}


def excel_serial_date(value, datemode):
    if isinstance(value, (int, float)) and value:
        return xlrd.xldate_as_datetime(value, datemode).date().isoformat()
    return None


def load_538(path: Path):
    workbook = xlrd.open_workbook(path)
    ws = workbook.sheet_by_index(0)
    headers = [str(value).strip() for value in ws.row_values(0)]
    index = {name: i for i, name in enumerate(headers)}
    groups = collections.defaultdict(list)
    for row_number in range(1, ws.nrows):
        row = ws.row_values(row_number)
        key = clean_id(row[index["Prj Gls Id Key"]], 1)
        groups[key].append(row)
    records = []
    for key, loans in sorted(groups.items()):
        # Current project fields are taken from the most recently closed loan.
        row = max(loans, key=lambda item: float(item[index["Date_Loan_Closing"]] or 0))
        lat, lon = row[index["Latitude"]], row[index["Longitude"]]
        lat = round(float(lat), 6) if isinstance(lat, (int, float)) and lat else None
        lon = round(float(lon), 6) if isinstance(lon, (int, float)) and lon else None
        records.append({
            "id": "538:" + key, "lat": lat, "lon": lon, "name": text(row[index["Project Name"]]),
            "addr": next((text(row[index[name]]) for name in
                          ("Main_Address_Line1", "Main_Address_Line2", "Main_Address_Line3") if text(row[index[name]])), ""),
            "city": text(row[index["City"]]),
            "st": text(row[index["State Abbreviation"]]).upper(), "zip": zip5(row[index["Zip_Code"]]),
            "units": as_int(row[index["Project_Size"]]), "program": "538", "maturity": None,
            "estimated_exit": None, "prepay": None, "prepay_year": None,
            "coord_source": "usda" if lat is not None else None, "loan_count": len(loans), "hud": [], "lihtc": [],
        })
    report_date = excel_serial_date(ws.cell_value(1, index["Report Date"]), workbook.datemode) if ws.nrows > 1 else None
    return records, {"loan_rows": ws.nrows - 1, "projects": len(records), "report_date": report_date}


def words(value):
    return re.findall(r"[A-Z0-9]+", text(value).upper())


def name_key(value):
    return {word for word in words(value) if word not in STOP and len(word) > 1}


def addr_key(value):
    tokens = [ABBR.get(word, word) for word in words(value)]
    if not tokens or not tokens[0].isdigit():
        return None, frozenset(word for word in tokens if word not in {"N", "S", "E", "W"})
    return tokens[0], frozenset(word for word in tokens[1:] if word not in {"N", "S", "E", "W", "ST", "AVE", "RD", "DR", "BLVD", "LN"})


def similarity(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def distance_m(lat1, lon1, lat2, lon2):
    radians = math.pi / 180
    x = (lon2 - lon1) * radians * math.cos((lat1 + lat2) / 2 * radians)
    return 6371000 * math.hypot(x, (lat2 - lat1) * radians)


def references(kind: str):
    if kind == "hud":
        rows = read_js(ROOT / "screener" / "hud_all.js")["P"]
        return [{"id": str(r[0]), "lat": r[1], "lon": r[2], "name": r[3], "addr": r[4], "city": r[5],
                 "st": r[6], "zip": r[7], "approx": bool(r[13])} for r in rows]
    rows = read_js(ROOT / "screener" / "lihtc.js")["P"]
    return [{"id": str(r[14]), "lat": r[0], "lon": r[1], "name": r[2], "addr": r[12], "city": r[3],
             "st": r[4], "zip": r[13], "approx": bool(r[10])} for r in rows if r[14]]


def build_match_index(refs):
    by_addr, by_city, grid = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    info = []
    for i, ref in enumerate(refs):
        number, street = addr_key(ref["addr"])
        info.append((number, street, name_key(ref["name"])))
        if number:
            by_addr[(ref["st"], ref["zip"], number)].append(i)
        by_city[(ref["st"], text(ref["city"]).upper())].append(i)
        if ref["lat"] is not None and ref["lon"] is not None and not ref["approx"]:
            grid[(int(ref["lat"] * 100), int(ref["lon"] * 100))].append(i)
    return info, by_addr, by_city, grid


def match_records(records, refs):
    info, by_addr, by_city, grid = build_match_index(refs)
    tier_counts = collections.Counter()
    rank = {"high": 0, "medium": 1, "low": 2}
    for n, record in enumerate(records, 1):
        number, street = addr_key(record["addr"])
        record_name = name_key(record["name"])
        candidates = set(by_addr.get((record["st"], record["zip"], number), ())) if number else set()
        for i in by_city.get((record["st"], text(record["city"]).upper()), ()):
            if similarity(record_name, info[i][2]) >= 0.6:
                candidates.add(i)
        if record["lat"] is not None and record["lon"] is not None:
            gy, gx = int(record["lat"] * 100), int(record["lon"] * 100)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    candidates.update(grid.get((gy + dy, gx + dx), ()))
        best = {}
        for i in candidates:
            ref = refs[i]
            ref_number, ref_street, ref_name = info[i]
            name_score = similarity(record_name, ref_name)
            street_score = similarity(street, ref_street)
            same_addr = bool(number and number == ref_number and record["zip"] == ref["zip"] and street_score >= 0.5)
            distance = None
            if record["lat"] is not None and ref["lat"] is not None and not ref["approx"]:
                distance = distance_m(record["lat"], record["lon"], ref["lat"], ref["lon"])
            if (same_addr and name_score >= 0.2) or (distance is not None and distance <= 100 and name_score >= 0.5):
                tier = "high"
            elif same_addr or (distance is not None and distance <= 250 and name_score >= 0.5) or (name_score >= 0.75 and record["zip"] == ref["zip"]):
                tier = "medium"
            elif distance is not None and distance <= 100 and street_score >= 0.5:
                tier = "low"
            else:
                continue
            score = (rank[tier], distance if distance is not None else 1e12, -name_score)
            if ref["id"] not in best or score < best[ref["id"]][0]:
                best[ref["id"]] = (score, tier)
        matches = [[target_id, value[1]] for target_id, value in sorted(best.items(), key=lambda item: (item[1][0], item[0]))]
        for _, tier in matches:
            tier_counts[tier] += 1
        if n % 2500 == 0:
            print(f"  matched {n:,}/{len(records):,} USDA records", flush=True)
        yield matches, tier_counts


def apply_matches(records):
    all_counts = {}
    for kind in ("hud", "lihtc"):
        refs = references(kind)
        counts = collections.Counter()
        for record, (matches, running_counts) in zip(records, match_records(records, refs)):
            record[kind] = matches
            counts = running_counts
        all_counts[kind] = dict(counts)
        print(kind, "match links", dict(counts), flush=True)
    return all_counts


def build_row(record):
    return [record[key] for key in ("id", "lat", "lon", "name", "addr", "city", "st", "zip", "units", "program",
                                           "maturity", "estimated_exit", "prepay", "prepay_year", "hud", "lihtc",
                                           "coord_source", "loan_count")]


def write_notes(path: Path, today: str, stats_515, stats_538, records, geocode_stats, match_counts):
    located = sum(record["lat"] is not None for record in records)
    hud_matched = sum(bool(record["hud"]) for record in records)
    lihtc_matched = sum(bool(record["lihtc"]) for record in records)
    unlocated = "; ".join(f"{record['id']} ({record['name']}, {record['city']}, {record['st']})"
                          for record in records if record["lat"] is None) or "none"
    path.write_text(
        f"""# USDA Rural Development multifamily layer notes

Generated: {today}

## Sources

- USDA RD MFH public-data landing page: {LANDING_URL}
- Section 515/514 active projects, report date 2026-11-17: {ACTIVE_URL}
- MFH Program Exit data, report date 2026-09-30: {EXIT_URL}
- Section 538 guaranteed loans, report date {stats_538['report_date']}: {G538_URL}
- U.S. Census Bureau batch geocoder for source rows without coordinates: {CENSUS_URL}

## Coverage and matching

- Section 515 active source rows retained/deduplicated: {stats_515['section_515_rows']:,} / {stats_515['section_515_rows'] - stats_515['duplicates_removed']:,}
- Section 515 properties joined to Program Exit data: {stats_515['exit_matches']:,}
- Section 538 loan rows / distinct GLS projects: {stats_538['loan_rows']:,} / {stats_538['projects']:,}
- Output properties: {len(records):,}; located: {located:,}; unlocated: {len(records) - located:,}
- Unlocated records: {unlocated}
- Missing-coordinate records with a usable address / Census matches: {geocode_stats['eligible_records']:,} / {geocode_stats['geocoded_records']:,}
- Properties with at least one HUD match: {hud_matched:,}; link tiers: {match_counts['hud']}
- Properties with at least one LIHTC match: {lihtc_matched:,}; link tiers: {match_counts['lihtc']}
- USDA properties unmatched to either HAPster source: {sum(not r['hud'] and not r['lihtc'] for r in records):,}

## Caveats

- Section 514 on-farm/off-farm labor housing rows are excluded; this layer covers Section 515 and Section 538 as requested.
- Section 538 is published loan-by-loan. Rows are grouped by USDA's GLS project key, and current project fields come from the most recently closed loan; `loan count` preserves the group size. Units are not summed across loans.
- The Section 515 Program Exit file is two months older than the active-project file. Newer active properties without an exit-file join retain null maturity/prepayment fields.
- `prepay eligible year` means the eligibility year when `prepay eligible` is true; USDA says that when it is false the field instead contains the natural-maturity year. Both the boolean and published year are retained.
- USDA's 538 publication does not contain maturity or prepayment fields, so those values are null rather than inferred.
- Matches are screening links based on address, name and distance. High/medium links should still be verified; low links are possible matches only.
- Source and Census coordinates are points, not parcel boundaries. Unmatched properties are retained, and unlocated properties remain in the data with null coordinates.
""",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, default=ROOT.parent / "hud_src" / "usda")
    parser.add_argument("--output", type=Path, default=ROOT / "map" / "usda.js")
    args = parser.parse_args()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    active_path, exit_path, g538_path = (args.cache_dir / ACTIVE_NAME, args.cache_dir / EXIT_NAME, args.cache_dir / G538_NAME)
    for url, path in ((ACTIVE_URL, active_path), (EXIT_URL, exit_path), (G538_URL, g538_path)):
        fetch(url, path)

    records_515, stats_515 = load_515(active_path, exit_path)
    records_538, stats_538 = load_538(g538_path)
    records = sorted(records_515 + records_538, key=lambda record: (record["program"], record["id"]))
    geocode_stats = geocode_missing(records, args.cache_dir / "geocode_cache.json")
    match_counts = apply_matches(records)
    today = dt.date.today().isoformat()
    located = sum(record["lat"] is not None for record in records)
    meta = {
        "built": today,
        "as_of": {"section_515": "2026-11-17", "section_515_exit": "2026-09-30", "section_538": stats_538["report_date"]},
        "counts": {
            "section_515": len(records_515), "section_538": len(records_538), "properties": len(records),
            "located": located, "unlocated": len(records) - located,
            "matched_hud": sum(bool(record["hud"]) for record in records),
            "matched_lihtc": sum(bool(record["lihtc"]) for record in records),
            "unmatched": sum(not record["hud"] and not record["lihtc"] for record in records),
        },
        "sources": [
            {"name": "USDA RD Section 515/514 active projects", "url": ACTIVE_URL, "as_of": "2026-11-17"},
            {"name": "USDA RD MFH Program Exit data", "url": EXIT_URL, "as_of": "2026-09-30"},
            {"name": "USDA RD Section 538 guaranteed loans", "url": G538_URL, "as_of": stats_538["report_date"]},
            {"name": "Census Bureau batch geocoder", "url": CENSUS_URL},
        ],
        "match_tiers": match_counts,
    }
    cols = ["RD id", "lat", "lon", "name", "addr", "city", "st", "zip", "units", "program", "loan maturity (UPB)",
            "estimated exit", "prepay eligible", "prepay eligible year", "HUD matches [id,tier]",
            "LIHTC matches [id,tier]", "coordinate source", "538 loan count"]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "window.HAP_USDA=" + json.dumps({"meta": meta, "cols": cols, "P": [build_row(record) for record in records]},
                                         separators=(",", ":"), ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    write_notes(args.cache_dir / "NOTES.md", today, stats_515, stats_538, records, geocode_stats, match_counts)
    print(f"wrote {args.output}: {len(records_515):,} Section 515 + {len(records_538):,} Section 538 properties", flush=True)


if __name__ == "__main__":
    main()
