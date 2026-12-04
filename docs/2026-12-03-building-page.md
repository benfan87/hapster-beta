# A building page for every property (think-through, 2026-12-03)

Ben sent an Urbanum building page (3201 Corte Malpaso, Camarillo, an 18,400 SF industrial box) and said having
that level of detail per building would be great. This note takes the page apart, lists what HAPster already has,
what the dossier batch now running adds, what is still missing and where it would come from, and a build order.
Nothing here is built yet.

## What the Urbanum page is

One modal per building with a fixed anatomy. A hero of two images, Street View on the left and a satellite tile on
the right. A headline line: name, full address, then four facts (rentable area, type, class, floors). A status strip:
space available now, with a link to the spaces. A card listing available spaces (empty here, with "add a listing").
A two-column "all building details" table of eleven facts (name, subtype, rentable area, floors, market, submarket,
total available, type, status, rating, average floor size). A location map. A "removal history" card (one space
removed in twelve months, detail behind the paywall). A "market context" card (where the building sits among its
market's buildings, behind the paywall) with a link to the market report. A right rail with "brokerages at this
building" and four actions: generate building report, watch this building, share, report an issue.

The lesson is not the fields, which are leasing fields that do not apply to us. It is the shape: a picture first,
four numbers that say what the building is, one strip that says what is happening now, a flat table of everything
known, history, market position, and actions that turn a reader into a user (report, watch, share).

## What HAPster already shows

The screener's detail panel already has most of the bones: a header, a tile row (units, market share, estimated
market gross, active contracts, overall expiration, rent study date, REAC score, LIHTC placed in service and year 15,
2027 zone, flood zone, Opportunity Zone, FHA loan ended, USDA) and tabs (Overview, Rents and estimate, Rent studies,
Contracts, REAC, Financing, Soft funding). The URL hash already carries the selection, which is "share". What it does
not have: a picture, the building's physical facts (year built, stories, construction, lot), who owns and manages it
with links, any narrative, any ownership or deal history, any verdict, and the two actions (report, watch).

## What the dossier batch adds

Each dossier (1,107 Year 15 properties queued tonight, Codex writing them) ends with two machine-readable blocks:
the events JSON (dated events: applications, awards, deeds, FHA loans, HAP dates, REAC, listings, news, each with a
confidence and a source) and the preview JSON (photo page links, map links, property and management websites, year
built, stories, construction, rehab years, with sources). It also carries the short story (section 2), the ownership
chain (section 3), the signals for a buyer (section 8), the open questions (section 9) and a one-word verdict
(traded, in motion, quiet, usda, unknown). That is the raw material for everything the panel lacks except the hero.

## The affordable-housing analog of each Urbanum element

Hero: Street View and satellite. Street View Static API images can be shown on a web page under Google's terms
with an API key (about seven dollars per thousand images, cached per property it is a few dollars for all of
California). Satellite: Esri World Imagery tiles are free for this use and the map already runs on Leaflet. The
dossier's photo links go under the hero as "photos of this building" (links to the pages that host them, never
copied).

Headline facts: units, housing type (family, senior, special needs), year built, stories, construction type,
HUD property category. Year built is the hard one: only Los Angeles, Alameda, Sacramento, Contra Costa and Tulare
publish parcel data without a login; elsewhere it comes from the CTCAC staff report, the HUD data or a listing, which
the dossier captures with its source.

The status strip is the clocks: Year 15, extended-use end, HAP current term end and overall expiration, FHA or USDA
maturity, prepayment eligibility, and the dossier's verdict. This is what a sourcing analyst opens the page for.

All building details: the flat table, two columns, everything known with its source: owner entity and sponsor,
GP, management company (with website), investor if named, CTCAC numbers, HUD property id, LIHTC id, APN, census
tract, DDA and QCT, bedroom mix, AMI mix, placed-in-service, restriction end.

History (Urbanum's removal history): a timeline from the events JSON merged with the database's deal_event and
parcel_transfer tables once Jobs B and C land: built, awards, sales with prices where a county publishes them,
refinances, HAP renewals, REAC scores, listings, news. Each item links to its source.

Market context: LIHTC and HUD properties within five miles (already computed), county summary, the sponsor's other
properties and whether that sponsor has been selling (the sponsor league table), and the market rent estimate the
panel already shows. Never the rent studies on anything public.

Actions: "Building report" renders the dossier plus the panel's numbers to a house-style PDF (the Fintok build_pdf
pipeline exists). "Watch" needs a backend; the honest v1 is a watchlist stored in the browser and a diff on each
monthly data refresh that lists which watched properties changed (HAP date, REAC, owner, FHA termination, new
dossier verdict). "Share" is the existing hash URL. "Report an issue" is a mailto.

## How the pieces would connect

A small builder reads every dossier, pulls the two JSON blocks, the verdict, the short story, the ownership chain and
the signals, keys them by LIHTC id and HUD property id (QUEUE.csv already holds both per slug), and writes
`screener/dossiers.js` in the same `window.NAME = {...}` shape as the other data files. The panel gains a "Building"
tab (preview facts, story, clocks, chain, signals, open questions) and the hero above the tiles. The full dossier
markdown stays private in `~/hud_src/lihtc/ca/dossiers/`; the public site gets the structured extract plus the story,
after a read for anything that should not be public (rent studies never; CoStar never; the dossiers do not use them).

## Gaps to accept or close

Coverage: 1,107 of about 6,000 California awards get dossiers this run; the rest get the panel as it is, with the
hero and the database facts, and the "Building" tab says "no dossier yet". Freshness: dossiers are a snapshot; the
timeline should show the dossier date, and re-runs are cheap (eight minutes of Codex per property). Accuracy: every
dossier fact carries a source and a confidence; the page should show the confidence word next to inferred items and
never present an inference as a record. Photos: links only unless Ben licenses something. Year built: unknown for
many; show "unknown" rather than a guess.

