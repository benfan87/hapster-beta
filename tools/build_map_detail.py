"""Split the contract rent map's data (assets/hud_data.js) into the files the one-map site (index.html) loads.

Usage: python -I tools/build_map_detail.py

Writes (all public HUD data, same as assets/hud_data.js):
  map/rents.js         every HUD property's current rents by bedroom, for the % FMR / % SAFMR columns:
                       window.HAP_RENTS = {meta, R: {hud id: [[bed, units, gross, est], ...]}}
                       Built from active, non-old contracts only. Per contract and bedroom the best-sourced
                       lines are kept (verified document > HUD rent file > estimate); tiers are unit-weighted.
                       est = 1 when every line behind that bedroom is an estimate (FMR x HUD ratio).
  map/detail/<ST>.js   the property panel's detail, loaded when a property in that state is opened:
                       window.HAP_DETAIL[ST] = {hud id: {...}} with contracts (and every rent line), owner and
                       management contacts, FHA loans and LIHTC match records.
Re-run after assets/hud_data.js is rebuilt.
"""
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "hud_data.js"
BASIS_RANK = {"V": 0, "R": 1, "E": 2, "U": 3}


def load_js(path):
    s = path.read_text(encoding="utf-8")
    return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))


def main():
    H = load_js(SRC)
    D = H["dict"]
    dv = lambda k, i: D[k][i] if isinstance(i, int) and 0 <= i < len(D.get(k, [])) else None  # noqa: E731
    P, C, L = H["P"], H["C"], H["L"]
    active = D["status"].index("Active")
    lines_by_c = defaultdict(list)
    for l in L:
        lines_by_c[l[0]].append(l)

    # ---------- rents summary ----------
    R = {}
    for ci, c in enumerate(C):
        old = c[2] < 0 and c[3] < 0 and c[6] < 0 and not c[9]
        if old or c[2] != active:
            continue
        by_bed = defaultdict(list)
        for l in lines_by_c.get(ci, []):
            if l[5] is not None and (l[2] or 0) > 0 and l[6] in BASIS_RANK:
                by_bed[l[1]].append(l)
        pid = P[c[0]][0]
        for bed, ls in by_bed.items():
            best = min(BASIS_RANK[l[6]] for l in ls)
            ls = [l for l in ls if BASIS_RANK[l[6]] == best]
            u = sum(l[2] for l in ls)
            g = sum(l[2] * l[5] for l in ls) / u
            R.setdefault(pid, []).append([bed, u, g, 1 if best == 2 else 0])
    for pid, rows in R.items():  # merge the same bedroom across several active contracts
        m = {}
        for bed, u, g, est in rows:
            if bed in m:
                u0, g0, e0 = m[bed]
                m[bed] = (u0 + u, (u0 * g0 + u * g) / (u0 + u), e0 and est)
            else:
                m[bed] = (u, g, est)
        R[pid] = [[bed, u, round(g), e] for bed, (u, g, e) in sorted(m.items())]
    meta = {"built": H["meta"]["built"], "rent_file": H["meta"].get("rent_file", {}).get("asof"),
            "properties": len(R), "cols": ["bedrooms", "units", "unit-weighted gross rent", "estimate (1/0)"]}
    out = ROOT / "map" / "rents.js"
    out.write_text("window.HAP_RENTS=" + json.dumps({"meta": meta, "R": R}, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"wrote {out} ({len(R):,} properties, {out.stat().st_size:,} bytes)")

    # ---------- per-state detail ----------
    own = D.get("own", []); mga = D.get("mga", [])
    contact = lambda r: r and [r[1], r[2], ", ".join(x for x in [r[3], r[4], " ".join(x for x in [r[5], r[6]] if x)] if x), r[7], r[8]]  # noqa: E731
    det = defaultdict(dict)
    def entry(pi):
        p = P[pi]
        return det[p[4] or "XX"].setdefault(p[0], {"m": p[7], "of": dv("office", p[17]), "os": p[19],
                                                   "lt": p[10], "c": [], "f": [], "l": []})
    for pi in range(len(P)):
        entry(pi)
    for r in H.get("OW", []):
        e = entry(r[0])
        e["ow"] = contact(own[r[1]]) if r[1] >= 0 else None
        e["ag"] = contact(mga[r[2]]) if r[2] >= 0 else None
    for ci, c in enumerate(C):
        old = c[2] < 0 and c[3] < 0 and c[6] < 0 and not c[9]
        ls = sorted(lines_by_c.get(ci, []), key=lambda l: (l[1], BASIS_RANK.get(l[6], 9)))
        # [no, doc, program, status, units, effective, current exp, overall exp, renewal option, gross/FMR %, lines,
        #  term months, renewal status, renewal type, renewal expiration, renewal rents final, owner-signed, max units]
        # Lines: [bedrooms, units, rent, UA, gross, basis (V/R/E/U), source].
        entry(c[0])["c"].append([
            c[1], dv("doc", c[6]), dv("program", c[3]), "Old (not in HUD's active list)" if old else dv("status", c[2]),
            c[7], c[9], c[10], c[11], dv("ropt", c[13]), c[17],
            [[l[1], l[2], l[3], l[4], l[5], l[6], dv("source", l[7])] for l in ls],
            c[12], dv("rstat", c[14]), dv("rtype", c[19]), c[15], c[16], c[20], c[8],
        ])
    for f in H.get("F", []):
        flags = ", ".join(x for x in [f[15] and "LIHTC", f[14] and "tax-exempt bonds", not f[5] and "not insured"] if x)
        entry(f[0])["f"].append([f[1], dv("soa", f[2]) or f[3], f[7] or f[6], f[9], f[10], f[8], f[11], flags,
                                 dv("lender", f[13])])
    li = H.get("LI", [])
    for r in H.get("PL", []):
        e = entry(r[0])
        for i, tier, why in r[1]:
            x = li[i]
            e["l"].append([x[0], ", ".join(v for v in [x[1], x[2], x[4]] if v), x[5], x[7], x[8], x[9], x[11], x[12],
                           x[13], dv("lsrc", x[14]), dv("lsrcUrl", x[14]), tier, why])
    det.pop("XX", None)  # properties with no state also have no location, so they are not on the map
    ddir = ROOT / "map" / "detail"
    ddir.mkdir(parents=True, exist_ok=True)
    total = 0
    for st, rows in sorted(det.items()):
        path = ddir / f"{st}.js"
        path.write_text("(window.HAP_DETAIL=window.HAP_DETAIL||{})[" + json.dumps(st) + "]="
                        + json.dumps(rows, separators=(",", ":")) + ";\n", encoding="utf-8")
        total += path.stat().st_size
    print(f"wrote {len(det)} state files to {ddir} ({total:,} bytes in all)")


if __name__ == "__main__":
    main()
