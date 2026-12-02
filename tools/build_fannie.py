"""Build a local-only HAPster layer from Fannie Mae DUS Disclose files.

Sources/layouts:
  https://mfdusdisclose.fanniemae.com/ (Monthly Ongoing and Monthly New Issuance)
  https://capitalmarkets.fanniemae.com/media/3486/display (ongoing layout)
  https://capitalmarkets.fanniemae.com/media/22136/display (issuance layout)
The DUS files require a registered login and Fannie Mae's legal terms limit the
data to internal use absent a separate agreement. Download files with the DUS
Disclose UI and pass them to this tool. Inputs are copied to ../hud_src/fannie/.

Output (never commit or publish):
  map/fannie.js = window.HAP_FANNIE={meta,R,U}
Rows contain loan/property balances and metrics plus conservative HUD/LIHTC
address/name matches. R is keyed by HUD property ID; U preserves every row with
no HUD match, including rows matched only to LIHTC. At-issuance files are
optional and add affordability fields when the transaction/property is found.

Usage:
  python3 tools/build_fannie.py --ongoing Ongoing_YYYYMM.csv \
      [--issuance MonthlyNewIssuance_YYYYMM.csv ...]
  python3 tools/build_fannie.py --self-test
  python3 tools/build_fannie.py --blocked  # write local terms/access receipt only
"""
import argparse
import collections
import csv
import datetime as dt
import io
import json
import pathlib
import re
import shutil
import urllib.request
import zipfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT.parent / "hud_src" / "fannie"
DEST = ROOT / "map" / "fannie.js"
CATALOG = "https://mfdusdisclose.fanniemae.com/service/resources/market/files"
PAGE = "https://mfdusdisclose.fanniemae.com/"
TERMS = "https://www.fanniemae.com/about-us/legal-disclosure"
COLS = ["loan", "propertyId", "name", "addr", "city", "st", "zip", "units", "originalBalance",
        "currentBalance", "rate", "maturity", "dscr", "occupancy", "affordable", "affordableType",
        "restrictedPct", "lat", "lon", "hudId", "hudTier", "lihtcIds", "lihtcTier"]
STOP = {"APARTMENTS", "APARTMENT", "APTS", "APT", "THE", "AT", "OF", "HOMES", "HOUSING", "VILLAGE",
        "MANOR", "TOWERS", "TOWER", "PLAZA", "COURT", "ESTATES", "SENIOR", "SENIORS", "II", "III", "IV",
        "PHASE", "LP", "LLC", "INC", "AND", "RESIDENCES", "PLACE", "GARDENS", "HOUSE"}
ABBR = {"STREET": "ST", "AVENUE": "AVE", "AV": "AVE", "ROAD": "RD", "DRIVE": "DR", "BOULEVARD": "BLVD",
        "LANE": "LN", "PLACE": "PL", "COURT": "CT", "PARKWAY": "PKWY", "HIGHWAY": "HWY", "CIRCLE": "CIR",
        "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "TERRACE": "TER", "SQUARE": "SQ"}


def load_js(path):
    s = path.read_text(encoding="utf-8")
    return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))


def words(value):
    return re.findall(r"[A-Z0-9]+", str(value or "").upper())


def name_key(value):
    return {w for w in words(value) if w not in STOP and len(w) > 1}


def addr_key(value):
    tokens = [ABBR.get(w, w) for w in words(value)]
    if not tokens or not tokens[0].isdigit():
        return None, frozenset(w for w in tokens if w not in {"N", "S", "E", "W"})
    return tokens[0], frozenset(w for w in tokens[1:] if w not in {"N", "S", "E", "W", "ST", "AVE", "RD", "DR", "BLVD", "LN"})


