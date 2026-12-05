/* Property page: one URL per building in the California Year 15 set (screener/property.html#<slug>, or #id=<HUD property id,
   HUD LIHTC id or CTCAC number>, with an optional /<section>). The view itself is screener/property_view.js, shared with the map
   and the rent screener, where the same breakdown opens as a sheet over the side panel. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const P = window.HAPsterProperty;
  $('#aboutBtn').addEventListener('click', () => $('#about').showModal());
  let current = null;
  async function route() {
    const raw = decodeURIComponent(location.hash.slice(1));
    const m = /^(?:id=([^/]+)|([^/]+))(?:\/(.+))?$/.exec(raw);
    if (!m) { $('#page').innerHTML = '<div class="propwrap"><p class="crumbs"><a href="properties.html">‹ All properties</a></p><header class="prophead card"><h1 class="propname">Property</h1><p class="note">Open a property from the <a href="../index.html">map</a>, the <a href="properties.html">directory</a>, the <a href="index.html?st=CA">screener</a> or an <a href="owners.html">owner</a>.</p></header></div>'; return; }
    let slug = m[2], secId = m[3];
    if (m[1]) {
      const D = await P.loadIndex(''); const id = m[1].replace(/^L:/, '');
      slug = D && D.by && (D.by[id] || D.by['CA-LIHTC-' + id]);
      if (!slug) { $('#page').innerHTML = `<div class="propwrap"><p class="crumbs"><a href="properties.html">‹ All properties</a></p><header class="prophead card"><h1 class="propname">No page for ${P.esc(m[1])}</h1><p class="note">No property in the California Year 15 set carries this id. <a href="properties.html?q=${encodeURIComponent(m[1])}">Search the directory</a>.</p></header></div>`; return; }
      location.replace(`#${encodeURIComponent(slug)}${secId ? '/' + secId : ''}`); return;
    }
    if (current !== slug) { current = slug; await P.show(slug, { el: $('#page'), base: '', root: '../', mode: 'page' }); }
    if (secId) { const s = $(`#sec-${CSS.escape(secId)}`); if (s) s.scrollIntoView({ block: 'start' }); } else window.scrollTo(0, 0);
  }
  window.addEventListener('hashchange', route);
  route();
})();
