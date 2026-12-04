"""Build the screener's deal-dossier layer from the California Year 15 dossiers.

  screener/dossiers.js          the index: one small record per queued property (name, verdict, date, year built,
                                management, strategy tags) and an id map (HUD property id, HUD LIHTC id, CTCAC
                                number) -> slug, so the panel can tell at once whether a place has a dossier
  screener/dossiers/<slug>.js   the detail, loaded when the Building tab opens: preview facts and links, the short
                                story, the capital strategy, the ownership chain, the signals, the open questions,
                                the dated events and the sources

Inputs (private, outside the repo):
  ~/hud_src/lihtc/ca/dossiers/<slug>.md          one dossier per property, written by the overnight Codex runner
  ~/hud_src/lihtc/ca/dossiers/_queue/QUEUE.csv   the queue: slug, status, ids, Year 15, units
  ~/hud_src/lihtc/ca/dossiers/_queue/PROGRESS-codex.csv   finish time and verdict per dossier
Rules:
  - Public sources only; the dossiers cite no CoStar, no rent studies, no paid data, so the extract is public.
  - Photos are links to the pages that host them, never copied.
  - Section headings drift between dossiers, so sections are found by number ("## 3", "## 5a") and appendices by
    word ("events", "preview", "strategy"), never by exact title.
  - Prose keeps its citations: each paragraph carries the footnote names it cites, resolved to URLs from the
    dossier's footnote list, so the page can link every statement to its source.
  - An inference stays labelled: "Inferred:" and "Inference:" markers are kept in the text.
  - Nothing is invented: a missing block is recorded as missing and the panel says so.
Usage: python tools/build_dossiers.py [--src DIR]
"""
import argparse
import csv
import datetime as dt
import json
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from public_scrub import scrub
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = pathlib.Path('~/hud_src/lihtc/ca/dossiers').expanduser()
VERDICTS = ('traded', 'in motion', 'quiet', 'usda', 'unknown')
URL_RE = re.compile(r'https?://[^\s`<>()\]]+')
FN_RE = re.compile(r'\[\^([^\]]+)\]')          # [^name]
NUM_RE = re.compile(r'\[(\d{1,3})\]')          # [12]


def section(text, num):
    """Body of '## <num>. ...' up to the next '## '. Heading titles drift, numbers do not."""
    m = re.search(r'^## ' + re.escape(num) + r'(?=[.\s:])[^\n]*\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    return m.group(1).strip() if m else None


def appendix_json(text, word):
    m = re.search(r'^## Appendix[^\n]*' + word + r'[^\n]*\n(.*?)(?=^## |\Z)', text, re.S | re.M | re.I)
    if not m:
        return None, 'missing'
    f = re.search(r'(```|~~~)(?:json)?\s*\n(.*?)\n\s*\1', m.group(1), re.S)
    if not f:
        return None, 'no fenced block'
    try:
        return json.loads(f.group(2)), None
    except json.JSONDecodeError as e:
        return None, f'bad json: {e.msg}'


def footnotes(text):
    """name -> {url, label} from '[^name]: ...' and '[n]: ...' definition lines."""
    out = {}
    for m in re.finditer(r'^\[\^([^\]]+)\]:\s*(.+)$', text, re.M):
        out[m.group(1)] = fn_entry(m.group(2))
    for m in re.finditer(r'^\[(\d{1,3})\]:\s*(.+)$', text, re.M):
        out[m.group(1)] = fn_entry(m.group(2))
    return out


def fn_entry(s):
    u = URL_RE.search(s)
    label = re.sub(r'`[^`]*`', '', s)
    label = URL_RE.sub('', label)
    label = re.sub(r'\s+', ' ', label).strip(' ,;.`')
    return {'url': u.group(0).rstrip('.,;') if u else None, 'label': label[:220]}


def clean(s, refs=None, numeric=False):
    """Strip citation markers and light markdown; collect the footnote names cited."""
    def take(m):
        if refs is not None:
            refs.append(m.group(1))
        return ''
    s = FN_RE.sub(take, s)
    if numeric:
        s = NUM_RE.sub(take, s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'\1', s)
    s = re.sub(r'(?<!\*)\*([^*\n]+)\*(?!\*)', r'\1', s)
    s = re.sub(r'`([^`]+)`', r'\1', s)
    s = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'\1', s)
    s = re.sub(r'\s+([.,;:])', r'\1', s)
    return re.sub(r'[ \t]+', ' ', s).strip()


