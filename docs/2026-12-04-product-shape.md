# The product shape: property pages, lists, private data, owner profiles

Date: 2026-12-04. Ben's ask, in his words: a better way to display all our information; an option to open the
individual property; a way to create our own lists (add something to a list); a way for someone to upload their own
proprietary data, which would be their own internal RCS data; and owner profiles, where for Related we should see
where they own, all their recent LIHTC closings or resyndications, who closed it, etc.

This note says what each of the four needs, what we already have for it, and what depends on the hosted-database
decision that is still open (Supabase "Fintok" project with a `hapster` schema, or a separate project).

## What the site looks like with all four

Today HAPster is a map and a screener with a side panel. The side panel stays, but it becomes the short view. Five
places to be in the product:

1. Map and screener: find properties (as today).
2. Property page: one URL per building, the whole record on one page.
3. Owners: a directory and one profile page per sponsor, investor, lender and manager.
4. Lists: the user's own lists of properties (watchlist, pipeline, comps), shareable with their team.
5. My data: the customer's own files joined onto the properties, visible only to their team.

The chat assistant sits over all five and answers with links into them.

## 1. Property page

What it is: `property.html#<slug>` (or a clean `/p/<slug>` on the hosted site). Header with name, address, units,
year built, verdict and the "See it" links; then the dossier in reading order: the short story, the building, the
capital strategy, ownership chain, tax-credit history, debt and HAP, news and press (the cards), signals, open
questions, timeline, sources. Right rail: map with the 5-mile neighbours, HAP and Year 15 dates, the HUD and
CTCAC ids, and "Add to list". A print view for an IC memo.

What exists: everything on the Building tab already (the per-slug dossier file carries the full record). This is a
page that renders the same object, plus the screener's own rows for rents, soft funds and HUD contract detail.

Depends on: nothing hosted. Ships static on the beta site.

## 2. Lists

What it is: "Add to list" on every property row, panel and page; a Lists page with the user's lists; each list is a
table of its properties with the columns the screener shows, a map of them, CSV export, and a share link for the
team. Lists also drive the assistant ("summarize my Year 15 watchlist").

What exists: nothing. Two steps:

- Step one, no accounts: lists live in the browser (localStorage), exportable as CSV and importable from one. Good
  enough for Ben to use it and for a demo; a list does not follow the user to another machine.
- Step two, hosted: Supabase auth (email magic link or Google), tables `list` (owner, org, name, created) and
  `list_item` (list, property key, note, added by, added at), row-level security so a list is visible to its org.
  The static site reads and writes through Supabase's REST API with the anon key; no server of ours.

Depends on: the Supabase decision for step two.

## 3. Private data (a customer's own RCS)

What it is: a customer drops a spreadsheet of their internal rent comparability studies (or any per-property data:
their underwriting, their contacts, their notes). The upload is parsed, joined to our properties by HUD id, CTCAC
number, or address, and from then on the screener, the property page and the assistant show their columns next to
ours, visible only to their organization. Our public data never changes, and their data never mixes with it.

Rules that do not move: their RCS is theirs; it is never read into our research pipeline, never used to improve our
public numbers, never visible to another customer, and we can delete it on request. Our own RCS files stay out of
the product entirely (standing rule).

Two steps, like lists:

- Step one, in the browser only: the file is parsed on the customer's machine and kept in IndexedDB; nothing is
  uploaded. The join runs locally. That is a strong privacy story ("your RCS never leaves your laptop") and needs no
  accounts, but it is per machine and cannot be shared with a colleague.
- Step two, hosted: Supabase Storage bucket per org (private), a `private_dataset` table (org, name, columns,
  uploaded by, row count) and `private_row` (dataset, property key, json), row-level security by org. The join key
  resolution (address to HUD id) runs once at upload time with the same matcher the queue builder uses.

Depends on: the Supabase decision for step two; step one needs nothing.

## 4. Owner profiles

What it is: one page per entity with a map of what they own in California (and later every state), the list of
properties with role (owner, GP, developer, manager, investor, lender) and dates, awards by year, resyndications,
recent closings with who closed them (bond issuer, lender, investor, from the staff reports), the people (officers
from 990s where nonprofit), the partners they work with most, news about them, and the dossier verdicts across
their portfolio (how many are in motion). "Related" shows Related California, Related Affordable, Related
Companies and the Related/partner joint ventures as one profile with the sub-brands listed.

What exists, and this is the part that is mostly data work:

- `deal_party` in the LIHTC database: 7,977 general-partner rows, 5,020 developer, 5,405 management, 3,627
  investor, 2,382 bond issuer, 2,465 seller, parsed from 3,193 staff reports and applications, each tied to a
  document with a date. That is "who closed it".
- The CTCAC project list (GP1 and developer per application, award year, credit type) and the HUD owner and
  agent names for every HUD property.
- The dossier store's parties, lenders and news (598 dossiers today).
- 108 queue rows name Related somewhere in GP, developer or HUD owner; the big sponsors by GP1 are Mercy (111
  rows), EAH (91), LINC (80), AOF (74), Wakeland (53), BRIDGE (39), Related (21).

What has to be built: entity resolution. The same sponsor appears as "Related California Residential LLC",
"Related/Peninsula Housing", "The Related Companies of California", "Related Affordable", and as the LP that
carries the property's name. A `party` table (canonical name, type: for-profit, nonprofit, housing authority,
investor, lender, issuer, manager; website; parent) and a `party_alias` table (raw string, party, how matched:
rule, manual) do it. Start with normalization rules (strip LP/LLC/L.P., "an affiliate of", punctuation), then a
manual alias file for the top 100 names by property count, which covers most of the portfolio; the long tail
resolves as it is touched. This is the same resolved-entities layer fintok.news has (`brain.investors`), and the
two can link so the news brain tags stories about a sponsor.

Depends on: nothing hosted. Static profile pages ship on the beta site; the resolution tables live in the LIHTC
database and publish with the dossiers.

## Order

1. Owner profiles data layer (entity resolution) and the property page: both static, both from data we hold, and
   the profiles are the feature nobody else sells. Start here.
2. Lists and private data in their browser-only form, so the product can be tried end to end without accounts.
3. The Supabase decision, then lists and private data move to hosted with auth and row-level security, and the
   assistant gets its tools over the same tables.

## Open decisions for Ben

- Supabase "Fintok" project (`hapster` schema) or a separate project for the sold product (same question as this
  morning; it gates lists and private data in their shared form).
- Whether the property page and owner profiles go on the beta site as they land, or wait for a release.
- For owner profiles: California only first (what we have), or pull the other states' CTCAC equivalents later.
