/* Properties: the directory of California Year 15 tax-credit properties (screener/properties.html). Reads screener/dossiers.js, the index
   built by tools/build_dossiers.py (meta, by, D). One row per queued property; a row opens property.html#<slug>. Public-source data only. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const int = v => v == null || v === '' || Number.isNaN(+v) ? '–' : Math.round(+v).toLocaleString('en-US');
  const DS = window.RS_DOSSIERS || { D: {}, by: {}, meta: {} };
  const D = DS.D, SL = Object.keys(D);
  const coN = c => c && c === c.toUpperCase() ? c.toLowerCase().replace(/\b[a-z]/g, m => m.toUpperCase()) : (c || '');
  const vHtml = v => v ? `<span class="b v-${esc(v.replace(/\s/g, ''))}">${esc(v)}</span>` : '';
  const VORD = { traded: 0, 'in motion': 1, usda: 2, quiet: 3, unknown: 4 };
  const Y15B = [['past', 'Year 15 reached (2026 or earlier)', y => y <= 2026], ['27', '2027 to 2030', y => y >= 2027 && y <= 2030], ['31', '2031 to 2035', y => y >= 2031 && y <= 2035], ['36', '2036 and later', y => y >= 2036]];

  $('#asof').textContent = DS.meta && DS.meta.built ? `Built ${DS.meta.built} · ${int(DS.meta.queued)} properties · ${int(DS.meta.done)} dossiers` : '';
  $('#aboutBtn').addEventListener('click', () => $('#about').showModal());

  const S = { q: '', verdict: '', county: '', y15: '', sort: 'y15', limit: 200 };
  const counties = [...new Set(SL.map(s => coN(D[s].co)))].filter(Boolean).sort();
  for (const c of counties) $('#county').insertAdjacentHTML('beforeend', `<option value="${esc(c)}">${esc(c)}</option>`);
  for (const [k, label] of Y15B) $('#y15').insertAdjacentHTML('beforeend', `<option value="${k}">${esc(label)}</option>`);
  const norm = s => (s || '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
  const KEY = {}; for (const s of SL) { const d = D[s]; KEY[s] = norm(`${d.n} ${d.c} ${d.co} ${d.m || ''} ${s}`); }

  function rows() {
    const q = norm(S.q), bucket = Y15B.find(b => b[0] === S.y15);
    let r = SL.filter(s => {
      const d = D[s];
      if (q && !KEY[s].includes(q)) return false;
      if (S.verdict === 'written' ? !d.v : S.verdict === 'open' ? d.v : S.verdict && d.v !== S.verdict) return false;
      if (S.county && coN(d.co) !== S.county) return false;
      if (bucket && !(d.y15 && bucket[2](d.y15))) return false;
      return true;
    });
    const by = {
      y15: (a, b) => (D[a].y15 || 9e3) - (D[b].y15 || 9e3) || D[a].n.localeCompare(D[b].n),
      d: (a, b) => (D[b].d || '').localeCompare(D[a].d || '') || D[a].n.localeCompare(D[b].n),
      u: (a, b) => (D[b].u || 0) - (D[a].u || 0) || D[a].n.localeCompare(D[b].n),
      v: (a, b) => (D[a].v ? VORD[D[a].v] : 9) - (D[b].v ? VORD[D[b].v] : 9) || (D[a].y15 || 9e3) - (D[b].y15 || 9e3) || D[a].n.localeCompare(D[b].n),
      n: (a, b) => D[a].n.localeCompare(D[b].n)
    };
    return r.sort(by[S.sort] || by.y15);
  }

  function renderList() {
    const r = rows(), filt = S.q || S.verdict || S.county || S.y15;
    const written = r.filter(s => D[s].v).length;
    $('#summary').textContent = `${int(r.length)} properties${filt ? ' match' : ''} · ${int(r.reduce((a, s) => a + (D[s].u || 0), 0))} units · ${int(written)} with a dossier · ${int(r.length - written)} still to research`;
    $('#otbl thead').innerHTML = '<tr><th>Property</th><th>City</th><th>County</th><th class="num">Units</th><th class="num">Year 15</th><th>Verdict</th><th>Outcome</th><th>HUD</th><th>Manager</th><th>Dossier</th></tr>';
    $('#otbl tbody').innerHTML = r.slice(0, S.limit).map(s => {
      const d = D[s], href = `property.html#${encodeURIComponent(s)}`;
      return `<tr><td class="wrap"><a href="${href}"><b>${esc(d.n)}</b></a></td><td class="wrap">${esc(d.c || '')}</td><td class="wrap">${esc(coN(d.co))}</td><td class="num">${d.u ? int(d.u) : ''}</td><td class="num">${d.y15 || ''}</td><td>${d.v ? `<a href="${href}" class="plain">${vHtml(d.v)}</a>` : `<span class="subnote">${d.s === 'working' ? 'being written' : 'not yet'}</span>`}</td><td class="wrap">${d.o && d.o !== 'none_seen' && d.o !== 'unknown' ? esc(d.o.replace(/_/g, ' ')) : ''}</td><td>${d.hud ? 'Section 8' : ''}</td><td class="wrap">${esc(d.m || '')}</td><td class="nowrap">${d.d ? esc(d.d) : ''}</td></tr>`;
    }).join('');
    $('#more').innerHTML = r.length > S.limit ? `<button class="btn" id="moreBtn">Show ${int(Math.min(200, r.length - S.limit))} more</button> <span class="subnote">${int(Math.min(S.limit, r.length))} of ${int(r.length)}</span>` : '';
    const mb = $('#moreBtn'); if (mb) mb.addEventListener('click', () => { S.limit += 200; renderList(); });
  }

  const reset = () => { S.limit = 200; renderList(); };
  let t; $('#q').addEventListener('input', e => { S.q = e.target.value; clearTimeout(t); t = setTimeout(reset, 120); });
  for (const k of ['verdict', 'county', 'y15', 'sort']) $('#' + k).addEventListener('change', e => { S[k] = e.target.value; reset(); });
  const qs = new URLSearchParams(location.search);
  for (const k of ['q', 'verdict', 'county', 'y15', 'sort']) if (qs.get(k)) { S[k] = qs.get(k); const el = $('#' + k); if (el) el.value = S[k]; }
  renderList();
})();