def paragraphs(body, numeric):
    out = []
    for para in re.split(r'\n\s*\n', body or ''):
        para = para.strip()
        if not para or para.startswith('|') or para.startswith('#'):
            continue
        refs = []
        t = clean(' '.join(para.splitlines()), refs, numeric)
        if t:
            out.append({'t': t, 'r': dedupe(refs)})
    return out


def dedupe(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x); out.append(x)
    return out


def table(body, numeric):
    """A markdown table -> {cols, rows}; each row is a list of cells plus a trailing list of footnote names."""
    lines = [l for l in (body or '').splitlines() if l.strip().startswith('|')]
    if len(lines) < 2:
        return None
    split = lambda l: [c.strip() for c in l.strip().strip('|').split('|')]
    cols = [clean(c) for c in split(lines[0])]
    rows = []
    for l in lines[2:] if re.match(r'^\|?\s*:?-', lines[1]) else lines[1:]:
        refs = []
        cells = [clean(c, refs, numeric) for c in split(l)]
        if any(cells):
            rows.append({'c': cells[:len(cols)], 'r': dedupe(refs)})
    return {'cols': cols, 'rows': rows}


def bullets(body, numeric):
    out = []
    for l in (body or '').splitlines():
        m = re.match(r'^\s*(?:[-*•]|\d+[.)])\s+(.*)', l)
        if m:
            refs = []
            t = clean(m.group(1), refs, numeric)
            if t:
                out.append({'t': t, 'r': dedupe(refs)})
        elif out and l.startswith('  ') and l.strip():
            refs = []
            out[-1]['t'] += ' ' + clean(l.strip(), refs, numeric)
            out[-1]['r'] = dedupe(out[-1]['r'] + refs)
    return out


NEWS_KINDS = ('news', 'listing', 'lawsuit', 'press')
MD_LINK = re.compile(r'\[([^\]]+)\]\((https?://[^)\s]+)\)')


def news_rows(body, numeric, events=None):
    """Section 6a (News and press) as a list of {d, o, h, u, s, k, r}: date, outlet, headline, url, what it says, kind,
    footnote names. Columns are matched by header word, so a drifted header order still parses. A dossier written before
    6a existed (or whose table is 'none found') falls back to the events appendix: items of kind news, listing or
    lawsuit become rows with the source URL, marked k='event' so the panel can say they came from the timeline."""
    out = []
    tb = table(body, numeric) if body else None
    if tb and tb['rows']:
        cols = [c.lower() for c in tb['cols']]
        def col(*words):
            for i, c in enumerate(cols):
                if any(w in c for w in words):
                    return i
            return None
        ci = {'d': col('date'), 'o': col('outlet', 'source', 'publication'), 'h': col('headline', 'title'),
              'u': col('url', 'link'), 's': col('says', 'summary', 'what', 'detail'), 'k': col('kind', 'type')}
        for r in tb['rows']:
            cells = r['c']
            get = lambda k: (cells[ci[k]] if ci[k] is not None and ci[k] < len(cells) else '') or ''
            raw_cells = cells
            if re.match(r'^\s*none\s*(found)?\b', ' '.join(cells), re.I):
                continue
            url = get('u')
            m = URL_RE.search(url) or URL_RE.search(' '.join(cells))
            url = m.group(0).rstrip('.,;') if m else None
            head = MD_LINK.sub(r'\1', get('h')) or None
            if not head and not url:
                continue
            out.append({'d': get('d')[:10] or None, 'o': get('o') or None, 'h': head, 'u': url, 's': get('s') or None,
                        'k': (get('k') or 'other').lower()[:20], 'r': r['r']})
    if not out and events:
        for e in events:
            if not isinstance(e, dict) or str(e.get('kind') or '').lower() not in NEWS_KINDS:
                continue
            src = e.get('source') if isinstance(e.get('source'), str) else None
            m = URL_RE.search(src or '')
            out.append({'d': str(e.get('date') or '')[:10] or None, 'o': None, 'h': e.get('detail') or e.get('parties'),
                        'u': m.group(0).rstrip('.,;') if m else None, 's': e.get('parties') if e.get('detail') else None,
                        'k': 'event', 'r': []})
    imgs = news_images()
    for row in out:
        c = imgs.get(row['u'] or '')
        if c and c.get('image'):
            row['i'] = c['image']
            if not row['h'] or row['h'] == row['u']:
                row['h'] = c.get('title') or row['h']
    out.sort(key=lambda x: x['d'] or '', reverse=True)
    return out


