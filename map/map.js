/* HAPster (index.html at the site root): the one public map. Every located HUD multifamily property and every LIHTC project,
   with current HUD contract rents as % of FY2027 FMR and SAFMR. It replaced the separate contract rent map on 2026-12-01.
   Data (public HUD data): screener/hud_all.js, screener/lihtc.js, screener/zones.js, screener/safmr.js, map/rents.js,
   and map/detail/<ST>.js (contracts, contacts, FHA loans, LIHTC records; loaded when a property in that state is opened). */
(function () {
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ESC[c]);
const ok = v => v != null && v !== '' && isFinite(v);
const int = v => !ok(v) ? '–' : Math.round(v).toLocaleString('en-US');
const mi = v => !ok(v) ? '–' : v < 10 ? v.toFixed(1) : Math.round(v).toString();
const titleCase = s => s && s === s.toUpperCase() ? s.toLowerCase().replace(/(^|[\s-])\w/g, c => c.toUpperCase()) : s;
const plural = (n, one, many = one + 's') => `${n.toLocaleString()} ${n === 1 ? one : many}`;
const stName = Object.fromEntries(window.RS_STATES || []);
const today = new Date().toISOString().slice(0, 10);
const addYears = n => { const d = new Date(); d.setFullYear(d.getFullYear() + n); return d.toISOString().slice(0, 10); };

/* ---------- 2027 QCT / DDA membership (zones.js): 1 = QCT, 2 = DDA ---------- */
const ZN = window.RS_ZONES || null, ZQ = new Set(ZN ? ZN.qct : []), ZD = new Set(ZN ? ZN.dda : []);
const zoneOf = id => (ZQ.has(id) ? 1 : 0) | (ZD.has(id) ? 2 : 0);
const zoneTxt = z => [z & 1 ? 'QCT' : '', z & 2 ? 'DDA' : ''].filter(Boolean).join(', ');
const ZONEF = { qct: z => z & 1, dda: z => z & 2, either: z => z > 0, both: z => z === 3, neither: z => !z };

/* ---------- data ---------- */
const loadJs = (src, key) => new Promise((res, rej) => {
  if (window[key]) return res(window[key]);
  const el = document.createElement('script'); el.src = src;
  el.onload = () => (window[key] ? res(window[key]) : rej(new Error('empty'))); el.onerror = rej; document.head.appendChild(el);
});
// Paths are relative to index.html at the site root (never '../'), so the map also works when another site proxies the folder.
// safmr.js is optional: without it the map works and the SAFMR columns and panel section are left out.
Promise.all([loadJs('screener/hud_all.js?v=2', 'RS_HUD'), loadJs('screener/lihtc.js?v=1', 'RS_LIHTC'),
  loadJs('screener/safmr.js?v=2', 'RS_SAFMR').catch(() => null), loadJs('map/rents.js?v=1', 'HAP_RENTS').catch(() => null),
  loadJs('map/mtsp.js?v=1', 'HAP_MTSP').catch(() => null), loadJs('map/reac.js?v=1', 'HAP_REAC').catch(() => null),
  // Beta layers (built by the overnight Codex jobs, 2026-12-01): each is optional, so a missing file costs only its feature.
  loadJs('map/oz.js?v=1', 'HAP_OZ').catch(() => null), loadJs('map/flood.js?v=1', 'HAP_FLOOD').catch(() => null),
  loadJs('map/fha_terminations.js?v=1', 'HAP_FHA_TERM').catch(() => null), loadJs('map/usda.js?v=1', 'HAP_USDA').catch(() => null),
  loadJs('screener/dossiers.js?v=1', 'RS_DOSSIERS').catch(() => null)])
  .then(([h, l, f, r, m, rc, oz, fl, tm, us, ds]) => { start(h, l, f, r, m, rc, oz, fl, tm, us, ds); $('#loading').remove(); })
  .catch(() => { $('#loading div').innerHTML = 'The HUD and LIHTC files did not load.<small>Check the connection and reload the page.</small>'; });

function start(HUD, LIH, SAF, RENT, MT, REAC, OZ, FLOOD, TERM, USDA, DOSS) {
  // HUD physical inspection scores (REAC, NSPIRE since October 2023): map/reac.js, tools/build_reac.py. Latest first.
  const reacOf = e => (REAC && e.id && REAC.R[e.id]) || null;
  const reacLatest = e => { const r = reacOf(e); return r ? r[0] : null; };
  const reacScore = e => { const r = reacLatest(e); return r ? r[0] : null; };
  const reacStd = d => d && d >= (REAC ? REAC.meta.nspire_from : '2023-10-01') ? 'NSPIRE' : 'UPCS';
  const LETTER = { a: 'no health-and-safety deficiencies', b: 'health-and-safety deficiencies', c: 'at least one life-threatening deficiency' };
  const reacCls = s => s == null ? '' : s < 60 ? 'rc-bad' : s < 80 ? 'rc-mid' : 'rc-good';
  const reacHtml = e => { const r = reacLatest(e); return r ? `<span class="rc ${reacCls(r[0])}" title="${esc(reacStd(r[2]))} inspection released ${esc(r[2] || '?')}${r[1] ? ', ' + LETTER[r[1]] : ''}">${r[0]}${r[1]}</span> <span class="muted">${r[2] ? r[2].slice(0, 4) : ''}</span>` : '–'; };
  /* ---------- deal dossiers (screener/dossiers.js, tools/build_dossiers.py): the public extract of the California Year 15
     research dossiers, keyed by HUD property id, HUD LIHTC id or CTCAC number. The index says whether a place has one; the
     detail (screener/dossiers/<slug>.js) loads when its Building tab opens. ---------- */
  const DOSSP = {};
  // The way into the full breakdown, under the panel's title on every tab: a property with a research dossier gets the button;
  // one still in the Year 15 queue says so.
  const dosCta = e => { const d = dosRec(e); if (!d) return ''; return d.s === 'done' ? `<p class="dos-cta"><a class="btn small on" href="screener/property.html#${encodeURIComponent(d.slug)}" data-sheet="${esc(d.slug)}">See the full breakdown ›</a><span class="muted">research dossier ${vHtml(d.v)}</span></p>` : `<p class="dos-cta muted">California Year 15 set · research dossier ${d.s === 'working' ? 'being written now' : 'not written yet'}</p>`; };
  const dosRec = e => { if (!DOSS || !e || e.pin) return null; const s = (e.id && DOSS.by[e.id]) || (e.lihId && DOSS.by[e.lihId]) || null; return s ? Object.assign({ slug: s }, DOSS.D[s]) : null; };
  const dosDetail = s => (window.RS_DOSSIER || {})[s] || null;
  const loadDossier = s => DOSSP[s] || (DOSSP[s] = new Promise((res, rej) => {
    if (dosDetail(s)) return res(dosDetail(s));
    const el = document.createElement('script'); el.src = `screener/dossiers/${s}.js?v=1`;
    el.onload = () => (dosDetail(s) ? res(dosDetail(s)) : rej(new Error('empty'))); el.onerror = rej; document.head.appendChild(el);
  }).catch(() => null));
  const VCLS = { traded: 'rc-bad', 'in motion': 'rc-mid', quiet: 'rc-good' };
  const vHtml = v => v ? `<span class="rc ${VCLS[v] || ''}">${esc(v)}</span>` : '';
  const dosTxt = e => { const d = dosRec(e); return d ? (d.v || d.s) : null; };
  const dosHtml = e => { const d = dosRec(e); return !d ? '–' : d.v ? vHtml(d.v) : `<span class="muted">${esc(d.s === 'working' ? 'being written' : d.s)}</span>`; };
  const dosMoney = v => !ok(v) ? '–' : (v < 0 ? '−$' : '$') + Math.abs(Math.round(v)).toLocaleString('en-US');
  /* ---------- place layers: Opportunity Zones (map/oz.js) and FEMA flood zones (map/flood.js), by HUD id, else LIHTC id ---------- */
  // OZ: hud[id] / lihtc[id] = 2010 tract GEOID (an array when a LIHTC id spans tracts); absent = tested, not in a zone.
  const ozTract = e => OZ && !e.pin ? ((e.id && OZ.hud[e.id]) || (e.lihId && OZ.lihtc[e.lihId]) || null) : null;
  const ozTxt = e => !OZ || e.pin ? '–' : ozTract(e) ? 'Yes' : 'No';
  // FLOOD: hud[id] / lihtc[id] = [zone, SFHA 0/1]; null = FEMA returned no feature; a list of pairs = a point on a boundary.
  const floodRaw = e => { if (!FLOOD || e.pin) return undefined; let v = e.id ? FLOOD.hud[e.id] : undefined; if (v === undefined && e.lihId) v = FLOOD.lihtc[e.lihId]; return v; };
  const floodOf = e => { const v = floodRaw(e); if (v == null) return v; if (Array.isArray(v[0])) { const s = v.find(x => x && x[1]) || v[0]; return { zone: s[0], sfha: !!s[1], mixed: true }; } return { zone: v[0], sfha: !!v[1], mixed: false }; };
  const floodHtml = e => { const f = floodOf(e); return f === undefined ? '–' : f === null ? '<span class="muted">none</span>' : `<span class="${f.sfha ? 'rc rc-bad' : ''}" title="${f.sfha ? 'Special Flood Hazard Area: 1% annual chance, flood insurance required on federally backed loans' : 'Outside the Special Flood Hazard Area'}${f.mixed ? '; this point touches more than one zone' : ''}">${esc(f.zone)}</span>`; };
  /* ---------- HUD-insured mortgages that ended since 2018 (map/fha_terminations.js): R[hud id] = [[fha, date, category, HUD type, claim, match]] ---------- */
  const termOf = e => (TERM && e.id && TERM.R[e.id]) || null;
  const termLatest = e => { const r = termOf(e); return r ? r.reduce((m, x) => x[1] > m ? x[1] : m, '') : null; };
  const TERMT = { prepayment: 'Prepaid', refinance: 'Prepaid, refinanced', maturity: 'Matured', claim: 'HUD claim', other: 'Other' };
  const yearsAgo = n => { const d = new Date(); d.setFullYear(d.getFullYear() - n); return d.toISOString().slice(0, 10); };
  /* ---------- USDA Rural Development 515 / 538 (map/usda.js): P rows carry [HUD matches], [LIHTC matches] as [id, tier] ---------- */
  const USDA_H = new Map(), USDA_L = new Map();
  if (USDA) for (const p of USDA.P) { for (const [id, t] of p[14]) { if (!USDA_H.has(id)) USDA_H.set(id, []); USDA_H.get(id).push([p, t]); } for (const [id, t] of p[15]) { if (!USDA_L.has(id)) USDA_L.set(id, []); USDA_L.get(id).push([p, t]); } }
  const TIER_RANK = { high: 0, medium: 1, low: 2 };
  const usdaOf = e => { if (!USDA || e.pin) return null; const seen = new Set(), out = []; for (const [p, t] of [...((e.id && USDA_H.get(e.id)) || []), ...((e.lihId && USDA_L.get(e.lihId)) || [])]) if (!seen.has(p[0])) { seen.add(p[0]); out.push([p, t]); } return out.length ? out.sort((a, b) => TIER_RANK[a[1]] - TIER_RANK[b[1]]) : null; };
  /* ---------- Small Area FMRs by ZIP (safmr.js): Z[zip] = [area index, FY27 0-4BR, FY26 0-4BR] ---------- */
  const SZ = SAF ? SAF.Z : {}, SA = SAF ? SAF.A : [], BRS = ['0BR', '1BR', '2BR', '3BR', '4BR'];
  const zip5 = z => { if (typeof z === 'number') return String(z).padStart(5, '0'); const m = String(z || '').trim().match(/^\d{5}/); return m ? m[0] : null; };
  const safRow = e => (e && !e.pin && zip5(e.zip) && SZ[zip5(e.zip)]) || null;
  const saf27 = (e, b) => { const r = safRow(e); return r ? r[1 + b] : null; };
  const x150 = v => ok(v) ? v * 1.5 : null;
  // FY27 area FMR for the ZIP's HUD area. HUD prices 5+ bedrooms off the 4BR figure (+15% per extra bedroom).
  const bigBr = (arr, b) => !arr ? null : b <= 4 ? arr[b] : ok(arr[4]) ? arr[4] * (1 + 0.15 * (b - 4)) : null;
  const fmrAt = (e, b) => { const r = safRow(e); return r ? bigBr(SAF.AF && SAF.AF[r[0]], b) : null; };
  const safAt = (e, b) => { const r = safRow(e); return r ? bigBr(r.slice(1, 6), b) : null; };
  const pct = v => !ok(v) ? '–' : Math.round(v * 100) + '%';
  /* ---------- current HUD contract rents (rents.js): R[hud id] = [[bedrooms, units, gross rent, estimate], ...] ---------- */
  const RT = RENT ? RENT.R : {};
  // Unit-weighted gross rent over unit-weighted FMR (or SAFMR) for the bedroom mix: one number per building.
  function rentPct(e, at) {
    const rows = e.id && RT[e.id]; if (!rows) return null;
    let g = 0, f = 0;
    for (const [b, u, gross] of rows) { const m = at(e, b); if (ok(m) && ok(gross)) { g += u * gross; f += u * m; } }
    return f ? g / f : null;
  }
  const pctF = e => (e._pf === undefined ? (e._pf = rentPct(e, fmrAt)) : e._pf);
  const pctS = e => (e._ps === undefined ? (e._ps = rentPct(e, safAt)) : e._ps);
  /* ---------- LIHTC 60% AMI max gross rent by HUD area (mtsp.js, aligned to safmr.js areas) ---------- */
  // HERA Special limits apply to projects placed in service by 2008 in the areas HUD names; HC holds the few
  // areas whose HERA limits differ by county.
  const heraOk = e => !!(e.lih && e.lih[7] && e.lih[7] <= 2008);
  const ctyKey = e => e.st + '|' + String(e.county || '').toLowerCase().replace(/\s+(county|parish|borough|census area|municipio)$/, '');
  function m60Row(e) {
    const r = MT && safRow(e); if (!r || !MT.M[r[0]]) return null;
    return { reg: MT.M[r[0]], hera: (e.county && MT.HC[ctyKey(e)]) || MT.H[r[0]] || null };
  }
  const m60Arr = e => { const m = m60Row(e); if (!m) return null; return m.hera && heraOk(e) ? m.reg.map((v, i) => Math.max(v, m.hera[i])) : m.reg; };
  const m60At = (e, b) => { const a = m60Arr(e); return !a ? null : b <= 5 ? a[b] : a[5] * (1 + 0.15 * (b - 5)); };
  const pctM = e => (e._pm === undefined ? (e._pm = rentPct(e, m60At)) : e._pm);
  const MFY = MT ? MT.meta.fy : '';
  const usd = v => !ok(v) ? '–' : '$' + Math.round(v).toLocaleString('en-US');
  // One entry per place, keyed by HUD property id (LIHTC-only projects: "L:" + LIHTC id). A LIHTC project matched to a
  // HUD property is the same entry as that property.
  const ENT = new Map();
  for (const h of HUD.P) ENT.set(h[0], { key: h[0], id: h[0], hud: true, lih: null, h, name: titleCase(h[3]) || `HUD ${h[0]}`, addr: h[4], city: titleCase(h[5]), st: h[6], zip: h[7],
    county: titleCase(h[8]), lat: h[1], lon: h[2], units: h[9] ?? h[10], owner: h[11], mgmt: h[12], zone: h[19], approx: h[13], spon: h[20] ?? -1 });
  for (const q of LIH.P) {
    let e = q[9] && ENT.get(q[9]);
    if (!e) { e = { key: q[9] || 'L:' + (q[14] || `${q[0]},${q[1]}`), id: q[9] || null, hud: !!q[9], lih: null, h: null, name: titleCase(q[2]) || 'LIHTC project', addr: q[12],
      city: titleCase(q[3]), st: q[4], zip: q[13], lat: q[0], lon: q[1], units: q[5], zone: q[11], approx: q[10] }; ENT.set(e.key, e); }
    e.lih = q; e.lihId = q[14]; q._e = e;
  }
  const ALL = [...ENT.values()].filter(e => e.lat != null);
  // Owner groups (likely sponsors): HUD owner entities sharing an organization's email domain, else a mailing address
  const SP = HUD.sp || [], SP_N = new Map(), SP_TEXT = new Map();
  for (const e of ALL) {
    if (e.spon == null || e.spon < 0) e.spon = -1;
    else { SP_N.set(e.spon, (SP_N.get(e.spon) || 0) + 1); SP_TEXT.set(e.spon, (SP_TEXT.get(e.spon) || SP[e.spon].toLowerCase()) + ' | ' + (e.owner || '').toLowerCase()); }
    e.hay = [e.name, e.addr, e.city, e.st, stName[e.st], e.zip, e.county, e.id, e.lihId, e.owner, e.mgmt, e.spon >= 0 ? SP[e.spon] : ''].filter(Boolean).join(' ').toLowerCase();
    e.lname = (e.name || '').toLowerCase();
  }
  const sponLabel = i => i == null || i < 0 ? '' : SP[i];
  // Cities: how many places each holds and where its located places centre, for "Center on <city>" search results
  const CITY = new Map();
  for (const e of ALL) {
    if (!e.city) continue;
    const k = e.city.toUpperCase() + '|' + (e.st || '');
    let c = CITY.get(k); if (!c) { c = { name: e.city, st: e.st, n: 0, lat: 0, lon: 0, m: 0 }; CITY.set(k, c); }
    c.n++; if (!e.approx) { c.lat += e.lat; c.lon += e.lon; c.m++; }
  }
  function cityMatches(q) {
    let t = q.trim().toUpperCase().replace(/[.,]+/g, ' ').replace(/\s+/g, ' '), st = null;
    const m = t.match(/^(.*\S)\s+([A-Z]{2})$/);
    if (m && stName[m[2]]) { t = m[1]; st = m[2]; }
    if (t.length < 3) return [];
    const res = [];
    for (const [k, c] of CITY) { const [name, s2] = k.split('|'); if ((st && s2 !== st) || !name.startsWith(t) || !c.m) continue; res.push([c, name === t ? 0 : 1]); }
    return res.sort((a, b) => a[1] - b[1] || b[0].n - a[0].n).slice(0, 2).map(r => r[0]);
  }
  const lihTxt = q => !q ? '–' : [q[7] ? `PIS ${q[7]}` : 'LIHTC', q[8] >= 0 ? LIH.cr[q[8]] : ''].filter(Boolean).join(' · ');
  const kindTxt = e => [e.hud && 'HUD', e.lih && 'LIHTC'].filter(Boolean).join(' + ');
  const kindBadges = e => (e.hud ? '<span class="b hud">HUD</span>' : '') + (e.lih ? '<span class="b lih">LIHTC</span>' : '') + (e.pin ? '<span class="b pin">Pin</span>' : '');
  const contractTxt = e => { const h = e.h; if (h) return h[15] ? (h[14] || 'Active') : 'No active contract'; return e.hud ? 'Not located in HUD files' : 'LIHTC only'; };
  const R_EARTH = 3958.8, rad = Math.PI / 180;
  const dist = (a, b) => {
    const dp = (b.lat - a.lat) * rad, dl = (b.lon - a.lon) * rad;
    const h = Math.sin(dp / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dl / 2) ** 2;
    return 2 * R_EARTH * Math.asin(Math.sqrt(h));
  };

  /* ---------- state ---------- */
  const DEF = () => ({ stf: '', county: '', zone: '', type: 'any', minUnits: '', pisMin: '', pisMax: '', activeOnly: false, exp: '', cur: '', spon: -1,
    pfMin: '', pfMax: '', psMin: '', psMax: '', y15Max: '', reacMin: '', reacMax: '', oz: '', flood: '', term: '' });
  // LIHTC Year 15: the end of the compliance period, placed-in-service year + 14 (the convention the classic map used).
  const y15At = e => (e.lih && e.lih[7]) ? e.lih[7] + 14 : null;
  const S = Object.assign(DEF(), { radius: 5, ctr: null, view: 'near', sel: null, selE: null, limit: 300, br: 2, sort: { near: { i: 'd', d: 1 }, view: { i: 'name', d: 1 } } });
  // Map layers are not filters: "Reset all" leaves them alone, but a layer that is off also leaves the lists.
  const MAPOPT = { hud: true, lih: true, qct: false, dda: false };
  const TYPEF = { any: () => true, hud: e => e.hud, lih: e => !!e.lih, lihHud: e => e.lih && e.hud, lihOnly: e => e.lih && !e.hud, hudNoLih: e => e.hud && !e.lih };
  const layerOn = e => (e.lih && MAPOPT.lih) || (e.hud && MAPOPT.hud);
  function entOk(e) {
    if (!layerOn(e) || !TYPEF[S.type](e)) return false;
    if (S.spon >= 0 && e.spon !== S.spon) return false;
    if (S.stf && e.st !== S.stf) return false;
    if (S.county && e.county !== S.county) return false;
    if (S.zone && ZN && !ZONEF[S.zone](e.zone || 0)) return false;
    if (ok(S.minUnits) && !(e.units >= +S.minUnits)) return false;
    if (ok(S.pisMin) || ok(S.pisMax)) { const y = e.lih && e.lih[7]; if (!y || (ok(S.pisMin) && y < +S.pisMin) || (ok(S.pisMax) && y > +S.pisMax)) return false; }
    if (S.activeOnly && !(e.h && e.h[15])) return false;
    if (S.exp) { const d = e.h && e.h[17]; if (!d || d > addYears(+S.exp)) return false; }
    if (S.cur) { const d = e.h && e.h[16]; if (!d || d > addYears(+S.cur)) return false; }
    if (ok(S.pfMin) || ok(S.pfMax)) { const v = pctF(e); if (!ok(v) || (ok(S.pfMin) && v * 100 < +S.pfMin) || (ok(S.pfMax) && v * 100 > +S.pfMax)) return false; }
    if (ok(S.psMin) || ok(S.psMax)) { const v = pctS(e); if (!ok(v) || (ok(S.psMin) && v * 100 < +S.psMin) || (ok(S.psMax) && v * 100 > +S.psMax)) return false; }
    if (ok(S.y15Max)) { const y = y15At(e); if (!y || y > +S.y15Max) return false; }
    if (ok(S.reacMin) || ok(S.reacMax)) { const s = reacScore(e); if (!ok(s) || (ok(S.reacMin) && s < +S.reacMin) || (ok(S.reacMax) && s > +S.reacMax)) return false; }
    if (S.oz && OZ) { const t = !!ozTract(e); if (S.oz === '1' ? !t : t) return false; }
    if (S.flood && FLOOD) { const f = floodOf(e); if (S.flood === 'sfha' ? !(f && f.sfha) : f === undefined || (f && f.sfha)) return false; }
    if (S.term && TERM) { const d = termLatest(e); if (!d || d < yearsAgo(+S.term)) return false; }
    return true;
  }

  /* ---------- rows ---------- */
  let NEAR = [], INVIEW = [];
  function nearRows() {
    const c = S.ctr, out = [], bandN = S.radius / 69 + 0.02;
    for (const e of ALL) {
      if (Math.abs(e.lat - c.lat) > bandN || !entOk(e)) continue;
      const d = dist(c, e); if (d <= S.radius) out.push({ e, d });
    }
    return out;
  }
  function viewRows() {
    const b = map.getBounds(), so = b.getSouth(), no = b.getNorth(), we = b.getWest(), ea = b.getEast(), out = [];
    for (const e of ALL) if (e.lat >= so && e.lat <= no && e.lon >= we && e.lon <= ea && entOk(e)) out.push({ e, d: S.ctr ? dist(S.ctr, e) : null });
    return out;
  }
  const C = (k, t, v, o = {}) => ({ k, t, v, ...o });
  const COLS = [
    C('name', 'Property', r => r.e.name, { f: r => `<b>${esc(r.e.name)}</b>` }),
    C('type', 'Type', r => kindTxt(r.e), { f: r => kindBadges(r.e), tip: 'HUD = HUD multifamily property · LIHTC = tax-credit project' }),
    C('city', 'City', r => r.e.city), C('st', 'State', r => r.e.st), C('county', 'County', r => r.e.county),
    C('d', 'Mi', r => r.d, { num: 1, f: r => mi(r.d), tip: 'Straight-line miles from the center of the area' }),
    C('units', 'Units', r => r.e.units, { num: 1, f: r => int(r.e.units), tip: 'Total units (HUD property file, else the LIHTC record)' }),
    ...(REAC ? [
      C('reac', 'REAC score', r => reacScore(r.e), { num: 1, f: r => reacHtml(r.e), tip: "HUD's latest physical inspection score (0-100; NSPIRE standard since October 2023) and its year. a/b/c on older scores: no, some, or life-threatening health-and-safety deficiencies" }),
      C('reacDate', 'Inspected', r => { const x = reacLatest(r.e); return x ? x[2] : null; }, { tip: 'Release date of the latest inspection score' }),
    ] : []),
    ...(SAF ? [
      C('pf', '% FMR', r => pctF(r.e), { num: 1, f: r => pct(pctF(r.e)), tip: "Current HUD contract gross rent (rent + utility allowance) as a % of FY2027 area FMR, unit-weighted across the building's bedroom sizes" }),
      C('ps', '% SAFMR', r => pctS(r.e), { num: 1, f: r => pct(pctS(r.e)), tip: "Current HUD contract gross rent as a % of the FY2027 Small Area FMR for the building's ZIP, unit-weighted across its bedroom sizes" }),
      ...(MT ? [C('pm', '% 60% max', r => pctM(r.e), { num: 1, f: r => pct(pctM(r.e)), tip: `Current HUD contract gross rent as a % of the FY${MFY} LIHTC 60% AMI maximum gross rent (HUD MTSP limits) for the building's HUD area, unit-weighted across its bedroom sizes` })] : []),
      C('saf', 'FY27 SAFMR', r => saf27(r.e, S.br), { num: 1, f: r => usd(saf27(r.e, S.br)), tf: () => `SAFMR ${BRS[S.br]}`, tip: "HUD FY2027 Small Area FMR (gross rent) for the place's ZIP, at the bedroom size picked above the table" }),
      C('saf150', '150% SAFMR', r => x150(saf27(r.e, S.br)), { num: 1, f: r => usd(x150(saf27(r.e, S.br))), tf: () => `150% SAFMR ${BRS[S.br]}`, tip: '150% of the FY2027 SAFMR at the bedroom size picked above the table' }),
    ] : []),
    ...(SAF && MT ? [
      C('m60', '60% max rent', r => m60At(r.e, S.br), { num: 1, f: r => usd(m60At(r.e, S.br)), tf: () => `60% max ${BRS[S.br]}`, tip: `FY${MFY} LIHTC 60% AMI maximum gross rent at the bedroom size picked above the table (HERA Special limits for projects placed in service by 2008 where HUD publishes them)` }),
    ] : []),
    C('lih', 'LIHTC', r => r.e.lih ? r.e.lih[7] : null, { f: r => esc(lihTxt(r.e.lih)), tip: 'Placed-in-service year and credit type (HUD LIHTC database and state award lists)' }),
    C('liu', 'Low-income units', r => r.e.lih ? r.e.lih[6] : null, { num: 1, f: r => int(r.e.lih && r.e.lih[6]) }),
    C('y15', 'LIHTC Year 15', r => y15At(r.e), { num: 1, f: r => y15At(r.e) ?? '–', tip: 'End of the LIHTC compliance period: placed-in-service year + 14' }),
    C('docs', 'HUD contract', r => contractTxt(r.e), { tip: 'Active contract types in HUD\'s Section 8 / multifamily files' }),
    C('next', 'Term ends', r => r.e.h ? r.e.h[16] : null, { tip: 'Earliest current-term expiration among the property\'s active contracts' }),
    C('ov', 'Overall exp.', r => r.e.h ? r.e.h[17] : null, { tip: 'Earliest overall contract expiration, including remaining option terms' }),
    C('cat', 'HUD category', r => r.e.h ? r.e.h[18] : null),
    ...(ZN ? [C('zone', '2027 QCT/DDA', r => zoneTxt(r.e.zone || 0), { tip: 'In a 2027 Qualified Census Tract and/or Difficult Development Area' })] : []),
    ...(FLOOD ? [C('flood', 'Flood zone', r => { const f = floodOf(r.e); return f ? f.zone : f === null ? 'none' : null; }, { f: r => floodHtml(r.e), tip: 'FEMA flood zone at the point. Red = Special Flood Hazard Area (A, AE, AH, AO, V, VE: 1% annual chance); X = outside it; none = no zone mapped' })] : []),
    ...(OZ ? [C('oz', 'Opp. Zone', r => ozTxt(r.e), { tip: 'Inside a Qualified Opportunity Zone census tract (2018 designations, 2010 tract boundaries)' })] : []),
    ...(TERM ? [C('term', 'FHA loan ended', r => termLatest(r.e), { tip: 'Latest HUD-insured mortgage that ended since 2018 (prepaid, refinanced, matured or claimed): a sale or refinance signal' })] : []),
    ...(USDA ? [C('usda', 'USDA RD', r => { const u = usdaOf(r.e); return u ? u.map(x => x[0][9]).filter((v, i, a) => a.indexOf(v) === i).map(v => 'Sec. ' + v).join(', ') : null; }, { tip: 'USDA Rural Development Section 515 (direct) or 538 (guaranteed) loan matched to this place' })] : []),
    ...(DOSS ? [C('dossier', 'Dossier', r => dosTxt(r.e), { f: r => dosHtml(r.e), tip: 'Verdict of the research dossier on this property (California Year 15 LIHTC properties): traded, in motion, quiet or usda; open = not written yet' })] : []),
    C('owner', 'Owner', r => r.e.owner), C('spon', 'Owner group', r => sponLabel(r.e.spon), { tip: 'Likely sponsor: owner entities sharing an email domain or mailing address' }),
    C('mgmt', 'Management agent', r => r.e.mgmt),
    C('id', 'ID', r => r.e.id || r.e.lihId, { tip: 'HUD property ID, else the LIHTC id' }),
  ];
  // Columns shown by default; the rest are one click away under "Columns" and always in the CSV.
  // The 60% maximum shows as dollars by default (Ben, 2026-12-01); the ratio column stays under "Columns".
  const DEF_COLS = ['name', 'type', 'city', 'st', 'd', 'units', 'reac', 'flood', 'pf', 'ps', 'm60', 'saf150', 'ov', 'spon'];
  let SHOWCOL = new Set(DEF_COLS);
  try { const v = JSON.parse(localStorage.getItem('hap.cols') || 'null'); if (Array.isArray(v) && v.length) { SHOWCOL = new Set(['name', ...v]); if (!localStorage.getItem('hap.cols.m60')) { SHOWCOL.delete('pm'); SHOWCOL.add('m60'); localStorage.setItem('hap.cols.m60', '1'); } if (!localStorage.getItem('hap.cols.reac')) { SHOWCOL.add('reac'); localStorage.setItem('hap.cols.reac', '1'); } if (!localStorage.getItem('hap.cols.flood')) { SHOWCOL.add('flood'); localStorage.setItem('hap.cols.flood', '1'); } } } catch (_) { /* private mode */ }
  const visCols = () => COLS.filter(c => SHOWCOL.has(c.k));
  const VIEWS = { near: { rows: () => NEAR, get cols() { return visCols(); } }, view: { rows: () => INVIEW, get cols() { return visCols().filter(c => c.k !== 'd' || S.ctr); } } };
  const ttl = c => c.tf ? c.tf() : c.t;
  const colOf = (V, k) => V.cols.find(c => c.k === k) || COLS.find(c => c.k === k) || V.cols[0];
  const colBtn = $('#colBtn'), colPop = $('#colPop');
  function saveCols() { try { localStorage.setItem('hap.cols', JSON.stringify([...SHOWCOL])); } catch (_) { /* private mode */ } }
  function renderColPop() {
    colPop.innerHTML = COLS.filter(c => c.k !== 'name').map(c => `<label class="chk"><input type="checkbox" value="${c.k}"${SHOWCOL.has(c.k) ? ' checked' : ''}> ${esc(ttl(c))}</label>`).join('') +
      '<div class="colpop-foot"><button class="link" data-cols="def">Back to default columns</button></div>';
  }
  if (colBtn && colPop) {
    colBtn.addEventListener('click', e => { e.stopPropagation(); if (colPop.hidden) renderColPop(); colPop.hidden = !colPop.hidden; colBtn.setAttribute('aria-expanded', String(!colPop.hidden)); });
    colPop.addEventListener('click', e => {
      e.stopPropagation();
      if (e.target.dataset.cols === 'def') { SHOWCOL = new Set(DEF_COLS); saveCols(); renderColPop(); renderTable(); }
    });
    colPop.addEventListener('change', e => { const k = e.target.value; if (e.target.checked) SHOWCOL.add(k); else SHOWCOL.delete(k); saveCols(); renderTable(); });
    document.addEventListener('click', () => { colPop.hidden = true; colBtn.setAttribute('aria-expanded', 'false'); });
  }
  function sorted() {
    const V = VIEWS[S.view], so = S.sort[S.view], col = colOf(V, so.i);
    const empty = x => x == null || x === '' || (typeof x === 'number' && !isFinite(x));
    return V.rows().slice().sort((a, b) => {
      const x = col.v(a), y = col.v(b);
      if (empty(x)) return empty(y) ? 0 : 1;
      if (empty(y)) return -1;
      return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))) * so.d;
    });
  }
  let SHOWN = [];
  const LIST_CAP = 3000;   // past this, an In view list is an alphabet of a whole region, not a list anyone reads
  function renderTable() {
    const V = VIEWS[S.view], so = S.sort[S.view], rows = S.view === 'view' && INVIEW.length > LIST_CAP ? [] : sorted();
    $('#ctbl thead').innerHTML = '<tr>' + V.cols.map(c => `<th data-k="${c.k}" class="${c.num ? 'num' : ''}" title="${esc(c.tip ? c.tip + '. Click to sort' : 'Click to sort')}">${esc(ttl(c))}${so.i === c.k ? `<span class="arr">${so.d > 0 ? ' ▲' : ' ▼'}</span>` : ''}</th>`).join('') + '</tr>';
    SHOWN = rows.slice(0, S.limit);
    $('#ctbl tbody').innerHTML = SHOWN.map((r, i) => `<tr data-i="${i}" data-id="${esc(r.e.key)}"${r.e.key === S.sel ? ' class="sel"' : ''}>` +
      V.cols.map(c => `<td class="${c.num ? 'num' : ''}">${c.f ? c.f(r) : esc(c.v(r) ?? '–')}</td>`).join('') + '</tr>').join('');
    const em = $('#empty');
    em.hidden = rows.length > 0;
    em.innerHTML = S.view === 'near'
      ? (S.ctr ? `<b>Nothing within ${S.radius} miles of the center</b> passes the filters. Widen the radius or <button class="link" data-act="reset">reset the filters</button>.`
        : '<b>No area set.</b> Search for any property, address or ZIP above, or drop a pin, to list everything within the radius.')
      : INVIEW.length > LIST_CAP ? `<b>${INVIEW.length.toLocaleString()} places are in view</b>, too many to list. Zoom the map in to a city or a region, or search a place and use the Nearby tab.`
      : `<b>Nothing in this part of the map</b> passes the filters. Pan or zoom out, or <button class="link" data-act="reset">reset the filters</button>.`;
    $('#more').innerHTML = rows.length > S.limit ? `Showing ${S.limit.toLocaleString()} of ${rows.length.toLocaleString()} rows <button class="btn small" id="moreBtn">Show 300 more</button>` : '';
    renderSummary(rows);
  }
  function renderSummary(rows) {
    if (S.view === 'view' && INVIEW.length > LIST_CAP) rows = INVIEW;
    const nH = rows.filter(r => r.e.hud).length, nL = rows.filter(r => r.e.lih).length, nB = rows.filter(r => r.e.hud && r.e.lih).length;
    const units = rows.reduce((a, r) => a + (ok(r.e.units) ? r.e.units : 0), 0);
    const mix = `${plural(rows.length, 'place')} · ${nH.toLocaleString()} HUD · ${nL.toLocaleString()} LIHTC (${nB.toLocaleString()} at a HUD property)${units ? ` · ${int(units)} units` : ''}`;
    $('#summary').innerHTML = S.view === 'near'
      ? (S.ctr ? `Within ${S.radius} mi of <b>${esc(S.ctr.label)}</b>: ${mix}` : 'Search for any property, address or ZIP, or drop a pin, to list everything within the radius.')
      : `In the part of the map in view: ${mix}`;
  }
  $('#ctbl thead').addEventListener('click', e => {
    const th = e.target.closest('th'); if (!th) return;
    const so = S.sort[S.view];
    if (so.i === th.dataset.k) so.d = -so.d; else { so.i = th.dataset.k; so.d = colOf(VIEWS[S.view], th.dataset.k).num ? -1 : 1; }
    renderTable();
  });
  $('#ctbl tbody').addEventListener('click', e => { const tr = e.target.closest('tr'); if (!tr) return; const en = ENT.get(tr.dataset.id); if (en) selectEnt(en, true); });
  $('#more').addEventListener('click', e => { if (e.target.id === 'moreBtn') { S.limit += 300; renderTable(); } });
  $('#empty').addEventListener('click', e => { if (e.target.dataset.act === 'reset') resetAll(); });

  /* ---------- map ---------- */
  const map = L.map('map', { preferCanvas: true }).setView([39.5, -98.35], 4);
  const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
  const tiles = (svc, attr) => L.tileLayer(`${ESRI}${svc}/MapServer/tile/{z}/{y}/{x}`, { attribution: attr, maxZoom: 19, maxNativeZoom: 16 });
  L.layerGroup([tiles('Canvas/World_Light_Gray_Base', 'Tiles &copy; Esri | HUD Multifamily | HUD LIHTC database'), tiles('Canvas/World_Light_Gray_Reference', '')]).addTo(map);
  map.createPane('reach').style.zIndex = 390;   // radius circle under the dots
  const reachRenderer = L.svg({ pane: 'reach' });
  const dots = L.layerGroup().addTo(map), ring = L.layerGroup().addTo(map);
  const LIHC = '#db2777', HUDC = '#475569';
  const ZONE_STYLE = { qct: { color: '#7c3aed', fillColor: '#7c3aed' }, dda: { color: '#0d9488', fillColor: '#0d9488' } };
  const legend = L.control({ position: 'bottomright' });
  let legendEl = null;
  function renderLegend() {
    if (!legendEl) return;
    legendEl.innerHTML = (MAPOPT.hud ? `<i style="background:${HUDC}"></i>HUD multifamily property<br>` : '') +
      (MAPOPT.lih ? `<i style="background:${LIHC}"></i>LIHTC project, not a HUD property<br><i class="ring"></i>LIHTC at a HUD property<br>` : '') +
      '<i class="approx"></i>Approximate location (ZIP centre)' +
      (MAPOPT.qct ? `<br><i class="sq" style="background:${ZONE_STYLE.qct.color}"></i>2027 QCT` : '') +
      (MAPOPT.dda ? `<br><i class="sq" style="background:${ZONE_STYLE.dda.color}"></i>2027 DDA` : '');
  }
  legend.onAdd = () => { legendEl = L.DomUtil.create('div', 'legend'); renderLegend(); return legendEl; };
  legend.addTo(map);
  const layersCtl = L.control({ position: 'topleft' });
  layersCtl.onAdd = () => {
    const d = L.DomUtil.create('div', 'legend mapopts');
    d.innerHTML = `<b>On the map</b>
      <label class="chk"><input type="checkbox" id="mHud"> HUD properties <i style="background:${HUDC}"></i></label>
      <label class="chk"><input type="checkbox" id="mLih"> LIHTC projects <i style="background:${LIHC}"></i></label>
      <div id="layerNote" class="hint" hidden></div>
      <label class="chk"><input type="checkbox" id="mQct"> 2027 QCTs <i class="sq" style="background:${ZONE_STYLE.qct.color}"></i></label>
      <label class="chk"><input type="checkbox" id="mDda"> 2027 DDAs <i class="sq" style="background:${ZONE_STYLE.dda.color}"></i></label>
      <div id="zoneNote" class="hint" hidden></div>`;
    L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d);
    return d;
  };
  layersCtl.addTo(map);
  $('#mHud').checked = MAPOPT.hud; $('#mLih').checked = MAPOPT.lih;
  $('#mHud').addEventListener('change', e => { MAPOPT.hud = e.target.checked; renderLegend(); refresh(); });
  $('#mLih').addEventListener('change', e => { MAPOPT.lih = e.target.checked; renderLegend(); refresh(); });

  // 2027 QCT / DDA polygons: the main map's file (assets/qct_dda_2027.js), loaded the first time either is turned on.
  map.createPane('zones').style.zIndex = 350;
  const zoneRenderer = L.canvas({ pane: 'zones', padding: 0.5 });
  const zoneLayers = { qct: L.layerGroup(), dda: L.layerGroup() };
  let zonesLoad = null;
  function loadZones() {
    if (!zonesLoad) zonesLoad = new Promise((res, rej) => {
      if (window.QCT_DDA_2027) return res();
      const el = document.createElement('script'); el.src = 'assets/qct_dda_2027.js'; el.onload = res; el.onerror = rej; document.head.appendChild(el);
    }).then(() => {
      for (const k of ['qct', 'dda']) L.geoJSON(window.QCT_DDA_2027[k], { renderer: zoneRenderer, interactive: false, style: { ...ZONE_STYLE[k], weight: 0.6, fillOpacity: 0.16 } }).addTo(zoneLayers[k]);
    }).catch(err => { zonesLoad = null; throw err; });
    return zonesLoad;
  }
  function setZoneLayer(k, on) {
    MAPOPT[k] = on; renderLegend();
    const note = $('#zoneNote');
    if (!on) { map.removeLayer(zoneLayers[k]); if (!MAPOPT.qct && !MAPOPT.dda) note.hidden = true; return; }
    note.hidden = false; note.textContent = 'Loading the 2027 QCT / DDA map…';
    loadZones().then(() => { if (MAPOPT[k]) zoneLayers[k].addTo(map); note.textContent = 'HUD 2027 designations. Filter by them with "2027 QCT / DDA" in the sidebar.'; })
      .catch(() => { note.textContent = 'Could not load the QCT / DDA map. Try again.'; MAPOPT[k] = false; $(k === 'qct' ? '#mQct' : '#mDda').checked = false; renderLegend(); });
  }
  $('#mQct').addEventListener('change', e => setZoneLayer('qct', e.target.checked));
  $('#mDda').addEventListener('change', e => setZoneLayer('dda', e.target.checked));

  // Dots are drawn for the part of the map in view. Past the cap, every k-th place is drawn so the national view still shows the pattern.
  const CAP = 20000;
  function tip(e) {
    const q = e.lih, h = e.h;
    let t = `<b>${esc(e.name)}</b> · ${esc([e.city, e.st].filter(Boolean).join(', '))}`;
    if (h) t += `<br>HUD ${esc(h[15] ? (h[14] || 'active contract') : 'no active contract')}${e.units != null ? ` · ${int(e.units)} units` : ''}${h[17] ? ` · overall exp. ${esc(h[17])}` : ''}`;
    if (q) t += `<br>LIHTC${q[6] ? ` · ${int(q[6])}${q[5] ? ` of ${int(q[5])}` : ''} units low-income` : q[5] ? ` · ${int(q[5])} units` : ''}${q[7] ? ` · placed in service ${q[7]}` : ''}${q[8] >= 0 ? ` · ${esc(LIH.cr[q[8]])}` : ''}`;
    if (e.zone) t += `<br>2027 ${zoneTxt(e.zone)}`;
    if (e.approx) t += '<br><i>Location approximate (ZIP centre)</i>';
    return t + '<br><i>Click for details</i>';
  }
  function drawDots() {
    dots.clearLayers();
    const note = $('#layerNote');
    if (!MAPOPT.hud && !MAPOPT.lih) { note.hidden = false; note.textContent = 'Both layers are off.'; return; }
    const b = map.getBounds().pad(0.15), so = b.getSouth(), no = b.getNorth(), we = b.getWest(), ea = b.getEast();
    const vis = [];
    for (const e of ALL) if (e.lat >= so && e.lat <= no && e.lon >= we && e.lon <= ea && entOk(e)) vis.push(e);
    const step = Math.max(1, Math.ceil(vis.length / CAP));
    // Zoomed out, the dots shrink so the national view reads as a pattern instead of a wall of rings.
    const z = map.getZoom(), k = z <= 5 ? 0.55 : z <= 8 ? 0.75 : 1;
    let nH = 0, nL = 0;
    for (let i = 0; i < vis.length; i += step) {
      const e = vis[i], asLih = e.lih && MAPOPT.lih;
      const m = asLih && e.hud ? L.circleMarker([e.lat, e.lon], { radius: 7 * k, weight: 2 * k, color: LIHC, fillColor: HUDC, fillOpacity: e.approx ? 0.3 : 0.7 })
        : asLih ? L.circleMarker([e.lat, e.lon], { radius: 4 * k, weight: k, color: '#fff', fillColor: LIHC, fillOpacity: e.approx ? 0.45 : 0.85 })
        : L.circleMarker([e.lat, e.lon], { radius: 3.5 * k, weight: 0.8 * k, color: '#fff', fillColor: HUDC, fillOpacity: e.approx ? 0.4 : 0.85 });
      if (e.key === S.sel) m.setStyle({ color: '#111', weight: 3, radius: 8 });
      m.bindTooltip(() => tip(e));
      m.on('click', () => selectEnt(e, false));
      dots.addLayer(m);
      if (e.hud) nH++; if (e.lih) nL++;
    }
    note.hidden = false;
    note.textContent = step > 1 ? `${vis.length.toLocaleString()} places in view; drawing 1 in ${step}. Zoom in to see them all.`
      : `In view: ${vis.filter(e => e.hud).length.toLocaleString()} HUD properties, ${vis.filter(e => e.lih).length.toLocaleString()} LIHTC projects (ringed when at a HUD property).`;
  }
  function drawRing() {
    ring.clearLayers();
    const c = S.ctr;
    if (!c) return;
    L.circle([c.lat, c.lon], { renderer: reachRenderer, radius: S.radius * 1609.344, color: '#1f4e99', weight: 1.5, dashArray: '6 6', fillColor: '#1f4e99', fillOpacity: 0.05, interactive: false }).addTo(ring);
    L.circleMarker([c.lat, c.lon], { renderer: reachRenderer, radius: 5, color: '#1f4e99', weight: 2.5, fillColor: '#fff', fillOpacity: 1, interactive: false }).addTo(ring);
  }
  let moveT;
  map.on('moveend', () => { clearTimeout(moveT); moveT = setTimeout(() => { drawDots(); if (S.view === 'view') { INVIEW = viewRows(); S.limit = 300; renderTable(); } }, 80); });

  /* ---------- selection and detail ---------- */
  function selectEnt(e, fromTable) {
    S.sel = e.key; S.selE = e;
    writeHash();
    $$('#ctbl tbody tr').forEach(tr => tr.classList.toggle('sel', tr.dataset.id === e.key));
    if (!fromTable) { const tr = $$('#ctbl tbody tr').find(tr => tr.dataset.id === e.key); if (tr) tr.scrollIntoView({ block: 'nearest' }); }
    renderDetail(e);
    $('.detail-scroll').scrollTop = 0;
    // Frame the place and the radius circle, keeping clear of the detail panel that covers the map's right side.
    // The panel has its own column on desktop, so the map needs no padding for it; on phones it overlays the map.
    const padR = (innerWidth > 900 ? 0 : Math.min($('#detail').offsetWidth, $('#map').offsetWidth * 0.7)) + 20, pts = [[e.lat, e.lon]];
    if (S.ctr) { const c = L.latLng(S.ctr.lat, S.ctr.lon).toBounds(S.radius * 1609.344 * 2); pts.push(c.getSouthWest(), c.getNorthEast()); }
    map.fitBounds(L.latLngBounds(pts), { paddingTopLeft: [20, 20], paddingBottomRight: [padR, 20], maxZoom: 15 });
    drawDots();
  }
  /* ---------- detail panel ---------- */
  // Per-state detail (contracts with every rent line, contacts, FHA loans, LIHTC records), loaded on first use.
  const DET = {}, DETFAIL = new Set();
  const detOf = e => (e.hud && e.st && window.HAP_DETAIL && window.HAP_DETAIL[e.st]) ? (window.HAP_DETAIL[e.st][e.id] || { c: [], f: [], l: [] }) : null;
  function detailFor(st) {
    if (!DET[st]) DET[st] = new Promise(res => {
      const el = document.createElement('script'); el.src = `map/detail/${encodeURIComponent(st)}.js?v=2`;
      el.onload = () => res(true); el.onerror = () => { DETFAIL.add(st); res(false); };
      document.head.appendChild(el);
    });
    return DET[st];
  }
  const BRL = b => b === 0 ? 'Studio' : `${b} BR`;
  const sec = (title, body, open) => `<details class="sec"${open ? ' open' : ''}><summary>${title}</summary><div class="sec-body">${body}</div></details>`;
  const BASIS_SHORT = { V: 'Verified', R: 'Reported', E: 'Estimate', U: 'Unavailable' };
  const basisBadge = b => `<span class="b ${esc(b || 'U')}">${BASIS_SHORT[b] || 'Unknown'}</span>`;
  // A row of facts; empty values print as "Unknown" in grey, the way the classic card did.
  const kvRows = pairs => `<dl class="kv ckv">${pairs.filter(Boolean).map(([k, v]) => `<dt>${k}</dt><dd>${v == null || v === '' ? '<span class="muted">Unknown</span>' : v}</dd>`).join('')}</dl>`;
  // One contract, the way the classic contract rent map showed it: the facts as a grid, then every rent line by bedroom
  // with its basis and source. Detail row: see tools/build_map_detail.py.
  function contractCard(c) {
    const [no, doc, prog, status, units, eff, curExp, ovExp, ropt, pctFmr, lines, term, rstat, rtype, rexp, rfinal, signed, maxUnits] = c;
    const old = /^Old/.test(status || '');
    const head = `<div class="contract-head"><b>${esc(no)}</b>${doc ? `<span class="b out">${esc(doc)}</span>` : ''}` +
      `<span>${esc(prog || 'Program unknown')}</span><span class="${status && status !== 'Active' ? 'flag' : ''}">${esc(status || 'Status unknown')}</span></div>` +
      (old ? '<p class="note flag">In HUD\'s rent/UA file but not in HUD\'s active Section 8 contract list: no type, program, status or dates. Most likely a predecessor contract replaced by a renewal; its rents may be years old.</p>' : '');
    const facts = kvRows([
      ['Contract assisted units', units != null ? int(units) + (maxUnits != null && maxUnits !== units ? ` <span class="muted">(max ${int(maxUnits)})</span>` : '') : null],
      ['HUD gross rent / FMR', ok(pctFmr) ? `${(+pctFmr).toFixed(2)}%` : null],
      ['Contract-term effective date', esc(eff || '')],
      ['Current term expiration', esc(curExp || '')],
      ['Overall expiration', esc(ovExp || '')],
      ['Term (months)', ok(term) ? int(term) : null],
      ['Renewal option', esc(ropt || '')],
      ['Renewal status / type', esc([rstat, rtype].filter(Boolean).join(' · '))],
      ['Renewal expiration', esc(rexp || '')],
      ['Renewal rents final', esc(rfinal || '')],
      ['Renewal owner-signature date', esc(signed || '')],
    ]);
    let t = '';
    if (lines && lines.length) {
      t = '<div class="scrollx"><table class="mini crent"><thead><tr><th class="num">Units</th><th class="num">Contract rent</th><th class="num">UA</th><th class="num">Gross</th><th>Basis</th><th>Source</th></tr></thead><tbody>';
      let lastBed = null;
      for (const [b, u, r, ua, g, basis, src] of lines) {
        if (b !== lastBed) { lastBed = b; t += `<tr class="bedrow"><td colspan="6"><b>${BRL(b)}</b></td></tr>`; }
        t += `<tr><td class="num">${int(u)}</td><td class="num">${ok(r) ? usd(r) : basis === 'E' ? '<span class="muted" title="Utility allowance unknown, so contract rent is not estimated">n/a</span>' : '–'}</td>` +
          `<td class="num">${ok(ua) ? usd(ua) : '<span class="muted">unknown</span>'}</td><td class="num">${ok(g) ? usd(g) + (basis === 'E' ? ' <span class="est">est.</span>' : '') : '–'}</td>` +
          `<td>${basisBadge(basis)}</td><td class="srccell">${esc(src || '')}</td></tr>`;
      }
      t += '</tbody></table></div>';
    } else t = '<p class="note">No bedroom-level rent or unit data for this contract in the source files.</p>';
    return `<div class="contract">${head}${facts}${t}</div>`;
  }
  const bedLine = (lbl, f) => `<tr><td>${lbl}</td>${BRS.map((_, i) => `<td class="num">${f(i)}</td>`).join('')}</tr>`;
  const bedHead = `<thead><tr><th></th>${BRS.map(b => `<th class="num">${b}</th>`).join('')}</tr></thead>`;
  const m60Note = e => { const m = m60Row(e); if (!m) return ''; return ` LIHTC 60% max: FY${MFY} HUD MTSP limits, 30% of the 60% AMI income limit at 1.5 persons per bedroom; a gross rent cap (tenant rent plus utility allowance)${m.hera && heraOk(e) ? '; HERA Special limits used (placed in service by 2008)' : ''}.`; };
  function rentsHtml(e) {
    if (!SAF) return '';
    const rows = e.id && RT[e.id], sr = safRow(e), z = zip5(e.zip);
    if (!sr) return z ? `<p class="hint">HUD publishes no FMR or SAFMR for ZIP ${esc(z)}.</p>` : '';
    const area = SA[sr[0]] || '';
    if (rows && rows.length) {
      let U = 0, G = 0, F = 0, Sm = 0, Um = 0, Gm = 0, Mm = 0, anyEst = false;
      const body = rows.map(([b, u, g, est]) => {
        const f = fmrAt(e, b), sm = safAt(e, b); anyEst = anyEst || !!est;
        if (ok(f) && ok(sm)) { U += u; G += u * g; F += u * f; Sm += u * sm; }
        const m6 = m60At(e, b); if (ok(m6) && ok(g)) { Um += u; Gm += u * g; Mm += u * m6; }
        return `<tr><td>${BRL(b)}</td><td class="num">${int(u)}</td><td class="num">${usd(g)}${est ? '<sup class="est" title="HUD estimate: no reported rent">e</sup>' : ''}</td>` +
          `<td class="num">${pct(ok(f) ? g / f : null)}</td><td class="num">${pct(ok(sm) ? g / sm : null)}</td>${MT ? `<td class="num">${usd(m6)}</td>` : ''}<td class="num">${usd(x150(sm))}</td></tr>`;
      }).join('');
      const tot = rows.length > 1 && U ? `<tr class="tot"><td>All</td><td class="num">${int(U)}</td><td class="num">${usd(G / U)}</td><td class="num">${pct(G / F)}</td><td class="num">${pct(G / Sm)}</td>${MT ? `<td class="num">${Um ? usd(Mm / Um) : '–'}</td>` : ''}<td></td></tr>` : '';
      return `<h3>Rents vs. FMR</h3><table class="mini rentvs"><thead><tr><th></th><th class="num">Units</th><th class="num">Gross</th><th class="num">% FMR</th><th class="num">% SAFMR</th>${MT ? '<th class="num" title="LIHTC 60% AMI maximum gross rent (HUD MTSP limits) for this bedroom size">60% max</th>' : ''}<th class="num">150% SAFMR</th></tr></thead><tbody>${body}${tot}</tbody></table>` +
        `<p class="hint">Current HUD contract rent + utility allowance${RENT && RENT.meta.rent_file ? ` (HUD rent file, ${esc(RENT.meta.rent_file)})` : ''}${anyEst ? '; <sup class="est">e</sup> = HUD estimate' : ''}. FMR area: ${esc(area)}. SAFMR: ZIP ${esc(z)}.${m60Note(e)}</p>`;
    }
    return `<h3>FMR &amp; SAFMR <span class="muted">· no HUD contract rents on file</span></h3><table class="mini rentvs">${bedHead}<tbody>` +
      bedLine('FY27 FMR', i => usd(fmrAt(e, i))) + bedLine('FY27 SAFMR', i => usd(sr[1 + i])) + bedLine('150% SAFMR', i => usd(x150(sr[1 + i]))) +
      (MT ? bedLine(`LIHTC 60% max`, i => usd(m60At(e, i))) : '') +
      `</tbody></table><p class="hint">Gross rents. FMR area: ${esc(area)}. SAFMR: ZIP ${esc(z)}.${m60Note(e)}</p>`;
  }
  function fmrDetailHtml(e, hasRents) {
    const sr = safRow(e); if (!sr || !hasRents) return '';
    const chg = i => ok(sr[1 + i]) && ok(sr[6 + i]) && sr[6 + i] ? `${((sr[1 + i] / sr[6 + i] - 1) * 100).toFixed(1)}%` : '–';
    return sec('FMR &amp; SAFMR by bedroom', `<table class="mini">${bedHead}<tbody>` +
      bedLine('FY27 area FMR', i => usd(fmrAt(e, i))) + bedLine('FY27 SAFMR', i => usd(sr[1 + i])) + bedLine('<b>150% SAFMR</b>', i => `<b>${usd(x150(sr[1 + i]))}</b>`) +
      bedLine('FY26 SAFMR', i => usd(sr[6 + i])) + bedLine('SAFMR change', chg) +
      (m60Row(e) ? bedLine(`LIHTC 60% max <span class="muted">FY${MFY}</span>`, i => usd(m60Row(e).reg[i])) + (m60Row(e).hera ? bedLine(`HERA Special 60%${heraOk(e) ? '' : ' <span class="muted">(PIS by 2008 only)</span>'}`, i => usd(m60Row(e).hera[i])) : '') : '') +
      `</tbody></table><p class="hint">${esc(SA[sr[0]] || '')} · ZIP ${esc(zip5(e.zip))}. Gross rents; FY2027 took effect October 1, 2026.</p>`);
  }
  const contact = c => !c ? '' : [c[0] && `<b>${esc(c[0])}</b>${c[1] ? ` <span class="muted">· ${esc(c[1])}</span>` : ''}`, c[2] && esc(c[2]),
    c[3] && `<a href="tel:${esc(String(c[3]).replace(/[^0-9+]/g, ''))}">${esc(c[3])}</a>`, c[4] && `<a href="mailto:${esc(c[4])}">${esc(c[4])}</a>`].filter(Boolean).join('<br>');
  // The per-state detail as four panes (contracts, contacts, financing, LIHTC records); the tabbed panel places them.
  function detailParts(d) {
    const p = { contracts: '', contacts: '', fha: '', lihtc: '', nC: 0, nAct: 0, nF: 0, nL: 0 };
    if (!d) return p;
    if (d.c.length) {
      p.nC = d.c.length; p.nAct = d.c.filter(c => c[3] === 'Active').length;
      p.contracts = d.c.map(contractCard).join('') + `<p class="hint">Rents are monthly per unit. Reported = HUD's contract rent / utility allowance file${RENT && RENT.meta.rent_file ? ` (as of ${esc(RENT.meta.rent_file)})` : ''}; Verified = a reviewed HUD document; Estimate = assistance-file FMR × HUD's gross-rent/FMR %, gross only. HUD publishes no last-approved RCS or market-reset date.</p>`;
    }
    if (d.ow || d.ag) p.contacts = `<dl class="kv">${d.ow ? `<dt>Owner</dt><dd>${contact(d.ow)}</dd>` : ''}${d.os ? `<dt>Owner since</dt><dd>${esc(d.os)}</dd>` : ''}${d.ag ? `<dt>Management</dt><dd>${contact(d.ag)}</dd>` : ''}${d.of ? `<dt>HUD office</dt><dd>${esc(d.of)}</dd>` : ''}</dl>` +
      '<p class="hint">HUD\'s Section 8 property file. The owner is usually a single-asset entity; confirm control with state entity records.</p>';
    if (d.f.length) { p.nF = d.f.length; p.fha = '<table class="mini"><thead><tr><th>FHA #</th><th>Type</th><th>Matures</th><th class="num">Rate</th><th class="num">Balance</th></tr></thead><tbody>' +
      d.f.map(([no, type, end, mat, rate, amt, upb, flags]) => `<tr><td>${esc(no)}</td><td class="wrap">${esc(type || '')}${flags ? `<div class="muted">${esc(flags)}</div>` : ''}${end ? `<div class="muted">endorsed ${esc(end)}</div>` : ''}</td><td>${esc(mat || '')}</td><td class="num">${ok(rate) ? (+rate).toFixed(2) + '%' : '–'}</td><td class="num">${usd(upb ?? amt)}</td></tr>`).join('') + '</tbody></table>'; }
    if (d.l.length) { p.nL = d.l.length; p.lihtc = '<table class="mini"><thead><tr><th>Record</th><th class="num">Alloc.</th><th class="num">PIS</th><th class="num">LI units</th></tr></thead><tbody>' +
      d.l.map(([proj, where, id, alloc, pis, credit, , , li, , url, tier]) => `<tr${tier === 2 ? ' class="dim"' : ''}><td class="wrap">${url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(proj || 'LIHTC record')}</a>` : esc(proj || 'LIHTC record')}<div class="muted">${[where && esc(where), id && esc(id), credit && esc(credit), tier === 2 && 'possible match'].filter(Boolean).join(' · ')}</div></td><td class="num">${alloc ?? '–'}</td><td class="num">${pis ?? '–'}</td><td class="num">${int(li)}</td></tr>`).join('') + '</tbody></table>'; }
    return p;
  }
  // The panel's tab: remembered in this browser, so someone who lives in Contracts lands there on every property.
  let DTAB = 'overview';
  try { DTAB = localStorage.getItem('hap.dtab') || 'overview'; } catch (_) { /* private mode */ }
  const dsec = (title, body) => `<h3>${title}</h3>${body}`;
  /* ---------- soft funding near here (softfund.js, California tax-credit deals) ---------- */
  // D row: [app, name, city, county, lat, lon, approx, year, credit, outcome, units, doc kind, staff report url, app url, sources]
  // One file per state with parsed applications: California (CTCAC) and, in beta, Texas (TDHCA; a sample so far).
  const SOFT_SRC = { CA: ['map/softfund.js?v=5', 'HAP_SOFT', 'CTCAC', 'California'], TX: ['map/softfund_tx.js?v=1', 'HAP_SOFT_TX', 'TDHCA', 'Texas'] };
  const SOFTS = {}, softLoading = {};
  const loadSoft = st => softLoading[st] || (softLoading[st] = loadJs(SOFT_SRC[st][0], SOFT_SRC[st][1]).then(x => (SOFTS[st] = x)).catch(() => null));
  // Which state's deals apply: the place's own state, or for a dropped pin the nearest located place within 25 miles.
  const softState = e => { if (SOFT_SRC[e.st]) return e.st; if (!e.pin) return null; let b = null, bd = 25; for (const x of ALL) if (!x.approx && SOFT_SRC[x.st]) { const d = dist(e, x); if (d < bd) { bd = d; b = x; } } return b ? b.st : null; };
  const OUTC = { A: 'Awarded', R: 'Recommended', W: 'Waitlisted', N: 'Not funded', U: 'Outcome unknown' };
  const won = d => d[9] === 'A' || d[9] === 'R';
  const median = a => { if (!a.length) return null; const s = a.slice().sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  const usdM = v => !ok(v) ? '–' : v >= 1e6 ? '$' + (v / 1e6).toFixed(v >= 1e7 ? 0 : 1) + 'M' : v >= 1e3 ? '$' + Math.round(v / 1e3) + 'K' : usd(v);
  const loanTxt = t => { if (!t) return ''; const s = String(t).replace(/^loan,\s*/i, '').replace(/\s+loan$/i, '').trim(); return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase(); };
  const PTYPE = { city: 'City', county: 'County', state: 'State', federal: 'Federal', regional: 'Regional', private: 'Private', other: 'Other' };
  function softPlace(e, SOFT) {
    let near = null, nd = Infinity;
    for (const d of SOFT.D) if (d[4] != null && !d[6]) { const x = dist(e, { lat: d[4], lon: d[5] }); if (x < nd) { nd = x; near = d; } }
    return { city: (e.city || '').toUpperCase(), county: (e.county || (nd < 15 && near ? near[3] : '') || '').toLowerCase(), cityName: e.city, countyName: e.county || (nd < 15 && near ? near[3] : '') };
  }
  function softDeals(e, pl, scope, SOFT) {
    const D = SOFT.D;
    if (scope === 'city') return pl.city ? D.filter(d => d[2].toUpperCase() === pl.city) : [];
    if (scope === 'county') return pl.county ? D.filter(d => d[3].toLowerCase() === pl.county) : [];
    return D.filter(d => d[4] != null && d[6] !== 2 && dist(e, { lat: d[4], lon: d[5] }) <= S.radius);
  }
  // Program profile (P[i][5], statewide) and researched rules (P[i][6]) shown at the top of each program's dropdown.
  const pctTxt = v => Math.round(v * 100) + '%';
  const mixTxt = m => m ? Object.entries(m).map(([k, v]) => `${esc(k)} ${pctTxt(v)}`).join(' · ') : '';
  const RULES = [['income_targeting', 'Income targeting'], ['populations', 'Populations'], ['affordability_years', 'Affordability term'],
    ['loan_terms', 'Loan terms'], ['limits', 'Limits'], ['eligibility', 'Eligibility'], ['stacking', 'Stacking'], ['how_awarded', 'How awarded'],
    ['latest_round', 'Latest round'], ['administrator', 'Administrator'], ['form', 'Form']];
  const ruleTxt = v => Array.isArray(v) ? v.filter(Boolean).join('; ') : v && typeof v === 'object' ? Object.entries(v).map(([k, x]) => `${k}: ${x}`).join('; ') : v == null ? '' : String(v);
  function progInfo(p, stLabel) {
    const f = p[5], r = p[6];
    let x = '';
    if (f && f.n) {
      const rows = [['Housing type', mixTxt(f.ht)], ['Set-aside', mixTxt(f.sa)], ['Credit', mixTxt(f.cr)]];
      if (f.ami != null) rows.push(['Income mix', `average ${f.ami}% AMI · ${pctTxt(f.le30)} of restricted units at or below 30% AMI <span class="muted">(${f.ami_n} application unit mixes)</span>`]);
      if (f.sn) rows.push(['Special needs', `${pctTxt(f.sn)} of units${f.pop ? ' · ' + mixTxt(f.pop) : ''}`]);
      x += `<div class="sf-info"><div class="sf-cap">What deals using it looked like <span class="muted">· ${f.n} ${stLabel} projects, ${pctTxt(f.won)} funded</span></div><dl>` +
        rows.filter(r => r[1]).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('') + '</dl></div>';
    }
    if (r) {
      const rows = RULES.map(([k, l]) => [l, ruleTxt(r[k])]).filter(z => z[1]).map(([l, v]) => [l, /^\d+$/.test(v) && l === 'Affordability term' ? v + ' years' : v]);
      const src = (r.source_urls || []).slice(0, 3).map((u, i) => `<a href="${esc(u)}" target="_blank" rel="noopener">source${r.source_urls.length > 1 ? ' ' + (i + 1) : ''}</a>`).join(' · ');
      x += `<div class="sf-info"><div class="sf-cap">Program rules <span class="muted">· as of ${esc(r.as_of || '?')}${r.confidence && r.confidence !== 'high' ? `, ${esc(r.confidence)} confidence` : ''}</span></div><dl>` +
        rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('') + `</dl>${src ? `<div class="tiny">${src} · check the current NOFA before relying on these</div>` : ''}</div>`;
    } else if (f && f.n) x += '<div class="sf-info muted tiny">Program rules not researched yet; the profile above is from the deals themselves.</div>';
    return x;
  }
  function softHtml(e) {
    const st = softState(e); if (!st) return '';
    const SOFT = SOFTS[st], [, , agency, stLabel] = SOFT_SRC[st];
    if (!SOFT) return sec('Soft funding near here', `<p class="hint">Loading ${agency} funding sources…</p>`);
    const pl = softPlace(e, SOFT);
    const nProj = a => new Set(a.map(d => d[15])).size;
    const n = { city: nProj(softDeals(e, pl, 'city', SOFT)), county: nProj(softDeals(e, pl, 'county', SOFT)), radius: nProj(softDeals(e, pl, 'radius', SOFT)) };
    let scope = S.sfScope && n[S.sfScope] ? S.sfScope : n.city ? 'city' : n.county ? 'county' : 'radius';
    const deals = softDeals(e, pl, scope, SOFT);
    const txNote = st === 'TX' ? ` <b>Texas is a sample so far</b>: ${SOFT.meta.unitmix_apps} of about 1,900 TDHCA applications (2018–2026) are parsed; the rest are queued, so absence here means nothing yet.` : '';
    const btn = (k, lbl) => `<button class="tab${k === scope ? ' active' : ''}" data-sf="${k}"${n[k] ? '' : ' disabled'}>${lbl} <span class="muted">${n[k]}</span></button>`;
    let x = `<div class="sf-scope">${btn('city', esc(pl.cityName || 'City'))}${btn('county', pl.countyName ? `${esc(pl.countyName)} County` : 'County')}${btn('radius', `Within ${S.radius} mi`)}</div>`;
    // One row per project and program: a project that applied in several rounds shows its funded application
    // (else its latest), with the other tries listed under it.
    const by = new Map();
    for (const d of deals) for (const [pi, amt, t, rate, term, raw] of d[14]) {
      let g = by.get(pi); if (!g) { g = new Map(); by.set(pi, g); }
      let pj = g.get(d[15]); if (!pj) { pj = []; g.set(d[15], pj); }
      pj.push({ d, amt, t, rate, term, raw });
    }
    const progs = [...by.entries()].map(([pi, projs]) => {
      const rows = [...projs.values()].map(apps => {
        apps.sort((a, b) => (won(b.d) - won(a.d)) || (b.d[7] - a.d[7]) || (b.d[0] > a.d[0] ? 1 : -1));
        return Object.assign({}, apps[0], { others: apps.slice(1) });
      });
      const yrs = rows.map(r => r.d[7]).filter(Boolean);
      return { p: SOFT.P[pi], rows, n: rows.length, won: rows.filter(r => won(r.d)).length,
        med: median(rows.map(r => r.amt)), medU: median(rows.filter(r => r.d[10]).map(r => r.amt / r.d[10])), y0: Math.min(...yrs), y1: Math.max(...yrs), tot: rows.reduce((s, r) => s + r.amt, 0) };
    }).sort((a, b) => b.n - a.n || b.tot - a.tot);
    if (!progs.length) return sec(`Soft funding near here <span class="muted">· ${stLabel} tax-credit deals</span>`, x + `<p class="hint">No ${agency} deal here used soft funding in 2018–2026.${txNote}</p>`);
    const LIM = 15, shown = S.sfAll ? progs : progs.slice(0, LIM);
    x += `<div class="sf-head"><span>Program</span><span class="num">Deals</span><span class="num">Median</span><span class="num">Per unit</span></div>`;
    x += shown.map(g => {
      const [, name, type, jur, url] = g.p;
      const sub = [PTYPE[type] || type, jur, g.y0 === g.y1 ? g.y0 : `${g.y0}–${g.y1}`].filter(Boolean).join(' · ');
      const list = g.rows.slice().sort((a, b) => (b.d[7] - a.d[7]) || (b.amt - a.amt)).map(r => {
        const d = r.d, terms = [loanTxt(r.t), ok(r.rate) ? `${(r.rate * 100).toFixed(2).replace(/\.?0+$/, '')}%` : '', ok(r.term) ? `${Math.round(r.term / 12)} yr` : ''].filter(Boolean).join(' · ');
        const links = [d[12] && `<a href="${esc(d[12])}" target="_blank" rel="noopener">staff report</a>`, d[13] && `<a href="${esc(d[13])}" target="_blank" rel="noopener">application</a>`].filter(Boolean).join(' · ');
        const tries = r.others.length ? `<div class="muted tiny">Also applied: ${r.others.map(o => `${o.d[7]} ${(OUTC[o.d[9]] || '').toLowerCase()}`).join(', ')}</div>` : '';
        const asWritten = r.raw && r.raw.toLowerCase() !== String(g.p[1]).toLowerCase() ? `<div class="muted tiny">As filed: ${esc(r.raw)}</div>` : '';
        return `<tr><td>${d[7] || ''}</td><td class="wrap"><b>${esc(d[1] || d[0])}</b><div class="muted">${esc(d[2])} · ${esc(d[8] || '')} · <span class="${won(d) ? 'sf-won' : 'sf-lost'}">${OUTC[d[9]] || ''}</span>${d[11] === 'E' ? ' <span class="muted">(as applied)</span>' : ''}</div>${terms ? `<div class="muted">${esc(terms)}</div>` : ''}${asWritten}${tries}${links ? `<div class="tiny">${links}</div>` : ''}</td>` +
          `<td class="num">${usd(r.amt)}${d[10] ? `<div class="muted">${usd(r.amt / d[10])}/unit</div>` : ''}</td></tr>`;
      }).join('');
      return `<details class="prog"><summary><span class="pn">${esc(name)}<small>${esc(sub)}${url ? ` · <a href="${esc(url)}" target="_blank" rel="noopener">site</a>` : ''}</small></span><span class="num">${g.n}<small>${g.won} won</small></span><span class="num">${usdM(g.med)}</span><span class="num">${usdM(g.medU)}</span></summary>` +
        progInfo(g.p, stLabel) + `<table class="mini sf-deals"><tbody>${list}</tbody></table></details>`;
    }).join('');
    if (progs.length > LIM) x += `<div class="callout"><button class="link" data-sfall="1">${S.sfAll ? `Show the top ${LIM} only` : `Show all ${progs.length} programs`}</button></div>`;
    const srcTxt = st === 'TX' ? 'Permanent soft sources from the sources-of-funds schedule in TDHCA\'s full applications (2018–2026), so every row is "as applied".'
      : 'Permanent soft sources from CTCAC staff reports (funded deals, 2018–2026) and applications (2021–2026; "as applied" when there is no staff report).';
    x += `<p class="hint">${nProj(deals)} projects (${deals.length} ${agency} applications), ${nProj(deals.filter(won))} funded. A project that applied in several rounds is counted once, at its funded application if any. ${srcTxt} Click a program for its deals. City-centre locations are used for ${deals.filter(d => d[6] === 1).length} deals with no geocoded address.${txNote}</p>`;
    return sec(`Soft funding near here <span class="muted">· ${stLabel} tax-credit deals</span>`, x);
  }
  /* ---------- private overlay: Freddie Mac ML loans, on localhost only ----------
     map/private/freddie.js is built from licensed MSIA files and git-ignored; the public site never requests it. */
  const LOCAL = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname);
  let FRED = null;
  if (LOCAL) loadJs('map/private/freddie.js?r=' + Date.now(), 'HAP_FREDDIE').then(x => { FRED = x; if (S.selE) renderDetail(S.selE); }).catch(() => null);
  const PAYST = { 0: 'Current', A: 'In grace period', B: 'Late, under 30 days', 1: '30-59 days late', 2: '60-89 days late', 3: '90+ days late', 4: 'Matured, balloon', 5: 'Matured, non-performing', 6: 'Matured, performing' };
  function freddieHtml(e) {
    const L = FRED && FRED.K[e.key]; if (!L) return '';
    const x = L.map(([deal, loan, prop, units, bal, rate, mat, noi, dscr, finAsOf, val, valDate, st, asOf, nProps]) =>
      `<table class="mini"><tbody>` +
      `<tr><td>Deal · loan</td><td class="num">${esc(deal)} · ${esc(loan)}</td></tr>` +
      (prop ? `<tr><td>Freddie name</td><td class="num">${esc(prop)}${ok(units) ? ` · ${int(units)} units` : ''}</td></tr>` : '') +
      `<tr><td>Balance</td><td class="num"><b>${usd(bal)}</b>${nProps > 1 ? `<div class="muted">loan covers ${nProps} properties</div>` : ''}</td></tr>` +
      `<tr><td>Rate</td><td class="num">${ok(rate) ? (rate * 100).toFixed(2) + '%' : '–'}</td></tr>` +
      `<tr><td>Maturity</td><td class="num">${esc(mat || '–')}</td></tr>` +
      `<tr><td>NOI · DSCR${nProps > 1 ? ' <span class="muted">(whole loan)</span>' : ''}</td><td class="num">${usd(noi)} · ${ok(dscr) ? dscr.toFixed(2) + 'x' : '–'}${finAsOf ? `<div class="muted">fiscal year ending ${esc(finAsOf)}</div>` : ''}</td></tr>` +
      `<tr><td>Value at contribution</td><td class="num">${usd(val)}${valDate ? `<div class="muted">${esc(valDate)}</div>` : ''}</td></tr>` +
      `<tr><td>Payment status</td><td class="num">${esc(PAYST[st] || st || '–')}</td></tr>` +
      `</tbody></table><p class="hint">Freddie Mac ${esc(deal)} investor report, distribution ${esc(asOf || '')}.</p>`).join('');
    return sec(`Freddie Mac loan <span class="muted">· private, this computer only</span>`, x);
  }
  function termHtml(e) {
    const rows = termOf(e); if (!rows) return '';
    const x = '<table class="mini"><thead><tr><th>FHA #</th><th>Ended</th><th>How</th></tr></thead><tbody>' +
      rows.slice().sort((a, b) => (b[1] > a[1]) - (b[1] < a[1])).map(([no, d, cat, src, claim]) => `<tr><td>${esc(no)}</td><td>${esc(d)}</td><td class="wrap">${esc(TERMT[cat] || cat)}${src && src.toLowerCase() !== cat && cat !== 'refinance' ? ` <span class="muted">· ${esc(src)}</span>` : ''}${claim ? ' <span class="rc rc-bad">claim</span>' : ''}</td></tr>`).join('') +
      `</tbody></table><p class="hint">HUD-insured mortgages on this property that ended since 2018 (HUD's terminated multifamily mortgages file, through ${esc(TERM.meta.asof)}). A prepayment usually means a sale or a refinance; "refinanced" is HUD's own flag on the property, not proof for this loan. Linked by property name, city and ZIP, so check the FHA number against the active loans.</p>`;
    return dsec('Insured loans paid off or ended', x);
  }
  const UTIER = { high: '', medium: 'likely match', low: 'possible match' };
  function usdaHtml(e) {
    const u = usdaOf(e); if (!u) return '';
    const x = u.map(([p, t]) => { const [rd, , , name, addr, city, st, zip, units, prog, mat, exit, pre, preY, , , , nLoans] = p;
      return `<table class="mini"><tbody><tr><td>USDA record</td><td class="num">${esc(name)}<div class="muted">${esc([addr, [city, st].filter(Boolean).join(' '), zip].filter(Boolean).join(', '))} · ${esc(rd)}${UTIER[t] ? ` · <span class="${t === 'low' ? 'muted' : ''}">${UTIER[t]}</span>` : ''}</div></td></tr>` +
        `<tr><td>Program</td><td class="num">Section ${esc(prog)}${prog === '515' ? ' direct loan' : prog === '538' ? ' guaranteed loan' : ''}${nLoans > 1 ? ` · ${nLoans} loans` : ''}${ok(units) ? ` · ${int(units)} units` : ''}</td></tr>` +
        (mat ? `<tr><td>Loan matures</td><td class="num">${esc(mat)}</td></tr>` : '') + (exit && exit !== mat ? `<tr><td>Estimated program exit</td><td class="num">${esc(exit)}</td></tr>` : '') +
        (pre != null ? `<tr><td>Prepayment</td><td class="num">${pre ? `Eligible${preY ? ` since ${preY}` : ''}` : `Not eligible${preY ? ` · natural maturity ${preY}` : ''}`}</td></tr>` : '') + '</tbody></table>'; }).join('');
    return dsec('USDA Rural Development', x + `<p class="hint">USDA RD Section 515 (direct) and 538 (guaranteed) multifamily portfolios as of ${esc(USDA.meta.as_of.section_515)} / ${esc(USDA.meta.as_of.section_538)}, matched to this place by address and name: a "likely" or "possible" match needs checking. Maturity and prepayment come from USDA's program-exit file (${esc(USDA.meta.as_of.section_515_exit)}); Section 538 publishes neither.</p>`);
  }
  /* ---------- Building tab: the research dossier ---------- */
  const KINDW = { fact: 'Fact', inference: 'Inference', verdict: 'Verdict', signal: 'Signal' };
  function dossierHtml(e, d) {
    if (d.s !== 'done') return `<p class="note">${d.s === 'working' ? 'The research dossier for this property is being written now.' : 'This property is in the California Year 15 queue; its research dossier has not been written yet.'}${DOSS && DOSS.meta ? ` ${int(DOSS.meta.done)} of ${int(DOSS.meta.queued)} are done.` : ''}</p>`;
    const x = dosDetail(d.slug);
    if (!x) { loadDossier(d.slug).then(v => { if (v && S.selE === e) renderDetail(e); }); return '<p class="note">Loading the dossier…</p>'; }
    const SRC = x.sources || {}, order = new Map();
    const refs = r => (r || []).map(k => { if (!order.has(k)) order.set(k, order.size + 1); const n = order.get(k), f = SRC[k]; const t = f ? esc(f.label || f.url || k) : esc(k); return f && f.url ? `<sup><a href="${esc(f.url)}" target="_blank" rel="noopener" title="${t}">${n}</a></sup>` : `<sup title="${t}">${n}</sup>`; }).join('');
    const txt = t => esc(t).replace(/\b(Inferred|Inference|Inferred from the pattern)(:)/g, '<span class="infer">$1$2</span>');
    const paras = list => (list || []).map(p => `<p>${txt(p.t)}${refs(p.r)}</p>`).join('');
    const link = (u, label) => u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(label || u.replace(/^https?:\/\/(www\.)?/, '').replace(/\/.*$/, ''))}</a>` : '';
    let h = `<p class="dos-meta">${vHtml(x.verdict)} Research dossier written ${esc(x.date)} by an agent from public sources; every fact cites a source and inferences say so. Not reviewed by a person.${d.fz ? ' Attached to this map point by address and name, not by id.' : ''} <a class="fullpage" href="screener/property.html#${encodeURIComponent(d.slug)}" data-sheet="${esc(d.slug)}">See the full breakdown ›</a></p>`;
    // the building
    const pv = x.preview || {}, mg = pv.management || {}, mp = pv.maps || {}, ps = pv.sources || {};
    const srcLink = k => ps[k] ? ` <a class="tiny" href="${esc(ps[k])}" target="_blank" rel="noopener">source</a>` : '';
    const where = [e.addr, e.city, e.st].filter(Boolean).join(', ');
    const gmap = mp.map || `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(where || `${e.lat},${e.lon}`)}`;
    const gsv = mp.street_view || (e.lat != null ? `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${e.lat},${e.lon}` : null);
    const gsat = mp.satellite || (e.lat != null ? `https://www.google.com/maps/@${e.lat},${e.lon},19z/data=!3m1!1e3` : null);
    let kv = '<dl class="kv">';
    kv += `<dt>See it</dt><dd>${[link(gmap, 'Google Maps'), link(gsv, 'Street View'), link(gsat, 'Satellite')].filter(Boolean).join(' · ')}</dd>`;
    if (pv.photos && pv.photos.length) kv += `<dt>Photos</dt><dd>${pv.photos.slice(0, 6).map((u, i) => link(u, `${u.replace(/^https?:\/\/(www\.)?/, '').replace(/\/.*$/, '')}`)).join(' · ')} <span class="muted">(pages that show the building)</span></dd>`;
    else kv += '<dt>Photos</dt><dd><span class="muted">No public photo page found</span></dd>';
    if (pv.website) kv += `<dt>Property website</dt><dd>${link(pv.website)}</dd>`;
    if (mg.name || mg.website) kv += `<dt>Management</dt><dd>${esc(mg.name || '')}${mg.website ? ` · ${link(mg.website)}` : ''}${srcLink('management')}</dd>`;
    kv += `<dt>Year built</dt><dd>${pv.year_built ? esc(pv.year_built) + srcLink('year_built') : '<span class="muted">unknown</span>'}</dd>`;
    if (pv.stories) kv += `<dt>Stories</dt><dd>${esc(pv.stories)}${srcLink('stories')}</dd>`;
    if (pv.construction) kv += `<dt>Construction</dt><dd>${esc(pv.construction)}${srcLink('construction')}</dd>`;
    if (pv.rehab_years && pv.rehab_years.length) kv += `<dt>Rehabbed</dt><dd>${pv.rehab_years.map(esc).join(', ')}${srcLink('rehab_years')}</dd>`;
    if (d.y15) kv += `<dt>Year 15</dt><dd>${esc(d.y15)}</dd>`;
    if (d.ct) kv += `<dt>CTCAC</dt><dd>${esc(d.ct)}</dd>`;
    kv += '</dl>';
    h += dsec('The building', kv);
    if (x.story && x.story.length) h += dsec('The short story', paras(x.story));
    // the capital strategy
    const st = x.strategy || {};
    if ((x.play && x.play.length) || st.summary) {
      let b = paras(x.play);
      const tags = [...new Set([].concat(st.structure || [], st.plays || []))];
      if (tags.length) b += `<p>${tags.map(t => `<span class="tag">${esc(String(t).replace(/_/g, ' '))}</span>`).join('')}</p>`;
      const hd = (st.hard_debt || []).filter(r => r && (r.product || r.lender || r.amount));
      if (hd.length) {
        b += `<div class="scrollx"><table class="dt"><thead><tr><th>Hard debt</th><th>Lender</th><th class="num">Amount</th><th class="num">Rate</th><th class="num">Term</th><th>Year</th></tr></thead><tbody>`;
        for (const r of hd) b += `<tr><td>${esc(r.product || '–')}</td><td class="wrap">${esc(r.lender || '–')}</td><td class="num">${dosMoney(r.amount)}</td><td class="num">${ok(r.rate) ? (r.rate < 1 ? (r.rate * 100).toFixed(2) : Number(r.rate).toFixed(2)) + '%' : '–'}${r.rate_kind && r.rate_kind !== 'null' ? ` <span class="muted">${esc(r.rate_kind)}</span>` : ''}</td><td class="num">${ok(r.term_years) ? r.term_years + ' y' : '–'}</td><td>${esc(r.year || '–')}</td></tr>`;
        b += '</tbody></table></div>';
      }
      const soft = (st.soft || []).filter(r => r && (r.program || r.lender));
      if (soft.length) b += `<p class="note">Soft: ${soft.map(r => `${esc(r.program || r.lender)}${r.amount ? ' ' + dosMoney(r.amount) : ''}${r.year ? ` (${esc(r.year)})` : ''}`).join(' · ')}</p>`;
      const eq = st.equity || {};
      if (eq.investor || eq.amount) b += `<p class="note">Equity: ${esc(eq.investor || 'investor not named')}${eq.amount ? ' ' + dosMoney(eq.amount) : ''}${ok(eq.price_per_credit) ? ` at $${Number(eq.price_per_credit).toFixed(2)} per credit` : ''}</p>`;
      if (st.outcome_after) b += `<p class="note">Seen since: <b>${esc(String(st.outcome_after).replace(/_/g, ' '))}</b></p>`;
      h += dsec('The capital strategy', b);
    }
    // ownership chain
    if (x.chain && x.chain.rows && x.chain.rows.length) {
      let t = `<div class="scrollx"><table class="dt"><thead><tr>${x.chain.cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>`;
      for (const r of x.chain.rows) t += `<tr>${r.c.map((c, i) => `<td class="wrap">${txt(c)}${i === r.c.length - 1 ? refs(r.r) : ''}</td>`).join('')}</tr>`;
      h += dsec('Ownership chain', t + '</tbody></table></div>');
    }
    if (x.signals && x.signals.length) h += dsec('Signals for a buyer', `<ul class="dos-list">${x.signals.map(sg => `<li>${sg.k ? `<span class="b ${esc(sg.k)}">${esc(KINDW[sg.k] || sg.k)}</span> ` : ''}${txt(sg.t)}${refs(sg.r)}</li>`).join('')}</ul>`);
    if (x.questions && x.questions.length) h += sec('Open questions', `<ol class="dos-list">${x.questions.map(qq => `<li>${txt(qq.t)}${refs(qq.r)}</li>`).join('')}</ol>`, false);
    if (x.events && x.events.length) {
      let t = `<div class="scrollx"><table class="dt"><thead><tr><th>Date</th><th>Event</th><th class="num">Amount</th><th>Detail</th><th>Confidence</th></tr></thead><tbody>`;
      for (const ev of x.events) t += `<tr><td>${esc(ev.date || '')}</td><td>${esc(String(ev.kind || '').replace(/_/g, ' '))}</td><td class="num">${dosMoney(ev.amount)}</td><td class="wrap">${esc(ev.detail || '')}${ev.parties ? ` <span class="muted">${esc(ev.parties)}</span>` : ''}${ev.source && /^https?:/.test(ev.source) ? ` <a href="${esc(ev.source)}" target="_blank" rel="noopener">source</a>` : ''}</td><td>${esc(ev.confidence || '')}</td></tr>`;
      h += sec(`Timeline <span class="muted">· ${x.events.length} events</span>`, t + '</tbody></table></div>', false);
    }
    if (order.size) h += sec(`Sources cited above <span class="muted">· ${order.size}</span>`, `<ol class="dos-src">${[...order.keys()].map(k => { const f = SRC[k] || {}; return `<li>${f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.label || f.url)}</a>` : esc(f.label || k)}</li>`; }).join('')}</ol>`, false);
    return `<div class="dos">${h}</div>`;
  }
  function renderDetail(e) {
    const h = e.h, q = e.lih;
    const where = [e.addr, [[e.city, e.st].filter(Boolean).join(', '), e.zip].filter(Boolean).join(' ')].filter(Boolean).join(', ');
    const at = e.pin ? `${e.lat.toFixed(5)}, ${e.lon.toFixed(5)}` : where || `${e.lat.toFixed(5)}, ${e.lon.toFixed(5)}`;
    const head = `<h2>${esc(e.name)} ${kindBadges(e)}</h2><div class="muted dwhere">${esc(at)}${e.county ? ` · ${esc(e.county)} County` : ''}` +
      (!e.pin ? ` · <a href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(where || `${e.lat},${e.lon}`)}" target="_blank" rel="noopener">Google Maps</a>` : '') + '</div>' + dosCta(e);
    let x = '<dl class="kv">';
    if (e.spon >= 0) x += `<dt>Owner group</dt><dd><b>${esc(sponLabel(e.spon))}</b> · ${(SP_N.get(e.spon) || 0).toLocaleString()} properties${S.spon === e.spon ? '' : ` · <button class="link" data-spon="${e.spon}">show all</button>`}</dd>`;
    if (e.owner) x += `<dt>Owner</dt><dd>${esc(e.owner)}</dd>`;
    if (e.mgmt) x += `<dt>Management</dt><dd>${esc(e.mgmt)}</dd>`;
    if (e.units != null) x += `<dt>Units</dt><dd>${int(e.units)}${h && h[10] != null && h[10] !== h[9] ? ` <span class="muted">· ${int(h[10])} assisted</span>` : ''}${q && q[6] ? ` <span class="muted">· ${int(q[6])} LIHTC</span>` : ''}</dd>`;
    if (h) x += `<dt>HUD contract</dt><dd>${h[15] ? `${esc(h[14] || 'Active')} · overall exp. ${esc(h[17] || '?')}` : '<span class="muted">None active</span>'}</dd>`;
    if (q) x += `<dt>LIHTC</dt><dd>${esc(lihTxt(q))}</dd>`;
    if (ZN && !e.pin && e.zone) x += `<dt>2027 QCT/DDA</dt><dd>${zoneTxt(e.zone)}</dd>`;
    if (OZ && !e.pin) { const t = ozTract(e); x += `<dt>Opportunity Zone</dt><dd>${t ? `Yes · tract ${esc(String([].concat(t)[0]))}` : 'No'}</dd>`; }
    { const f = floodOf(e); if (f !== undefined) x += `<dt>FEMA flood zone</dt><dd>${f ? `${esc(f.zone)}${f.sfha ? ' · <b>Special Flood Hazard Area</b>' : ' · outside the high-risk area'}${f.mixed ? ' <span class="muted">(on a zone boundary)</span>' : ''}` : '<span class="muted">No flood zone mapped at this point</span>'}</dd>`; }
    if (e.hud) x += `<dt>HUD ID</dt><dd>${esc(e.id || '–')}</dd>`;
    x += '</dl>';
    const d = detOf(e), pending = !d && e.hud && e.st && !DETFAIL.has(e.st), P = detailParts(d);
    const hasRents = !!(e.id && RT[e.id]);
    // Key figures first: what a buyer scans before anything else.
    const tiles = [];
    if (e.units != null) tiles.push([int(e.units), 'units']);
    if (hasRents && ok(pctF(e))) tiles.push([pct(pctF(e)), '% of FMR']);
    if (hasRents && ok(pctS(e))) tiles.push([pct(pctS(e)), '% of SAFMR']);
    if (h && h[17]) tiles.push([esc(h[17]), 'overall exp.']);
    if (h) tiles.push([h[15] ? `${h[15]} ${esc(h[14] || '')}`.trim() : 'None', h[15] === 1 ? 'active contract' : 'active contracts']);
    { const r = reacLatest(e); if (r) tiles.push([`<span class="rc ${reacCls(r[0])}">${r[0]}${r[1]}</span>`, `REAC score ${r[2] ? r[2].slice(0, 4) : ''}`]); }
    if (q && q[7]) { tiles.push([q[7], 'LIHTC placed in service']); tiles.push([y15At(e), 'LIHTC Year 15']); }
    { const d = dosRec(e); if (d && d.v) tiles.push([vHtml(d.v), 'dossier verdict']); if (d && d.yb) tiles.push([d.yb, 'year built']); }
    if (ZN && !e.pin && e.zone) tiles.push([zoneTxt(e.zone), '2027']);
    { const f = floodOf(e); if (f) tiles.push([`<span class="${f.sfha ? 'rc rc-bad' : ''}">${esc(f.zone)}</span>`, f.sfha ? 'flood zone · high risk' : 'FEMA flood zone']); }
    if (ozTract(e)) tiles.push(['Yes', 'Opportunity Zone']);
    { const d = termLatest(e); if (d) tiles.push([esc(d.slice(0, 4)), 'FHA loan ended']); }
    { const u = usdaOf(e); if (u) tiles.push([`USDA ${esc(u[0][0][9])}`, u.length > 1 ? `${u.length} RD records` : 'rural development']); }
    const tileHtml = tiles.length ? `<div class="tiles">${tiles.map(([v, l]) => `<div class="tile"><b>${v}</b><span>${l}</span></div>`).join('')}</div>` : '';
    const isCtr = S.ctr && S.ctr.key === e.key;
    const callout = (e.approx ? '<p class="note">Location approximate (ZIP or area centre), so distances are rough.</p>' : '') +
      (isCtr ? '' : `<div class="callout"><button class="btn small" data-center="${esc(e.key)}">List everything within ${S.radius} mi of here</button></div>`);
    const loading = '<p class="hint">Loading contracts, contacts and financing…</p>';
    const soft = softHtml(e), fred = freddieHtml(e), term = termHtml(e), usda = usdaHtml(e);
    const nFin = (P.nF || 0) + (termOf(e) || []).length + (usdaOf(e) || []).length;
    const finHtml = (pending ? loading : P.fha ? ((term || usda) ? dsec('Active FHA-insured loans', P.fha) : P.fha) : '') + usda + term + fred;
    const tabs = [{ id: 'overview', label: 'Overview', html: x + (e.pin ? '' : rentsHtml(e)) + callout }];
    if (e.hud && (pending || P.nC)) tabs.push({ id: 'contracts', label: 'Contracts', n: P.nC || null, html: pending ? loading : P.contracts });
    if (!e.pin && (hasRents ? fmrDetailHtml(e, true) : safRow(e))) tabs.push({ id: 'rents', label: 'Rents & FMR', html: hasRents ? fmrDetailHtml(e, true) : rentsHtml(e) });
    { const rr = reacOf(e); if (rr) tabs.push({ id: 'reac', label: 'Inspections', n: rr.length, html: '<table class="mini"><thead><tr><th>Released</th><th class="num">Score</th><th>Standard</th><th>Health &amp; safety</th></tr></thead><tbody>' +
      rr.map(([s, l, d]) => `<tr><td>${esc(d || '?')}</td><td class="num"><span class="rc ${reacCls(s)}">${s}${l}</span></td><td>${reacStd(d)}</td><td class="wrap">${l ? esc(LETTER[l]) : reacStd(d) === 'NSPIRE' ? '<span class="muted">not flagged under NSPIRE</span>' : '<span class="muted">none flagged</span>'}</td></tr>`).join('') +
      `</tbody></table><p class="hint">HUD physical inspection scores (REAC), the last three released, as of ${esc(REAC.meta.asof)}. Under 60 fails; 60 to 79 is re-inspected sooner. NSPIRE replaced the UPCS standard in October 2023, so scores before and after are not strictly comparable. Letters on older scores: a = no health-and-safety deficiencies, b = some, c = at least one life-threatening.</p>` }); }
    if (e.hud && (pending || P.contacts)) tabs.push({ id: 'contacts', label: 'Contacts', html: pending ? loading : P.contacts });
    if ((e.hud && (pending || P.nF)) || fred || term || usda) tabs.push({ id: 'fha', label: 'Financing', n: nFin || null, html: finHtml });
    if (e.hud && (pending || P.nL)) tabs.push({ id: 'lihtc', label: 'LIHTC', n: P.nL || null, html: pending ? loading : P.lihtc });
    if (soft) tabs.push({ id: 'soft', label: 'Soft funding', html: soft });
    { const d = dosRec(e); if (d) tabs.push({ id: 'dossier', label: 'Building', html: dossierHtml(e, d) }); }
    const cur = tabs.find(t => t.id === DTAB) ? DTAB : 'overview';
    const bar = tabs.length > 1 ? `<div class="dtabs" role="tablist">${tabs.map(t => `<button class="dtab${t.id === cur ? ' active' : ''}" role="tab" aria-selected="${t.id === cur}" data-dtab="${t.id}">${t.label}${t.n ? ` <span class="n">${t.n}</span>` : ''}</button>`).join('')}</div>` : '';
    const pane = tabs.find(t => t.id === cur);
    // details.sec inside a pane (the FMR-by-bedroom and soft-funding blocks) keep their open state across re-renders
    const open = new Set($$('#detailBody details.sec[open] summary').map(el => el.textContent));
    $('#detailBody').innerHTML = head + tileHtml + bar + `<div class="dpane">${pane.html.replace(/<details class="sec"( open)?><summary>/g, '<details class="sec" open><summary>')}</div>`;
    $$('#detailBody details.sec').forEach(el => { if (open.has($('summary', el).textContent)) el.open = true; });
    $('#detail').hidden = false;
    if (!document.body.classList.contains('detail-open')) { document.body.classList.add('detail-open'); requestAnimationFrame(() => map.invalidateSize({ pan: false })); }
    if (pending) detailFor(e.st).then(() => { if (S.selE === e) renderDetail(e); });
    { const st = softState(e); if (st && !SOFTS[st]) loadSoft(st).then(x => { if (x && S.selE === e) renderDetail(e); }); }
  }
  $('#detailBody').addEventListener('click', ev => {
    const fp = ev.target.closest('a[data-sheet]'); if (fp && window.HAPsterProperty && !ev.metaKey && !ev.ctrlKey && !ev.shiftKey) { ev.preventDefault(); HAPsterProperty.openSheet(fp.dataset.sheet, { base: 'screener/', root: '', host: 'map', back: 'Back to the map' }); return; }
    const t = ev.target.closest('[data-dtab]'); if (t && S.selE) { DTAB = t.dataset.dtab; try { localStorage.setItem('hap.dtab', DTAB); } catch (_) { /* private mode */ } renderDetail(S.selE); return; }
    const b = ev.target.closest('[data-center]'); if (b) { const e = b.dataset.center === 'pin' ? S.selE : ENT.get(b.dataset.center); if (e) setCenter(e); }
    const g = ev.target.closest('[data-spon]'); if (g) filterToSponsor(+g.dataset.spon);
    const sf = ev.target.closest('[data-sf]'); if (sf && S.selE) { S.sfScope = sf.dataset.sf; S.sfAll = false; renderDetail(S.selE); }
    const sa = ev.target.closest('[data-sfall]'); if (sa && S.selE) { S.sfAll = !S.sfAll; renderDetail(S.selE); }
  });
  function filterToSponsor(i) {
    $('#sugg').hidden = true; $('#q').value = '';
    S.spon = i; S.stf = ''; S.county = ''; S.ctr = null;
    setView('view');   // the In view list shows the portfolio once the map frames it
    const pts = ALL.filter(e => e.spon === i && !e.approx).map(e => [e.lat, e.lon]);
    if (pts.length) map.fitBounds(L.latLngBounds(pts), { padding: [20, 20], maxZoom: 12 });
    syncControls(); refresh();
  }
  $('#f-spon').addEventListener('click', e => { if (e.target.dataset.clearSpon != null) { S.spon = -1; syncControls(); refresh(); } });
  function closeDetail() { $('#detail').hidden = true; document.body.classList.remove('detail-open'); requestAnimationFrame(() => map.invalidateSize({ pan: false })); S.sel = null; S.selE = null; writeHash(); $$('#ctbl tbody tr.sel').forEach(tr => tr.classList.remove('sel')); drawDots(); }
  $('#closeDetail').addEventListener('click', closeDetail);
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || $('#about').open) return;
    if (!$('#sugg').hidden) { $('#sugg').hidden = true; return; }
    if (!$('#detail').hidden) closeDetail();
  });

  /* ---------- controls ---------- */
  const county = $('#county'), stateF = $('#stateF');
  const stN = {};
  for (const e of ALL) stN[e.st] = (stN[e.st] || 0) + 1;
  stateF.innerHTML = '<option value="">All states</option>' + Object.keys(stN).filter(c => c).sort((a, b) => (stName[a] || a).localeCompare(stName[b] || b))
    .map(c => `<option value="${esc(c)}">${esc(stName[c] || c)} (${stN[c].toLocaleString()})</option>`).join('');
  function fillCounties() {
    if (!S.stf) { county.innerHTML = '<option value="">All counties (pick a state first)</option>'; county.disabled = true; return; }
    const n = {};
    for (const e of ALL) if (e.st === S.stf && e.county) n[e.county] = (n[e.county] || 0) + 1;
    county.disabled = false;
    county.innerHTML = '<option value="">All counties</option>' + Object.keys(n).sort().map(c => `<option value="${esc(c)}">${esc(c)} (${n[c].toLocaleString()})</option>`).join('');
    county.value = S.county;
  }
  function syncControls() {
    stateF.value = S.stf; fillCounties();
    $('#zone').value = S.zone; $('#type').value = S.type; $('#minUnits').value = S.minUnits; $('#pisMin').value = S.pisMin; $('#pisMax').value = S.pisMax;
    $('#activeOnly').checked = S.activeOnly; $('#exp').value = S.exp; $('#cur').value = S.cur; $('#radius').value = S.radius;
    for (const k of ['pfMin', 'pfMax', 'psMin', 'psMax', 'y15Max', 'reacMin', 'reacMax', 'oz', 'flood', 'term']) $('#' + k).value = S[k];
    $('#f-spon').innerHTML = S.spon >= 0 ? `<span class="chip">${esc(sponLabel(S.spon))} <span class="n">${(SP_N.get(S.spon) || 0).toLocaleString()}</span><button class="link" data-clear-spon title="Remove">×</button></span>` : '<span class="muted">All owners</span>';
  }
  function renderCtr() {
    $('#ctrInfo').innerHTML = S.ctr ? `Area: <b>${esc(S.ctr.label)}</b> · ${S.radius} mi · see the Nearby tab` : 'No area set. Pick a search result or drop a pin to list everything within the radius.';
    const n = [S.type !== 'any', S.stf, S.county, S.zone, ok(S.minUnits), ok(S.pisMin) || ok(S.pisMax), S.activeOnly, S.exp, S.cur, S.spon >= 0,
      ok(S.pfMin) || ok(S.pfMax), ok(S.psMin) || ok(S.psMax), ok(S.y15Max), ok(S.reacMin) || ok(S.reacMax), S.oz, S.flood, S.term].filter(Boolean).length;
    $('#filtersBtn').textContent = n ? `Filters (${n})` : 'Filters';
  }
  // The screen in the address bar: area, radius, tab, every non-default filter and the open property, so a colleague
  // opens exactly what you see. replaceState does not fire hashchange, so writing it never re-reads it.
  const HASH_KEYS = ['stf', 'county', 'zone', 'type', 'minUnits', 'pisMin', 'pisMax', 'exp', 'cur', 'pfMin', 'pfMax', 'psMin', 'psMax', 'y15Max', 'reacMin', 'reacMax', 'oz', 'flood', 'term'];
  let hashLock = false;
  function writeHash() {
    if (hashLock) return;
    const h = new URLSearchParams(), d = DEF();
    if (window.HAPsterProperty && HAPsterProperty.sheetSlug()) h.set('p', HAPsterProperty.sheetSlug());   // the open sheet stays in the link
    if (S.sel && S.sel !== 'pin') h.set('sel', S.sel);
    if (S.ctr) { h.set('c', `${S.ctr.lat.toFixed(5)},${S.ctr.lon.toFixed(5)}`); if (S.ctr.label) h.set('cl', S.ctr.label); }
    if (S.radius !== 5) h.set('r', String(S.radius));
    if (S.view !== 'near') h.set('v', S.view);
    for (const k of HASH_KEYS) if (S[k] !== d[k] && S[k] !== '') h.set(k, String(S[k]));
    if (S.activeOnly) h.set('active', '1');
    if (S.spon >= 0) h.set('spon', String(S.spon));
    if (S.br !== 2) h.set('br', String(S.br));
    const next = h.toString() ? '#' + h : location.pathname + location.search;
    if (next !== location.hash && !(next === location.pathname + location.search && !location.hash)) history.replaceState(null, '', next);
  }
  function refresh() {
    S.limit = 300;
    NEAR = S.ctr ? nearRows() : [];
    INVIEW = S.view === 'view' ? viewRows() : [];
    renderCtr(); drawRing(); drawDots(); renderTable();
    if (S.selE && !$('#detail').hidden) renderDetail(S.selE);
    writeHash();
  }
  function fitState() {
    if (!S.stf) return map.fitBounds([[24.5, -124.8], [49.4, -66.9]]);
    const pts = ALL.filter(e => e.st === S.stf && !e.approx).map(e => [e.lat, e.lon]);
    if (pts.length) map.fitBounds(L.latLngBounds(pts), { padding: [10, 10] });
  }
  function resetAll() { const f = S.stf; Object.assign(S, DEF()); syncControls(); refresh(); if (f) fitState(); }

  /* ---------- search any place, set the area ---------- */
  function setCenter(e) {
    S.ctr = e ? { lat: e.lat, lon: e.lon, label: e.name, key: e.key } : null;
    if (e) setView('near');
    refresh();
    if (e) { const c = L.latLng(e.lat, e.lon).toBounds(S.radius * 1609.344 * 2); map.fitBounds(c, { padding: [20, 20] }); }
  }
  $('#clearCtr').addEventListener('click', () => { $('#q').value = ''; setCenter(null); });
  let PIN = false;
  function setPin(on) { PIN = on; document.body.classList.toggle('pinmode', on); $('#pinBtn').classList.toggle('on', on); $('#pinBtn').textContent = on ? 'Click the map…' : 'Drop a pin'; }
  $('#pinBtn').addEventListener('click', () => setPin(!PIN));
  map.on('click', ev => { if (!PIN) return; setPin(false); pinAt(ev.latlng.lat, ev.latlng.lng, 'Dropped pin'); });
  function pinAt(lat, lon, label) {
    $('#sugg').hidden = true;
    const e = { key: 'pin', pin: true, name: label, lat, lon, hud: false, lih: null, h: null };
    if (!$('#detail').hidden) closeDetail();   // a pin has nothing to show in the panel; the Nearby list is the result
    setCenter(e);
  }
  function pick(e) { $('#sugg').hidden = true; $('#q').value = e.name; setCenter(e); selectEnt(e, false); }
  let suggItems = [], suggHi = -1;
  function showSugg(items) {
    suggItems = items; suggHi = items.length ? 0 : -1;
    const el = $('#sugg');
    if (!items.length) { el.hidden = true; return; }
    el.innerHTML = items.map((it, i) => `<div data-i="${i}" class="${i === suggHi ? 'hi' : ''}">${it.html}</div>`).join('');
    el.hidden = false;
  }
  function matches(q) {
    const toks = q.toLowerCase().replace(/[.,;#]/g, ' ').split(/\s+/).filter(Boolean), qt = q.trim().toLowerCase();
    if (!toks.length) return [];
    const res = [];
    for (const e of ALL) {
      if (!toks.every(t => e.hay.includes(t))) continue;
      const nm = e.lname, sc = (e.id && e.id.toLowerCase() === qt) || (e.lihId && e.lihId.toLowerCase() === qt) || nm === qt ? 0 : nm.startsWith(qt) ? 1 : nm.startsWith(toks[0]) ? 2 : nm.includes(toks[0]) ? 3 : 4;
      res.push([sc + (e.approx ? 0.5 : 0), e]);
      if (res.length > 800) break;
    }
    return res.sort((a, b) => a[0] - b[0]).slice(0, 10).map(x => x[1]);
  }
  function suggest() {
    const q = $('#q').value.trim();
    if (!q) return showSugg([]);
    const places = matches(q).slice(0, 8).map(e => ({ html: `${esc(e.name)} ${kindBadges(e)}<small>${esc([e.addr, e.city, e.st, e.zip].filter(Boolean).join(', '))}${e.id ? ' · ' + esc(e.id) : e.lihId ? ' · ' + esc(e.lihId) : ''}${e.approx ? ' · approximate location' : ''}</small>`, go: () => pick(e) }));
    const t = q.toLowerCase().replace(/^@/, ''), groups = [];
    if (t.length >= 3) {
      const sp = [];
      for (const [i, txt] of SP_TEXT) { const at = txt.indexOf(t); if (at >= 0) sp.push([i, at < SP[i].length ? 0 : 1]); }
      sp.sort((a, b) => a[1] - b[1] || (SP_N.get(b[0]) || 0) - (SP_N.get(a[0]) || 0)).slice(0, 2).forEach(([i]) => groups.push({
        html: `Owner group ${esc(sponLabel(i))}<small>${(SP_N.get(i) || 0).toLocaleString()} HUD properties · shows the whole portfolio and clears the area</small>`, go: () => filterToSponsor(i) }));
    }
    const cities = cityMatches(q).map(c => ({ html: `Center on ${esc(c.name)}, ${esc(c.st)}<small>${c.n.toLocaleString()} places in the city · lists everything within ${S.radius} mi of its centre</small>`,
      go: () => pinAt(c.lat / c.m, c.lon / c.m, `${c.name}, ${c.st}`) }));
    const items = [...cities, ...groups, ...places];
    const st = Object.keys(stName).find(c => c !== 'US' && (c.toLowerCase() === q.toLowerCase() || (q.length >= 3 && stName[c].toLowerCase().startsWith(q.toLowerCase()))));
    if (st && stN[st]) items.unshift({ html: `Show all of ${esc(stName[st])} (${st})<small>State filter · ${stN[st].toLocaleString()} places</small>`, go: () => { $('#sugg').hidden = true; $('#q').value = ''; S.stf = st; S.county = ''; syncControls(); refresh(); fitState(); } });
    if (/^\d{5}$/.test(q)) {
      const zs = ALL.filter(e => e.zip === q && !e.approx);
      if (zs.length) items.unshift({ html: `ZIP ${esc(q)}<small>Center on the ${zs.length} places in this ZIP</small>`,
        go: () => pinAt(zs.reduce((a, e) => a + e.lat, 0) / zs.length, zs.reduce((a, e) => a + e.lon, 0) / zs.length, `ZIP ${q}`) });
    }
    const ll = q.match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
    if (ll) items.unshift({ html: `Use coordinates ${esc(q)}`, go: () => pinAt(+ll[1], +ll[2], `Coordinates ${q}`) });
    else items.push({ html: `Find address on map: “${esc(q)}”<small>Esri World Geocoder (sends this text to geocode.arcgis.com)</small>`, go: () => geocode(q) });
    showSugg(items);
  }
  async function geocode(q) {
    const el = $('#sugg');
    el.hidden = false; el.innerHTML = '<div>Geocoding…</div>';
    try {
      const u = 'https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?' +
        new URLSearchParams({ SingleLine: q, f: 'json', maxLocations: '6', countryCode: 'USA', outFields: 'Match_addr' });
      const d = await (await fetch(u)).json();
      const cands = (d.candidates || []).filter(c => c.score >= 70);
      if (!cands.length) { el.innerHTML = '<div>No address match.</div>'; return; }
      showSugg(cands.map(c => ({ html: `${esc(c.address)}<small>match score ${Math.round(c.score)}</small>`, go: () => pinAt(c.location.y, c.location.x, c.address) })));
    } catch (err) { el.innerHTML = '<div>Address search failed. Try again.</div>'; }
  }
  let qT;
  $('#q').addEventListener('input', () => { clearTimeout(qT); qT = setTimeout(suggest, 140); });
  $('#q').addEventListener('keydown', e => {
    const el = $('#sugg');
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (!suggItems.length) return;
      suggHi = (suggHi + (e.key === 'ArrowDown' ? 1 : -1) + suggItems.length) % suggItems.length;
      [...el.children].forEach((c, i) => c.classList.toggle('hi', i === suggHi)); e.preventDefault();
    } else if (e.key === 'Enter') { e.preventDefault(); if (el.hidden) suggest(); else if (suggItems[suggHi]) suggItems[suggHi].go(); }
  });
  $('#sugg').addEventListener('click', e => { const d = e.target.closest('[data-i]'); if (d) suggItems[+d.dataset.i]?.go(); });
  document.addEventListener('click', e => { if (!e.target.closest('.searchwrap')) $('#sugg').hidden = true; });
  stateF.addEventListener('change', () => { S.stf = stateF.value; S.county = ''; syncControls(); refresh(); fitState(); });
  county.addEventListener('change', () => { S.county = county.value; refresh(); });
  $('#radius').addEventListener('change', e => { const v = +e.target.value; if (v > 0) { S.radius = Math.min(v, 500); syncControls(); refresh(); } else syncControls(); });
  $$('[data-r]').forEach(b => b.addEventListener('click', () => { S.radius = +b.dataset.r; syncControls(); refresh(); }));
  const bind = (id, k) => $(id).addEventListener('change', e => { S[k] = e.target.type === 'checkbox' ? e.target.checked : e.target.value; syncControls(); refresh(); });
  bind('#type', 'type'); bind('#zone', 'zone'); bind('#minUnits', 'minUnits'); bind('#pisMin', 'pisMin'); bind('#pisMax', 'pisMax'); bind('#activeOnly', 'activeOnly'); bind('#exp', 'exp'); bind('#cur', 'cur');
  bind('#pfMin', 'pfMin'); bind('#pfMax', 'pfMax'); bind('#psMin', 'psMin'); bind('#psMax', 'psMax'); bind('#y15Max', 'y15Max'); bind('#reacMin', 'reacMin'); bind('#reacMax', 'reacMax'); bind('#oz', 'oz'); bind('#flood', 'flood'); bind('#term', 'term');
  $('#resetAll').addEventListener('click', resetAll);
  function setView(v) { S.view = v; $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.view === v)); }
  $$('.tab').forEach(t => t.addEventListener('click', () => { setView(t.dataset.view); refresh(); }));
  const brSel = $('#safBr');
  if (brSel) { if (SAF) brSel.addEventListener('change', () => { S.br = +brSel.value; renderTable(); }); else brSel.closest('label').hidden = true; }
  $('#filtersBtn').addEventListener('click', () => { const on = document.body.classList.toggle('filters-open'); if (on) $('#filtersBlock').scrollIntoView({ behavior: 'smooth', block: 'start' }); });

  /* ---------- CSV ---------- */
  $('#exportBtn').addEventListener('click', () => {
    const V = VIEWS[S.view], rows = sorted();
    const cell = v => { if (v == null || (typeof v === 'number' && !isFinite(v))) return ''; const s = typeof v === 'number' ? String(Math.round(v * 10000) / 10000) : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    const safCols = SAF ? BRS.flatMap((b, i) => [C(`saf${i}`, `FY27 SAFMR ${b}`, r => saf27(r.e, i)), C(`saf150_${i}`, `150% SAFMR ${b}`, r => x150(saf27(r.e, i)))]) : [];
    const cols = [...COLS.filter(c => (c.k !== 'd' || S.ctr) && c.k !== 'saf' && c.k !== 'saf150'), ...safCols, C('lat', 'Latitude', r => r.e.lat), C('lon', 'Longitude', r => r.e.lon), C('approx', 'Location approximate', r => r.e.approx ? 'Y' : '')];
    const csv = [cols.map(c => cell(ttl(c))).join(','), ...rows.map(r => cols.map(c => cell(c.v(r))).join(','))].join('\r\n');
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv' })), download: `hapster-${S.view}-${today}.csv` });
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  });

  /* ---------- about ---------- */
  const nHud = HUD.P.length, nLih = LIH.P.length, nOn = LIH.meta.on_hud, nOnly = LIH.meta.lihtc_only;
  $('#asof').textContent = `${nHud.toLocaleString()} HUD multifamily properties (HUD files ${HUD.meta.hud_built.slice(0, 10)}) · ${nLih.toLocaleString()} LIHTC projects (${nOn.toLocaleString()} at HUD properties; LIHTC lists built ${LIH.meta.lihtc_built})`;
  $('#aboutBody').innerHTML = `<h2>About HAPster</h2>
    <p>HAPster is one map of every located HUD multifamily property and every LIHTC project, with each HUD property's current contract rents against FY2027 FMR and Small Area FMR. Public HUD data only: no password, and nothing proprietary.</p>
    <h3>HUD multifamily properties (slate dots)</h3>
    <ul><li>${nHud.toLocaleString()} properties from HUD's Multifamily Assistance &amp; Section 8 contract, property and active-portfolio files (published ${esc(HUD.meta.hud_built.slice(0, 10))}), with the owner entity, management agent, unit counts, HUD property category, active contract types and the earliest current-term and overall contract expirations. ${HUD.meta.unlocated_left_out.toLocaleString()} property IDs with no usable location are left out (the <a href="classic.html">classic contract rent map</a> still lists them).</li>
      <li>Coordinates come from HUD's <i>Multifamily Properties - Assisted</i> GIS layer; properties it does not locate are placed at their ZIP centroid and drawn hollow ("approximate").</li>
      <li>A property's panel opens with its rents against FMR; below that, sections open for every contract with its rents and utility allowances by bedroom, owner and management contacts, FHA financing and the LIHTC records matched to it.</li></ul>
    ${RENT ? `<h3>% FMR and % SAFMR</h3>
    <ul><li>Each HUD property's current gross rent (contract rent plus utility allowance) by bedroom, from its active Section 8 contracts: the rent shown in a verified HUD document when there is one, else HUD's rent file, else HUD's estimate (marked <sup class="est">e</sup>). Several contracts are combined, weighted by units.</li>
      <li>% FMR divides that rent by the FY2027 FMR for the property's HUD FMR area; % SAFMR divides it by the FY2027 Small Area FMR for its ZIP. For the whole building both are weighted by units across its bedroom sizes. 5+ bedroom units use HUD's rule: the 4BR figure plus 15% per extra bedroom.</li>
      <li>Over 100% means the contract pays above market as HUD measures it. A Mark-to-Market or rent-comparability study, not this ratio, sets what a renewal can pay.</li></ul>` : ''}
    <h3>LIHTC projects (pink dots)</h3>
    <ul><li>${nLih.toLocaleString()} projects: HUD's LIHTC database (projects placed in service through about 2020–2022) plus state housing-agency award and property lists for newer allocations. ${nOn.toLocaleString()} are matched to a HUD property by address, location and name (high or medium confidence) and drawn as a pink ring on that property's dot; ${nOnly.toLocaleString()} are LIHTC-only. ${LIH.meta.lihtc_only_unlocated.toLocaleString()} LIHTC-only records with no location are left out.</li>
      <li>Units = total units; low-income units = the largest low-income count on the project's records; placed-in-service year and credit type come from its latest allocation. Matching is by address and name, so treat a match as a lead to verify, not a conclusion.</li></ul>
    ${SAF ? `<h3>Small Area FMRs</h3>
    <ul><li>HUD's FY2027 (effective 2026-10-01) and FY2026 Small Area Fair Market Rents for ${SAF.meta.fy27_zips.toLocaleString()} ZIP codes, joined on each place's ZIP. The 150% SAFMR column (and the SAFMR column under "Columns") use the bedroom size picked above the table; a place's panel shows every bedroom size and the change from FY2026; the CSV export carries all bedroom sizes and every column.</li>
      <li>SAFMRs are gross rents (rent plus utilities). A ZIP that crosses HUD FMR areas uses its first row in HUD's table (those rows carry the same rents).</li></ul>` : ''}
    ${REAC ? `<h3>Inspection scores (REAC)</h3>
    <ul><li>HUD's physical inspection scores for ${REAC.meta.properties.toLocaleString()} multifamily properties, the last three released per property, from HUD's <a href="${esc(REAC.meta.page)}" target="_blank" rel="noopener">Physical Inspection Scores</a> page (as of ${esc(REAC.meta.asof)}). 0 to 100; under 60 fails. NSPIRE replaced the UPCS standard in October 2023; the letters a/b/c on older scores flag health-and-safety deficiencies (none / some / life-threatening). The "REAC score" column and the "Inspection score" filter use the latest score.</li></ul>` : ''}
    <h3>2027 QCT / DDA</h3>
    <ul><li>HUD's 2027 Qualified Census Tracts and Difficult Development Areas (effective 2027-01-01), tested point-in-polygon for every place. Turn the polygons on from "On the map"; filter by them in the sidebar.</li></ul>
    ${OZ ? `<h3>Opportunity Zones</h3>
    <ul><li>${OZ.meta.counts.hud_in_oz.toLocaleString()} HUD properties and ${OZ.meta.counts.lihtc_in_oz.toLocaleString()} LIHTC projects sit in one of the ${OZ.meta.counts.designated_tracts.toLocaleString()} census tracts designated as Qualified Opportunity Zones in 2018 (Treasury/CDFI Fund list, IRS Notices 2018-48 and 2019-42, tested point-in-polygon against 2010 tract boundaries). The November 2026 redesignation is not applied yet.</li></ul>` : ''}
    ${FLOOD ? `<h3>FEMA flood zones</h3>
    <ul><li>The FEMA National Flood Hazard Layer zone at every place's point (${FLOOD.meta.counts.coordinates_queried.toLocaleString()} points, queried ${esc(FLOOD.meta.sources[0].accessed)}). A, AE, AH, AO, V and VE are Special Flood Hazard Areas (1% annual chance; flood insurance is required on federally backed loans); X is outside them, and "none" means FEMA has no zone mapped there. A point lookup, not a flood determination or an elevation certificate.</li></ul>` : ''}
    ${TERM ? `<h3>Insured loans paid off or ended</h3>
    <ul><li>${TERM.meta.rows.toLocaleString()} HUD-insured multifamily mortgages that ended since 2018 (HUD's terminated multifamily mortgages file, through ${esc(TERM.meta.asof)}); ${TERM.meta.matched_properties.toLocaleString()} are linked to a property here by name, city and ZIP, the rest belong to properties outside HUD's current assisted portfolio. A prepayment is the sale-or-refinance signal; the "FHA loan paid off" filter and the "FHA loan ended" column use the latest one.</li></ul>` : ''}
    ${USDA ? `<h3>USDA Rural Development</h3>
    <ul><li>${USDA.meta.counts.section_515.toLocaleString()} Section 515 and ${USDA.meta.counts.section_538.toLocaleString()} Section 538 multifamily properties from USDA RD's published portfolios (${esc(USDA.meta.as_of.section_515)} / ${esc(USDA.meta.as_of.section_538)}), with loan maturity and prepayment eligibility from the program-exit file. ${USDA.meta.counts.matched_hud.toLocaleString()} are matched to HUD properties and ${USDA.meta.counts.matched_lihtc.toLocaleString()} to LIHTC projects by address and name; the ${USDA.meta.counts.unmatched.toLocaleString()} matched to neither are not drawn yet.</li></ul>` : ''}
    <h3>Soft funding near here</h3>
    <ul><li>California: permanent soft sources on every CTCAC tax-credit deal 2018–2026, from staff reports and applications, with researched program rules. Texas (beta): the same from TDHCA's full applications, but only a sample is parsed so far (18 of about 1,900), so Texas results are illustrative until the rest are processed.</li></ul>
    <h3>Using the map</h3>
    <ul><li>Search finds any HUD property, LIHTC project, state, ZIP, address (Esri geocoder) or coordinates; "Drop a pin" picks any point. The pick becomes the center of an area, and the Nearby tab lists everything within the radius. The In view tab lists whatever is inside the current map window.</li>
      <li>Owner group (likely sponsor): HUD owner entities are usually single-asset LLCs or LPs, so they are grouped by a shared organization email domain (free and ISP mail ignored) or, without one, a shared mailing address. Search a sponsor name or email domain (e.g. "mercyhousing") and pick the owner-group result, or open a HUD property and click "show all" next to its owner group. It is a lead, not proof of control.</li>
      <li>The checkboxes at the top left of the map switch the HUD and LIHTC layers on and off; the "Show" filter in the sidebar does the same with finer splits (for example LIHTC projects that are not HUD properties). Both lists follow the layers and filters.</li>
      <li>"Columns", above the table, adds or hides columns (HUD category, LIHTC year, owner, management agent and more). The choice is remembered in this browser.</li>
      <li>Past ${CAP.toLocaleString()} places in view, the map draws a sample (1 in 2, 1 in 3 …) so the national view still shows the pattern; zoom in to see every place.</li></ul>
    <p class="note">For screening only. HUD and state files lag sales, resyndications and new contracts; verify before relying on any record. Built ${esc(LIH.meta.built)}.</p>`;
  $('#aboutBtn').addEventListener('click', () => $('#about').showModal());

  // One look: Apple (Ben, 2026-12-01). map/themes/apple.css, scoped to body[data-theme="apple"], set in index.html.
  // Filters sidebar: hidden with one click so the map and the list get the room; remembered in this browser.
  function setSide(hidden, save) {
    document.body.classList.toggle('side-hidden', hidden);
    $('#sideBtn').textContent = hidden ? 'Show filters' : 'Hide filters';
    $('#sideBtn').setAttribute('aria-expanded', String(!hidden));
    if (save) { try { localStorage.setItem('hap.side', hidden ? 'hidden' : ''); } catch (_) { /* private mode */ } }
    requestAnimationFrame(() => map.invalidateSize({ pan: false }));
  }
  $('#sideBtn').addEventListener('click', () => setSide(!document.body.classList.contains('side-hidden'), true));
  { let s = ''; try { s = localStorage.getItem('hap.side') || ''; } catch (_) { /* private mode */ } setSide(s === 'hidden', false); }

  /* ---------- go ---------- */
  syncControls();
  hashLock = true; refresh(); hashLock = false;   // the first draw must not overwrite an incoming share link
  const fromHash = () => {
    const h = new URLSearchParams(location.hash.slice(1));
    hashLock = true;
    let changed = false;
    for (const k of HASH_KEYS) if (h.has(k)) { S[k] = h.get(k); changed = true; }
    if (h.has('active')) { S.activeOnly = h.get('active') === '1'; changed = true; }
    if (h.has('spon')) { S.spon = +h.get('spon'); changed = true; }
    if (h.has('br')) { S.br = +h.get('br'); $('#safBr').value = String(S.br); changed = true; }
    if (h.has('r') && +h.get('r') > 0) { S.radius = +h.get('r'); changed = true; }
    const c = h.get('c') && h.get('c').split(',').map(Number);
    if (c && c.length === 2 && c.every(isFinite)) { S.ctr = { lat: c[0], lon: c[1], label: h.get('cl') || 'Shared pin', key: 'pin' }; changed = true; }
    if (h.has('v')) { setView(h.get('v') === 'view' ? 'view' : 'near'); changed = true; }
    if (changed) {
      syncControls(); refresh();
      if (S.ctr && !h.has('sel')) map.fitBounds(L.latLng(S.ctr.lat, S.ctr.lon).toBounds(S.radius * 1609.344 * 2), { padding: [20, 20] });
    }
    const e0 = h.get('sel') && ENT.get(h.get('sel'));
    if (e0 && e0.key !== S.sel && e0.lat != null) { map.setView([e0.lat, e0.lon], 13); selectEnt(e0, false); }
    hashLock = false;
    writeHash();
  };
  const P0 = new URLSearchParams(location.hash.slice(1)).get('p');   // a shared link with the full breakdown open
  fromHash();
  window.addEventListener('hashchange', fromHash);
  if (P0 && window.HAPsterProperty) HAPsterProperty.openSheet(P0, { base: 'screener/', root: '', host: 'map', back: 'Back to the map' }, false, true);
  window.HLMAP = { S, MAPOPT, ENT, ALL, SP, SP_N, map, refresh, setCenter, selectEnt, entOk, nearRows, viewRows, filterToSponsor };
}
})();
