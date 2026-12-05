# The property page

Date: 2026-12-04. One URL per building in the California Year 15 set: `screener/property.html#<slug>`, or
`screener/property.html#id=<HUD property id, HUD LIHTC id or CTCAC number>` (which redirects to the slug), with an
optional `/<section>` anchor (`#<slug>/news`). It is the second item in the product shape
(docs/2026-12-04-product-shape.md): the side panel's Building tab stays the short view; this page is the whole record.

## What the page shows

Header: name, HUD and LIHTC badges, HUD's address when the HUD record matched by id (else the queue's), county, Google
Maps, the verdict line, and tiles (units and HUD-assisted units, year built, Year 15, placed in service, credit, active
contracts, HAP term end, last inspection score, outcome seen since the award, resyndicated, USDA, 2027 QCT/DDA).

Main column, in reading order, each with a table-of-contents link and an anchor: the short story, the building (see-it
links, photo pages, website, management, year built, stories, construction, rehabs, units, zone), the capital strategy
(the play, strategy tags, equity, outcome), ownership chain, tax-credit history (CTCAC awards, number, HUD LIHTC record,
Year 15, resyndication, developer and general partner at award), debt, HAP and inspections (hard-debt table, soft
sources, HUD contract detail, REAC/NSPIRE scores, link to the screener for rents), news and press (the cards), signals for
a buyer, open questions, timeline, sources. Every paragraph keeps its numbered footnotes; "Inferred:" stays marked.

Right rail (sticky; stacks below on narrow screens): a Leaflet map of the building with the five-mile ring and the other
Year 15 properties inside it coloured by verdict; "Open on the map" and "Open in the screener"; dates (Year 15, HAP term
end, overall expiration, placed in service, last inspection, dossier date); ids; the organizations behind the building
with links to their owner profiles; the Year 15 neighbours within five miles, nearest first, each linking to its own page
when its dossier is done; and the map's counts of all HUD and LIHTC properties within five miles.

Print: the top bar, table of contents and map drop out, the rail prints below the text, sections avoid page breaks.

## Data

`tools/build_dossiers.py` now writes a `ctx` block into every `screener/dossiers/<slug>.js`, so the page loads one
file and never the 8 MB HUD list or the 9 MB owners index:

- the queue row's facts: address, city, county, units, lat/lon, Year 15 (and whether estimated), resyndicated, DDA, QCT,
  first and last award, HUD contracts and term end, HUD owner, USDA program, counts within five miles, developer and
  general partner at award, every id the dossier is known by;
- `hud_rec` from screener/hud_all.js by HUD id (name, address, units, assisted, owner entity, management agent, contract
  types, active contracts, term end, overall expiration, category, HUD file date);
- `lih_rec` from screener/lihtc.js by HUD LIHTC id or CTCAC number (credit, placed in service, low-income units);
- `reac` from map/reac.js: the last three scores;
- `owners` from screener/owners.js: the resolved organizations behind any of the ids (slug, name, kind, roles, counts);
- `near`: queued properties within five miles by great-circle distance (slug, name, city, units, verdict, status, Year
  15, coordinates, miles), nearest first, forty at most, plus the total.

The index (screener/dossiers.js) gained `ll` per property for the distance pass; the page loads the index only for an id
route or a property whose dossier is not written yet (then it shows the queue facts and the queue's progress).

Detail files are written after the address-and-name matching pass so a dossier attached to a map point by address
(`fz`) carries that point's ids too (`fzid`).

## The look (reworked the same afternoon)

Ben's note on the first build: "we'll need to rework the user experience and look, make sure it holds the same apple
design elements." Refero (the design-research MCP) has no active subscription, so the reference lock is the product's
own Apple theme (map/themes/apple.css) and the two surfaces that already use it, the map's property panel and the owners
page. Audit of the first build against that lock: text sat straight on the grey canvas with no white card, so the grey
tiles vanished; the table of contents was a bare link row; key-value blocks and tables lacked the panel's grouped-list
and table treatment; the page had no bar of its own for its actions.

What changed, each tied to a rule in apple.css:

- Three white cards on the grey canvas (the panel's surface: --ap-card, 18 px radius, the soft shadow): the hero
  (title, address, verdict line, tiles), the text, the rail. Tiles are grey on white again.
- A local nav, Apple product-page style: a translucent sticky bar (the .top bar's treatment) under the site bar with
  the property name and verdict, the section links as pills, and the actions on the right: "Open on the map" as the
  one filled blue button, "Screener" and "Print" as outline pills. The current section is marked as the reader scrolls.
- Section labels in the panel's small uppercase grey style, hairlines between sections, grouped key-value fields on
  the grey tint with 12 px radius, tables with the panel's uppercase grey headers and hairline rows.
- Rail lists (owners, neighbours) as grouped lists on the grey tint; the rail's actions as pills.
- Narrow screens: one column, the local nav keeps the section links and the primary action only.

Kept from the first build: the news cards (the Building tab's Apple News treatment Ben asked for on 12-04), the
Leaflet rail map, reading order and anchors, print view.

## Links in

- Building tab in the map (map/map.js) and the screener (screener/screener.js): "Open the full page ›" in the dossier
  meta line.
- Owner profiles (screener/owners_page.js): a portfolio row whose dossier is done links its name and verdict to the page,
  with a small "screener" link beside it; a closing with a dossier links "property page".

## Rules kept

Public sources only: the page reads the dossier extract and HUD's public files; no CoStar, no rent study, nothing from a
customer's upload. Rents and the contract-rent gap stay behind the screener's password. People appear by name and role
only. A dossier is labelled as written by an agent and not reviewed by a person.

## Not done

- Lists ("Add to list") and private data wait on the Supabase decision (product shape, items 2 and 3).
- The page renders only the California Year 15 set; a HUD property outside it has no page (the map's panel is the view).
- The renderer repeats the Building tab's dossier rendering in page form rather than sharing one module; if the dossier
  shape changes, change screener/screener.js, map/map.js and screener/property_page.js together.
- Verified in the local preview on Pacific Meadows (HUD + LIHTC), Regency Towers (id route), 2175 Market Street (no HUD
  record) and Grey Goose Townhomes (queued, not written). Not on the beta site; nothing committed.

Scrub note (12-04, 9:50 PM rebuild): a dossier label cut off right after "/Users" slipped past the path pattern, which wanted at least one character after the slash. tools/public_scrub.py now treats a bare /Users, /tmp or /home at the end of a string as a path too. The audit's phone pattern also matches assessor parcel numbers (237-0304-010-0000) and CFR section ranges; those are not phones and are left alone.