_NEWS_IMAGES = None


def news_images():
    """db/news_images.json from the lihtc-database repo (written by scripts/news_images.py): url -> {image, title, ...}.
    The card shows the outlet's own preview image from the outlet's server; nothing is copied."""
    global _NEWS_IMAGES
    if _NEWS_IMAGES is None:
        p = pathlib.Path('~/lihtc-database/db/news_images.json').expanduser()
        try:
            _NEWS_IMAGES = json.loads(p.read_text()) if p.exists() else {}
        except json.JSONDecodeError:
            _NEWS_IMAGES = {}
    return _NEWS_IMAGES


KIND_RE = re.compile(r'^\**\s*(fact|inference|inferred|signal|verdict|observation|record)\s*[:\-–]?\s*\**\s*', re.I)


def signals(body, numeric):
    """Section 8 is a table (type | signal | assessment), bullets or prose; normalise to [{k, t, r}]."""
    out = []
    tb = table(body, numeric)
    if tb and tb['rows']:
        lc = [c.lower() for c in tb['cols']]
        ki = next((i for i, c in enumerate(lc) if c in ('type', 'kind', 'label', 'basis')), None)
        for row in tb['rows']:
            cells = row['c']
            if ki is not None and len(cells) > ki:
                k = cells[ki].lower()
                rest = [c for i, c in enumerate(cells) if i != ki and c]
            else:
                k, rest = '', [c for c in cells if c]
            t = ' — '.join(rest)
            km = KIND_RE.match(t)
            if not k and km:
                k = km.group(1).lower(); t = t[km.end():]
            out.append({'k': kind_word(k), 't': t, 'r': row['r']})
    for b in bullets(body, numeric):
        km = KIND_RE.match(b['t'])
        k = km.group(1).lower() if km else ''
        out.append({'k': kind_word(k), 't': b['t'][km.end():] if km else b['t'], 'r': b['r']})
    if not out:
        for p in paragraphs(body, numeric):
            out.append({'k': '', 't': p['t'], 'r': p['r']})
    return out


def kind_word(k):
    k = (k or '').lower()
    if k.startswith('infer'):
        return 'inference'
    if k.startswith('fact') or k.startswith('record'):
        return 'fact'
    return k[:12]


def questions(body, numeric):
    qs = bullets(body, numeric)
    if qs:
        return qs
    tb = table(body, numeric)
    if tb:
        return [{'t': ' — '.join(c for c in r['c'] if c), 'r': r['r']} for r in tb['rows']]
    return paragraphs(body, numeric)


def verdict_in(text):
    m = re.search(r'verdict[:\s*]+\**\s*(traded|in motion|quiet|usda|unknown)', text, re.I)
    return m.group(1).lower() if m else None


def num(v):
    try:
        return int(v) if v not in (None, '') else None
    except (TypeError, ValueError):
        return None


