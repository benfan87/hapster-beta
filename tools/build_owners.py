"""Build the screener's owner-profile layer: who is behind the assisted and tax-credit housing, nationwide.

Three sources, joined by email domain and by name:
  National: HUD's Section 8 database (assets/hud_data.js, built by tools/merge_owners.py) names one owner entity and one
           management agent per property, each with a contact address, phone and email, for every state. Owner entities
           are single-asset LLCs, so they are grouped into one organization by the contact's organization email domain
           (free-mail domains are not used), else by mailing address; management agents by domain, else name.
  California: the resolved LIHTC parties (lihtc-database/scripts/resolve_parties.py): developers, general partners,
           management companies, investors, lenders and architects on 7,000 CTCAC deals, with portfolios, closings and
           deal teams. A California organization that owns a HUD owner group's domain takes that group over, so Related's
           profile carries both its California closings and its HUD-assisted buildings in New York.
  Other states: the award and allocation lists of nine state allocators (lihtc-database/scripts/state_awards: TX, FL, WI,
           IL, PA, OH, MI, NV, CO), resolved into the same organizations by resolve_parties.py (a named developer, owner,
           general partner, manager or applicant; or, where a list prints only a contact email, the organization that owns
           that email domain through its named deals). Each deal is matched here to HUD's national LIHTC database
           (screener/lihtc.js) by state and address, else by name and city, so it can open in the screener.

Writes
  screener/owners.js            the index: one record per organization (name, kind, headquarters, states, counts, years) and
                                an id map (HUD property id, HUD LIHTC id, CTCAC number) -> the organizations behind that
                                property with their roles, so any property's panel can name the owner and its team
  screener/owners/<slug>.js     the profile, loaded when an owner page opens

Inputs (private, outside the repo): ~/lihtc-database/export/orgs.jsonl and export/orgs/<slug>.json, and the dossier queue
for California property ids. Rules: public sources only; people by name and role (no emails or phones ship); every link
between two names is a lead, and the profile says how it was made.
Usage: python tools/build_owners.py
"""
import collections
import csv
import datetime as dt
import json
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from public_scrub import scrub
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPORT = pathlib.Path('~/lihtc-database/export').expanduser()
QUEUE = pathlib.Path('~/hud_src/lihtc/ca/dossiers/_queue/QUEUE.csv').expanduser()
ROLE_SHORT_SA = {'developer': 'dev', 'owner': 'owner', 'general partner': 'gp', 'management': 'mgmt', 'applicant': 'applicant'}
ROLE_SHORT = {'developer': 'dev', 'sponsor': 'sponsor', 'GP parent': 'parent', 'general partner': 'gp', 'applicant': 'applicant',
              'owner': 'owner', 'management': 'mgmt', 'investor': 'investor', 'investor or consultant': 'investor', 'lender': 'lender',
              'architect': 'architect', 'general contractor': 'gc', 'consultant': 'consultant', 'bond issuer': 'issuer', 'seller': 'seller'}
FREE_MAIL = set("""gmail.com yahoo.com aol.com hotmail.com outlook.com live.com msn.com icloud.com me.com mac.com ymail.com
mail.com protonmail.com comcast.net att.net sbcglobal.net bellsouth.net cox.net verizon.net charter.net earthlink.net juno.com
q.com frontier.com frontiernet.net windstream.net centurylink.net centurytel.net embarqmail.com rr.com optonline.net
optimum.net netzero.net netzero.com prodigy.net suddenlink.net mchsi.com twc.com roadrunner.com tds.net knology.net
rocketmail.com aim.com gmx.com zoho.com cableone.net wowway.com ptd.net epix.net hughes.net pacbell.net surewest.net sonic.net""".split())
SUFFIX = re.compile(r'\b(llc|l\.l\.c\.|lp|l\.p\.|inc\.?|incorporated|corp\.?|corporation|company|co\.?|ltd\.?|limited partnership|limited|a (california|delaware|new york) (limited partnership|limited liability company)|lllp|llp)\b\.?', re.I)


