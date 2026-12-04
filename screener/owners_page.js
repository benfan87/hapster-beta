/* Owners: who is behind the assisted and tax-credit housing (HUD Section 8 nationwide, CTCAC deals in California, nine other states' award lists). Reads screener/owners.js (the index, built by tools/build_owners.py)
   and screener/owners/<slug>.js (one profile, loaded when opened). Public-source data only; people by name and role. */
(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const int = v => v == null || v === '' || Number.isNaN(+v) ? '–' : Math.round(+v).toLocaleString('en-US');
  const money = v => v == null || Number.isNaN(+v) ? '–' : (+v >= 1e6 ? `$${(+v / 1e6).toFixed(+v >= 1e8 ? 0 : 1)}M` : `$${Math.round(+v).toLocaleString('en-US')}`);
  const pct = v => v == null || Number.isNaN(+v) ? '–' : `${(+v * 100).toFixed(1)}%`;
  const OW = window.RS_OWNERS || { O: {}, by: {}, meta: {} };
  const O = OW.O, SL = Object.keys(O);
  const KIND_ORDER = ['developer', 'nonprofit developer', 'public agency', 'management company', 'investor or syndicator', 'bond issuer', 'consultant', 'architect', 'contractor', 'seller'];
  const screenerLink = (r, st = 'CA') => r.hud_id ? `index.html?st=${esc(st)}#sel=${encodeURIComponent(r.hud_id)}` : r.lihtc_id ? `index.html?st=${esc(st)}#sel=${encodeURIComponent('L:' + r.lihtc_id)}` : null;
  const orgLink = (slug, name) => slug && O[slug] ? `<a href="#org/${encodeURIComponent(slug)}">${esc(name || O[slug].n)}</a>` : esc(name || slug || '');
  const kindBadge = k => `<span class="b kind">${esc(k)}</span>`;
  const vHtml = v => v ? `<span class="b v-${esc(v.replace(/\s/g, ''))}">${esc(v)}</span>` : '';
  const PROF = {}, PROFP = {};
  const loadProfile = s => PROFP[s] || (PROFP[s] = new Promise((res, rej) => {
    if ((window.RS_OWNER || {})[s]) return res(window.RS_OWNER[s]);
    const el = document.createElement('script'); el.src = `owners/${s}.js?v=1`;
    el.onload = () => ((window.RS_OWNER || {})[s] ? res(window.RS_OWNER[s]) : rej(new Error('empty'))); el.onerror = rej; document.head.appendChild(el);
  }).then(p => { PROF[s] = p; return p; }).catch(() => null));

  $('#asof').textContent = OW.meta && OW.meta.built ? `Built ${OW.meta.built} · ${int(OW.meta.orgs)} organizations` : '';
  $('#aboutBtn').addEventListener('click', () => $('#about').showModal());

  /* ---------- browse ---------- */
  const S = { q: '', kind: '', county: '', state: '', sort: 'np', limit: 200, tab: 'portfolio' };
  const kinds = [...new Set(SL.map(s => O[s].k))].sort((a, b) => KIND_ORDER.indexOf(a) - KIND_ORDER.indexOf(b));
  for (const k of kinds) $('#kind').insertAdjacentHTML('beforeend', `<option value="${esc(k)}">${esc(k[0].toUpperCase() + k.slice(1))}</option>`);
  const states = [...new Set(SL.flatMap(s => O[s].st || []))].filter(Boolean).sort();
  for (const st of states) $('#state').insertAdjacentHTML('beforeend', `<option value="${esc(st)}">${esc(st)}</option>`);
  const counties = [...new Set(SL.flatMap(s => O[s].co))].filter(Boolean).sort();
  for (const c of counties) $('#county').insertAdjacentHTML('beforeend', `<option value="${esc(c)}">${esc(c)}</option>`);
  const norm = s => (s || '').toLowerCase().replace(/[^a-z0-9@. ]+/g, ' ').replace(/\s+/g, ' ').trim();
  function rows() {
    const q = norm(S.q), toks = q.split(' ').filter(Boolean);
    let out = SL.filter(s => {
      const o = O[s];
      if (S.kind && o.k !== S.kind) return false;
      if (S.county && !o.co.includes(S.county)) return false;
      if (S.state && !(o.st || []).includes(S.state)) return false;
      if (!toks.length) return true;
      const hay = norm(`${o.n} ${(o.a || []).join(' ')} ${o.hq || ''} ${(o.d || []).join(' ')} ${o.co.join(' ')} ${(o.st || []).join(' ')}`);
      return toks.every(t => hay.includes(t));
    });
    const key = S.sort, val = o => key === 'np' ? (o.np || 0) + (o.nh || 0) + (o.ns || 0) : key === 'u' ? (o.u || 0) + (o.hu || 0) + (o.su || 0) : key === 'ca' ? (o.np || 0) : (o[key] || 0);
    out.sort((a, b) => key === 'n' ? O[a].n.localeCompare(O[b].n) : (val(O[b]) - val(O[a])) || O[a].n.localeCompare(O[b].n));
    return out;
  }
  function renderList() {
    const r = rows();
    $('#summary').textContent = `${int(r.length)} organizations${S.q || S.kind || S.county || S.state ? ' match' : ''} · ${int(r.reduce((a, s) => a + (O[s].nh || 0), 0))} HUD-assisted properties · ${int(r.reduce((a, s) => a + (O[s].np || 0), 0))} California tax-credit properties · ${int(r.reduce((a, s) => a + (O[s].ns || 0), 0))} tax-credit awards in other states · ${int(r.reduce((a, s) => a + (O[s].u || 0) + (O[s].hu || 0) + (O[s].su || 0), 0))} units`;
    $('#otbl thead').innerHTML = '<tr><th>Organization</th><th>Kind</th><th>Headquarters</th><th>States</th><th class="num">HUD-assisted</th><th class="num">CA tax credit</th><th class="num">Other states</th><th class="num">Units</th><th>CA awards</th><th class="num">Names</th></tr>';
    $('#otbl tbody').innerHTML = r.slice(0, S.limit).map(s => { const o = O[s]; return `<tr data-org="${esc(s)}"><td class="wrap"><a href="#org/${encodeURIComponent(s)}"><b>${esc(o.n)}</b></a>${o.d && o.d.length ? `<br><span class="subnote">@${esc(o.d[0])}</span>` : ''}</td><td>${kindBadge(o.k)}</td><td class="wrap">${esc(o.hq || '')}</td><td class="wrap">${esc((o.st || []).join(', '))}</td><td class="num">${o.nh ? int(o.nh) : ''}</td><td class="num">${o.np ? int(o.np) : ''}</td><td class="num">${o.ns ? int(o.ns) : ''}</td><td class="num">${int((o.u || 0) + (o.hu || 0) + (o.su || 0))}</td><td>${o.y0 ? `${o.y0}–${o.y1}` : ''}</td><td class="num">${int(o.nn)}</td></tr>`; }).join('');
    $('#more').innerHTML = r.length > S.limit ? `<button class="btn" id="moreBtn">Show ${int(Math.min(200, r.length - S.limit))} more</button>` : '';
    const mb = $('#moreBtn'); if (mb) mb.addEventListener('click', () => { S.limit += 200; renderList(); });
  }
  $('#q').addEventListener('input', e => { S.q = e.target.value; S.limit = 200; renderList(); });
  $('#kind').addEventListener('change', e => { S.kind = e.target.value; S.limit = 200; renderList(); });
  $('#county').addEventListener('change', e => { S.county = e.target.value; S.limit = 200; renderList(); });
  $('#state').addEventListener('change', e => { S.state = e.target.value; S.limit = 200; renderList(); });
  $('#sort').addEventListener('change', e => { S.sort = e.target.value; renderList(); });

  /* ---------- profile ---------- */
  const tile = (v, l) => `<div class="tile"><b>${v}</b><span>${l}</span></div>`;
  const yr15 = aw => { const w = aw && aw.length ? aw[aw.length - 1] : null; const y = w && w.pis ? +w.pis.slice(0, 4) : null; return y ? y + 14 : null; };
  function portfolioHtml(p) {
    if (!p.portfolio.length) return '<p class="note">No property is tied to this organization on the ownership side.</p>';
    let t = '<div class="scrollx"><table class="dt"><thead><tr><th>Property</th><th>City</th><th>County</th><th class="num">Units</th><th>Role</th><th>Awards</th><th>Year 15</th><th>Dossier</th></tr></thead><tbody>';
    for (const r of p.portfolio) {
      const link = screenerLink(r);
      const aw = (r.awards || []).map(w => `${w.year}${w.program ? ` <span class="muted">${esc(w.program)}</span>` : ''}`).join(', ');
      const page = r.dossier && r.verdict ? `property.html#${encodeURIComponent(r.dossier)}` : null;
      t += `<tr><td class="wrap">${page ? `<a href="${page}">${esc(r.name)}</a>` : link ? `<a href="${link}">${esc(r.name)}</a>` : esc(r.name)}${page && link ? ` <a class="tiny muted" href="${link}">screener</a>` : ''}${r.resyndicated ? ' <span class="b resyn">resyndicated</span>' : ''}</td><td>${esc(r.city || '')}</td><td>${esc(r.county || '')}</td><td class="num">${int(r.units)}</td><td class="wrap">${esc(r.roles.join(', '))}</td><td class="wrap">${aw || '<span class="muted">–</span>'}</td><td>${yr15(r.awards) || ''}</td><td>${r.verdict ? (page ? `<a href="${page}">${vHtml(r.verdict)}</a>` : vHtml(r.verdict)) : (r.dossier ? '<span class="muted">queued</span>' : '')}</td></tr>`;
    }
    return t + '</tbody></table></div>';
  }
  function closingsHtml(p) {
    if (!p.closings.length) return '<p class="note">No award on record.</p>';
    let h = '', year = null;
    for (const c of p.closings) {
      if (c.year !== year) { year = c.year; h += `<h3 class="yearhead">${esc(year || 'Undated')}</h3>`; }
      const link = screenerLink(c);
      const lenders = (c.lenders || []).filter(l => !/equity/i.test(l.name)).map(l => `<li>${esc(l.name)}${l.amount ? ` · ${money(l.amount)}` : ''}${l.rate ? ` at ${pct(l.rate)}` : ''}${l.term ? ` · ${Math.round(l.term / 12)} yr` : ''}${l.phase ? ` <span class="muted">${esc(l.phase)}</span>` : ''}</li>`).join('');
      const team = Object.entries(c.team || {}).map(([role, ts]) => `<dt>${esc(role)}</dt><dd>${ts.map(t => orgLink(t.org, t.name) + (t.contacts && t.contacts.length ? ` <span class="muted">(${esc(t.contacts.slice(0, 2).join(', '))})</span>` : '')).join('; ')}</dd>`).join('');
      h += `<div class="closing"><div class="closing-head"><b>${link ? `<a href="${link}">${esc(c.name)}</a>` : esc(c.name)}</b> <span class="muted">${esc([c.city, c.county && c.county + ' County'].filter(Boolean).join(', '))}</span>${c.resyndication ? ` <span class="b resyn">resyndication${c.prior ? ` of ${esc(c.prior)}` : ''}</span>` : ''}</div>
        <div class="tiles small">${tile(esc(c.program || '–'), 'credit')}${tile(money(c.fed_award), 'federal award / yr')}${c.state_award ? tile(money(c.state_award), 'state credit') : ''}${tile(int(c.units), 'units')}${c.cost ? tile(money(c.cost), 'total cost') : ''}${c.cost_per_unit ? tile(money(c.cost_per_unit), 'per unit') : ''}${c.investor_equity ? tile(money(c.investor_equity), 'tax credit equity') : ''}${c.credit_price ? tile(`$${(+c.credit_price).toFixed(2)}`, 'credit price') : ''}${c.pis ? tile(esc(c.pis.slice(0, 4)), 'placed in service') : ''}</div>
        <div class="closing-cols">${team ? `<div><h4>Deal team</h4><dl class="kv team">${team}</dl></div>` : ''}${lenders ? `<div><h4>Hard debt</h4><ul class="dos-list">${lenders}</ul></div>` : ''}</div>
        <div class="subnote">${esc(c.app || '')}${c.dossier ? ` · <a href="property.html#${encodeURIComponent(c.dossier)}">property page</a>${link ? ` · <a href="${link}">screener</a>` : ''}` : ''}</div></div>`;
    }
    return h;
  }
  function peopleHtml(p) {
    if (!p.contacts.length) return '<p class="note">No named contact in the filings for this organization.</p>';
    return `<p class="hint">People named as the contact for an ownership-side party in CTCAC filings. Names and roles only; the filings are public, the contact details are not shown here.</p><div class="scrollx"><table class="dt"><thead><tr><th>Name</th><th>Named as</th><th>Years</th><th class="num">Deals</th></tr></thead><tbody>${p.contacts.map(c => `<tr><td>${esc(c.name)}</td><td class="wrap">${esc(c.roles.join(', '))}</td><td>${esc(c.years || '')}</td><td class="num">${int(c.deals)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function partnersHtml(p) {
    const order = ['general partner', 'GP parent', 'developer', 'sponsor', 'owner', 'management', 'investor', 'investor or consultant', 'consultant', 'architect', 'general contractor', 'bond issuer', 'seller', 'applicant'];
    const roles = Object.keys(p.partners || {}).sort((a, b) => order.indexOf(a) - order.indexOf(b));
    let h = '';
    if (p.lenders && p.lenders.length) h += `<h3>Lenders used most</h3><p class="chips">${p.lenders.filter(l => !/equity/i.test(l.name)).map(l => `<span class="chip">${esc(l.name)} <span class="n">${int(l.n)}</span></span>`).join('')}</p>`;
    for (const r of roles) {
      const ps = p.partners[r]; if (!ps || !ps.length) continue;
      h += `<h3>${esc(r[0].toUpperCase() + r.slice(1))}${r === 'general partner' ? ' <span class="muted">· co-GPs on its deals</span>' : ''}</h3><p class="chips">${ps.map(x => `<span class="chip">${orgLink(x.org, x.name)} <span class="n">${int(x.n)}</span></span>`).join('')}</p>`;
    }
    return h || '<p class="note">No partners on record.</p>';
  }
  function namesHtml(p) {
    const how = Object.entries(p.how_linked || {}).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${esc(k)} (${int(n)} mentions)`).join(', ');
    let h = `<p class="hint">How these names were linked: ${how || 'by name alone'}. A shared email domain or office is a lead that the names belong to one organization, not proof.</p>`;
    if (p.addresses && p.addresses.length) h += `<h3>Offices</h3><ul class="dos-list">${p.addresses.map(a => `<li>${esc(a)}</li>`).join('')}</ul>`;
    if (p.domains && p.domains.length) h += `<h3>Email domains</h3><p class="chips">${p.domains.map(d => `<span class="chip">@${esc(d)}</span>`).join('')}</p>`;
    h += `<h3>Names used in filings <span class="muted">· ${int(p.aliases.length)}</span></h3><div class="scrollx"><table class="dt"><thead><tr><th>Name</th><th>As</th><th class="num">Mentions</th></tr></thead><tbody>${p.aliases.map(a => `<tr><td class="wrap">${esc(a.name)}</td><td class="wrap">${esc(a.roles.join(', '))}</td><td class="num">${int(a.n)}</td></tr>`).join('')}</tbody></table></div>`;
    return h;
  }
  function hudHtml(p) {
    if (!p.hud_owners || !p.hud_owners.length) return '<p class="note">No HUD Section 8 owner entity shares this organization\'s email domain.</p>';
    return `<p class="hint">Owner entities in HUD's Section 8 contract database whose owner contact uses one of this organization's email domains. HUD lists one entity per property; the match is by domain, so confirm with state entity records.</p><div class="scrollx"><table class="dt"><thead><tr><th>HUD owner entity</th><th>Type</th><th>City</th><th>Domain</th></tr></thead><tbody>${p.hud_owners.map(h => `<tr><td class="wrap">${esc(h.name)}</td><td>${esc(h.type || '')}</td><td>${esc([h.city, h.st].filter(Boolean).join(', '))}</td><td>@${esc(h.domain)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function hudPortfolioHtml(p) {
    const rows = p.hud_portfolio || [];
    if (!rows.length) return '<p class="note">No HUD Section 8 property is tied to this organization.</p>';
    let t = `<p class="hint">Properties in HUD's Section 8 contract database whose owner entity or management agent resolves to this organization. HUD data published ${esc(OW.meta.hud_published || '')}.</p><div class="scrollx"><table class="dt"><thead><tr><th>Property</th><th>City</th><th>St</th><th class="num">Units</th><th class="num">Assisted</th><th>Owner entity</th><th>Management agent</th><th class="num">Contracts</th><th>Term ends</th></tr></thead><tbody>`;
    for (const r of rows) t += `<tr><td class="wrap"><a href="index.html?st=${esc(r.st)}#sel=${encodeURIComponent(r.hud_id)}">${esc(r.name)}</a></td><td>${esc(r.city || '')}</td><td>${esc(r.st || '')}</td><td class="num">${int(r.units)}</td><td class="num">${int(r.assisted)}</td><td class="wrap">${esc(r.owner || '')}</td><td class="wrap">${esc(r.agent || '')}</td><td class="num">${int(r.contracts)}</td><td>${esc(r.term_end || '')}</td></tr>`;
    return t + '</tbody></table></div>';
  }
  function stateAwardsHtml(p) {
    const rows = p.state_awards || [];
    if (!rows.length) return '<p class="note">No tax-credit award outside California is tied to this organization.</p>';
    const named = rows.filter(r => (r.evidence || []).includes('named')).length, byMail = rows.length - named;
    let t = `<p class="hint">Tax-credit awards in other states, from the allocators' own award and allocation lists (TDHCA, Florida Housing via the Shimberg Center, WHEDA, IHDA, PHFA, OHFA, MSHDA, Nevada Housing Division, CHFA). ${named ? `${int(named)} name this organization as developer, owner, general partner, manager or applicant` : ''}${byMail ? `${named ? '; ' : ''}${int(byMail)} print only a contact email at one of its domains, so the link is by domain and is a lead, not proof` : ''}. A property opens in the screener when the award matched HUD's LIHTC database by address or by name and city.</p><div class="scrollx"><table class="dt"><thead><tr><th>Property</th><th>City</th><th>St</th><th class="num">Units</th><th>Year</th><th>Credit</th><th>Role</th><th>Named as</th><th>Source</th></tr></thead><tbody>`;
    for (const r of rows) {
      const link = screenerLink(r, r.state);
      const names = (r.names || []).join('; ');
      t += `<tr><td class="wrap">${link ? `<a href="${link}">${esc(r.name)}</a>` : esc(r.name)}${r.applied_only ? ' <span class="b resyn">application only</span>' : ''}${r.address ? `<br><span class="subnote">${esc(r.address)}</span>` : ''}</td><td>${esc(r.city || '')}</td><td>${esc(r.state)}</td><td class="num">${int(r.units)}</td><td>${esc(r.year || '')}</td><td>${esc(r.credit || '')}${r.amount ? ` <span class="muted">${money(r.amount)}</span>` : ''}</td><td class="wrap">${esc((r.roles || []).join(', '))}</td><td class="wrap">${names ? esc(names) : '<span class="muted">contact email domain only</span>'}</td><td class="wrap">${r.source_url ? `<a href="${esc(r.source_url)}" target="_blank" rel="noopener">${esc(r.allocator || 'list')}${r.allocator_id ? ` ${esc(r.allocator_id)}` : ''}</a>` : esc(r.allocator || '')}</td></tr>`;
    }
    return t + '</tbody></table></div>';
  }
  function renderProfile(p) {
    const hp = p.hud_portfolio || [];
    const sa = (p.state_awards || []).filter(r => !r.applied_only);
    const tabs = [
      { id: 'hud', label: 'HUD-assisted', n: hp.length, html: hudPortfolioHtml },
      { id: 'portfolio', label: 'California tax credit', n: p.portfolio.length, html: portfolioHtml },
      { id: 'states', label: 'Other states tax credit', n: (p.state_awards || []).length, html: stateAwardsHtml },
      { id: 'closings', label: 'Closings', n: p.closings.length, html: closingsHtml },
      { id: 'people', label: 'People', n: p.contacts.length, html: peopleHtml },
      { id: 'partners', label: 'Partners', html: partnersHtml },
      { id: 'names', label: 'Names', n: p.aliases.length, html: namesHtml },
      { id: 'hudown', label: 'HUD owner entities', n: (p.hud_owners || []).length, html: hudHtml }].filter(t => t.n || ['partners', 'names'].includes(t.id));
    const first = p.portfolio.length >= hp.length && p.portfolio.length >= sa.length ? 'portfolio' : hp.length >= sa.length ? 'hud' : 'states';
    const cur = tabs.find(t => t.id === S.tab && (t.n || true)) ? S.tab : first;
    const head = `<p><a href="#" class="back">‹ All owners</a></p><h1 class="ownname">${esc(p.name)}</h1><p class="dos-meta">${kindBadge(p.kind)} ${p.hq ? esc(p.hq) : ''}${p.domains && p.domains.length ? ` · @${esc(p.domains[0])}` : ''}${p.first_year ? ` · California awards ${p.first_year}–${p.last_year}` : ''}</p>`;
    const states = (p.states || []).map(x => x.st);
    const tiles = `<div class="tiles">${tile(int(hp.length + p.n_properties + sa.length), 'properties')}${hp.length ? tile(int(hp.length), 'HUD-assisted') : ''}${p.n_properties ? tile(int(p.n_properties), 'CA tax credit') : ''}${sa.length ? tile(int(sa.length), 'other states tax credit') : ''}${tile(int(p.units + hp.reduce((a, r) => a + (r.units || 0), 0) + sa.reduce((a, r) => a + (r.units || 0), 0)), 'units')}${tile(states.length ? esc(states.slice(0, 3).join(' ')) + (states.length > 3 ? ` +${states.length - 3}` : '') : '–', states.length === 1 ? 'state' : 'states')}${p.n_awards ? tile(int(p.n_awards), 'CA awards') : ''}${p.n_resyndications ? tile(int(p.n_resyndications), 'resyndications') : ''}${p.first_year ? tile(esc(`${p.first_year}–${p.last_year}`), 'CA awards span') : ''}${p.contacts.length ? tile(int(p.contacts.length), 'people named') : ''}${p.next_term_end ? tile(esc(p.next_term_end), 'next HAP term end') : ''}</div>`;
    const bar = `<div class="dtabs" role="tablist">${tabs.map(t => `<button class="dtab${t.id === cur ? ' active' : ''}" role="tab" data-dtab="${t.id}">${t.label}${t.n ? ` <span class="n">${t.n}</span>` : ''}</button>`).join('')}</div>`;
    const pane = tabs.find(t => t.id === cur);
    $('#profile').innerHTML = head + tiles + bar + `<div class="dpane">${pane.html(p)}</div>`;
    $$('#profile [data-dtab]').forEach(b => b.addEventListener('click', () => { S.tab = b.dataset.dtab; renderProfile(p); }));
    document.title = `${p.name} · Owners · Rent Screener`;
  }
  function route() {
    const m = location.hash.match(/^#org\/(.+)$/);
    if (m) {
      const slug = decodeURIComponent(m[1]);
      $('#browse').hidden = true; $('#profile').hidden = false;
      $('#profile').innerHTML = `<p><a href="#" class="back">‹ All owners</a></p><p class="note">Loading ${esc(O[slug] ? O[slug].n : slug)}…</p>`;
      loadProfile(slug).then(p => { if (location.hash !== `#org/${m[1]}`) return; if (p) renderProfile(p); else $('#profile').innerHTML = '<p><a href="#" class="back">‹ All owners</a></p><p class="note">No profile for this organization.</p>'; });
      window.scrollTo(0, 0);
    } else {
      $('#profile').hidden = true; $('#browse').hidden = false; document.title = 'Owners · Rent Screener';
      const q = new URLSearchParams(location.hash.slice(1)).get('q'); if (q != null && q !== S.q) { S.q = q; $('#q').value = q; }
      renderList();
    }
  }
  window.addEventListener('hashchange', route);
  route();
})();
