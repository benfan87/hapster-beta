# Owner profiles, nationwide

Built 2026-12-04 on branch building-tab. Ben's direction: owner profiles first among the product-shape items, found by looking at who shares a headquarters, an email domain or a phone, and nationwide rather than California only. The goal for each organization: where it owns, its recent tax-credit closings and resyndications, and who closed each deal.

## What a user sees

- screener/owners.html: a browse page over every organization. Search by name, filter by kind, state, California county, sort by properties, units, California deals, most recent award or name. Opening a row (hash `#org/<slug>`) shows the profile: tiles (properties, HUD-assisted, California tax-credit, units, states, awards, resyndications, span, people named, next HAP term end) and tabs for the HUD portfolio, the California portfolio, closings (year by year, with cost, investor equity, credit price, hard debt and the deal team by role), people, partners, names (how each name was linked, offices, domains, aliases) and HUD owner entities.
- The screener panel (index.html) gets an Owners tab for any property the index maps: role, organization, kind, property count, states, headquarters city, each linking to the profile. The header carries an Owners link.

## Sources

California: deal_party (E-App and staff-report parties with contact, address, phone, email) and role_link (CTCAC project-list roles gp1 to gp5, owner, management, developer, applicant, cdlac_applicant, parents, partnership) in ~/lihtc-database/db/lihtc.sqlite, joined to property, award, application, deal_project, deal_credits and funding_source. Nationwide: HUD's Section 8 owner entities and management agents from assets/hud_data.js (own, mga, OW) and the screener's property rows in screener/hud_all.js. Nothing from CoStar, Freddie or any rent study.

## How names become organizations (scripts/resolve_parties.py in lihtc-database)

1. Every mention gets a name core: corporate suffixes, articles, "of" and "and" stripped, numbers kept (TPC Holdings IX is not TPC Holdings V).
2. A domain, address (with suite) or phone is a signal only for the name that owns it: at least half of the rows carrying that signal in an ownership role (applicant, owner, general partner, parent, developer, sponsor, management, partnership). cdlac_applicant is the bond issuer, never an owner role.
3. Firms (three or more deals) merge on a shared owned domain, an address held by at most one organization, or a phone. Vehicles (single-asset partnerships) attach to one firm by majority signal and never bridge two firms, so joint-venture partners stay apart.
4. Brand heads ("related / x development co") with three or more vehicles become the firm's pseudo-core, except banks and construction companies.
5. Service domains (mostly consultants, architects, contractors, investors, issuers) never merge anything.
6. Display name prefers the firm's own name over a vehicle's, weighted by role; a trade name given as "X (dba Y)" wins, so Lincoln Avenue Capital LLC shows as Lincoln Avenue Communities. Domains listed are those the firm owns (10 percent of its rows or five rows).
6a. Two folds added 12-04 evening after Ben asked why Lincoln Avenue Communities was missing: "X (dba Y)" joins the trade-name core to the legal name's core, and a name cut short by a form (20 or more characters that start exactly one firm's name, "Community Revitalization and Dev") joins that firm. Neither fold ever joins two firms with three or more deals each, so a fragment already attached to one firm by its email domain cannot bridge it to another (the first attempt fused Central Valley Coalition into Pacific West). The index carries up to four search aliases per organization, so the owners page finds a firm by its old or legal name too.
7. HUD owner entities and agents group by organization email domain (free mail excluded) else mailing address; a California organization that owns the domain absorbs the group.

Output: ~/lihtc-database/db/parties.sqlite (org, org_alias, org_signal, org_contact, deal_role, org_hud) and export/orgs.jsonl plus export/orgs/<slug>.json. The org_contact table and the emails and phones in it never leave the private database.

## Build

    cd ~/lihtc-database && python3 -m scripts.state_awards.build --offline   # the nine states' lists, cached files only
    cd ~/lihtc-database && python3 scripts/resolve_parties.py      # ~40 s, 12,722 organizations
    cd ~/hud-contract-rent-map && python3 tools/build_owners.py       # writes screener/owners.js (8.3 MB) and screener/owners/<slug>.js (59 MB)

