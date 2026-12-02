"""Build HAPster's Ginnie Mae multifamily debt layer (map/ginnie.js).

Source/catalog:
  https://bulk.ginniemae.gov/
  https://www.ginniemae.gov/bulk-content/api/disclosure-data
The input is the latest ``mfplmon4_YYYYMM.zip`` Multifamily Pool and Loan
Monthly Portfolio Disclosure.  Production downloads currently require a
Ginnie Mae login, so a browser-downloaded ZIP can be supplied with --input.
Files are cached under ../hud_src/ginnie/.

Output:
  window.HAP_GINNIE={"meta":{"cols":[...]},"R":{"<HUD id>":[rows...]}};
Each row is [fha, upb, noteRate, maturity, issueDate, pool, issuer, paidOff,
removalReason].  FHA case numbers are joined to assets/hud_data.js F rows.

Usage:
  python3 tools/build_ginnie.py [--input mfplmon4_YYYYMM.zip]
  python3 tools/build_ginnie.py --input mfplmon4_sample.txt --sample
  python3 tools/build_ginnie.py --blocked  # write access-blocked empty receipt
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT.parent / "hud_src" / "ginnie"
DEST = ROOT / "map" / "ginnie.js"
HUD_DATA = ROOT / "assets" / "hud_data.js"
CATALOG = "https://www.ginniemae.gov/bulk-content/api/disclosure-data"
PAGE = "https://bulk.ginniemae.gov/"
DOWNLOAD = "https://www.ginniemae.gov/disclosure-api/api/download?dlfile={}"
TITLE = "MULTIFAMILY POOL AND LOAN MONTHLY PORTFOLIO DISCLOSURE"
COLS = ["fha", "upb", "noteRate", "maturity", "issueDate", "pool", "issuer", "paidOff", "removalReason"]
REMOVAL = {"1": "Mortgagor payoff", "2": "Repurchase of delinquent loan", "3": "Foreclosure",
           "4": "Loss mitigation", "5": "Substitution", "6": "Other"}


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "HAPster public-data builder/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def latest_catalog_file():
    rows = fetch_json(CATALOG)["Multifamily"]
    matches = [r for r in rows if r.get("title") == TITLE]
    if not matches:
        raise RuntimeError("Ginnie catalog has no monthly multifamily portfolio entry")
    row = max(matches, key=lambda r: re.search(r"(\d{6})", r.get("fileName", "")).group(1))
    month = re.search(r"(\d{6})", row["fileName"]).group(1)
    return row, month


def download(row, target):
    dlfile = f"{row['directoryName']}/{row['fileName']}"
    url = DOWNLOAD.format(urllib.parse.quote(dlfile, safe=""))
    req = urllib.request.Request(url, headers={"User-Agent": "HAPster public-data builder/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            content_type = r.headers.get_content_type()
            final = r.geturl()
            if content_type == "text/html" or "download-login" in final:
                raise RuntimeError(
                    "Ginnie production ZIP requires login; download the catalog's latest "
                    f"{row['fileName']} in a browser and rerun with --input"
                )
            target.write_bytes(r.read())
    except urllib.error.URLError as e:
        raise RuntimeError(f"Ginnie download failed: {e}") from e
    return url


def load_js(path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1:].rstrip().rstrip(";"))


def fha_key(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) > 8:
        digits = digits[-8:]
    return digits.zfill(8) if digits else ""


def date8(value):
    value = (value or "").strip()
    try:
        return dt.datetime.strptime(value, "%Y%m%d").date().isoformat() if value else None
    except ValueError:
        return None


def number(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        n = float(value)
        return int(n) if n.is_integer() else n
    except ValueError:
        return None


def lines(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if len(names) != 1:
                raise RuntimeError(f"Expected one disclosure file in {path.name}; found {len(names)}")
            with z.open(names[0]) as f:
                for raw in f:
                    yield raw.decode("utf-8-sig", errors="replace").rstrip("\r\n")
    else:
        yield from path.read_text(encoding="utf-8-sig").splitlines()


def parse(path):
    """Yield the nine output values plus the disclosure as-of month.

    V4 has I1, P1..P31, then L1..L44.  Only M records carry loan data;
    N records are non-level-payment schedules and are intentionally skipped.
    """
    for line_no, line in enumerate(lines(path), 1):
        if not line or not line.startswith("M|"):
            continue
        p = line.split("|")
        if len(p) < 76:
            raise RuntimeError(f"V4 record has {len(p)} fields, expected at least 76 ({path.name}:{line_no})")
        if p[34] != "F":  # L3 agency type: only FHA joins HUD's FHA numbers
            continue
        removal = REMOVAL.get(p[59])
        yield ([fha_key(p[33]), number(p[54]), number(p[39]), date8(p[38]), date8(p[6]), p[2] or None,
                p[10].strip() or None, 1 if p[58] == "Y" else 0, removal], p[73])


def write_blocked():
    row, month = latest_catalog_file()
    hud = load_js(HUD_DATA)
    numbers = {fha_key(f[1]) for f in hud["F"] if fha_key(f[1])}
    source = DOWNLOAD.format(urllib.parse.quote(f"{row['directoryName']}/{row['fileName']}", safe=""))
    out = {"meta": {"source": source, "page": PAGE, "file": row["fileName"],
                    "asof": f"{month[:4]}-{month[4:6]}", "built": dt.date.today().isoformat(), "cols": COLS,
                    "source_rows": 0, "matched_rows": 0, "matched_properties": 0, "unmatched_source_rows": 0,
                    "hud_fha_numbers": len(numbers), "hud_fha_numbers_matched": 0,
                    "blocked": "Production ZIP redirects to Ginnie Mae login; builder validated against official v4 sample. Run with a browser-downloaded mfplmon4_YYYYMM.zip.",
                    "note": "Latest monthly Ginnie multifamily portfolio only; paidOff marks a liquidation in that reporting month."},
           "R": {}}
    DEST.write_text("window.HAP_GINNIE=" + json.dumps(out, separators=(",", ":")) + ";", encoding="utf-8")
    print(f"{DEST}: wrote access-blocked empty receipt for {row['fileName']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=pathlib.Path, help="browser-downloaded production ZIP (or official sample text)")
    ap.add_argument("--sample", action="store_true", help="validate parser only; do not write map/ginnie.js")
    ap.add_argument("--blocked", action="store_true", help="write an empty receipt when production download needs login")
    args = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)

    if args.blocked:
        write_blocked()
        return

    catalog_row = None
    if args.input:
        src = args.input.resolve()
        if not src.exists():
            ap.error(f"input does not exist: {src}")
        m = re.search(r"(\d{6})", src.name)
        month = m.group(1) if m else None
        cached = CACHE / src.name
        if src != cached.resolve():
            shutil.copy2(src, cached)
        source_url = PAGE
    else:
        catalog_row, month = latest_catalog_file()
        cached = CACHE / catalog_row["fileName"]
        source_url = DOWNLOAD.format(urllib.parse.quote(f"{catalog_row['directoryName']}/{catalog_row['fileName']}", safe=""))
        if not cached.exists():
            print(f"Downloading {catalog_row['fileName']} ...", file=sys.stderr)
            download(catalog_row, cached)
        else:
            print(f"Using cached {cached}", file=sys.stderr)

    parsed = list(parse(cached))
    print(f"Parsed {len(parsed):,} FHA disclosure rows from {cached}", file=sys.stderr)
    if args.sample:
        if not parsed:
            raise RuntimeError("sample contained no FHA M records")
        print(json.dumps({"rows": len(parsed), "first": parsed[0][0]}, indent=2))
        return
    asofs = {a for _, a in parsed if a}
    if len(asofs) == 1:
        month = next(iter(asofs))
    if not month:
        raise RuntimeError("Could not determine disclosure month; use a production file named with YYYYMM")

    hud = load_js(HUD_DATA)
    pids = {i: p[0] for i, p in enumerate(hud["P"])}
    by_fha = {}
    for f in hud["F"]:
        by_fha.setdefault(fha_key(f[1]), set()).add(pids[f[0]])
    R, matched_rows, unmatched_rows = {}, 0, 0
    seen = set()
    for row, _ in parsed:
        key = row[0]
        ids = by_fha.get(key, ())
        if not ids:
            unmatched_rows += 1
        for pid in ids:
            sig = (pid, *row)
            if sig in seen:
                continue
            seen.add(sig)
            R.setdefault(pid, []).append(row)
            matched_rows += 1
    for rows in R.values():
        rows.sort(key=lambda r: (r[0], r[5] or ""))

    out = {"meta": {"source": source_url, "page": PAGE, "file": cached.name,
                    "asof": f"{month[:4]}-{month[4:6]}", "built": dt.date.today().isoformat(), "cols": COLS,
                    "source_rows": len(parsed), "matched_rows": matched_rows, "matched_properties": len(R),
                    "unmatched_source_rows": unmatched_rows, "hud_fha_numbers": len(by_fha),
                    "hud_fha_numbers_matched": len({r[0] for rows in R.values() for r in rows}),
                    "note": "Latest monthly Ginnie multifamily portfolio only; paidOff marks a liquidation in that reporting month."},
           "R": R}
    DEST.write_text("window.HAP_GINNIE=" + json.dumps(out, separators=(",", ":")) + ";", encoding="utf-8")
    print(f"{DEST}: {matched_rows:,} rows on {len(R):,} HUD properties")


if __name__ == "__main__":
    main()