def sim(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def number(value):
    value = str(value or "").strip().replace(",", "")
    if not value:
        return None
    try:
        n = float(value)
        return int(n) if n.is_integer() else n
    except ValueError:
        return None


def date(value):
    value = str(value or "").strip()
    for fmt in ("%Y/%m/%d", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def val(row, index):
    return row[index].strip() if index < len(row) and row[index] is not None else ""


def file_rows(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".csv", ".txt"))]
            if not names:
                raise RuntimeError(f"No CSV/text disclosure in {path.name}")
            for name in names:
                with z.open(name) as raw:
                    yield from csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline=""))
    else:
        with path.open(encoding="utf-8-sig", errors="replace", newline="") as f:
            yield from csv.reader(f)


def parse_ongoing(rows):
    loans, properties, periods = {}, [], set()
    for r in rows:
        if not r or val(r, 0) not in {"1", "2", "3", "4"}:
            continue
        if val(r, 0) == "1":
            if date(val(r, 2)):
                periods.add(date(val(r, 2)))
        elif val(r, 0) == "2":
            key = (val(r, 1), val(r, 3) or val(r, 4))
            loans[key] = {"loan": key[1], "original": number(val(r, 55)),
                          "current": number(val(r, 24)) if number(val(r, 24)) is not None else number(val(r, 7)),
                          "rate": number(val(r, 10)), "maturity": date(val(r, 11)),
                          "dscr": number(val(r, 53)), "occupancy": number(val(r, 38))}
        elif val(r, 0) == "3":
            properties.append({"key": (val(r, 1), val(r, 2) or val(r, 3)), "propertyId": val(r, 4) or None,
                               "name": val(r, 6) or None, "addr": val(r, 7) or None, "city": val(r, 8) or None,
                               "st": val(r, 9) or None, "zip": val(r, 10)[:5] or None, "units": number(val(r, 14)),
                               "occupancy": number(val(r, 22)), "dscr": number(val(r, 55))})
    return loans, properties, periods


def parse_issuance(rows):
    loans, properties = {}, {}
    for r in rows:
        if not r or val(r, 0) not in {"3", "4"}:
            continue
        if val(r, 0) == "3":
            key = (val(r, 1), val(r, 2))
            loans[key] = {"loan": key[1], "units": number(val(r, 3)), "occupancy": number(val(r, 5)),
                          "original": number(val(r, 7)), "rate": number(val(r, 12)) or number(val(r, 13)),
                          "maturity": date(val(r, 32)), "dscr": number(val(r, 38))}
        else:
            key = (val(r, 1), val(r, 2), val(r, 3))
            buckets = [number(val(r, i)) for i in (30, 31, 32, 46, 47, 48)]
            restricted = number(val(r, 33))
            if restricted is None and any(v is not None for v in buckets):
                restricted = sum(v or 0 for v in buckets)
            affordable_type = val(r, 29) or None
            properties[key] = {"propertyId": key[2] or None, "name": val(r, 4) or None, "addr": val(r, 5) or None,
                               "city": val(r, 6) or None, "st": val(r, 7) or None, "zip": val(r, 8)[:5] or None,
                               "units": number(val(r, 14)), "occupancy": number(val(r, 16)),
                               "affordableType": affordable_type, "restrictedPct": restricted,
                               "affordable": 1 if affordable_type or (restricted or 0) > 0 else 0}
    return loans, properties


def make_candidates():
    hud = load_js(ROOT / "screener" / "hud_all.js")
    hc = hud["meta"]["cols"]
    hi = {name: hc.index(name) for name in ("id", "name", "addr", "city", "st", "zip")}
    hrows = [{"id": str(p[hi["id"]]), "name": p[hi["name"]], "addr": p[hi["addr"]], "city": p[hi["city"]],
              "st": p[hi["st"]], "zip": str(p[hi["zip"]] or "")[:5]} for p in hud["P"]]
    lihtc = load_js(ROOT / "screener" / "lihtc.js")
    lc = lihtc["meta"]["cols"]
    li = {name: lc.index(name) for name in ("name", "addr", "city", "st", "zip", "LIHTC id (HUD LIHTC id, else state id)")}
    lrows = [{"id": str(p[li["LIHTC id (HUD LIHTC id, else state id)"]]), "name": p[li["name"]],
              "addr": p[li["addr"]], "city": p[li["city"]], "st": p[li["st"]],
              "zip": str(p[li["zip"]] or "")[:5]} for p in lihtc["P"]]
    return hrows, lrows