def domain_of(email):
    m = re.search(r'@([a-z0-9.-]+\.[a-z]{2,})', (email or '').lower())
    d = m.group(1).strip('.') if m else None
    return d if d and d not in FREE_MAIL else None


def addr_key(line, city, st):
    a = re.sub(r'[^a-z0-9 ]', ' ', (line or '').lower())
    a = re.sub(r'\b(street|st)\b', 'st', a); a = re.sub(r'\b(avenue|ave)\b', 'ave', a); a = re.sub(r'\b(suite|ste)\b', 'ste', a)
    a = re.sub(r'\s+', ' ', a).strip()
    if not a or not re.search(r'\d', a):
        return None
    return f'{a} | {(city or "").lower().strip()} {(st or "").lower()}'


def tidy(name):
    """A display name from an owner entity: 'ALASKA HOUSING FINANCE CORPORATION' -> 'Alaska Housing Finance Corporation'."""
    n = re.sub(r'\s+', ' ', (name or '')).strip(' ,.')
    if n.isupper():
        n = n.title().replace("'S", "'s").replace(' Llc', ' LLC').replace(' Lp', ' LP').replace(' Ii', ' II').replace(' Iii', ' III')
    return n


def common_name(names):
    """The most frequent name once single-asset tails are removed; for 'Related Fontana LP', 'Related Olive LP' this is the
    most frequent leading words shared by half the names."""
    cores = collections.Counter(SUFFIX.sub('', n).strip(' ,.') for n in names if n)
    if not cores:
        return None
    top, n = cores.most_common(1)[0]
    if n >= 2 or len(cores) == 1:
        return top
    words = collections.Counter()
    for c in cores:
        ws = c.split()
        for k in (3, 2):
            if len(ws) >= k:
                words[' '.join(ws[:k])] += 1
    if words:
        w, m = words.most_common(1)[0]
        if m >= max(2, 0.5 * len(cores)) and len(w) > 5:
            return w
    return top


STREET_WORDS = {'street': 'st', 'avenue': 'ave', 'road': 'rd', 'drive': 'dr', 'boulevard': 'blvd', 'lane': 'ln', 'court': 'ct',
                'place': 'pl', 'parkway': 'pkwy', 'highway': 'hwy', 'circle': 'cir', 'terrace': 'ter', 'trail': 'trl', 'way': 'way',
                'north': 'n', 'south': 's', 'east': 'e', 'west': 'w', 'northeast': 'ne', 'northwest': 'nw', 'southeast': 'se', 'southwest': 'sw'}
NAME_NOISE = re.compile(r'\b(apartments?|apts?|homes?|housing|senior|seniors|family|phase|ph|the|at|of|and|village|villas?|place|court|commons|'
                        r'residences?|towers?|manor|gardens?|estates?|i|ii|iii|iv|v|1|2|3|4|5|lp|llc|ltd|l\.p\.)\b')


def norm_street(addr):
    """'2942 South Riverside Drive' -> ('2942', 'riverside'): the house number and the first street word that is not a
    direction or type word. None when there is no house number."""
    a = re.sub(r'[^a-z0-9 ]', ' ', (addr or '').lower())
    m = re.match(r'\s*(\d+)[a-z]?\b(.*)$', a)
    if not m:
        return None
    words = [STREET_WORDS.get(w, w) for w in m.group(2).split()]
    words = [w for w in words if w not in STREET_WORDS.values() and not w.isdigit()] or words
    return (m.group(1), words[0]) if words else None


def norm_proj(name):
    n = re.sub(r'[^a-z0-9 ]', ' ', (name or '').lower())
    n = NAME_NOISE.sub(' ', n)
    return ' '.join(n.split())


def norm_city(city):
    c = re.sub(r'[^a-z ]', ' ', (city or '').lower())
    c = re.sub(r'^(no|n|north|so|s|south|e|east|w|west|ft|fort|st|saint|mt|mount)\.? ', '', c.strip())
    return ' '.join(c.split())


