#!/usr/bin/env python3
"""Build HAPster FEMA National Flood Hazard Layer point classifications.

Source: FEMA's public NFHL ArcGIS REST service, layer 28, "Flood Hazard
Zones". Each unique HAPster coordinate is queried as an intersecting point for
``FLD_ZONE``, ``ZONE_SUBTY`` and ``SFHA_TF``. Identical HUD/LIHTC coordinates
are queried only once.

Usage (from the repository root):
    python3 tools/build_flood.py
    python3 tools/build_flood.py --max-new 5000       # bounded/resumable run
    python3 tools/build_flood.py --workers 4 --pause 1

Every successful ArcGIS answer, including an empty feature set, is committed to
``../hud_src/flood/nfhl_points.sqlite3`` before the next batch. Reruns query only
missing points. ``map/flood.js`` is written after each run as
``window.HAP_FLOOD={meta,hud,lihtc};``. Each ID maps to ``[zone,sfha]`` (SFHA is
0/1) or ``null`` when FEMA returned no flood-hazard feature. A list of such
values is used only when one ID has multiple distinct point results. IDs whose
coordinates have not yet been queried are omitted, and coverage is in ``meta``
and ``../hud_src/flood/NOTES.md``.

Requires Python 3 and requests. Be conservative with concurrency;
the defaults intentionally pause between small batches. Ctrl-C produces a
partial, explicitly counted output from answers already committed to the cache.
"""

import argparse
import concurrent.futures
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time

import requests


ROOT = Path(__file__).resolve().parents[1]
LAYER_URL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
QUERY_URL = LAYER_URL + "/query"
OUT_FIELDS = "FLD_ZONE,ZONE_SUBTY,SFHA_TF"
UA = "HAPster public-data builder; public FEMA NFHL point lookup"
THREAD_LOCAL = threading.local()


def read_js(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1 :].rstrip().rstrip(";"))


def coord_key(lat, lon) -> str:
    """Stable cache key at the precision published in the HAPster inputs."""
    return f"{float(lat):.6f},{float(lon):.6f}"


def input_rows():
    hud_doc = read_js(ROOT / "screener" / "hud_all.js")
    lihtc_doc = read_js(ROOT / "screener" / "lihtc.js")
    hud = [(str(row[0]), coord_key(row[1], row[2])) for row in hud_doc["P"]
           if row[1] is not None and row[2] is not None]
    lihtc = [(str(row[14]), coord_key(row[0], row[1])) for row in lihtc_doc["P"]
             if row[0] is not None and row[1] is not None and row[14]]
    return hud, lihtc, len(lihtc_doc["P"])