def matcher(rows):
    by_addr, by_place = collections.defaultdict(list), collections.defaultdict(list)
    for r in rows:
        r["nk"] = name_key(r["name"])
        r["num"], r["street"] = addr_key(r["addr"])
        if r["num"] and r["zip"]:
            by_addr[(r["zip"], r["num"])].append(r)
        by_place[(str(r["st"] or "").upper(), str(r["city"] or "").upper())].append(r)

    def match(p):
        nk, (num, street) = name_key(p.get("name")), addr_key(p.get("addr"))
        zip5, state, city = (p.get("zip") or "")[:5], (p.get("st") or "").upper(), (p.get("city") or "").upper()
        candidates = list(by_addr.get((zip5, num), ())) if num else []
        candidates.extend(r for r in by_place.get((state, city), ()) if r not in candidates and sim(nk, r["nk"]) >= 0.6)
        hits = []
        for r in candidates:
            ns = sim(nk, r["nk"])
            same_addr = num and r["num"] == num and r["zip"] == zip5 and sim(street, r["street"]) >= 0.5
            if same_addr and ns >= 0.2:
                hits.append((0, r["id"], "high"))
            elif same_addr or (r["zip"] == zip5 and ns >= 0.75):
                hits.append((1, r["id"], "medium"))
        if not hits:
            return [], None
        best = min(h[0] for h in hits)
        ids = sorted({h[1] for h in hits if h[0] == best})
        return ids, "high" if best == 0 else "medium"
    return match


def combine(ongoing_loans, ongoing_properties, issuance_loans, issuance_properties):
    out, used = [], set()
    for p in ongoing_properties:
        loan = dict(issuance_loans.get(p["key"], {}), **ongoing_loans.get(p["key"], {}))
        issue = issuance_properties.get((*p["key"], p["propertyId"] or ""), {})
        merged = dict(issue, **{k: v for k, v in p.items() if k != "key" and v is not None})
        out.append((p["key"], loan, merged))
        used.add(p["key"])
    for key, loan in ongoing_loans.items():
        if key not in used:
            out.append((key, dict(issuance_loans.get(key, {}), **loan), {}))
    return out


def self_test():
    loan = [""] * 57
    loan[0:4] = ["2", "T1", "", "L1"]
    loan[7], loan[10], loan[11], loan[24], loan[38], loan[53], loan[55] = "900", "4.25", "2030/01/01", "890", "95", "1.4", "1000"
    prop = [""] * 59
    prop[0:5] = ["3", "T1", "L1", "", "P1"]
    prop[6:11] = ["Test Homes", "1 Main St", "Town", "CA", "90001"]
    prop[14], prop[22], prop[55] = "10", "96", "1.5"
    loans, props, _ = parse_ongoing([loan, prop])
    assert loans[("T1", "L1")]["current"] == 890 and props[0]["name"] == "Test Homes"
    print("Fannie ongoing parser self-test passed")