class LihtcIndex:
    """HUD's national LIHTC rows (screener/lihtc.js) by state, for matching a state award to a mapped property."""
    def __init__(self, path):
        t = path.read_text(encoding='utf-8', errors='ignore')
        d = json.loads(t[t.index('=') + 1:].rstrip().rstrip(';'))
        self.by_addr = collections.defaultdict(list)       # (st, number, street) -> rows
        self.by_name = collections.defaultdict(list)       # (st, norm name) -> rows
        self.by_zip_name = collections.defaultdict(list)   # (st, zip) -> rows
        self.n = 0
        for r in d['P']:
            lat, lon, name, city, st, units, li, pis, cr, hud_id, approx, zone, addr, zipc, lid = (r + [None] * 15)[:15]
            row = {'lat': lat, 'lon': lon, 'name': name, 'city': city, 'st': st, 'units': units, 'pis': pis, 'hud_id': hud_id,
                   'addr': addr, 'zip': zipc, 'lihtc_id': lid, 'nname': norm_proj(name), 'ncity': norm_city(city)}
            self.n += 1
            k = norm_street(addr)
            if k:
                self.by_addr[(st, k[0], k[1])].append(row)
            if row['nname']:
                self.by_name[(st, row['nname'])].append(row)
            if zipc:
                self.by_zip_name[(st, str(zipc)[:5])].append(row)

    def match(self, deal):
        """One HUD LIHTC row for a state award, or None. Address first (same state, house number and street word; the
        city or zip must agree when both sides have one), else the normalized name in the same city or zip. A tie is no
        match."""
        st = deal.get('state')
        k = norm_street(deal.get('address'))
        city = norm_city(deal.get('city'))
        zipc = str(deal.get('zip') or '')[:5]
        def ok_place(r):
            if zipc and r['zip'] and str(r['zip'])[:5] == zipc:
                return True
            if city and r['ncity'] and (city == r['ncity'] or city in r['ncity'] or r['ncity'] in city):
                return True
            return not (zipc and r['zip']) and not (city and r['ncity'])
        if k:
            cands = [r for r in self.by_addr.get((st, k[0], k[1]), []) if ok_place(r)]
            if len({(r['lihtc_id'], ) for r in cands}) == 1:
                return cands[0], 'address'
            if len(cands) > 1:
                same = [r for r in cands if r['nname'] == norm_proj(deal.get('name'))]
                if len(same) == 1:
                    return same[0], 'address and name'
        nn = norm_proj(deal.get('name'))
        if nn and len(nn) >= 4:
            cands = [r for r in self.by_name.get((st, nn), []) if ok_place(r) and (city or zipc)]
            if len({r['lihtc_id'] for r in cands}) == 1:
                return cands[0], 'name and city'
        return None, None


def slugify(s):
    s = re.sub(r'[^a-z0-9]+', '-', (s or '').lower()).strip('-')
    return s[:80] or 'org'


def search_aliases(name, aliases, cap=4):
    """Other names the organization files under, so a search for the trade name or an old name finds it."""
    key = lambda x: ' '.join(re.sub(r'[^a-z0-9 ]+', ' ', (x or '').lower()).split())
    out, seen = [], {key(name)}
    for a in sorted(aliases, key=lambda a: -(a.get('n') or 0)):
        k = key(a.get('name'))
        if not k or k in seen or (a.get('n') or 0) < 2 or len(k) > 60:
            continue
        seen.add(k); out.append(a['name'])
        if len(out) >= cap:
            break
    return out


