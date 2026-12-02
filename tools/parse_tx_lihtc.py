#!/usr/bin/env python3
"""Parse cached TDHCA logs and full applications into tx_lihtc.sqlite.

The database deliberately implements the objects consumed by build_softfund.py:
round, property, application, funding_program, funding_source,
funding_document and v_funding_permanent.  Texas unit/rent rows are retained in
unit_mix. Missing application PDFs produce document rows with status='missing';
unknown values remain NULL.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sqlite3
import subprocess
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path

import requests
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2] / "hud_src" / "lihtc" / "tx"


SCHEMA = """
pragma foreign_keys=on;
create table round(id integer primary key, year integer not null, program text not null,
                   unique(year, program));
create table property(id integer primary key, name text, address text, city text, county text,
                      state text, zip text, lat real, lon real, geocode_source text,
                      unique(address, city, state, zip));
create table application(id integer primary key, round_id integer not null references round,
    app_number text not null unique, name_filed text, city text, county text, units_total integer,
    outcome text, property_id integer references property, housing_type text, set_aside text,
    credit_request real, construction_type text, target_population text, parse_status text);
create table funding_program(id integer primary key, key text not null unique, name text not null,
    type text, jurisdiction text, url text);
create table funding_source(id integer primary key, application_id integer not null references application,
    app_number text not null, doc_kind text not null, phase text, seq integer, name_raw text,
    program_id integer references funding_program, amount real, source_type text,
    financing_type text, rate real, term_months integer, soft integer not null default 0);
create table funding_document(id integer primary key, application_id integer references application,
    app_number text, kind text not null, url text not null, status text not null, path text,
    unique(kind, url));
create table unit_mix(id integer primary key, application_id integer not null references application,
    app_number text not null, bedrooms integer, ami real, units integer, rent real,
    market_rate integer not null default 0, source_page integer);
create view v_funding_permanent as
    select * from funding_source where phase='permanent';
