/* Property view: the full breakdown of one California Year 15 property, shared by three hosts. On screener/property.html it
   is the page (mode "page"); on the map and inside the rent screener it opens as a sheet over the side panel (mode "sheet"),
   and closing the sheet puts the earlier view back untouched. Reads screener/dossiers/<slug>.js (the dossier plus its context
   block, built by tools/build_dossiers.py) and, when a property is not written yet or the route is an id, screener/dossiers.js.
   Public-source data only; every statement keeps its numbered source; inferences stay labelled. */
window.HAPsterProperty = (() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ok = v => v != null && v !== '' && !Number.isNaN(+v);
  const int = v => ok(v) ? Math.round(+v).toLocaleString('en-US') : '–';
  const money = v => ok(v) ? (+v >= 1e6 ? `$${(+v / 1e6).toFixed(+v >= 1e8 ? 0 : 1)}M` : `$${Math.round(+v).toLocaleString('en-US')}`) : '–';
  const VCLS = { traded: 'rc-bad', 'in motion': 'rc-mid', quiet: 'rc-good' };
  const vHtml = v => v ? `<span class="rc ${VCLS[v] || ''}">${esc(v)}</span>` : '';
  const KINDW = { fact: 'Fact', inference: 'Inference', verdict: 'Verdict', signal: 'Signal' };
  const ROLE = { dev: 'developer', gp: 'general partner', parent: 'GP parent', mgmt: 'management', applicant: 'applicant', owner: 'owner', sponsor: 'sponsor', 'hud owner': 'HUD owner entity', 'hud mgmt': 'HUD management agent' };
  const reacCls = s => s >= 90 ? 'rc-good' : s >= 60 ? 'rc-mid' : 'rc-bad';
  const loadScript = (src, done) => new Promise((res, rej) => { if (done()) return res(done()); const el = document.createElement('script'); el.src = src; el.onload = () => (done() ? res(done()) : rej(new Error('empty'))); el.onerror = rej; document.head.appendChild(el); });
  const loadIndex = base => loadScript(`${base}dossiers.js?v=${window.RS_BUILD || 1}`, () => window.RS_DOSSIERS).catch(() => null);
  const loadDossier = (base, s) => loadScript(`${base}dossiers/${encodeURIComponent(s)}.js?v=${window.RS_BUILD || 1}`, () => (window.RS_DOSSIER || {})[s]).catch(() => null);
  const link = (u, label) => u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(label || u.replace(/^https?:\/\/(www\.)?/, '').replace(/\/.*$/, ''))}</a>` : '';
  const tile = (v, l) => `<div class="tile"><b>${v}</b><span>${l}</span></div>`;
  const kvRow = (k, v) => v ? `<dt>${k}</dt><dd>${v}</dd>` : '';
  /* The host: C.base is the path from the host page to the screener folder ('' on the screener pages, 'screener/' on the map);
     C.root is the path to the site root; C.el is where the view renders; C.host names the page the sheet sits on. */
  const C = { base: '', root: '../', el: null, mode: 'page', host: '', back: '' };
  const pageLink = s => `${C.base}property.html#${encodeURIComponent(s)}`;
  const propA = (s, label) => `<a href="${pageLink(s)}" data-prop="${esc(s)}">${label}</a>`;
  const crumbs = () => C.mode === 'sheet' ? `<p class="crumbs"><button type="button" class="back" data-back>‹ ${esc(C.back || 'Back')}</button></p>` : `<p class="crumbs"><a href="${C.base}properties.html">‹ All properties</a></p>`;
  const screenerBtn = c => C.host === 'screener' ? '' : `<a class="btn small" href="${screenerHref(c)}">Screener</a>`;

  /* ---------- the dossier, section by section ---------- */
  function sections(x, c) {
    const SRC = x.sources || {}, order = new Map();
    const refs = r => (r || []).map(k => { if (!order.has(k)) order.set(k, order.size + 1); const n = order.get(k), f = SRC[k]; const t = f ? esc(f.label || f.url || k) : esc(k); return f && f.url ? `<sup><a href="${esc(f.url)}" target="_blank" rel="noopener" title="${t}">${n}</a></sup>` : `<sup title="${t}">${n}</sup>`; }).join('');
    const txt = t => esc(t).replace(/\b(Inferred|Inference|Inferred from the pattern)(:)/g, '<span class="infer">$1$2</span>');
    const paras = list => (list || []).map(p => `<p>${txt(p.t)}${refs(p.r)}</p>`).join('');
    const out = [];   // [id, title, html]
    const sec = (id, title, html, n) => { if (html) out.push([id, title, html, n]); };
    sec('story', 'The short story', paras(x.story));
    // the building
    const pv = x.preview || {}, mg = pv.management || {}, mp = pv.maps || {}, ps = pv.sources || {};
    const srcLink = k => ps[k] ? ` <a class="tiny" href="${esc(ps[k])}" target="_blank" rel="noopener">source</a>` : '';
    const where = c.hud_rec ? [c.hud_rec.addr, c.hud_rec.city, c.hud_rec.st, c.hud_rec.zip].filter(Boolean).join(', ') : c.addr || '';
    const ll = c.ll;
    const gmap = mp.map || `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(where || (ll ? `${ll[0]},${ll[1]}` : x.name))}`;
    const gsv = mp.street_view || (ll ? `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${ll[0]},${ll[1]}` : null);
    const gsat = mp.satellite || (ll ? `https://www.google.com/maps/@${ll[0]},${ll[1]},19z/data=!3m1!1e3` : null);
    let kv = '<dl class="kv">';
    kv += `<dt>See it</dt><dd>${[link(gmap, 'Google Maps'), link(gsv, 'Street View'), link(gsat, 'Satellite')].filter(Boolean).join(' · ')}</dd>`;
    kv += `<dt>Photos</dt><dd>${pv.photos && pv.photos.length ? pv.photos.slice(0, 8).map(u => link(u)).join(' · ') + ' <span class="muted">(pages that show the building; nothing is copied)</span>' : '<span class="muted">No public photo page found</span>'}</dd>`;
    kv += kvRow('Property website', link(pv.website));
    kv += kvRow('Management', mg.name || mg.website ? `${esc(mg.name || '')}${mg.website ? ` · ${link(mg.website)}` : ''}${srcLink('management')}` : (c.hud_rec && c.hud_rec.mgmt ? `${esc(c.hud_rec.mgmt)} <span class="muted">(HUD management agent)</span>` : ''));
    kv += `<dt>Year built</dt><dd>${pv.year_built ? esc(pv.year_built) + srcLink('year_built') : '<span class="muted">unknown</span>'}</dd>`;
    kv += kvRow('Stories', pv.stories ? esc(pv.stories) + srcLink('stories') : '');
    kv += kvRow('Construction', pv.construction ? esc(pv.construction) + srcLink('construction') : '');
    kv += kvRow('Rehabbed', pv.rehab_years && pv.rehab_years.length ? pv.rehab_years.map(esc).join(', ') + srcLink('rehab_years') : '');
    kv += kvRow('Units', c.units != null ? `${int(c.units)}${c.lih_rec && ok(c.lih_rec.li_units) ? ` · ${int(c.lih_rec.li_units)} low-income` : ''}${c.hud_rec && ok(c.hud_rec.assisted) ? ` · ${int(c.hud_rec.assisted)} HUD-assisted` : ''}` : '');
    kv += kvRow('Zone', [c.qct && '2027 Qualified Census Tract', c.dda && '2027 Difficult Development Area'].filter(Boolean).join(' · '));
    kv += '</dl>';
    sec('building', 'The building', kv);
    // the capital strategy
    const st = x.strategy || {};
    if ((x.play && x.play.length) || st.summary) {
      let b = paras(x.play);
      const tags = [...new Set([].concat(st.structure || [], st.plays || []))];
      if (tags.length) b += `<p>${tags.map(t => `<span class="tag">${esc(String(t).replace(/_/g, ' '))}</span>`).join('')}</p>`;
      const eq = st.equity || {};
      if (eq.investor || eq.amount) b += `<p class="note">Equity: ${esc(eq.investor || 'investor not named')}${eq.amount ? ' ' + money(eq.amount) : ''}${ok(eq.price_per_credit) ? ` at $${Number(eq.price_per_credit).toFixed(2)} per credit` : ''}</p>`;
      if (st.outcome_after) b += `<p class="note">Seen since: <b>${esc(String(st.outcome_after).replace(/_/g, ' '))}</b></p>`;
      sec('strategy', 'The capital strategy', b);
    }
    // ownership chain
    if (x.chain && x.chain.rows && x.chain.rows.length) {
      let t = `<div class="scrollx"><table class="dt"><thead><tr>${x.chain.cols.map(cc => `<th>${esc(cc)}</th>`).join('')}</tr></thead><tbody>`;
      for (const r of x.chain.rows) t += `<tr>${r.c.map((cc, i) => `<td class="wrap">${txt(cc)}${i === r.c.length - 1 ? refs(r.r) : ''}</td>`).join('')}</tr>`;
      sec('chain', 'Ownership chain', t + '</tbody></table></div>');
    }
    // tax-credit history: the queue's awards, the HUD LIHTC record, resyndication
    {
      let b = '<dl class="kv">';
      const aw = [...new Set(c.awards || [])];
      b += kvRow('CTCAC awards', aw.length ? esc(aw.join(' → ')) : '');
      b += kvRow('CTCAC number', c.ids.filter(k => /^CA-\d{4}-\d+$/.test(k)).map(esc).join(', '));
      if (c.lih_rec) b += kvRow("HUD LIHTC record", `${esc(c.lih_rec.id)} · ${esc(c.lih_rec.credit || 'credit type not on file')} · placed in service ${esc(c.lih_rec.pis || '?')}${ok(c.lih_rec.li_units) ? ` · ${int(c.lih_rec.li_units)} low-income units` : ''} <span class="muted">(HUD LIHTC database ${esc(c.lih_rec.as_of || '')})</span>`);
      b += kvRow('Year 15', c.y15 ? `${esc(c.y15)}${c.y15_est ? ' <span class="muted">(estimated from the award year)</span>' : ''}` : '');
      b += kvRow('Resyndicated', c.resyn ? 'Yes: a later award on the same property' : '');
      b += kvRow('Credit', st.credit ? esc(st.credit) : '');
      b += kvRow('Developer at award', c.developer ? esc(c.developer) : '');
      b += kvRow('General partner at award', c.gp ? esc(c.gp) : '');
      b += '</dl>';
      sec('credits', 'Tax-credit history', b);
    }
    // debt and HAP
    {
      let b = '';
      const hd = (st.hard_debt || []).filter(r => r && (r.product || r.lender || r.amount));
      if (hd.length) {
        b += `<div class="scrollx"><table class="dt"><thead><tr><th>Hard debt</th><th>Lender</th><th class="num">Amount</th><th class="num">Rate</th><th class="num">Term</th><th>Year</th></tr></thead><tbody>`;
        for (const r of hd) b += `<tr><td>${esc(r.product || '–')}</td><td class="wrap">${esc(r.lender || '–')}</td><td class="num">${money(r.amount)}</td><td class="num">${ok(r.rate) ? (r.rate < 1 ? (r.rate * 100).toFixed(2) : Number(r.rate).toFixed(2)) + '%' : '–'}${r.rate_kind && r.rate_kind !== 'null' ? ` <span class="muted">${esc(r.rate_kind)}</span>` : ''}</td><td class="num">${ok(r.term_years) ? r.term_years + ' y' : '–'}</td><td>${esc(r.year || '–')}</td></tr>`;
        b += '</tbody></table></div>';
      }
      const soft = (st.soft || []).filter(r => r && (r.program || r.lender));
      if (soft.length) b += `<p class="note">Soft: ${soft.map(r => `${esc(r.program || r.lender)}${r.amount ? ' ' + money(r.amount) : ''}${r.year ? ` (${esc(r.year)})` : ''}`).join(' · ')}</p>`;
      if (c.hud_rec) {
        const h = c.hud_rec;
        b += `<h3>HUD</h3><dl class="kv">${kvRow('HUD property', `${esc(h.name)} · ${esc(h.id)} <span class="muted">(HUD files ${esc(h.as_of || '')})</span>`)}${kvRow('Category', esc(h.category || ''))}${kvRow('Active contracts', h.contracts ? `${h.contracts} (${esc(h.doc_types || 'type not on file')}) · current term ends ${esc(h.term_end || '?')} · overall expiration ${esc(h.overall_exp || '?')}` : "None in HUD's active list")}${kvRow('Owner entity', esc(h.owner || ''))}${kvRow('Management agent', esc(h.mgmt || ''))}${kvRow('Units', ok(h.total) ? `${int(h.total)} total · ${int(h.assisted)} assisted` : '')}</dl>`;
      } else if (c.hud_contracts || c.hud_owner) b += `<h3>HUD</h3><dl class="kv">${kvRow('Active contracts', c.hud_contracts ? `${c.hud_contracts}${c.hap_term_end ? ` · term ends ${esc(c.hap_term_end)}` : ''}` : '')}${kvRow('Owner entity', esc(c.hud_owner || ''))}</dl>`;
      if (c.usda) b += `<p class="note">USDA Rural Development Section ${esc(c.usda)} property.</p>`;
      if (c.reac && c.reac.length) b += `<h3>Inspections</h3><p class="reacline">${c.reac.map(r => `<span class="rc ${reacCls(r[0])}">${r[0]}${esc(r[1] || '')}</span> <span class="muted">${esc(r[2])}</span>`).join(' · ')} <span class="muted">· REAC and NSPIRE physical inspection scores, newest first</span></p>`;
      b += `<p class="tiny">Contract rents, the gap to market and the rent studies nearby are in the ${rentLink(c)}.</p>`;
      sec('debt', 'Debt, HAP and inspections', b);
    }
    // news
    if (x.news && x.news.length) {
      const ago = d => { if (!d) return ''; const m = /^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?/.exec(d); if (!m) return d.toUpperCase(); const dt = new Date(+m[1], m[2] ? +m[2] - 1 : 0, m[3] ? +m[3] : 1), days = Math.floor((Date.now() - dt) / 864e5); if (days < 0) return d; if (days < 1) return 'TODAY'; if (days < 30) return `${days}D AGO`; if (days < 365) return `${Math.floor(days / 30)}MO AGO`; return `${Math.floor(days / 365)}Y AGO`; };
      const host = u => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (_) { return ''; } };
      const fromTimeline = x.news.every(nw => nw.k === 'event');
      let t = '<div class="newsgrid">';
      for (const nw of x.news) {
        const head = nw.h || nw.u || 'untitled', hst = host(nw.u), outlet = nw.o || hst || 'source';
        const kind = nw.k && nw.k !== 'event' && nw.k !== 'other' ? nw.k : (hst ? hst : 'news');
        const tl = `<div class="newstile"><span>${esc(outlet.trim().charAt(0).toUpperCase() || '·')}</span><em>${esc(outlet)}</em></div>`;
        const pic = nw.i ? `<div class="newspic"><img src="${esc(nw.i)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.classList.add('broken')">${tl}</div>` : tl;
        const card = pic + `<div class="newsmeta"><span>${esc(kind.replace(/_/g, ' '))}</span><span>${esc(ago(nw.d))}</span></div><div class="newshead">${esc(head)}</div>` + (nw.s ? `<div class="newssum">${txt(nw.s)}</div>` : '') + (nw.r && nw.r.length ? `<div class="newsrefs">${refs(nw.r)}</div>` : '');
        t += nw.u ? `<a class="newscard" href="${esc(nw.u)}" target="_blank" rel="noopener" title="${esc(nw.d || '')}">${card}</a>` : `<div class="newscard" title="${esc(nw.d || '')}">${card}</div>`;
      }
      t += '</div>';
      if (fromTimeline) t += '<p class="tiny muted">Drawn from the dossier\'s dated events; this dossier predates the news table.</p>';
      sec('news', 'News and press', t, x.news.length);
    }
    if (x.signals && x.signals.length) sec('signals', 'Signals for a buyer', `<ul class="dos-list">${x.signals.map(sg => `<li>${sg.k ? `<span class="b ${esc(sg.k)}">${esc(KINDW[sg.k] || sg.k)}</span> ` : ''}${txt(sg.t)}${refs(sg.r)}</li>`).join('')}</ul>`);
    if (x.questions && x.questions.length) sec('questions', 'Open questions', `<ol class="dos-list">${x.questions.map(qq => `<li>${txt(qq.t)}${refs(qq.r)}</li>`).join('')}</ol>`);
    if (x.events && x.events.length) {
      let t = `<div class="scrollx"><table class="dt"><thead><tr><th>Date</th><th>Event</th><th class="num">Amount</th><th>Detail</th><th>Confidence</th></tr></thead><tbody>`;
      for (const ev of x.events) t += `<tr><td class="nowrap">${esc(ev.date || '')}</td><td>${esc(String(ev.kind || '').replace(/_/g, ' '))}</td><td class="num">${money(ev.amount)}</td><td class="wrap">${esc(ev.detail || '')}${ev.parties ? ` <span class="muted">${esc(ev.parties)}</span>` : ''}${ev.source && /^https?:/.test(ev.source) ? ` <a href="${esc(ev.source)}" target="_blank" rel="noopener">source</a>` : ''}</td><td>${esc(ev.confidence || '')}</td></tr>`;
      sec('timeline', 'Timeline', t + '</tbody></table></div>', x.events.length);
    }
    if (order.size) sec('sources', 'Sources', `<ol class="dos-src">${[...order.keys()].map(k => { const f = SRC[k] || {}; return `<li>${f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.label || f.url)}</a>` : esc(f.label || k)}</li>`; }).join('')}</ol>`, order.size);
    return out;
  }
  const screenerHref = c => { const id = c.hud_rec ? c.hud_rec.id : (c.ids || []).find(k => /^\d{9}$/.test(k)); const lih = (c.lih_rec && c.lih_rec.id) || (c.ids || []).find(k => /^CAA/.test(k)); return `${C.base}index.html?st=CA#sel=${encodeURIComponent(id || (lih ? 'L:' + lih : ''))}`; };
  const mapHref = c => { const id = c.hud_rec ? c.hud_rec.id : (c.ids || []).find(k => /^\d{9}$/.test(k)); const lih = (c.lih_rec && c.lih_rec.id) || (c.ids || []).find(k => /^CAA/.test(k)); return id ? `${C.root}index.html#sel=${encodeURIComponent(id)}` : lih ? `${C.root}index.html#sel=${encodeURIComponent('L:' + lih)}` : `${C.root}index.html`; };
  const mapBtn = (c, cls) => C.host === 'map' ? '' : `<a class="${cls}" href="${mapHref(c)}">Open on the map</a>`;
  const rentLink = c => { const id = c.hud_rec ? c.hud_rec.id : (c.ids || []).find(k => /^\d{9}$/.test(k)); const lih = (c.lih_rec && c.lih_rec.id) || (c.ids || []).find(k => /^CAA/.test(k)); return `<a href="index.html?st=CA#sel=${encodeURIComponent(id || (lih ? 'L:' + lih : ''))}">screener</a>`; };

  /* ---------- the rail ---------- */
  function railHtml(x, c, slug) {
    let h = '<div id="railmap" class="railmap"></div>';
    const hudId = c.hud_rec ? c.hud_rec.id : (c.ids || []).find(k => /^\d{9}$/.test(k));
    const lihId = (c.lih_rec && c.lih_rec.id) || (c.ids || []).find(k => /^CAA/.test(k));
    h += `<p class="raillinks">${mapBtn(c, 'btn small on')}${screenerBtn(c)}<a class="btn small" href="${C.base}owners.html">Owners</a></p>`;
    let d = '<dl class="kv">';
    d += kvRow('Year 15', c.y15 ? `${esc(c.y15)}${c.y15_est ? ' <span class="muted">est.</span>' : ''}` : '');
    if (c.hud_rec) { d += kvRow('HAP term ends', esc(c.hud_rec.term_end || '')); d += kvRow('Overall expiration', c.hud_rec.overall_exp && c.hud_rec.overall_exp !== c.hud_rec.term_end ? esc(c.hud_rec.overall_exp) : ''); }
    else d += kvRow('HAP term ends', esc(c.hap_term_end || ''));
    if (c.lih_rec) d += kvRow('Placed in service', esc(c.lih_rec.pis || ''));
    if (c.reac && c.reac.length) d += kvRow('Last inspection', `<span class="rc ${reacCls(c.reac[0][0])}">${c.reac[0][0]}${esc(c.reac[0][1] || '')}</span> <span class="muted">${esc(c.reac[0][2])}</span>`);
    d += kvRow('Dossier', `${vHtml(x.verdict)} <span class="muted">${esc(x.date)}</span>`);
    d += '</dl>';
    h += `<h3>Dates</h3>${d}`;
    let i = '<dl class="kv">';
    i += kvRow('HUD property', hudId ? esc(hudId) : '');
    i += kvRow('HUD LIHTC', lihId ? esc(lihId) : '');
    i += kvRow('CTCAC', c.ids.filter(k => /^CA-\d{4}-\d+$/.test(k)).map(esc).join(', '));
    i += '</dl>';
    h += `<h3>Ids</h3>${i}`;
    if (c.owners && c.owners.length) {
      h += `<h3>Owners and deal team</h3><ul class="ownlist">${c.owners.map(o => { const hqCity = o.hq ? o.hq.split(',').pop().trim() : ''; return `<li><span class="role">${esc(o.roles.split(',').map(r => ROLE[r] || r).join(', '))}</span><span><a href="${C.base}owners.html#org/${encodeURIComponent(o.slug)}"><b>${esc(o.n)}</b></a> <span class="muted">${o.k ? esc(o.k) : ''}${o.np ? ` · ${int(o.np)} ${o.np === 1 ? 'property' : 'properties'}` : ''}${o.st && o.st.length ? ` · ${esc(o.st.join(' '))}` : ''}${hqCity && !/^(suite|ste\.?|floor|fl\.?|#|\d)/i.test(hqCity) ? ` · ${esc(hqCity)}` : ''}</span></span></li>`; }).join('')}</ul><p class="hint">Resolved from HUD's contacts and CTCAC filings by shared email domain, office and phone: a lead, not proof.</p>`;
    }
    if (c.near && c.near.length) {
      h += `<h3>Year 15 properties within 5 miles <span class="muted">· ${int(c.near_total)}</span></h3><ul class="nearlist">${c.near.map(n => `<li><span class="mi">${n.mi.toFixed(1)} mi</span><span>${n.s === 'done' ? propA(n.slug, esc(n.n)) : esc(n.n)} <span class="muted">${esc(n.c)}${ok(n.u) ? ` · ${int(n.u)} u` : ''}${n.y15 ? ` · Y15 ${n.y15}` : ''}</span> ${n.v ? vHtml(n.v) : `<span class="muted tiny">${n.s === 'working' ? 'being written' : 'queued'}</span>`}</span></li>`).join('')}</ul>${c.near_total > c.near.length ? `<p class="tiny muted">Nearest ${c.near.length} shown.</p>` : ''}`;
      if (ok(c.hud_5mi) || ok(c.lihtc_5mi)) h += `<p class="tiny muted">All HUD properties within 5 miles: ${int(c.hud_5mi)} · all LIHTC projects: ${int(c.lihtc_5mi)} (on the map).</p>`;
    }
    return h;
  }
  function drawMap(c) {
    const el = $('#railmap', C.el); if (!el || !window.L || !c.ll) { if (el) el.remove(); return; }
    const map = L.map(el, { zoomControl: false, attributionControl: false, scrollWheelZoom: false, dragging: false, doubleClickZoom: false, boxZoom: false, keyboard: false, touchZoom: false });
    const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
    L.tileLayer(`${ESRI}Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 19, maxNativeZoom: 16 }).addTo(map);
    const pts = [[c.ll[0], c.ll[1]]];
    for (const n of (c.near || [])) { L.circleMarker([n.ll[0], n.ll[1]], { radius: 4, color: '#fff', weight: 1, fillColor: n.v === 'traded' ? '#b42318' : n.v === 'in motion' ? '#b45309' : '#6e6e73', fillOpacity: .9 }).addTo(map).bindTooltip(`${n.n} · ${n.mi} mi`); pts.push([n.ll[0], n.ll[1]]); }
    L.circleMarker([c.ll[0], c.ll[1]], { radius: 7, color: '#fff', weight: 2, fillColor: '#0071e3', fillOpacity: 1 }).addTo(map);
    if (pts.length > 1) map.fitBounds(pts, { padding: [18, 18], maxZoom: 13 }); else map.setView(pts[0], 14);
    L.circle([c.ll[0], c.ll[1]], { radius: 8046.7, color: '#0071e3', weight: 1, fill: false, dashArray: '3 4', opacity: .5 }).addTo(map);
  }

  /* ---------- the page ---------- */
  function render(x, slug) {
    const c = x.ctx || { ids: [] };
    const where = c.hud_rec ? [c.hud_rec.addr, [c.hud_rec.city, c.hud_rec.st].filter(Boolean).join(', '), c.hud_rec.zip].filter(Boolean).join(', ') : c.addr || '';
    const badges = `${c.hud_rec || c.hud_contracts ? '<span class="b hud">HUD</span>' : ''}<span class="b lih">LIHTC</span>`;
    const head = `<h1 class="propname">${esc(x.name)} ${badges}</h1>
      <p class="propwhere">${esc(where)}${c.county ? ` · ${esc(c.county)} County` : ''}${where ? ` · <a href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(where)}" target="_blank" rel="noopener">Google Maps</a>` : ''}</p>
      <p class="dos-meta">${vHtml(x.verdict)} Research dossier written ${esc(x.date)} by an agent from public sources; every fact cites a source and inferences say so. Not reviewed by a person.</p>`;
    const pv = x.preview || {}, st = x.strategy || {};
    const tiles = [];
    if (c.units != null) tiles.push([int(c.units), c.hud_rec && ok(c.hud_rec.assisted) && c.hud_rec.assisted !== c.units ? `units · ${int(c.hud_rec.assisted)} assisted` : 'units']);
    if (pv.year_built) tiles.push([esc(pv.year_built), 'year built']);
    if (c.y15) tiles.push([esc(c.y15), 'Year 15']);
    if (c.lih_rec && c.lih_rec.pis) tiles.push([esc(c.lih_rec.pis), 'placed in service']);
    if (st.credit || (c.lih_rec && c.lih_rec.credit)) tiles.push([esc(st.credit || c.lih_rec.credit), 'credit']);
    if (c.hud_rec) tiles.push([c.hud_rec.contracts ? `${c.hud_rec.contracts} ${esc(c.hud_rec.doc_types || '')}`.trim() : 'None', c.hud_rec.contracts === 1 ? 'active contract' : 'active contracts']);
    if (c.hud_rec && c.hud_rec.term_end) tiles.push([esc(c.hud_rec.term_end.slice(0, 4)), 'HAP term ends']);
    if (c.reac && c.reac.length) tiles.push([`<span class="rc ${reacCls(c.reac[0][0])}">${c.reac[0][0]}${esc(c.reac[0][1] || '')}</span>`, `inspection ${esc(c.reac[0][2].slice(0, 4))}`]);
    if (st.outcome_after && !/^(unknown|none_seen|none)$/.test(st.outcome_after)) tiles.push([esc(String(st.outcome_after).replace(/_/g, ' ')), 'seen since']);
    if (c.resyn) tiles.push(['Yes', 'resyndicated']);
    if (c.usda) tiles.push([`USDA ${esc(c.usda)}`, 'rural development']);
    if (c.qct || c.dda) tiles.push([[c.qct && 'QCT', c.dda && 'DDA'].filter(Boolean).join(' + '), '2027']);
    const tileHtml = `<div class="tiles">${tiles.map(([v, l]) => tile(v, l)).join('')}</div>`;
    const secs = sections(x, c);
    const SHORT = { story: 'Story', building: 'Building', strategy: 'Strategy', chain: 'Ownership', credits: 'Tax credits', debt: 'Debt & HAP', news: 'News', signals: 'Signals', questions: 'Questions', timeline: 'Timeline', sources: 'Sources' };
    const nav = `<div class="localnav"><div class="in"><span class="lname">${esc(x.name)}${vHtml(x.verdict)}</span><nav>${secs.map(([id, t, , n]) => `<a href="#${encodeURIComponent(slug)}/${id}" data-sec="${id}">${esc(SHORT[id] || t)}${n ? `<span class="n">${int(n)}</span>` : ''}</a>`).join('')}</nav><span class="acts">${mapBtn(c, 'btn small on')}${screenerBtn(c)}<button class="btn small" id="printBtn2">Print</button></span></div></div>`;
    const main = secs.map(([id, t, h, n]) => `<section class="psec" id="sec-${id}"><h2>${esc(t)}${n ? ` <span class="muted">· ${int(n)}</span>` : ''}</h2>${h}</section>`).join('');
    C.el.innerHTML = `${nav}<div class="propwrap">${crumbs()}<header class="prophead card">${head}${tileHtml}</header><div class="propcols"><main class="propmain dos card">${main}</main><aside class="proprail card">${railHtml(x, c, slug)}</aside></div></div>`;
    if (C.mode === 'page') { document.title = `${x.name} · HAPster`; const asof = $('#asof'); if (asof) asof.textContent = `Dossier ${x.date}${c.hud_rec ? ` · HUD files ${(c.hud_rec.as_of || '').slice(0, 10)}` : ''}`; }
    $('#printBtn2', C.el).addEventListener('click', () => window.print());
    $$('.localnav nav a', C.el).forEach(a => a.addEventListener('click', e => { e.preventDefault(); const s = $(`#sec-${a.dataset.sec}`, C.el); if (s) s.scrollIntoView({ behavior: 'smooth', block: 'start' }); if (C.mode === 'page') history.replaceState(null, '', a.getAttribute('href')); }));
    spy();
    drawMap(c);
  }
  let spyObs = null;
  function spy() {
    if (spyObs) spyObs.disconnect();
    const links = $$('.localnav nav a', C.el), secs = $$('.psec', C.el); if (!links.length || !('IntersectionObserver' in window)) return;
    const seen = new Map();
    spyObs = new IntersectionObserver(es => {
      for (const e of es) seen.set(e.target.id, e.isIntersecting ? e.intersectionRatio : 0);
      let best = null, bestTop = Infinity;
      for (const sc of secs) { const r = sc.getBoundingClientRect(); if (r.bottom > 120 && r.top < bestTop) { bestTop = r.top; best = sc; } }
      if (!best) return;
      const id = best.id.replace(/^sec-/, '');
      for (const a of links) a.classList.toggle('cur', a.dataset.sec === id);
      const cur = links.find(a => a.classList.contains('cur')); if (cur) cur.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }, { root: C.mode === 'sheet' ? C.el : null, rootMargin: '-110px 0px -60% 0px', threshold: [0, .1, .5, 1] });
    secs.forEach(sc => spyObs.observe(sc));
  }
  function renderQueued(rec, slug) {
    const why = rec.s === 'working' ? 'The research dossier for this property is being written now.' : 'This property is in the California Year 15 queue; its research dossier has not been written yet.';
    const D = window.RS_DOSSIERS, meta = D && D.meta;
    C.el.innerHTML = `<div class="propwrap">${crumbs()}<header class="prophead card"><h1 class="propname">${esc(rec.n)} <span class="b lih">LIHTC</span></h1><p class="propwhere">${esc([rec.c, rec.co && rec.co + ' County'].filter(Boolean).join(' · '))}</p>
      <div class="tiles">${rec.u != null ? tile(int(rec.u), 'units') : ''}${rec.y15 ? tile(esc(rec.y15), 'Year 15') : ''}${rec.ct ? tile(esc(rec.ct), 'CTCAC') : ''}</div>
      <p class="note">${why}${meta ? ` ${int(meta.done)} of ${int(meta.queued)} are done.` : ''}</p>
      <p class="raillinks">${C.host === 'map' ? '' : rec.hud ? `<a class="btn small on" href="${C.root}index.html#sel=${encodeURIComponent(rec.hud)}">Open on the map</a>` : rec.lih ? `<a class="btn small on" href="${C.root}index.html#sel=${encodeURIComponent('L:' + rec.lih)}">Open on the map</a>` : ''}</p></header></div>`;
    if (C.mode === 'page') document.title = `${rec.n} · HAPster`;
  }
  const notFound = what => { C.el.innerHTML = `<div class="propwrap">${crumbs()}<header class="prophead card"><h1 class="propname">No page for ${esc(what)}</h1><p class="note">No property in the California Year 15 set has this page name. <a href="${C.base}properties.html?q=${encodeURIComponent(String(what).replace(/-/g, ' '))}">Search the directory</a> for it, or the <a href="${C.root}index.html">map</a> for anything else.</p></header></div>`; };

  /* ---------- hosts ---------- */
  async function show(slug, o) {
    Object.assign(C, { base: '', root: '../', mode: 'page', host: '', back: '' }, o || {});
    const x = await loadDossier(C.base, slug);
    if (x) { render(x, slug); return x; }
    const D = await loadIndex(C.base); const rec = D && D.D && D.D[slug];
    if (rec) renderQueued(rec, slug); else notFound(slug);
    return null;
  }
  /* The sheet: the view over the host page, under the site bar. Opening pushes a history entry (the hash gains p=<slug>), so the
     browser's Back closes it, as does Escape and the ‹ Back button; the host page underneath is never redrawn. */
  const SHEET = { el: null, slug: null, o: null, pushed: false };
  function sheetEl() {
    if (SHEET.el) return SHEET.el;
    const el = document.createElement('div'); el.id = 'propsheet'; el.className = 'propsheet'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Property'); el.hidden = true;
    el.addEventListener('click', e => {
      if (e.target.closest('[data-back]')) { closeSheet(); return; }
      const a = e.target.closest('a[data-prop]'); if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); openSheet(a.dataset.prop, SHEET.o, true); }
    });
    document.body.appendChild(el);
    window.addEventListener('keydown', e => { if (e.key === 'Escape' && SHEET.slug) { e.stopPropagation(); closeSheet(); } }, true);   // capture: the host's own Escape (close the side panel) must not fire
    window.addEventListener('popstate', () => { const p = new URLSearchParams(location.hash.slice(1)).get('p'); if (!p && SHEET.slug) teardown(); else if (p && p !== SHEET.slug && SHEET.o) openSheet(p, SHEET.o, false, true); });
    SHEET.el = el; return el;
  }
  const hashWith = p => { const h = new URLSearchParams(location.hash.slice(1)); if (p) h.set('p', p); else h.delete('p'); const s = h.toString(); return s ? '#' + s : location.pathname + location.search; };
  async function openSheet(slug, o, replace, fromPop) {
    const el = sheetEl(); SHEET.o = o || {}; const first = !SHEET.slug; SHEET.slug = slug;
    if (first && !fromPop) { history.pushState({ hapSheet: 1 }, '', hashWith(slug)); SHEET.pushed = true; } else history.replaceState(history.state, '', hashWith(slug));
    el.hidden = false; document.body.classList.add('sheet-open'); el.scrollTop = 0;
    el.innerHTML = '<div class="propwrap"><p class="note">Loading…</p></div>';
    await show(slug, Object.assign({ el, mode: 'sheet', back: SHEET.o.back || 'Back' }, SHEET.o));
    if (SHEET.slug === slug) { el.scrollTop = 0; const bk = $('[data-back]', el); if (bk) bk.focus({ preventScroll: true }); }
  }
  function teardown() { if (!SHEET.el) return; SHEET.el.hidden = true; SHEET.el.innerHTML = ''; SHEET.slug = null; SHEET.pushed = false; document.body.classList.remove('sheet-open'); if (spyObs) spyObs.disconnect(); }
  function closeSheet() {
    if (!SHEET.slug) return;
    if (SHEET.pushed && history.state && history.state.hapSheet) { history.back(); return; }   // popstate finishes the close
    history.replaceState(null, '', hashWith(null)); teardown();
  }
  const sheetSlug = () => SHEET.slug;
  return { show, loadIndex, loadDossier, openSheet, closeSheet, sheetSlug, esc, int, vHtml };
})();
