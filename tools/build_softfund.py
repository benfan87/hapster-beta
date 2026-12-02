"""Build map/softfund.js: soft funding on California tax-credit deals, for HAPster's "Soft funding near here".

Usage: python -I tools/build_softfund.py [--state CA|TX] PATH/TO/lihtc.sqlite [PATH/TO/eapp_unitmix.csv]

Reads the LIHTC history database's funding tables (built from CTCAC staff reports and E-App workbooks, both
public CTCAC documents) and writes, per CTCAC application that used soft money, its location, year, credit type,
outcome and permanent soft sources. Staff-report sources (funded or recommended deals) win over the application's
own list when both exist; deals with only an application are "applied". Rate, term and loan type come from the
application's source list when it names the same program.

Output: window.HAP_SOFT = {meta, P: [[key, name, type, jurisdiction, url]], D: [[app number, name, city, county,
lat, lon, approx, year, credit, outcome, units, doc kind, staff report url, application url,
[[program index, amount, loan type, rate, term months, name as written], ...], project index, housing type,
set-aside], ...]}. Each P row also carries a statewide profile of the projects that used it (housing type, set-aside,
credit, share funded, and from the application unit mixes the average AMI, share of units at or below 30% AMI and
special-needs share) and the program's rules from tools/softfund_program_rules.json when researched.
A project groups one development's applications across rounds (same linked property, else same name and city).
City and county money is rolled up to one program per funder (see rollup()).
outcome: A awarded, W waitlisted, N not funded, R recommended in a staff report, U unknown.
approx = 1 when the deal has no geocoded property and sits at its city's centre (0 = located, 2 = no location).
"""
import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_CA = ROOT / "map" / "softfund.js"
OUT_TX = ROOT / "map" / "softfund_tx.js"
RULES = ROOT / "tools" / "softfund_program_rules.json"
AMI_BANDS = ["20", "25", "30", "35", "40", "45", "50", "55", "60", "70", "80"]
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


def ht_norm(v):
    v = (v or "").strip()
    return "Large Family" if v.startswith("Large Family") else v or None


def sa_norm(v):
    v = (v or "").strip()
    if not v:
        return None
    if v.lower().startswith("nonprofit"):
        return "Nonprofit (homeless)" if "homeless" in v.lower() else "Nonprofit"
    return v


def read_unitmix(path):
    """db/eapp_unitmix.csv from the LIHTC repo's research/ctcac_docs/eapp_unitmix.py: AMI targeting per application."""
    out = {}
    if not path or not Path(path).exists():
        return out
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("status") != "ok" or not r.get("app_number"):
                continue
            num = lambda k: float(r[k]) if r.get(k) not in (None, "") else 0.0  # noqa: E731
            restricted, avg = num("units_restricted"), num("avg_ami_restricted")
            if not restricted or not avg:
                continue
            # avg_ami_restricted (a fraction) covers every level, including off-grid ones in ami_other
            out[r["app_number"]] = {"units": num("units_total") or restricted, "restricted": restricted,
                                     "ami_w": avg * 100 * restricted, "ami_units": restricted,
                                     "le30": sum(num("ami_" + b) for b in AMI_BANDS if int(b) <= 30),
                                     "sn": num("special_needs_units"), "pop": (r.get("special_needs_population") or "").strip()}
    return out


POPS = [("homeless", "Homeless"), ("disabilit", "Disabilities"), ("mental", "Disabilities"), ("veteran", "Veterans"),
        ("transition", "Transition-age youth"), ("youth", "Transition-age youth"), ("farmworker", "Farmworkers"),
        ("domestic", "Domestic violence survivors"), ("hiv", "HIV/AIDS"), ("senior", "Special-needs seniors"),
        ("frail", "Special-needs seniors"), ("reentry", "Re-entry"), ("justice", "Re-entry")]
NOT_POP = ("sensory", "mobility", "cbc", "ada", "large family", "rural", "native american")


def pop_label(x):
    """'Other (Individuals with Developmental Disabilities): 12' -> 'Disabilities'; accessibility lines -> None."""
    x = re.sub(r":\s*[\d.]+\s*$", "", x.strip())
    m = re.match(r"other\s*\((.*)\)$", x, re.I)
    x = (m.group(1) if m else x).strip()
    low = x.lower()
    if any(w in low for w in NOT_POP):
        return None
    return next((lbl for w, lbl in POPS if w in low), "Other")


def shares(values):
    """{label: share} for the non-empty values, largest first, top 4."""
    vals = [v for v in values if v]
    n = len(vals)
    if not n:
        return {}
    cnt = defaultdict(int)
    for v in vals:
        cnt[v] += 1
    return {k: round(v / n, 2) for k, v in sorted(cnt.items(), key=lambda x: -x[1])[:4]}


