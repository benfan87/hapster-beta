"""Build map/softfund.js: soft funding on California tax-credit deals, for HAPster's "Soft funding near here".

Usage: python -I tools/build_softfund.py PATH/TO/lihtc.sqlite

Reads the LIHTC history database's funding tables (built from CTCAC staff reports and E-App workbooks, both
public CTCAC documents) and writes, per CTCAC application that used soft money, its location, year, credit type,
outcome and permanent soft sources. Staff-report sources (funded or recommended deals) win over the application's
own list when both exist; deals with only an application are "applied". Rate, term and loan type come from the
application's source list when it names the same program.

Output: window.HAP_SOFT = {meta, P: [[key, name, type, jurisdiction, url]], D: [[app number, name, city, county,
lat, lon, approx, year, credit, outcome, units, doc kind, staff report url, application url,
[[program index, amount, loan type, rate, term months, name as written], ...], project index], ...]}
A project groups one development's applications across rounds (same linked property, else same name and city).
City and county money is rolled up to one program per funder (see rollup()).
outcome: A awarded, W waitlisted, N not funded, R recommended in a staff report, U unknown.
approx = 1 when the deal has no geocoded property and sits at its city's centre (0 = located, 2 = no location).
"""
import json
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "map" / "softfund.js"
OUTCOME = {"awarded": "A", "waitlisted": "W", "not_funded": "N", "unknown": "U"}
PLACE_NAME = {"city": "City of {}", "county": "County of {}"}


def rollup(key, name, typ, jur):
    """One program per local funder. The database splits a city's or county's money by the words on each loan
    ("County of Los Angeles: Cdc Ahtf", ": Tranche B", ": AHF 6.0"); for the site those are one funder. Three lines
    stay apart: the jurisdiction's general money, its land / fee waivers (in-kind), and its housing authority.
    Named measures and state or federal programs already have keys of their own and are left alone.
    Returns (key, name, type, jurisdiction)."""
    parts = key.split(":")
    if parts[0] not in PLACE_NAME or len(parts) < 2:
        return key, name, typ, jur
    place = name.split(":")[0].split("(")[0].strip() or PLACE_NAME[parts[0]].format(parts[1].title())
    sub = ":".join(parts[2:])
    if sub == "in-kind":
        return f"{parts[0]}:{parts[1]}:in-kind", f"{place}: land / fee waivers", typ, jur
    if "housing authority" in sub:
        if parts[1] == "sacramento":  # the city and county housing authorities are SHRA
            return "shra", "Sacramento Housing and Redevelopment Agency (SHRA)", "regional", "Sacramento"
        return f"{parts[0]}:{parts[1]}:ha", f"{place}: Housing Authority", typ, jur
    return f"{parts[0]}:{parts[1]}", f"{place} (local funds)", typ, jur