def open_cache(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute(
        """CREATE TABLE IF NOT EXISTS point_result (
               coordinate TEXT PRIMARY KEY,
               response_json TEXT NOT NULL,
               queried_at TEXT NOT NULL
           )"""
    )
    db.commit()
    return db


def query_point(key: str, retries: int):
    lat, lon = key.split(",")
    params = {
        "f": "json",
        "geometry": f"{lon},{lat}",
        "geometryType": "esriGeometryPoint",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": OUT_FIELDS,
        "returnGeometry": "false",
    }
    if not hasattr(THREAD_LOCAL, "session"):
        THREAD_LOCAL.session = requests.Session()
        THREAD_LOCAL.session.headers.update({"User-Agent": UA, "Accept": "application/json"})
    last_error = None
    for attempt in range(retries + 1):
        try:
            response = THREAD_LOCAL.session.get(QUERY_URL, params=params, timeout=60)
            response.raise_for_status()
            result = response.json()
            if "error" in result:
                raise RuntimeError(json.dumps(result["error"], separators=(",", ":")))
            if not isinstance(result.get("features"), list):
                raise RuntimeError("ArcGIS response has no features list")
            return key, json.dumps(result, separators=(",", ":"), sort_keys=True), None
        except (OSError, ValueError, RuntimeError, requests.RequestException) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                time.sleep(min(30, 2 ** attempt))
    return key, None, last_error


def normalized_point_values(response_json: str):
    response = json.loads(response_json)
    values = set()
    for feature in response["features"]:
        attrs = feature.get("attributes") or {}
        zone = attrs.get("FLD_ZONE")
        sfha_text = attrs.get("SFHA_TF")
        sfha = 1 if sfha_text == "T" else 0 if sfha_text == "F" else None
        values.add((zone, sfha))
    return [[zone, sfha] for zone, sfha in sorted(values, key=lambda item: (str(item[0]), str(item[1])))]


def aggregate_ids(rows, cached):
    """Map IDs to cached results, preserving distinct outcomes for repeated IDs."""
    grouped = {}
    for item_id, key in rows:
        if key not in cached:
            continue
        values = normalized_point_values(cached[key])
        group = grouped.setdefault(item_id, {"values": {}, "empty": False})
        if not values:
            group["empty"] = True
        for value in values:
            token = json.dumps(value, separators=(",", ":"), sort_keys=True)
            group["values"][token] = value
    out = {}
    for item_id, group in grouped.items():
        ordered = [group["values"][token] for token in sorted(group["values"])]
        if not ordered:
            out[item_id] = None
        elif len(ordered) == 1 and not group["empty"]:
            out[item_id] = ordered[0]
        else:
            out[item_id] = ([None] if group["empty"] else []) + ordered
    return out


def cache_stats(cached, needed):
    present = needed & cached.keys()
    with_feature = sum(bool(json.loads(cached[key]).get("features")) for key in present)
    return {
        "coordinates_needed": len(needed),
        "coordinates_queried": len(present),
        "coordinates_unqueried": len(needed - cached.keys()),
        "coordinates_with_feature": with_feature,
        "coordinates_without_feature": len(present) - with_feature,
    }


def write_outputs(output: Path, notes: Path, hud_rows, lihtc_rows, lihtc_source_rows, cached,
                  query_times, run_stats, errors):
    today = dt.date.today().isoformat()
    needed = {key for _, key in hud_rows + lihtc_rows}
    stats = cache_stats(cached, needed)
    hud = aggregate_ids(hud_rows, cached)
    lihtc = aggregate_ids(lihtc_rows, cached)
    meta = {
        "built": today,
        "query_first_at": min(query_times) if query_times else None,
        "query_last_at": max(query_times) if query_times else None,
        "complete": stats["coordinates_unqueried"] == 0,
        "cols": ["flood zone", "SFHA (1 = true)"],
        "counts": {
            **stats,
            "hud_points": len(hud_rows),
            "hud_ids_with_answer": len(hud),
            "lihtc_points": len(lihtc_rows),
            "lihtc_ids_with_answer": len(lihtc),
            "lihtc_without_id": lihtc_source_rows - len(lihtc_rows),
        },
        "sources": [{
            "name": "FEMA National Flood Hazard Layer, layer 28 Flood Hazard Zones",
            "url": LAYER_URL,
            "fields": OUT_FIELDS.split(","),
            "accessed": today,
        }],
        "note": "null means the NFHL point query returned no feature; omitted IDs have not been queried",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "window.HAP_FLOOD=" + json.dumps({"meta": meta, "hud": hud, "lihtc": lihtc}, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    status = "complete" if meta["complete"] else "PARTIAL"
    notes.write_text(
        f"""# FEMA NFHL flood-zone layer notes

Generated: {today} ({status})

## Source

- FEMA National Flood Hazard Layer ArcGIS REST service, layer 28, *Flood Hazard Zones*: {LAYER_URL}
- Point-query fields: `FLD_ZONE`, `ZONE_SUBTY`, `SFHA_TF`
- Cached query access period: {meta['query_first_at']} to {meta['query_last_at']}

## Coverage

- Unique coordinates needed: {stats['coordinates_needed']:,}
- Cached successful answers: {stats['coordinates_queried']:,}
- Coordinates still unqueried: {stats['coordinates_unqueried']:,}
- Answers with an NFHL feature: {stats['coordinates_with_feature']:,}
- Answers with no intersecting feature: {stats['coordinates_without_feature']:,}
- HUD points / IDs represented: {len(hud_rows):,} / {len(hud):,}
- LIHTC point rows / IDs represented: {len(lihtc_rows):,} / {len(lihtc):,}
- LIHTC source rows without an ID (not keyable): {lihtc_source_rows - len(lihtc_rows):,}
- New answers cached this run: {run_stats['new_cached']:,} of {run_stats['attempted']:,} attempted
- Requests exhausted after retries this run: {len(errors):,}

## Caveats

- This is a point lookup in FEMA's effective NFHL, not a parcel determination, elevation certificate, insurance quote, or prediction of all flood risk.
- `null` is a successful FEMA response with no intersecting layer-28 feature. An omitted ID is different: its coordinate has not yet been successfully queried.
- FEMA coverage is not universal. Zone X can mean minimal hazard or an area with 0.2-percent annual-chance/levee-related hazard; this compact output retains the requested zone code and SFHA flag, while the cache preserves `ZONE_SUBTY`.
- HAPster rows marked approximate use ZIP/area centroids, so the result describes the centroid rather than a verified building location.
- Coordinates are keyed at six decimal places (about 0.1 metre of latitude); identical HUD/LIHTC points share one cached FEMA answer.
- A repeated LIHTC ID or a point on a polygon boundary can yield multiple distinct results; those values are retained as a list rather than silently choosing one.
""",
        encoding="utf-8",
    )
    if errors:
        with (notes.parent / "errors.jsonl").open("a", encoding="utf-8") as handle:
            stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            for key, message in errors:
                handle.write(json.dumps({"at": stamp, "coordinate": key, "error": message}, separators=(",", ":")) + "\n")
    print(f"wrote {output} ({status}): {stats['coordinates_queried']:,}/{stats['coordinates_needed']:,} coordinates", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, default=ROOT.parent / "hud_src" / "flood")
    parser.add_argument("--output", type=Path, default=ROOT / "map" / "flood.js")
    parser.add_argument("--max-new", type=int, default=0, help="maximum uncached coordinates this run; 0 = all")
    parser.add_argument("--workers", type=int, default=4, help="simultaneous FEMA requests (default: 4)")
    parser.add_argument("--batch-size", type=int, default=40)
    parser.add_argument("--pause", type=float, default=0.5, help="seconds between request batches")
    parser.add_argument("--retries", type=int, default=4)
    args = parser.parse_args()
    if args.workers < 1 or args.workers > 16:
        parser.error("--workers must be between 1 and 16")
    if args.batch_size < args.workers:
        parser.error("--batch-size must be at least --workers")
    if args.max_new < 0 or args.pause < 0 or args.retries < 0:
        parser.error("--max-new, --pause and --retries cannot be negative")

    args.cache_dir.mkdir(parents=True, exist_ok=True)
    hud_rows, lihtc_rows, lihtc_source_rows = input_rows()
    needed = {key for _, key in hud_rows + lihtc_rows}
    db = open_cache(args.cache_dir / "nfhl_points.sqlite3")
    cached_keys = {row[0] for row in db.execute("SELECT coordinate FROM point_result")}
    todo = sorted(needed - cached_keys)
    if args.max_new:
        todo = todo[: args.max_new]
    print(f"{len(needed):,} unique points; {len(needed & cached_keys):,} cached; {len(todo):,} queued", flush=True)

    attempted = new_cached = 0
    errors = []
    interrupted = False
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for start in range(0, len(todo), args.batch_size):
                batch = todo[start : start + args.batch_size]
                futures = [pool.submit(query_point, key, args.retries) for key in batch]
                for future in concurrent.futures.as_completed(futures):
                    key, response_json, error = future.result()
                    attempted += 1
                    if response_json is not None:
                        db.execute(
                            "INSERT OR REPLACE INTO point_result(coordinate,response_json,queried_at) VALUES(?,?,?)",
                            (key, response_json, dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")),
                        )
                        db.commit()  # each answer is durable before the next batch
                        new_cached += 1
                    else:
                        errors.append((key, error))
                done = min(start + len(batch), len(todo))
                print(f"  {done:,}/{len(todo):,} attempted; {new_cached:,} cached; {len(errors):,} errors", flush=True)
                if done < len(todo) and args.pause:
                    time.sleep(args.pause)
    except KeyboardInterrupt:
        interrupted = True
        print("interrupted; writing partial output from durable cache", file=sys.stderr, flush=True)

    cache_rows = [(key, response, queried_at) for key, response, queried_at in
                  db.execute("SELECT coordinate,response_json,queried_at FROM point_result") if key in needed]
    cached = {key: response for key, response, _ in cache_rows}
    query_times = [queried_at for _, _, queried_at in cache_rows]
    write_outputs(args.output, args.cache_dir / "NOTES.md", hud_rows, lihtc_rows, lihtc_source_rows, cached,
                  query_times, {"attempted": attempted, "new_cached": new_cached}, errors)
    db.close()
    if errors:
        print(f"{len(errors)} requests failed after retries; see {args.cache_dir / 'errors.jsonl'}", file=sys.stderr)
    if interrupted:
        raise SystemExit(130)


if __name__ == "__main__":
    main()