create index funding_source_app on funding_source(application_id);
create index unit_mix_app on unit_mix(application_id);
"""


def clean(v):
    if v is None:
        return None
    s = re.sub(r"\s+", " ", str(v)).strip()
    return s or None


def number(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^0-9.()-]", "", str(v))
    if not s or s.upper() == "TBD":
        return None
    try:
        return -float(s[1:-1]) if s.startswith("(") and s.endswith(")") else float(s)
    except ValueError:
        return None


def appnum(v):
    s = clean(v) or ""
    m = re.match(r"(\d{5})", s)
    return m.group(1) if m else None


def norm_header(v):
    s = unicodedata.normalize("NFKD", clean(v) or "").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def find_header(rows):
    for i, row in enumerate(rows):
        h = [norm_header(x) for x in row]
        if any(x in ("application number", "application", "tdhca number", "tdhca") for x in h):
            return i, h
    return None, None


def col(headers, *needles):
    for needle in needles:
        n = norm_header(needle)
        for i, h in enumerate(headers):
            if h == n:
                return i
    for needle in needles:
        n = norm_header(needle)
        for i, h in enumerate(headers):
            if n and n in h:
                return i
    return None


def val(row, headers, *names):
    i = col(headers, *names)
    return row[i] if i is not None and i < len(row) else None


def workbook_rows(path: Path):
    wb = load_workbook(path, read_only=True, data_only=True)
    for ws in wb.worksheets:
        # Several TDHCA files format all 1,048,576 rows. Real tables are <500 rows.
        rows = list(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 2000),
                                 max_col=min(ws.max_column, 80), values_only=True))
        hi, headers = find_header(rows)
        if hi is None:
            continue
        for row in rows[hi + 1:]:
            if not any(x is not None for x in row):
                continue
            yield ws.title, headers, row


def outcome9(v, award_only=False):
    s = (clean(v) or "").lower()
    if "award" in s or "forward" in s or "credit return" in s:
        return "awarded"
    if any(x in s for x in ("withdraw", "not recommended", "terminate", "ineligible")):
        return "not_funded"
    return "awarded" if award_only else "waitlisted"


def read_9pct(root: Path):
    apps, awards = {}, {}
    for p in sorted(root.glob("20??/9/application_log/*.xlsx")):
        year = int(p.parts[-4])
        print(f"parse 9% application log {p.relative_to(root)}")
        for _, h, r in workbook_rows(p):
            num = appnum(val(r, h, "application number"))
            if not num or int(num[:2]) != year % 100:
                continue
            apps[num] = {
                "year": year, "credit": "9%", "name": clean(val(r, h, "development name", "development")),
                "address": clean(val(r, h, "development address", "address")),
                "city": clean(val(r, h, "city")), "county": clean(val(r, h, "county")),
                "zip": clean(val(r, h, "zip code", "zip")),
                "units": number(val(r, h, "total units")),
                "target": clean(val(r, h, "target population")),
                "construction": clean(val(r, h, "construction type")),
                "request": number(val(r, h, "htc request", "recommended award htc request",
                                      "awarded award htc request")),
                "outcome": "not_funded", "parse_status": "log",
            }
    for p in sorted(root.glob("20??/9/award_list/*.xlsx")):
        year = int(p.parts[-4])
        award_only = "awardwaiting" not in p.name.lower() and "awardwait" not in p.name.lower()
        print(f"parse 9% award list {p.relative_to(root)}")
        for _, h, r in workbook_rows(p):
            num = appnum(val(r, h, "application number"))
            if not num:
                continue
            # Prefer outcome-bearing columns; status is useful in older lists.
            ov = val(r, h, "recommendation", "tentative recommendation", "status", "notes")
            awards[num] = outcome9(ov, award_only)
    for num in apps:
        if num in awards:
            apps[num]["outcome"] = awards[num]
    return apps


def outcome4(v):
    s = (clean(v) or "").lower()
    if any(x in s for x in ("approved", "closed")) and "did not close" not in s:
        return "awarded"
    if any(x in s for x in ("withdraw", "denied", "terminate", "did not close")):
        return "not_funded"
    return "unknown"


def read_4pct(root: Path):
    apps = {}
    for p in sorted(root.glob("20??/4/status_log/*.xlsx")):
        print(f"parse 4% status log {p.relative_to(root)}")
        for _, h, r in workbook_rows(p):
            num = appnum(val(r, h, "tdhca number", "tdhca", "tdhca #"))
            if not num or not 18 <= int(num[:2]) <= 26:
                continue
            year = 2000 + int(num[:2])
            status = val(r, h, "application status", "status")
            apps[num] = {
                "year": year, "credit": "4%", "name": clean(val(r, h, "development name")),
                "address": clean(val(r, h, "development address")),
                "city": clean(val(r, h, "development city", "city")),
                "county": clean(val(r, h, "development county", "county")),
                "zip": clean(val(r, h, "development zip code", "zip code")),
                "units": number(val(r, h, "total units")),
                "target": clean(val(r, h, "target population")),
                "construction": clean(val(r, h, "construction type")),
                "request": number(val(r, h, "requested htc amount")),
                "outcome": outcome4(status), "parse_status": "status log",
            }
    return apps


LOCAL_ALIASES = [
    ("hchfc", "tx_harris_county", "Harris County housing funds", "Harris County"),
    ("houston housing authority", "tx_houston_housing_authority", "Houston Housing Authority", "Houston"),
    ("houston housing finance", "tx_houston_hfc", "Houston Housing Finance Corporation", "Houston"),
    ("houston hcdd", "tx_city_houston", "City of Houston housing funds", "Houston"),
    ("city of houston", "tx_city_houston", "City of Houston housing funds", "Houston"),
    ("harris county", "tx_harris_county", "Harris County housing funds", "Harris County"),
    ("city of dallas", "tx_city_dallas", "City of Dallas housing funds", "Dallas"),
    ("dallas housing finance", "tx_dallas_hfc", "Dallas Housing Finance Corporation", "Dallas"),
    ("austin housing finance", "tx_austin_hfc", "Austin Housing Finance Corporation", "Austin"),
    ("city of austin", "tx_city_austin", "City of Austin housing funds", "Austin"),
    ("san antonio housing trust", "tx_san_antonio_housing_trust", "San Antonio Housing Trust", "San Antonio"),
    ("city of san antonio", "tx_city_san_antonio", "City of San Antonio housing funds", "San Antonio"),
    ("bexar county", "tx_bexar_county", "Bexar County housing funds", "Bexar County"),
    ("travis county housing finance", "tx_travis_county_hfc", "Travis County Housing Finance Corporation", "Travis County"),
    ("tarrant county housing finance", "tx_tarrant_county_hfc", "Tarrant County Housing Finance Corporation", "Tarrant County"),
    ("fort worth housing finance", "tx_fort_worth_hfc", "Fort Worth Housing Finance Corporation", "Fort Worth"),
    ("el paso housing finance", "tx_el_paso_hfc", "El Paso Housing Finance Corporation", "El Paso"),
]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:70]


def program(name, desc):
    raw = f"{name or ''} {desc or ''}".strip()
    low = raw.lower()
    if re.search(r"federal home loan|\bfhlb\b|affordable housing program|\bahp\b", low):
        return "tx_fhlb_dallas_ahp", "FHLB Dallas Affordable Housing Program", "federal", "Texas", "https://www.fhlb.com/community-programs/ahp"
    for text, key, label, jurisdiction in LOCAL_ALIASES:
        if text in low:
            return key, label, "local", jurisdiction, None
    if "national housing trust" in low or re.search(r"\bnhtf\b", low):
        return "tx_tdhca_nhtf", "TDHCA National Housing Trust Fund", "state", "Texas", "https://www.tdhca.texas.gov/multifamily-direct-loan-program"
    if "tax credit assistance" in low or "tcap" in low:
        return "tx_tdhca_tcap_rf", "TDHCA TCAP Repayment Funds", "state", "Texas", "https://www.tdhca.texas.gov/multifamily-direct-loan-program"
    if re.search(r"\bhome(?:-arp)?\b", low):
        key = "tx_tdhca_home" if "tdhca" in low or "texas department" in low else "hud_home"
        return key, "TDHCA HOME" if key.startswith("tx_") else "HOME (local participating jurisdiction)", "state" if key.startswith("tx_") else "federal", "Texas", "https://www.tdhca.texas.gov/home-division"
    if "housing trust fund" in low or re.search(r"\bhtf\b", low):
        return "tx_tdhca_htf", "Texas Housing Trust Fund", "state", "Texas", "https://www.tdhca.texas.gov/texas-housing-trust-fund"
    if "choice neighborhood" in low:
        return "hud_choice_neighborhoods", "HUD Choice Neighborhoods", "federal", "United States", "https://www.hud.gov/hud-partners/public-indian-housing-choice-neighborhoods"
    if "cdbg" in low or "community development block grant" in low:
        return "hud_cdbg", "Community Development Block Grant", "federal", "Texas", "https://www.hud.gov/hud-partners/community-development-block-grants"
    if "tsahc" in low or "texas state affordable housing corporation" in low:
        return "tx_tsahc", "Texas State Affordable Housing Corporation", "state", "Texas", "https://www.tsahc.org/developers/affordable-housing-program"
    if "tdhca" in low or "texas department of housing" in low:
        return "tx_tdhca_direct_loan", "TDHCA Multifamily Direct Loan", "state", "Texas", "https://www.tdhca.texas.gov/multifamily-direct-loan-program"
    if "usda" in low or "rural development" in low:
        return "usda_rd", "USDA Rural Development", "federal", "United States", "https://www.rd.usda.gov/programs-services/multifamily-housing-programs"
    public = re.search(r"\b(city|county|housing authority|housing finance|\bhfc\b|\bpfc\b|public facility|redevelopment|government)\b", low)
    if public:
        label = clean(name) or clean(desc) or "Local public funding"
        return "tx_local:" + slug(label), label, "local", None, None
    return None


def money_tokens(line):
    return [(m.start(), number(m.group())) for m in re.finditer(r"\$\s*[\d,]+(?:\.\d+)?", line)]


def parse_funding_page(text):
    lines = text.splitlines()
    try:
        hrow = next(i for i, line in enumerate(lines) if "Financing Participants" in line and "Funding Description" in line)
    except StopIteration:
        return []
    desc_col = lines[hrow].find("Funding Description")
    construction_col = lines[hrow].find("Loan/Equity")
    perm_col = next((line.find("Loan/Equity") for line in lines[hrow:hrow + 4]
                     if "Position Loan/Equity Amount" in line), -1)
    if perm_col < 0:
        perm_col = max(80, desc_col + 45)
    section, out = "Debt", []
    for line in lines[hrow + 1:]:
        stripped = line.strip()
        if stripped in ("Debt", "Grant", "Deferred Developer Fee", "Other", "Third Party Equity"):
            section = stripped
            continue
        if "Total Sources of Funds" in line:
            break
        if not section or not stripped or any(x in stripped for x in ("Loan/Equity", "Lien Position", "Amount Interest")):
            continue
        name = clean(line[:desc_col])
        desc = clean(line[desc_col:construction_col if construction_col > desc_col else perm_col])
        if not name or name.lower() in ("fhtc", "shtc"):
            continue
        toks = [(p, v) for p, v in money_tokens(line) if p >= perm_col - 5 and v is not None]
        if not toks:
            continue
        pos, amount = toks[-1]
        tail = line[pos + 1:]
        pct = re.search(r"([\d.]+)%", tail)
        rate = float(pct.group(1)) if pct else None
        after = tail[pct.end():] if pct else tail
        ints = [int(x) for x in re.findall(r"(?<![\d.])(\d{1,2})(?![\d.])", after)]
        term = next((x * 12 for x in ints if x >= 5), None)
        out.append({"name": name, "description": desc, "amount": amount, "section": section,
                    "rate": rate, "term_months": term})
    return out


def parse_unit_mix(pages):
    out = []
    for page_no, text in pages:
        if "Rent Schedule" not in text:
            continue
        for line in text.splitlines():
            m = re.match(r"\s*TC\s*(20|30|40|50|60|70|80)%\s+(.*)$", line)
            if m:
                nums = [int(x.replace(",", "")) for x in re.findall(r"(?<![\d.])(\d[\d,]*)(?![\d.])", m.group(2))]
                if len(nums) >= 2:
                    out.append({"bedrooms": -1, "ami": float(m.group(1)), "units": nums[-2],
                                "market_rate": 0, "page": page_no})
            m = re.match(r"\s*MR Total\s+(.*)$", line)
            if m:
                nums = [int(x.replace(",", "")) for x in re.findall(r"(?<![\d.])(\d[\d,]*)(?![\d.])", m.group(1))]
                if nums:
                    out.append({"bedrooms": -1, "ami": None, "units": nums[-1],
                                "market_rate": 1, "page": page_no})
    # Aggregate repeated lines from the first and continuation rent pages by AMI.
    best = {}
    for r in out:
        best[(r["ami"], r["market_rate"])] = r
    return list(best.values())


def pdftotext(path: Path):
    p = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    if p.returncode:
        raise RuntimeError(p.stderr[:300])
    return [(i + 1, t) for i, t in enumerate(p.stdout.split("\f"))]


def is_soft(row, prog):
    if not prog or row["section"] in ("Third Party Equity", "Deferred Developer Fee"):
        return 0
    low = f"{row['name']} {row['description']}".lower()
    if any(x in low for x in ("owner financ", "seller note", "deferred developer")):
        return 0
    return 1


def insert_applications(db, apps):
    rounds, props = {}, {}
    for num, a in sorted(apps.items()):
        rk = (a["year"], a["credit"])
        if rk not in rounds:
            cur = db.execute("insert into round(year,program) values(?,?)", rk)
            rounds[rk] = cur.lastrowid
        pk = (a["address"], a["city"], "TX", a["zip"])
        if pk not in props:
            cur = db.execute("insert into property(name,address,city,county,state,zip) values(?,?,?,?,?,?)",
                             (a["name"], a["address"], a["city"], a["county"], "TX", a["zip"]))
            props[pk] = cur.lastrowid
        db.execute("""insert into application(round_id,app_number,name_filed,city,county,units_total,outcome,
                   property_id,housing_type,set_aside,credit_request,construction_type,target_population,parse_status)
                   values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (rounds[rk], num, a["name"], a["city"], a["county"], int(a["units"]) if a["units"] is not None else None,
                    a["outcome"], props[pk], a["target"], None, a["request"], a["construction"], a["target"], a["parse_status"]))