def main():
    ids = {}
    if QUEUE.exists():
        for q in csv.DictReader(open(QUEUE, encoding='utf-8')):
            if q.get('property_id'):
                ids[int(q['property_id'])] = {'hud': q['hud_id'] or None, 'lih': q['lihtc_id'] or None, 'ct': q['ctcac'] or None, 'slug': q['slug']}
    t = (ROOT / 'assets' / 'hud_data.js').read_text(encoding='utf-8', errors='ignore')
    H = json.loads(t[t.index('=') + 1:].rstrip().rstrip(';'))
    HA = json.loads((ROOT / 'screener' / 'hud_all.js').read_text(encoding='utf-8')[len('window.RS_HUD='):].rstrip().rstrip(';'))
    hud_rows = {r[0]: r for r in HA['P']}
    LI = LihtcIndex(ROOT / 'screener' / 'lihtc.js')
    sa_stats = collections.Counter()          # id -> [id, lat, lon, name, addr, city, st, zip, county, units, assisted, owner, agent, approx, doc types, n contracts, term end, overall exp, category, zone, group]
    own, mga = H['dict']['own'], H['dict']['mga']
    hud_id_of = {i: p[0] for i, p in enumerate(H['P'])}

    # ---- national groups from HUD owner entities (and management agents) ----
    groups = {}                                      # key -> {'kind', 'label', 'owners': set(idx), 'agents': set(idx), 'props': set(hud id)}
    def grp(key, kind, label):
        g = groups.get(key)
        if not g:
            g = groups[key] = {'kind': kind, 'label': label, 'owners': set(), 'agents': set(), 'props': set(), 'states': collections.Counter()}
        return g
    owner_key = {}
    for i, o in enumerate(own):
        d = domain_of(o[8])
        k = ('domain', d) if d else (('addr', addr_key(o[3], o[4], o[5])) if addr_key(o[3], o[4], o[5]) else None)
        owner_key[i] = k
        if k:
            grp(k, 'HUD owner group', d or f'{tidy(o[3])}, {tidy(o[4])} {o[5]}')['owners'].add(i)
    agent_key = {}
    for i, m in enumerate(mga):
        d = domain_of(m[8])
        k = ('domain', d) if d else ('agent', re.sub(r'\s+', ' ', (m[1] or '').lower()).strip())
        agent_key[i] = k
        if k[1]:
            grp(k, 'management company', d or tidy(m[1]))['agents'].add(i)
    for p, oi, ai in H['OW']:
        hid = hud_id_of.get(p)
        if hid is None or hid not in hud_rows:
            continue
        st = hud_rows[hid][6]
        if oi is not None and oi >= 0 and owner_key.get(oi):
            g = groups[owner_key[oi]]; g['props'].add(hid); g['states'][st] += 1
        if ai is not None and ai >= 0 and agent_key.get(ai) and agent_key[ai][1]:
            g = groups[agent_key[ai]]; g['props'].add(hid); g['states'][st] += 1

    # ---- California organizations (resolved parties) ----
    ca = []
    for line in (EXPORT / 'orgs.jsonl').read_text(encoding='utf-8').splitlines():
        c = json.loads(line)
        ca.append(c)
    ca_by_domain = {}
    for c in ca:
        for d in c['domains']:
            if d not in ca_by_domain or ca_by_domain[d]['n_properties'] < c['n_properties']:
                ca_by_domain[d] = c
    taken = set()                                    # HUD group keys absorbed by a California org

    outdir = ROOT / 'screener' / 'owners'
    outdir.mkdir(exist_ok=True)
    for old in outdir.glob('*.js'):
        old.unlink()
    index, by, slugs = {}, {}, set()

    def hud_portfolio(g):
        rows = []
        for hid in sorted(g['props']):
            r = hud_rows[hid]
            rows.append({'hud_id': hid, 'name': tidy(r[3]), 'city': tidy(r[5]), 'st': r[6], 'units': r[9], 'assisted': r[10], 'owner': tidy(r[11]),
                         'agent': tidy(r[12]), 'contracts': r[15], 'term_end': r[16], 'category': r[18]})
        rows.sort(key=lambda x: (x['st'], x['city'], x['name']))
        return rows

    def add_by(hid, slug, roles, yr=None):
        if not hid:
            return
        lst = by.setdefault(hid, [])
        if not any(x[0] == slug for x in lst):
            lst.append([slug, roles, yr])

    def unique_slug(base):
        s, i = base, 2
        while s in slugs:
            s = f'{base}-{i}'; i += 1
        slugs.add(s)
        return s

    n_ca = n_hud = 0
    for c in ca:
        p = json.loads((EXPORT / 'orgs' / f'{c["slug"]}.json').read_text(encoding='utf-8'))
        slug = unique_slug(c['slug'])
        # HUD groups this org owns, by domain
        hud = {'props': set(), 'states': collections.Counter(), 'owners': set(), 'agents': set()}
        for d in c['domains']:
            g = groups.get(('domain', d))
            if g and ca_by_domain.get(d) is c:
                taken.add(('domain', d))
                for k in ('props', 'owners', 'agents'):
                    hud[k] |= g[k]
                hud['states'].update(g['states'])
        hp = hud_portfolio(hud)
        for r in hp:
            add_by(r['hud_id'], slug, 'hud owner' if any(own[i][1] and tidy(own[i][1]) == r['owner'] for i in hud['owners']) or r['agent'] not in {tidy(mga[i][1]) for i in hud['agents']} else 'hud mgmt')
        # an organization the resolver knows only by its email domain ("@envolvellc.com") takes its display name from the
        # HUD owner entities or agents on that domain, when there are any; the domain stays as a search alias
        if c['name'].startswith('@') and (hud['owners'] or hud['agents']):
            hud_names = [mga[i][1] for i in hud['agents']] or [own[i][1] for i in hud['owners']]
            nm = tidy(common_name(hud_names) or hud_names[0])
            if nm and len(nm) >= 3:
                p['aliases'] = [{'name': c['name'], 'roles': ['contact email domain'], 'n': p.get('n_state_awards') or 1}] + (p.get('aliases') or [])
                c['name'] = p['name'] = nm
        for row in p['portfolio']:
            roles = ','.join(ROLE_SHORT.get(r, r) for r in row['roles'])
            q = ids.get(row['pid'], {})
            q_ct = q.get('ct') or row.get('ctcac')
            yr = row['awards'][-1]['year'] if row['awards'] else None
            for k in (q.get('hud'), q.get('lih') or row.get('lihtc_id'), q_ct, q_ct and 'CA-LIHTC-' + q_ct):
                add_by(k, slug, roles, yr)
            row['hud_id'] = q.get('hud') or row.get('hud_id'); row['lihtc_id'] = q.get('lih') or row.get('lihtc_id'); row['dossier'] = row.get('dossier') or q.get('slug')
        for cl in p['closings']:
            q = ids.get(cl['pid'], {})
            cl['hud_id'] = q.get('hud'); cl['lihtc_id'] = q.get('lih'); cl['dossier'] = cl.get('dossier') or q.get('slug')
            cl['team'] = {role: [t for t in ts if t.get('org')] for role, ts in cl['team'].items()}
            cl['team'] = {role: ts for role, ts in cl['team'].items() if ts}
        # other states' awards, matched to HUD's national LIHTC rows so they open in the screener
        sa = []
        for d in p.get('state_awards') or []:
            row, how = LI.match(d)
            e = {'state': d['state'], 'year': d['year'], 'name': d['name'], 'address': d['address'], 'city': d['city'], 'county': d.get('county'),
                 'zip': d.get('zip'), 'units': d['units'], 'li_units': d.get('li_units'), 'credit': d.get('credit'), 'amount': d.get('amount'),
                 'allocator': d.get('allocator'), 'allocator_id': d.get('allocator_id'), 'roles': d['roles'], 'names': d['names'],
                 'evidence': d['evidence'], 'applied_only': d.get('applied_only', False), 'source_url': d.get('source_url'),
                 'source_label': d.get('source_label'), 'lihtc_id': row['lihtc_id'] if row else None,
                 'hud_id': row['hud_id'] if row else None, 'lat': row['lat'] if row else None, 'lon': row['lon'] if row else None,
                 'matched_by': how, 'hud_name': row['name'] if row else None}
            sa.append(e)
            sa_stats['deals'] += 1
            if row:
                sa_stats['matched'] += 1
                sa_stats['by ' + how] += 1
                roles = ','.join(ROLE_SHORT_SA.get(r, r) for r in d['roles'])
                add_by(row['lihtc_id'], slug, roles, d['year'])
                add_by(row['hud_id'], slug, roles, d['year'])
        sa_live = [e for e in sa if not e['applied_only']]
        sa_states = collections.Counter(e['state'] for e in sa_live)
        states = collections.Counter({'CA': c['n_properties']}) if c['n_properties'] else collections.Counter()
        states.update(hud['states'])
        states.update(sa_states)
        index[slug] = {'n': c['name'], 'k': c['kind'], 'hq': c['hq'], 'np': c['n_properties'], 'na': c['n_awards'], 'u': c['units'],
                       'nh': len(hp), 'hu': sum(r['units'] or 0 for r in hp), 'st': [s for s, _ in states.most_common(6)],
                       'y0': c['first_year'], 'y1': c['last_year'], 'co': c['counties'][:3], 'd': c['domains'][:2], 'nn': c['n_names'],
                       'ns': len(sa_live), 'su': sum(e['units'] or 0 for e in sa_live),
                       'src': '+'.join(x for x, ok in (('ca', c['n_properties']), ('hud', hp), ('st', sa_live)) if ok) or 'ca',
                       'a': search_aliases(c['name'], p.get('aliases') or [])}
        detail = {k: p[k] for k in ('slug', 'name', 'kind', 'hq', 'addresses', 'domains', 'first_year', 'last_year', 'n_properties',
                                    'n_awards', 'units', 'n_resyndications', 'counties', 'aliases', 'contacts', 'portfolio', 'closings',
                                    'partners', 'lenders', 'hud_owners', 'how_linked')}
        detail['slug'] = slug
        detail['hud_portfolio'] = hp
        detail['state_awards'] = sorted(sa, key=lambda e: (-(e['year'] or 0), e['state'], e['name'] or ''))
        detail['n_state_awards'] = len(sa_live)
        detail['state_award_units'] = sum(e['units'] or 0 for e in sa_live)
        detail['states'] = [{'st': s, 'n': n} for s, n in states.most_common()]
        (outdir / f'{slug}.js').write_text('window.RS_OWNER=window.RS_OWNER||{};window.RS_OWNER[' + json.dumps(slug) + ']=' + json.dumps(scrub(detail), ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
        n_ca += 1

    # ---- national-only organizations from the remaining HUD groups ----
    for key, g in groups.items():
        if key in taken or not g['props']:
            continue
        kind, val = key
        owner_names = [own[i][1] for i in g['owners']]
        agent_names = [mga[i][1] for i in g['agents']]
        if g['kind'] == 'management company' or (agent_names and not owner_names):
            name = tidy(common_name(agent_names) or agent_names[0])
            k = 'management company'
        else:
            name = tidy(common_name(agent_names) if agent_names and kind == 'domain' else None) or tidy(common_name(owner_names) or owner_names[0])
            k = 'HUD owner group'
        if not name or len(name) < 3:
            name = '@' + val if kind == 'domain' else g['label']
        slug = unique_slug(slugify(name if kind != 'domain' else (name if len(name) < 60 else val)))
        hp = hud_portfolio(g)
        agent_set = {tidy(mga[i][1]) for i in g['agents']}
        for r in hp:
            add_by(r['hud_id'], slug, 'hud mgmt' if g['kind'] == 'management company' and r['agent'] in agent_set and r['owner'] not in {tidy(own[i][1]) for i in g['owners']} else 'hud owner')
        hq = None
        if g['owners']:
            o = own[sorted(g['owners'])[0]]
            hq = ', '.join(x for x in (tidy(o[3]), tidy(o[4]), o[5]) if x)
        elif g['agents']:
            m = mga[sorted(g['agents'])[0]]
            hq = ', '.join(x for x in (tidy(m[3]), tidy(m[4]), m[5]) if x)
        ends = sorted(r['term_end'] for r in hp if r['term_end'])
        index[slug] = {'n': name, 'k': k, 'hq': hq, 'np': 0, 'na': 0, 'u': 0, 'nh': len(hp), 'hu': sum(r['units'] or 0 for r in hp),
                       'st': [s for s, _ in g['states'].most_common(6)], 'y0': None, 'y1': None, 'co': [], 'd': [val] if kind == 'domain' else [],
                       'nn': len(set(owner_names) | set(agent_names)), 'ns': 0, 'su': 0, 'src': 'hud'}
        detail = {'slug': slug, 'name': name, 'kind': k, 'hq': hq, 'addresses': sorted({', '.join(x for x in (tidy(own[i][3]), tidy(own[i][4]), own[i][5]) if x) for i in g['owners']} | {', '.join(x for x in (tidy(mga[i][3]), tidy(mga[i][4]), mga[i][5]) if x) for i in g['agents']})[:8],
                  'domains': [val] if kind == 'domain' else [], 'first_year': None, 'last_year': None, 'n_properties': 0, 'n_awards': 0, 'units': 0,
                  'n_resyndications': 0, 'counties': [], 'aliases': sorted(({'name': tidy(n), 'roles': ['HUD owner entity'], 'n': owner_names.count(n)} for n in set(owner_names)), key=lambda x: -x['n'])
                  + sorted(({'name': tidy(n), 'roles': ['management agent'], 'n': agent_names.count(n)} for n in set(agent_names)), key=lambda x: -x['n']),
                  'contacts': [], 'portfolio': [], 'closings': [], 'partners': {}, 'lenders': [], 'hud_owners': [],
                  'how_linked': {('email domain' if kind == 'domain' else 'mailing address' if kind == 'addr' else 'agent name'): len(g['owners']) + len(g['agents'])},
                  'hud_portfolio': hp, 'state_awards': [], 'n_state_awards': 0, 'state_award_units': 0,
                  'states': [{'st': s, 'n': n} for s, n in g['states'].most_common()], 'next_term_end': ends[0] if ends else None}
        (outdir / f'{slug}.js').write_text('window.RS_OWNER=window.RS_OWNER||{};window.RS_OWNER[' + json.dumps(slug) + ']=' + json.dumps(scrub(detail), ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
        n_hud += 1

    out = {'meta': {'built': dt.date.today().isoformat(), 'orgs': len(index), 'ca_orgs': n_ca, 'hud_orgs': n_hud,
                    'hud_built': H['meta'].get('built'), 'hud_published': H['meta'].get('hud_published'),
                    'with_5_plus': sum(1 for v in index.values() if v['np'] + v['nh'] + v.get('ns', 0) >= 5),
                    'state_awards': {'deals': sa_stats['deals'], 'matched': sa_stats['matched'], 'orgs': sum(1 for v in index.values() if v.get('ns')),
                                     'states': sorted({e for v in index.values() if v.get('ns') for e in v['st']} - {'CA'})},
                    'source': "HUD Section 8 owner and management-agent contacts (every state); CTCAC project list, staff reports and E-Apps (California); "
                              "state allocator award and allocation lists (TX, FL, WI, IL, PA, OH, MI, NV, CO)",
                    'note': 'Names are grouped by shared email domain, office address or phone; a link is a lead, not proof. People by name and role only.'},
           'O': index, 'by': by}
    dest = ROOT / 'screener' / 'owners.js'
    dest.write_text('window.RS_OWNERS=' + json.dumps(scrub(out), ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
    size = sum(f.stat().st_size for f in outdir.glob('*.js')) / 1e6
    print(f'{dest}: {len(index):,} organizations ({n_ca:,} California, {n_hud:,} HUD-only; {out["meta"]["with_5_plus"]:,} with 5+ properties), '
          f'{len(by):,} property ids mapped, {dest.stat().st_size / 1e6:.1f} MB; profiles {size:.0f} MB in {outdir}')
    print(f'state awards: {sa_stats["deals"]:,} deals on {out["meta"]["state_awards"]["orgs"]:,} organizations, {sa_stats["matched"]:,} matched to HUD LIHTC rows '
          + ', '.join(f'{k[3:]} {n:,}' for k, n in sa_stats.items() if k.startswith('by ')) + f'; LIHTC index {LI.n:,} rows')


if __name__ == '__main__':
    main()