def load_js(path):
    """window.X={...}; -> the object."""
    return json.loads(path.read_text(encoding='utf-8').split('=', 1)[1].rstrip().rstrip(';'))


def context_sources(lih, hud):
    """The lookups the property page's header and rail need, keyed by id: HUD property rows (screener/hud_all.js), HUD LIHTC
    rows (screener/lihtc.js), REAC scores (map/reac.js) and the resolved owners behind each id (screener/owners.js).
    Only ids are read here; the page never loads those files."""
    src = {'hud': {str(h[0]): h for h in hud['P']}, 'lih': {}, 'reac': {}, 'own_by': {}, 'own_o': {}, 'hud_meta': hud.get('meta', {}),
           'lih_meta': lih.get('meta', {}), 'cr': lih.get('cr', [])}
    for r in lih['P']:
        for k in (r[14], r[9]):
            if k:
                src['lih'].setdefault(str(k), r)
    p = ROOT / 'map' / 'reac.js'
    if p.exists():
        src['reac'] = load_js(p).get('R', {})
    p = ROOT / 'screener' / 'owners.js'
    if p.exists():
        ow = load_js(p)
        src['own_by'], src['own_o'] = ow.get('by', {}), ow.get('O', {})
    return src


def fnum(v):
    try:
        return float(v) if v not in (None, '') else None
    except (TypeError, ValueError):
        return None