def main(db):
    c = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    q = lambda s, *a: c.execute(s, a).fetchall()  # noqa: E731

    # City centres from geocoded CA properties, for deals whose property has no coordinates.
    cent = defaultdict(lambda: [0.0, 0.0, 0])
    for r in q("select upper(trim(city)) c, lat, lon from property where state='CA' and lat is not null and city is not null"):
        t = cent[r["c"]]; t[0] += r["lat"]; t[1] += r["lon"]; t[2] += 1

    docs = defaultdict(dict)  # app -> {kind: url}
    for r in q("select app_number, kind, url from funding_document where status='ok' and app_number is not null order by id"):
        docs[r["app_number"]][r["kind"]] = r["url"]
    # rate / term / type from the application's own rows, by app and program
    ea = {}
    for r in q("""select app_number, program_id, coalesce(source_type, financing_type) t, rate, term_months
                  from funding_source where doc_kind='eapp' and phase='permanent' and soft=1 and program_id is not null"""):
        ea.setdefault((r["app_number"], r["program_id"]), (r["t"], r["rate"], r["term_months"]))

    rows = q("""select s.app_number, s.doc_kind, s.program_id, s.amount, coalesce(s.source_type, s.financing_type) t,
                       s.rate, s.term_months, s.name_raw, a.name_filed, a.city, a.county, a.units_total, a.outcome,
                       a.property_id, r.year, r.program credit, p.lat, p.lon
                from v_funding_permanent s
                join application a on a.id = s.application_id
                join round r on r.id = a.round_id
                left join property p on p.id = a.property_id
                where s.soft = 1 and s.program_id is not null and s.amount > 0
                order by s.app_number, s.seq""")
    progs, pidx, D, didx, proj = [], {}, [], {}, {}
    pkey = {}  # program id -> rolled-up program index
    for r in q("select id, key, name, type, jurisdiction, url from funding_program"):
        k, name, typ, jur = rollup(r["key"], r["name"], r["type"], r["jurisdiction"])
        if k not in pidx:
            pidx[k] = len(progs)
            progs.append([k, name, typ, jur, r["url"] if k == r["key"] else None])
        pkey[r["id"]] = pidx[k]
    used = set()

    parent = {}

    def find(k):
        while parent.setdefault(k, k) != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def project_of(r):
        """The same project applies in several rounds; group its applications. Two applications are one project
        when they share a linked property, or the same filed name and city once punctuation, case and words like
        'Apartments' are set aside (one round may be linked to a property and the next not). Returns a key; the
        final project numbers are given after every application is seen."""
        n = re.sub(r"\b(apartments?|apts|homes|housing|the|lp|l\.p\.)(?=\W|$)", " ", (r["name_filed"] or "").lower())
        k = "n" + re.sub(r"[^a-z0-9]", "", n) + "|" + (r["city"] or "").strip().upper()
        if r["property_id"] is not None:
            parent[find(k)] = find(f"p{r['property_id']}")
        return k
    for r in rows:
        app = r["app_number"]
        if app not in didx:
            lat, lon, approx = r["lat"], r["lon"], 0
            if lat is None:
                t = cent.get((r["city"] or "").strip().upper())
                lat, lon, approx = (t[0] / t[2], t[1] / t[2], 1) if t and t[2] else (None, None, 2)
            out = OUTCOME.get(r["outcome"], "U")
            if r["doc_kind"] == "staff_report" and out == "U":
                out = "R"
            didx[app] = len(D)
            D.append([app, r["name_filed"], (r["city"] or "").strip(), (r["county"] or "").strip(),
                      round(lat, 5) if lat is not None else None, round(lon, 5) if lon is not None else None, approx,
                      r["year"], r["credit"], out, r["units_total"], "S" if r["doc_kind"] == "staff_report" else "E",
                      docs[app].get("staff_report"), docs[app].get("eapp"), [], project_of(r)])
        pid = r["program_id"]
        pi = pkey[pid]; used.add(pi)
        t, rate, term = r["t"], r["rate"], r["term_months"]
        if r["doc_kind"] == "staff_report" and (app, pid) in ea:
            t, rate, term = ea[(app, pid)]
        raw = re.sub(r"\s+", " ", r["name_raw"] or "").strip()[:90]
        src = D[didx[app]][14]
        same = next((x for x in src if x[0] == pi), None)
        if same:  # several loans from one funder on a deal (e.g. AHTF + CRA loan): add them, keep both names
            same[1] += round(r["amount"])
            if raw and raw not in same[5]:
                same[5] = f"{same[5]} + {raw}" if same[5] else raw
        else:
            src.append([pi, round(r["amount"]), t, round(rate, 4) if rate is not None else None,
                        round(term) if term is not None else None, raw])
    for d in D:  # project numbers from the grouped keys
        d[15] = proj.setdefault(find(d[15]), len(proj))
    # drop programs no deal uses and renumber
    keep = sorted(used)
    remap = {old: new for new, old in enumerate(keep)}
    progs = [progs[i] for i in keep]
    for d in D:
        for s in d[14]:
            s[0] = remap[s[0]]
    meta = {"built": date.today().isoformat(), "deals": len(D), "programs": len(progs),
            "projects": len(proj), "located": sum(1 for d in D if d[6] == 0), "city_centre": sum(1 for d in D if d[6] == 1),
            "source": "CTCAC staff reports (2018-2026) and E-App workbooks (2021-2026); permanent soft sources"}
    OUT.write_text("window.HAP_SOFT=" + json.dumps({"meta": meta, "P": progs, "D": D}, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    print(f"wrote {OUT} ({len(D):,} deals, {len(progs):,} programs, {OUT.stat().st_size:,} bytes); "
          f"located {meta['located']:,}, at city centre {meta['city_centre']:,}")


if __name__ == "__main__":
    main(sys.argv[1])
