"""Build HAPster's terminated FHA multifamily mortgage layer.

Sources (HUD, monthly public workbooks):
  https://www.hud.gov/sites/default/files/Housing/documents/FHA-BF90-RM-T.xlsx
  https://www.hud.gov/sites/default/files/Housing/documents/activeportfoliopropdata.xlsx
  https://www.hud.gov/hud-partners/multifamily-fhasl-active
The first workbook is FHA-BF90 terminated multifamily insured mortgages. The
second maps FHA numbers and property identities to HUD property IDs. Downloads
are cached under ../hud_src/fha_terminations/.

Output:
  map/fha_terminations.js = window.HAP_FHA_TERM={meta,R,U}
  R maps HUD property ID to rows; U contains unlinked rows. Row shape is
  [fha, terminationDate, type, sourceType, claim, match]. Only 2018 onward is
  kept. An exact unique name/city/state/ZIP match is used only when the current
  active-portfolio FHA-number map does not contain the terminated number.

Usage: python3 tools/build_fha_terminations.py
"""
import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import urllib.request

import openpyxl


ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT.parent / "hud_src" / "fha_terminations"
DEST = ROOT / "map" / "fha_terminations.js"
PAGE = "https://www.hud.gov/hud-partners/multifamily-fhasl-active"
FILES = {
    "terminated": ("FHA-BF90-RM-T.xlsx",
                   "https://www.hud.gov/sites/default/files/Housing/documents/FHA-BF90-RM-T.xlsx"),
    "portfolio": ("activeportfoliopropdata.xlsx",
                  "https://www.hud.gov/sites/default/files/Housing/documents/activeportfoliopropdata.xlsx"),
}
COLS = ["fha", "terminationDate", "type", "sourceType", "claim", "match"]