def insert_documents(db, root, index):
    for d in index["documents"]:
        if d["kind"] != "application":
            continue
        num = d["app_number"]
        app = db.execute("select id from application where app_number=?", (num,)).fetchone()
        if not app:
            continue
        path = root / str(d["year"]) / d["credit"].replace("%", "") / "applications" / f"{num}.pdf"
        db.execute("insert or ignore into funding_document(application_id,app_number,kind,url,status,path) values(?,?,?,?,?,?)",
                   (app[0], num, "eapp", d["url"], "ok" if path.exists() else "missing",
                    path.relative_to(root).as_posix() if path.exists() else None))


def parse_pdfs(db, root):
    pmap = {}
    for row in db.execute("select id,key from funding_program"):
        pmap[row[1]] = row[0]
    docs = db.execute("select application_id,app_number,path from funding_document where kind='eapp' and status='ok'").fetchall()
    good = 0
    for n, (aid, num, rel) in enumerate(docs, 1):
        path = root / rel
        print(f"[{n}/{len(docs)}] parse application {num} ({path.stat().st_size:,} bytes)", flush=True)
        try:
            pages = pdftotext(path)
            funding_pages = [text for _, text in pages
                             if "Schedule of Sources of Funds and Financing Narrative" in text]
            # Revised forms are appended to many application PDFs. The last schedule is
            # the latest applicant submission; summing every historical copy double-counts sources.
            funds = parse_funding_page(funding_pages[-1]) if funding_pages else []
            mixes = parse_unit_mix(pages)
            seq = 0
            for f in funds:
                prog = program(f["name"], f["description"])
                pid = None
                if prog:
                    key, label, typ, jur, url = prog
                    if key not in pmap:
                        cur = db.execute("insert into funding_program(key,name,type,jurisdiction,url) values(?,?,?,?,?)",
                                         (key, label, typ, jur, url))
                        pmap[key] = cur.lastrowid
                    pid = pmap[key]
                seq += 1
                db.execute("""insert into funding_source(application_id,app_number,doc_kind,phase,seq,name_raw,
                           program_id,amount,source_type,financing_type,rate,term_months,soft)
                           values(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (aid, num, "eapp", "permanent", seq, f["name"], pid, f["amount"],
                            f["section"], f["description"], f["rate"], f["term_months"], is_soft(f, prog)))
            for u in mixes:
                db.execute("""insert into unit_mix(application_id,app_number,bedrooms,ami,units,rent,market_rate,source_page)
                           values(?,?,?,?,?,?,?,?)""",
                           (aid, num, u["bedrooms"], u["ami"], u["units"], None, u["market_rate"], u["page"]))
            db.execute("update application set parse_status=? where id=?",
                       (f"application parsed: {len(funds)} sources, {len(mixes)} mix rows", aid))
            good += 1
        except Exception as e:
            print(f"  BLOCKED parse {num}: {type(e).__name__}: {e}")
            db.execute("update application set parse_status=? where id=?", (f"PDF parse error: {type(e).__name__}: {e}"[:300], aid))
        db.commit()
    return good


def geocode(db, root):
    cache_path = root / "geocode_cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    rows = db.execute("select id,address,city,state,zip from property where lat is null").fetchall()
    todo = []
    for pid, addr, city, state, z in rows:
        addr = clean(addr) or ""
        if not re.search(r"\d", addr):
            continue
        addr = re.split(r"\s*(?:&|;|/|\band\b|\(|,\s*(?=\d))\s*", addr, maxsplit=1, flags=re.I)[0]
        addr = re.sub(r"^(\d+)\s*-\s*\d+\b", r"\1", addr)
        key = "|".join((addr.upper(), (city or "").upper().strip(), state or "TX", (z or "")[:5]))
        if key not in cache:
            todo.append((pid, key))
    print(f"geocode: {len(todo)} new addressed properties; {len(cache)} cached")
    for start in range(0, len(todo), 1000):
        chunk = todo[start:start + 1000]
        buf = io.StringIO(); w = csv.writer(buf)
        for i, (_, key) in enumerate(chunk):
            a, c, s, z = key.split("|")
            w.writerow([i, a, c, s, z])
        files = {"addressFile": ("addresses.csv", buf.getvalue(), "text/csv")}
        try:
            r = requests.post("https://geocoding.geo.census.gov/geocoder/locations/addressbatch",
                              files=files, data={"benchmark": "Public_AR_Current"}, timeout=600)
            r.raise_for_status()
            got = {}
            for row in csv.reader(io.StringIO(r.text)):
                if len(row) >= 6 and row[2] == "Match":
                    lon, lat = map(float, row[5].split(","))
                    got[int(row[0])] = [round(lat, 6), round(lon, 6), row[3]]
            for i, (_, key) in enumerate(chunk):
                cache[key] = got.get(i)
            cache_path.write_text(json.dumps(cache, indent=2) + "\n", encoding="utf-8")
            print(f"  {start + len(chunk)}/{len(todo)}: {len(got)} matched")
        except requests.RequestException as e:
            print(f"  BLOCKED Census batch: {e}")
            break
    matched = 0
    for pid, addr, city, state, z in rows:
        addr = clean(addr) or ""
        if not re.search(r"\d", addr):
            continue
        addr = re.split(r"\s*(?:&|;|/|\band\b|\(|,\s*(?=\d))\s*", addr, maxsplit=1, flags=re.I)[0]
        addr = re.sub(r"^(\d+)\s*-\s*\d+\b", r"\1", addr)
        key = "|".join((addr.upper(), (city or "").upper().strip(), state or "TX", (z or "")[:5]))
        g = cache.get(key)
        if g:
            matched += 1
            db.execute("update property set lat=?,lon=?,geocode_source='census' where id=?", (g[0], g[1], pid))
    db.commit()
    print(f"geocode: {matched} properties matched")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--geocode", action="store_true")
    args = ap.parse_args()
    index = json.loads((args.root / "source_index.json").read_text(encoding="utf-8"))
    apps = read_9pct(args.root)
    apps.update(read_4pct(args.root))
    dbpath = args.root / "tx_lihtc.sqlite"
    tmp = dbpath.with_suffix(".sqlite.tmp")
    if tmp.exists():
        tmp.unlink()
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    insert_applications(db, apps)
    insert_documents(db, args.root, index)
    db.commit()
    parsed = parse_pdfs(db, args.root)
    if args.geocode:
        geocode(db, args.root)
    db.execute("pragma optimize")
    db.commit(); db.close()
    tmp.replace(dbpath)
    with sqlite3.connect(dbpath) as q:
        print(f"wrote {dbpath}: {q.execute('select count(*) from application').fetchone()[0]} applications, "
              f"{parsed} application PDFs parsed, {q.execute('select count(*) from funding_source').fetchone()[0]} funding rows, "
              f"{q.execute('select count(*) from unit_mix').fetchone()[0]} unit-mix rows")


if __name__ == "__main__":
    main()