def context(q, rec, src, index, prog, by):
    """One block per dossier: the queue row's own facts (address, ids, Year 15, awards, USDA), the HUD property record, the
    HUD LIHTC record, the last REAC scores, the organizations resolved behind the ids, and the queued neighbours within
    five miles with their verdicts. Public ids and public records only."""
    ids = [k for k in (rec.get('hud'), rec.get('lih'), rec.get('ct'), rec.get('ct') and 'CA-LIHTC-' + rec['ct']) if k] + list(rec.get('fzid') or [])
    lat, lon = fnum(q.get('lat')), fnum(q.get('lon'))
    c = {'addr': q.get('address') or None, 'city': q.get('city') or None, 'county': q.get('county') or None, 'units': num(q.get('units')),
         'll': [round(lat, 5), round(lon, 5)] if lat is not None and lon is not None else None,
         'y15': num(q.get('y15')), 'y15_est': q.get('y15_estimated') == 'Y', 'resyn': q.get('resyndicated') == 'Y',
         'dda': q.get('dda') == 'Y', 'qct': q.get('qct') == 'Y', 'awards': [y for y in (q.get('first_award'), q.get('last_award')) if y],
         'hud_contracts': num(q.get('hud_contracts')), 'hap_term_end': q.get('hap_term_end') or None, 'hud_owner': q.get('hud_owner') or None,
         'usda': (q.get('usda_program') or 'Y') if q.get('usda') == 'Y' else None,
         'lihtc_5mi': num(q.get('lihtc_5mi')), 'hud_5mi': num(q.get('hud_5mi')),
         'developer': q.get('developer') or None, 'gp': q.get('gp1') or None, 'ids': ids}
    h = next((src['hud'][k] for k in ids if k in src['hud']), None)
    if h:
        c['hud_rec'] = {'id': str(h[0]), 'name': h[3], 'addr': h[4], 'city': h[5], 'st': h[6], 'zip': h[7], 'total': h[9], 'assisted': h[10],
                        'owner': h[11], 'mgmt': h[12], 'doc_types': h[14], 'contracts': h[15], 'term_end': h[16], 'overall_exp': h[17],
                        'category': h[18], 'approx': bool(h[13]), 'll': [h[1], h[2]] if h[1] is not None else None, 'as_of': src['hud_meta'].get('hud_built')}
        if c['ll'] is None and h[1] is not None and not h[13]:
            c['ll'] = [round(h[1], 5), round(h[2], 5)]
        for k in (str(h[0]),):
            if k not in ids:
                ids.append(k)
    l = next((src['lih'][k] for k in ids if k in src['lih']), None)
    if l:
        cr = src['cr'][l[8]] if l[8] is not None and l[8] >= 0 and l[8] < len(src['cr']) else None
        c['lih_rec'] = {'id': l[14], 'hud': l[9] or None, 'name': l[2], 'addr': l[12], 'city': l[3], 'units': l[5], 'li_units': l[6], 'pis': l[7],
                        'credit': cr, 'approx': bool(l[10]), 'll': [l[0], l[1]] if l[0] is not None else None, 'as_of': src['lih_meta'].get('lihtc_built')}
        if c['ll'] is None and l[0] is not None and not l[10]:
            c['ll'] = [round(l[0], 5), round(l[1], 5)]
    for k in ids:
        if k in src['reac']:
            c['reac'] = src['reac'][k][:3]
            break
    seen, owners = set(), []
    for k in ids:
        for slug, roles, yr in src['own_by'].get(k, []):
            if slug in seen:
                continue
            seen.add(slug)
            o = src['own_o'].get(slug, {})
            owners.append({'slug': slug, 'n': o.get('n', slug), 'k': o.get('k'), 'roles': roles, 'yr': yr,
                           'np': (o.get('np') or 0) + (o.get('nh') or 0) + (o.get('ns') or 0), 'st': (o.get('st') or [])[:4], 'hq': o.get('hq')})
    c['owners'] = owners
    # Queued neighbours within five miles, nearest first: what else in the Year 15 set sits around this building
    near = []
    if c['ll']:
        import math
        la0, lo0 = math.radians(c['ll'][0]), math.radians(c['ll'][1])
        for s2, r2 in index.items():
            if s2 == q['slug'] or r2.get('ll') is None:
                continue
            la1, lo1 = math.radians(r2['ll'][0]), math.radians(r2['ll'][1])
            a = math.sin((la1 - la0) / 2) ** 2 + math.cos(la0) * math.cos(la1) * math.sin((lo1 - lo0) / 2) ** 2
            d = 3958.8 * 2 * math.asin(math.sqrt(a))
            if d <= 5:
                near.append({'slug': s2, 'n': r2['n'], 'c': r2['c'], 'u': r2.get('u'), 'v': r2.get('v'), 's': r2['s'], 'y15': r2.get('y15'), 'll': r2['ll'], 'mi': round(d, 1)})
        near.sort(key=lambda x: x['mi'])
    c['near'] = near[:40]
    c['near_total'] = len(near)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=str(SRC))
    a = ap.parse_args()
    src = pathlib.Path(a.src).expanduser()
    queue = list(csv.DictReader(open(src / '_queue' / 'QUEUE.csv', encoding='utf-8')))
    prog = {}
    for line in (src / '_queue' / 'PROGRESS-codex.csv').read_text(encoding='utf-8').splitlines()[1:]:
        f = next(csv.reader([line]))
        if f and re.fullmatch(r'\d+', f[0]):
            f = f[1:]
        if len(f) >= 7:
            prog[f[0]] = {'finished': f[3][:10], 'verdict': f[6].strip()}

    outdir = ROOT / 'screener' / 'dossiers'
    outdir.mkdir(exist_ok=True)
    for old in outdir.glob('*.js'):
        old.unlink()
    index, by, problems = {}, {}, []
    details = {}   # slug -> detail dict, written after the id matching below so each context block knows its final ids
    n_done = 0
    lih = json.loads((ROOT / 'screener' / 'lihtc.js').read_text(encoding='utf-8').split('=', 1)[1].rstrip().rstrip(';'))
    hud = json.loads((ROOT / 'screener' / 'hud_all.js').read_text(encoding='utf-8').split('=', 1)[1].rstrip().rstrip(';'))
    ctx_src = context_sources(lih, hud)
    for q in queue:
        slug = q['slug']
        lat, lon = fnum(q.get('lat')), fnum(q.get('lon'))
        rec = {'n': q['name'], 'c': q['city'], 'co': q['county'], 'u': num(q['units']), 'y15': num(q['y15']), 's': q['status'],
               'hud': q['hud_id'] or None, 'lih': q['lihtc_id'] or None, 'ct': q['ctcac'] or None,
               'll': [round(lat, 4), round(lon, 4)] if lat is not None and lon is not None else None}
        for k in (q['hud_id'], q['lihtc_id'], q['ctcac'], q['ctcac'] and 'CA-LIHTC-' + q['ctcac']):
            if k:
                by.setdefault(k, slug)
        path = src / f'{slug}.md'
        if q['status'] != 'done' or not path.exists():
            index[slug] = rec
            continue
        text = path.read_text(encoding='utf-8')
        numeric = not re.search(r'^\[\^', text, re.M) and bool(re.search(r'^\[\d+\]:', text, re.M))
        fns = footnotes(text)
        p = prog.get(slug, {})
        verdict = p.get('verdict') if p.get('verdict') in VERDICTS else verdict_in(text) or 'unknown'
        date = p.get('finished') or dt.datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d')
        events, e_err = appendix_json(text, 'events')
        preview, p_err = appendix_json(text, 'preview')
        strategy, s_err = appendix_json(text, 'strategy')
        for w, err in (('events', e_err), ('preview', p_err), ('strategy', s_err)):
            if err:
                problems.append(f'{slug}: {w} appendix {err}')
        if isinstance(events, dict):
            events = events.get('events') or []
        if not isinstance(events, list):
            events = []
        if not isinstance(preview, dict):
            preview = {}
        if not isinstance(strategy, dict):
            strategy = {}
        detail = {
            'slug': slug, 'name': q['name'], 'date': date, 'verdict': verdict,
            'preview': preview, 'strategy': strategy,
            'story': paragraphs(section(text, '2'), numeric),
            'play': paragraphs(section(text, '5a'), numeric),
            'chain': table(section(text, '3'), numeric),
            'news': news_rows(section(text, '6a'), numeric, events),
            'signals': signals(section(text, '8'), numeric),
            'questions': questions(section(text, '9'), numeric),
            'events': sorted([e for e in events if isinstance(e, dict)], key=lambda e: str(e.get('date') or '')),
            'sources': fns,
            'lines': text.count('\n'),
        }
        mg = preview.get('management') if isinstance(preview.get('management'), dict) else {}
        rec.update({'v': verdict, 'd': date, 'yb': num(preview.get('year_built')), 'st': num(preview.get('stories')),
                    'm': (mg.get('name') or None), 'o': strategy.get('outcome_after'), 'cr': strategy.get('credit'),
                    'tags': sorted(set((strategy.get('plays') or []) + (strategy.get('structure') or [])))[:12]})
        index[slug] = rec
        details[slug] = (detail, q)
        n_done += 1

    # How many dossiers the screener can attach: ids present in its own lists
    known = {str(r[14]) for r in lih['P'] if r[14]} | {str(r[9]) for r in lih['P'] if r[9]} | {str(h[0]) for h in hud['P']}
    # Fallback: the queue's CTCAC number is not always the id the screener's LIHTC list carries (HUD's LIHTC id wins
    # there), and these rows have no coordinates, so a property with no known id is attached to the LIHTC point whose
    # street number and street match, or whose name shares two meaningful words in the same city, when that pick is
    # unique. Such a link is marked fz so the panel can say it was made by address and name, not by id.
    STOP = {'apartments', 'apartment', 'apts', 'senior', 'family', 'housing', 'homes', 'the', 'and', 'of', 'at', 'phase',
            'site', 'village', 'villas', 'court', 'place', 'manor', 'terrace', 'gardens', 'plaza', 'commons', 'residences',
            'ii', 'iii', 'iv', 'inc', 'llc'}
    ABBR = {'boulevard': 'blvd', 'street': 'st', 'avenue': 'ave', 'road': 'rd', 'drive': 'dr', 'lane': 'ln', 'court': 'ct',
            'place': 'pl', 'highway': 'hwy', 'parkway': 'pkwy', 'circle': 'cir', 'terrace': 'ter', 'north': 'n', 'south': 's',
            'east': 'e', 'west': 'w'}
    toks = lambda t: {w for w in re.findall(r'[a-z0-9]+', (t or '').lower()) if len(w) >= 3 and w not in STOP}

    def addr(t):
        w = [ABBR.get(x, x) for x in re.findall(r'[a-z0-9]+', (t or '').lower().split(',')[0])]
        return (w[0] if w and w[0].isdigit() else None, set(w[1:] if w and w[0].isdigit() else w) - {'n', 's', 'e', 'w'})
    ca = [r for r in lih['P'] if r[4] == 'CA']
    by_coord = 0
    for q in queue:
        slug, rec = q['slug'], index[q['slug']]
        if q['status'] != 'done' or any(k in known for k in (rec['hud'], rec['lih'], rec['ct'], rec['ct'] and 'CA-LIHTC-' + rec['ct']) if k):
            continue
        qn, qs = addr(q['address']); qt = toks(q['name']); city = q['city'].lower()
        best = []
        for r in ca:
            rn, rs = addr(r[12]); sc = 0
            if qn and rn == qn and (qs & rs):
                sc += 3
            same_city = str(r[3]).lower() == city
            ov = len(qt & toks(r[2]))
            if same_city:
                sc += ov
            elif sc:
                sc += min(ov, 1)
            if sc >= 2:
                best.append((sc, r))
        best.sort(key=lambda x: -x[0])
        if not best or (len(best) > 1 and best[0][0] == best[1][0]):
            continue
        pick = best[0][1]
        for k in (pick[14], pick[9]):
            if k and str(k) not in by:
                by[str(k)] = slug
        rec['fz'] = 1
        rec['fzid'] = [k for k in (pick[9], pick[14]) if k]
        by_coord += 1
    # Write the detail files, each with its context block (the page's header, rail and neighbours)
    for slug, (detail, q) in details.items():
        detail['ctx'] = context(q, index[slug], ctx_src, index, prog, by)
        (outdir / f'{slug}.js').write_text(
            'window.RS_DOSSIER=window.RS_DOSSIER||{};window.RS_DOSSIER[' + json.dumps(slug) + ']='
            + json.dumps(scrub(detail), ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
    known_slugs = set(by.values())
    unmatched = [s for s, r in index.items() if r['s'] == 'done' and not r.get('fz') and not any(k in known for k in (r['hud'], r['lih'], r['ct'], r['ct'] and 'CA-LIHTC-' + r['ct']) if k)]
    meta = {'built': dt.datetime.now().strftime('%Y-%m-%d %H:%M'), 'queued': len(index), 'done': n_done,
            'unmatched': len(unmatched), 'state': 'CA',
            'note': 'Research dossiers written by an agent from public sources, one per California Year 15 property; every fact cites a source and inferences are labelled; not reviewed by a person.'}
    (ROOT / 'screener' / 'dossiers.js').write_text(
        'window.RS_DOSSIERS=' + json.dumps(scrub({'meta': meta, 'by': by, 'D': index}), ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf-8')
    print(f'queued {len(index)}  done {n_done}  detail files {n_done}  attached by address and name {by_coord}  unmatched to the screener lists {len(unmatched)}')
    for s in unmatched[:40]:
        r = index[s]
        print(f'  unmatched: {s}  hud={r["hud"]} lih={r["lih"]} ctcac={r["ct"]}')
    for pr in problems:
        print('  problem:', pr)
    size = sum(f.stat().st_size for f in outdir.glob('*.js'))
    print(f'index {(ROOT / "screener" / "dossiers.js").stat().st_size // 1024} KB, details {size // 1024} KB total')
    return 0


if __name__ == '__main__':
    sys.exit(main())