def read_db_unitmix(c):
    """Texas aggregate AMI rows parsed from TDHCA application rent schedules."""
    try:
        rows = c.execute("""select u.app_number, u.ami, u.units, u.market_rate, a.units_total
                            from unit_mix u join application a on a.id=u.application_id
                            where u.bedrooms=-1""").fetchall()
    except sqlite3.OperationalError:
        return {}
    agg = defaultdict(lambda: {"units": 0, "restricted": 0, "ami_w": 0, "ami_units": 0,
                               "le30": 0, "sn": 0, "pop": ""})
    totals = {}
    for r in rows:
        a = agg[r["app_number"]]
        totals[r["app_number"]] = r["units_total"]
        n = float(r["units"] or 0)
        if not r["market_rate"] and r["ami"] is not None:
            a["restricted"] += n
            a["ami_units"] += n
            a["ami_w"] += n * float(r["ami"])
            if float(r["ami"]) <= 30:
                a["le30"] += n
    for app, a in agg.items():
        a["units"] = float(totals.get(app) or a["restricted"])
    return {k: v for k, v in agg.items() if v["restricted"]}


def main(db, unitmix=None, state="CA"):
    state = state.upper()
    if state not in ("CA", "TX"):
        raise ValueError("state must be CA or TX")
    out_path = OUT_TX if state == "TX" else OUT_CA
    window_name = "HAP_SOFT_TX" if state == "TX" else "HAP_SOFT"
    c = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    q = lambda s, *a: c.execute(s, a).fetchall()  # noqa: E731

    # City centres from geocoded CA properties, for deals whose property has no coordinates.
    cent = defaultdict(lambda: [0.0, 0.0, 0])
    for r in q("select upper(trim(city)) c, lat, lon from property where state=? and lat is not null and city is not null", state):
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
                       a.property_id, a.housing_type, a.set_aside, r.year, r.program credit, p.lat, p.lon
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
                      docs[app].get("staff_report"), docs[app].get("eapp"), [], project_of(r),
                      ht_norm(r["housing_type"]), sa_norm(r["set_aside"])])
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
    # Statewide profile per program: what the projects that used it look like (one application per project: the
    # funded one, else the latest), and the program's rules when tools/softfund_program_rules.json has them.
    um = read_db_unitmix(c) if state == "TX" else read_unitmix(unitmix)
    rules = json.loads(RULES.read_text(encoding="utf-8")) if RULES.exists() else {}
    won = lambda d: d[9] in ("A", "R")  # noqa: E731
    by_proj = defaultdict(list)
    for d in D:
        by_proj[d[15]].append(d)
    prof = defaultdict(dict)  # program index -> project -> representative application
    for pj, apps in by_proj.items():
        for d in sorted(apps, key=lambda d: (won(d), d[7] or 0, d[0])):
            for s in d[14]:
                prof[s[0]][pj] = d  # the last write is the funded / latest application
    for i, prog in enumerate(progs):
        reps = list(prof[i].values())
        amix = [um.get(d[0]) or next((um[a[0]] for a in by_proj[d[15]] if a[0] in um), None) for d in reps]
        amix = [a for a in amix if a]
        ami_units = sum(a["ami_units"] for a in amix)
        pops = shares([lbl for a in amix for lbl in {pop_label(x) for x in a["pop"].split(";") if x.strip()}])
        prog.append({
            "n": len(reps),
            "ht": shares(d[16] for d in reps), "sa": shares(d[17] for d in reps), "cr": shares(d[8] for d in reps),
            "won": round(sum(1 for d in reps if won(d)) / len(reps), 2) if reps else None,
            "ami_n": len(amix),
            "ami": round(sum(a["ami_w"] for a in amix) / ami_units, 1) if ami_units else None,
            "le30": round(sum(a["le30"] for a in amix) / sum(a["restricted"] for a in amix), 2) if amix else None,
            "sn": round(sum(a["sn"] for a in amix) / sum(a["units"] for a in amix), 2) if amix else None,
            "pop": pops or None,
        })
        prog.append(rules.get(prog[0]))
    meta = {"built": date.today().isoformat(), "state": state, "unitmix_apps": len(um), "rules": sum(1 for p in progs if p[6]), "deals": len(D), "programs": len(progs),
            "projects": len(proj), "located": sum(1 for d in D if d[6] == 0), "city_centre": sum(1 for d in D if d[6] == 1),
            "source": ("TDHCA application/status logs, award lists and individually imaged applications (2018-2026); permanent soft sources"
                       if state == "TX" else
                       "CTCAC staff reports (2018-2026) and E-App workbooks (2021-2026); permanent soft sources")}
    out_path.write_text(f"window.{window_name}=" + json.dumps({"meta": meta, "P": progs, "D": D}, separators=(",", ":")) + ";\n",
                        encoding="utf-8")
    print(f"wrote {out_path} ({len(D):,} deals, {len(progs):,} programs, {out_path.stat().st_size:,} bytes); "
          f"located {meta['located']:,}, at city centre {meta['city_centre']:,}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("db", nargs="?")
    ap.add_argument("unitmix", nargs="?")
    ap.add_argument("--state", choices=("CA", "TX"), default="CA")
    args = ap.parse_args()
    if not args.db:
        if args.state == "TX":
            args.db = str(ROOT.parent / "hud_src" / "lihtc" / "tx" / "tx_lihtc.sqlite")
        else:
            ap.error("db is required for CA")
    main(args.db, args.unitmix, args.state)