def download(url, path):
    print(f"Downloading {url} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "HAPster public-data builder/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        path.write_bytes(r.read())


def page_asof():
    req = urllib.request.Request(PAGE, headers={"User-Agent": "HAPster public-data builder/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        html = r.read().decode("utf-8", errors="replace")
    plain = re.sub(r"<[^>]+>", " ", html)
    match = re.search(r"Current\s+as\s+of\s+([A-Z][a-z]+\s+\d{1,2},\s+\d{4})", plain, re.I)
    return dt.datetime.strptime(match.group(1), "%B %d, %Y").date() if match else None


def rows(path, sheet=None, skip=0):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.active
    ws.reset_dimensions()
    it = ws.iter_rows(values_only=True)
    for _ in range(skip):
        next(it)
    header = [str(v).strip() if v is not None else "" for v in next(it)]
    for values in it:
        yield {header[i]: values[i] for i in range(min(len(header), len(values)))}


def text(value):
    return value.strip() if isinstance(value, str) else value


def fha(value):
    return re.sub(r"\D", "", str(value or "")).zfill(8)


def day(value):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if value:
        for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
            try:
                return dt.datetime.strptime(str(value).split()[0], fmt).date()
            except ValueError:
                pass
    return None


def identity(name, city, state, zip_code):
    norm = lambda v: " ".join(re.findall(r"[A-Z0-9]+", str(v or "").upper()))
    return norm(name), norm(city), norm(state), re.sub(r"\D", "", str(zip_code or ""))[:5]


def load_js(path):
    s = path.read_text(encoding="utf-8")
    return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))


def category(source_type, claim, refinanced):
    source = (source_type or "").upper()
    if claim == "CLAIM":
        return "claim"
    if source == "MATURITY":
        return "maturity"
    if source == "PREPAYMENT":
        return "refinance" if refinanced else "prepayment"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start-year", type=int, default=2018)
    ap.add_argument("--asof", type=dt.date.fromisoformat, help="override HUD page's current-as-of date (YYYY-MM-DD)")
    ap.add_argument("--force-download", action="store_true")
    args = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    for filename, url in FILES.values():
        path = CACHE / filename
        if args.force_download or not path.exists():
            download(url, path)

    site = load_js(ROOT / "screener" / "hud_all.js")
    site_ids = {str(p[0]) for p in site["P"]}
    by_identity = collections.defaultdict(set)
    refinance = {}
    for r in rows(CACHE / FILES["portfolio"][0], "Step_01_Property_Level_data"):
        pid = str(text(r.get("property_id")) or "")
        if not pid or pid not in site_ids:
            continue
        key = identity(r.get("property_name_text"), r.get("city_name_text"), r.get("state_code"), r.get("zip_code"))
        by_identity[key].add(pid)
        refinance[pid] = text(r.get("is_refinanced_ind")) == "Y"

    by_fha = collections.defaultdict(set)
    for r in rows(CACHE / FILES["portfolio"][0], "All active Properties with FHA "):
        pid = str(text(r.get("property_id")) or "")
        if pid in site_ids and r.get("fha_number"):
            by_fha[fha(r["fha_number"])].add(pid)

    R, U = {}, []
    counts = collections.Counter()
    source_types = collections.Counter()
    latest = None
    for r in rows(CACHE / FILES["terminated"][0], skip=1):
        terminated = day(r.get("TERM_DATE"))
        if not terminated:
            counts["missing_date"] += 1
            continue
        latest = max(latest or terminated, terminated)
        if terminated.year < args.start_year:
            continue
        project = fha(r.get("HUD PROJECT NUMBER"))
        source_type = str(text(r.get("TERMINATION TYPE DESCRIPTION")) or "Unknown")
        claim = str(text(r.get("TYPE (Claim/Non Claim)")) or "")
        ids = by_fha.get(project, set())
        method = "fha"
        if not ids:
            key = identity(r.get("PROPERTY NAME"), r.get("PROPERTY CITY"), r.get("PROPERTY STATE"), r.get("PROPERTY ZIP"))
            ids = by_identity.get(key, set())
            method = "identity"
        if len(ids) != 1:
            method = None
            ids = set()
        pid = next(iter(ids), None)
        kind = category(source_type, claim, refinance.get(pid, False))
        row = [project, terminated.isoformat(), kind, source_type, 1 if claim == "CLAIM" else 0, method]
        source_types[source_type] += 1
        counts[kind] += 1
        if pid:
            R.setdefault(pid, []).append(row)
            counts[f"matched_{method}"] += 1
        else:
            U.append(row)
    for linked in R.values():
        linked.sort(key=lambda r: (r[1], r[0]), reverse=True)
    U.sort(key=lambda r: (r[1], r[0]), reverse=True)

    total = sum(source_types.values())
    matched = sum(len(v) for v in R.values())
    source_asof = args.asof or page_asof() or latest
    out = {"meta": {"source": FILES["terminated"][1], "page": PAGE, "portfolio_source": FILES["portfolio"][1],
                    "asof": source_asof.isoformat(), "latest_termination": latest.isoformat(),
                    "built": dt.date.today().isoformat(), "from": f"{args.start_year}-01-01",
                    "cols": COLS, "rows": total, "matched_rows": matched, "matched_properties": len(R),
                    "unmatched_rows": len(U), "matched_by_fha": counts["matched_fha"],
                    "matched_by_identity": counts["matched_identity"], "type_counts": dict(sorted(source_types.items())),
                    "category_counts": {k: counts[k] for k in ("prepayment", "refinance", "maturity", "claim", "other")},
                    "note": "Refinance is a prepayment linked to a current active-portfolio property flagged is_refinanced_ind=Y; verify prepayment signals before relying on them."},
           "R": R, "U": U}
    DEST.write_text("window.HAP_FHA_TERM=" + json.dumps(out, separators=(",", ":")) + ";", encoding="utf-8")
    print(f"{DEST}: {total:,} terminations since {args.start_year}; {matched:,} linked to {len(R):,} HAPster properties; {len(U):,} unmatched")


if __name__ == "__main__":
    main()