## Build order (none started)

1. Dossier extract builder and `screener/dossiers.js`, with the id mapping and a count of unmatched dossiers.
2. "Building" tab in the panel: preview facts, clocks, story, ownership chain, signals, verdict, dossier date.
3. Hero: Street View Static image behind an API key plus the Esri satellite crop, photo links underneath.
4. Building report PDF.
5. Watchlist and refresh diff.
6. After Jobs B and C: deal economics (sources and uses, debt product, rate, investor pricing) as a tab, and the
   database's event tables merged into the timeline.

## The strategy layer (Ben, later the same night)

Ben's second thought: collect enough that the tool can suggest what to do with a deal from what past deals did
(pair a 221(d)(4) with a later 223(f) so the blended cost of debt falls, a split tax-exempt and taxable tranche, a
rate buydown), and give each deal a summary of its strategy.

Two parts. The per-deal summary starts tonight: every dossier now carries a section 5a, the play in plain words
(what the sponsor set out to do, how the stack was built, the rate structure where visible, what happened after,
what that says about the next move), and a strategy JSON with a fixed tag vocabulary (new_construction, acq_rehab,
preservation_hud, resyndication, rad, fha_221d4, fha_223f, fha_221d4_then_223f, hud_risk_share, freddie_tel,
split_tranche, rate_buydown, seller_carryback, deferred_developer_fee, hap_mark_up_to_market, investor_exit and so
on), the hard-debt products with lender, amount, rate, term and year, the soft loans, the equity investor and price,
and the outcome seen after (refinanced, prepaid, resyndicated, sold, HAP renewed, RAD, none seen). Tags are only
applied where a document or record shows the fact; inferred ones are said to be inferred in the prose.

The suggestion engine comes once there is enough tagged history, and it should be built as "deals like this one
did", not as advice. The inputs are the strategy JSON across the dossiers plus Job B's economics tables (every
source on every E-App since 2021 and every staff report since 2007, with product, rate, term and lender) and Job C's
events (what happened at year 15: resyndicated, sold, refinanced, nothing). Given a subject property (credit type,
HUD or USDA subsidy, current debt product and vintage, county, size, sponsor type, year 15 distance), find the
closest past deals on those fields, and show the distribution of what they did and the structures they used, with
the deals themselves as the evidence, each a click away. The 221(d)(4) then 223(f) sequence, the risk-share to
223(f) take-out, the bond private placement replacing a public bond, the seller carryback bridging a year 15
buyout, the HAP mark-up-to-market before a refinance, all fall out of the tagged history as counts, not as rules
we wrote. Where the history is thin the page says so. Rates and terms stay as the documents state them; the tool
never computes a "blended rate" the sponsor would get, it shows what comparable sponsors got and when.

What this needs before it is credible: a few hundred dossiers with honest tags (tonight), the economics step
finished and spot-checked (Job B), the event history loaded (Job C), and a read of the tag distribution to see which
plays are common enough to compare. That read is the next design step after the batch, not before.

## Built on 2026-12-04 morning: steps 1 and 2 (branch `building-tab`, not merged)

`tools/build_dossiers.py` reads every dossier in `~/hud_src/lihtc/ca/dossiers/` with the queue and progress files and
writes `screener/dossiers.js` (the index: one small record per queued property with its verdict, dossier date, year
built, stories, management, credit type, outcome seen and strategy tags, plus an id map from HUD property id, HUD
LIHTC id and CTCAC number to slug) and `screener/dossiers/<slug>.js` (the detail: preview facts and links, short
story, capital strategy with the strategy JSON, ownership chain, signals, open questions, dated events, footnote
sources). Sections are found by number and appendices by word because headings drift between dossiers; `~~~` fences
are accepted as well as backticks; citations stay attached to each paragraph, row and bullet as footnote names,
resolved to URLs for the page. A property whose CTCAC number the screener's LIHTC list does not carry (HUD's LIHTC id
wins there) is attached by street number and street, or by two shared name words in the same city, when the pick is
unique; such links are marked `fz` and the page says so. First run: 1,107 queued, 384 done, 71 attached by address and
name, 41 unmatched (mostly scattered-site children and city-name mismatches such as Reseda against Los Angeles).

The panel, in both faces (`map/map.js` for HAPster and `screener/screener.js` for the private screener): a "dossier
verdict" tile and a "year built" tile when a dossier exists; a Dossier column in the table (verdict, or "open" for a
queued property); a "Building" tab that loads the detail file on first open. The tab reads: a verdict line with the
dossier date and the agent-written caveat; The building (Google Maps, Street View and satellite links, photo pages,
property website, management with its website, year built, stories, construction, rehab years, Year 15, CTCAC
number, each with its source link); The short story; The capital strategy (the 5a prose, the tags, a hard-debt table,
soft sources, equity, "seen since"); Ownership chain; Signals for a buyer with Fact and Inference badges; Open
questions, Timeline and Sources cited as closed sections. "Inferred:" is highlighted wherever it appears. Styles are
in `map/map.css` (the screener links it too). Rebuild with `python3 tools/build_dossiers.py` whenever the batch
advances; the index and detail files are generated and should be committed with the rest.

Not built yet: the Street View hero (needs an API key), the building report PDF, the watchlist, the economics tab
(Jobs B and C) and the suggestion engine. Known rough edges: the hard-debt table is wide for the panel and scrolls
sideways; the hard-debt product tag is "bank" or "other" in about 60 percent of rows, so the strategy JSON needs a
product normaliser before any comparison across deals.