Last run (12-04 evening, with the nine states' award lists): 18,836 organizations (9,128 from the resolver, 9,708 HUD-only; 1,978 with five or more properties), 42,496 property ids mapped. State awards: 12,922 rows loaded (TX 4,573, MI 2,033, FL 1,861, OH 1,466, IL 1,375, WI 1,142, CO 241, PA 188, NV 43), 4,961 deals on 2,522 organizations, 4,040 matched to HUD LIHTC rows (2,641 by address, 1,393 by name and city). Lincoln Avenue Communities is one organization again: 12 California properties, 17 awards in CO, IL, TX and FL, plus its HUD-assisted buildings. The resolver step takes about 40 s with the state rows.

## Other states' award lists (added 12-04 evening)

Lincoln Avenue Communities showed 25 properties (12 CTCAC, 13 HUD Section 8) because outside California the only owner source was HUD's Section 8 database; HUD's national LIHTC database (screener/lihtc.js, 50,556 rows) names no owner. The fix is a third source: the state allocators' own award and allocation lists, parsed into `lihtc-database/db/state_awards.sqlite` by `scripts/state_awards/<st>.py` (`python3 -m scripts.state_awards.build [--state ..] [--offline]`), fed into the resolver, and matched here to HUD's LIHTC rows.

Nine states so far, in Ben's order: TX (TDHCA), FL (Florida Housing, through the Shimberg Center's Assisted Housing Inventory), WI (WHEDA), IL (IHDA), PA (PHFA), OH (OHFA), MI (MSHDA), NV (Nevada Housing Division), CO (CHFA). The survey of every allocator's lists and what each names is `lihtc-database/docs/state-award-sources.md`.

How a state row joins an organization (resolve_parties.load_state_awards):
- A named developer, owner, general partner, management agent or applicant is a party mention with the same name core as a California row, so "Lincoln Avenue Capital" on IHDA's list is the same core as the CTCAC spelling. The list's contact (person, address, phone, email) attaches to the party the list gives it for, else to every party on the row.
- A row that names no firm but prints a contact email at an organization domain (every Texas bond log; Florida's developer contacts) becomes a contact-only mention whose core is "contact:<domain>". It owns that domain and nothing else, so it joins the organization that already owns the domain through its named deals (Lincoln Avenue's Texas deals arrive through lincolnavecap.com) or stands alone as "@<domain>" with kind "known by email domain only". It never picks the display name, never appears as an alias and cannot bridge two firms. The profile marks these deals "contact email domain only".
- A trade name a filer spelled out on two or more rows ("Lincoln Avenue Capital LLC (dba Lincoln Avenue Communities)") now joins the two cores even when both are firms on their own: Colorado's lists name the trade name and Florida's the legal one, and without this the firm split in two. A one-row dba still never joins two firms.
- Rows whose note begins "application only" (Nevada's 2021 applications-received list, Nevada rows with no reservation) are mentions but never counted as a property.

Matching to the map (tools/build_owners.py, LihtcIndex): same state, house number and first street word of the address, with the city or zip agreeing when both sides have one; else the normalized project name in the same city or zip. A tie is no match; an unmatched award is still listed, without a screener link. Each organization's profile gains `state_awards` (one entry per deal: state, year, name, address, units, credit, roles, the names as printed, the evidence, the source URL and allocator id, and the HUD LIHTC id when matched), the index gains `ns` and `su`, and the page an "Other states tax credit" tab, a tile and a list column.

What the lists do not give: Texas names no firm on any list (owners and managers exist only on per-property Vacancy Clearinghouse pages, about 3,300 of them, not crawled); Nevada names no owner entity; Pennsylvania's 2024 list names no sponsor and its 2025 PDF is image-only (the news-page text copy parses); Michigan's allocation reports stop at 2020, so 2021 on comes from the funding-round reservation memos.

## Rules

- A link is a lead, not proof; the Names tab says how each name was linked.
- People appear by name and role only. Emails and phones stay in parties.sqlite.
- Counties are title-cased in the resolver (one property row carried ALAMEDA in capitals).

## Known gaps

- Abbreviated names that are not prefixes ("Central Valley Coalition for Aff Hsg") still stay separate singletons.
- Headquarters city is missing when no row carried one (Community Revitalization and Development Corporation shows the street only).
- The index is 8.3 MB; trim fields or split by state before the public build.
- Deal teams come from California filings only; HUD-only organizations have portfolios but no closings.
- Other states' awards carry no deal team, no placed-in-service date and no Year 15; a deal matched to HUD's LIHTC row opens in the screener, an unmatched one is listed only.
- State award years are the allocation year as the list gives it (Florida: the affordability start date, which runs to 2029 for deals in the pipeline).