def write_blocked():
    out = {"meta": {"source": PAGE, "terms": TERMS, "asof": None, "built": dt.date.today().isoformat(), "cols": COLS,
                    "rows": 0, "matched_hud": 0, "matched_lihtc": 0,
                    "blocked": "DUS monthly files require a registered login and the data is licensed for internal use only; provide UI-downloaded files to build a local snapshot.",
                    "redistribution": "forbidden absent a separate written agreement; never commit or publish map/fannie.js"},
           "R": {}, "U": []}
    DEST.write_text("window.HAP_FANNIE=" + json.dumps(out, separators=(",", ":")) + ";", encoding="utf-8")
    print(f"{DEST}: wrote local blocked receipt (gitignored)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ongoing", type=pathlib.Path)
    ap.add_argument("--issuance", type=pathlib.Path, action="append", default=[])
    ap.add_argument("--blocked", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        return
    if args.blocked:
        write_blocked()
        return
    if not args.ongoing:
        catalog = json.load(urllib.request.urlopen(CATALOG, timeout=60))
        latest = max((r for r in catalog if r.get("ConsumableType") == "ongoing"),
                     key=lambda r: tuple(map(int, r["ConsumableDate"].split("-"))))
        raise SystemExit(f"Latest DUS ongoing file is {latest['ConsumableDate']} but requires login. Download it in the DUS UI and pass --ongoing FILE.")

    CACHE.mkdir(parents=True, exist_ok=True)
    paths = [args.ongoing, *args.issuance]
    cached = []
    for source in paths:
        source = source.resolve()
        if not source.exists():
            ap.error(f"input does not exist: {source}")
        target = CACHE / source.name
        if source != target.resolve():
            shutil.copy2(source, target)
        cached.append(target)
    ongoing_loans, ongoing_properties, periods = parse_ongoing(file_rows(cached[0]))
    issuance_loans, issuance_properties = {}, {}
    for path in cached[1:]:
        il, ip = parse_issuance(file_rows(path))
        issuance_loans.update(il)
        issuance_properties.update(ip)
    if not ongoing_loans:
        raise RuntimeError("No record-type 2 loans found; input is not a DUS Monthly Ongoing file")

    hud_rows, lihtc_rows = make_candidates()
    match_hud, match_lihtc = matcher(hud_rows), matcher(lihtc_rows)
    R, U, hud_count, lihtc_count = {}, [], 0, 0
    for key, loan, prop in combine(ongoing_loans, ongoing_properties, issuance_loans, issuance_properties):
        hud_ids, hud_tier = match_hud(prop)
        lihtc_ids, lihtc_tier = match_lihtc(prop)
        hud_id = hud_ids[0] if len(hud_ids) == 1 else None
        if hud_id:
            hud_count += 1
        if lihtc_ids:
            lihtc_count += 1
        row = [loan.get("loan") or key[1], prop.get("propertyId"), prop.get("name"), prop.get("addr"), prop.get("city"),
               prop.get("st"), prop.get("zip"), prop.get("units") or loan.get("units"), loan.get("original"),
               loan.get("current"), loan.get("rate"), loan.get("maturity"), prop.get("dscr") or loan.get("dscr"),
               prop.get("occupancy") or loan.get("occupancy"), prop.get("affordable"), prop.get("affordableType"),
               prop.get("restrictedPct"), None, None, hud_id, hud_tier if hud_id else None, lihtc_ids, lihtc_tier]
        (R.setdefault(hud_id, []).append(row) if hud_id else U.append(row))
    for rows in R.values():
        rows.sort(key=lambda r: (r[0] or "", r[1] or ""))
    U.sort(key=lambda r: (r[0] or "", r[1] or ""))
    asof = max(periods) if periods else None
    total = sum(len(v) for v in R.values()) + len(U)
    out = {"meta": {"source": PAGE, "terms": TERMS, "asof": asof, "built": dt.date.today().isoformat(), "cols": COLS,
                    "ongoing_file": cached[0].name, "issuance_files": [p.name for p in cached[1:]], "rows": total,
                    "loans": len(ongoing_loans), "properties": len(ongoing_properties), "matched_hud": hud_count,
                    "matched_hud_properties": len(R), "matched_lihtc": lihtc_count,
                    "redistribution": "forbidden absent a separate written agreement; never commit or publish map/fannie.js",
                    "note": "High/medium address-name matches are screening links; affordability is present only when an at-issuance property row was supplied."},
           "R": R, "U": U}
    DEST.write_text("window.HAP_FANNIE=" + json.dumps(out, separators=(",", ":")) + ";", encoding="utf-8")
    print(f"{DEST}: {total:,} loan/property rows; {hud_count:,} HUD matches; {lihtc_count:,} LIHTC matches (local only)")


if __name__ == "__main__":
    main()
