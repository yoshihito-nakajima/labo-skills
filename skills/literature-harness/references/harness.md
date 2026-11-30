# The literature harness: records, checks and pages

`scripts/lit.py` keeps a project of items, sources, records, summaries, gaps, relations, marks, markers
and searches and checks them. `scripts/survey_html.py` and `scripts/atlas_html.py` render the local pages.
Optional adapters live in `scripts/adapters/`: `http` (cached GET), `biodb` (atlas records from biological
databases; entry `fetch.py`), `openalex` and `pubmed` (searches into the ledger; entries `search.py`, `pubmed.py`) and `chem_items` (compound names to ChEMBL; entry `resolve_items.py`). Card parsing and
fingerprints are copied from `method-harness/scripts/method.py`, which is the reference copy of those parts.

```sh
L() { python3 <skill>/scripts/lit.py --root <project> "$@"; }
L init                          # create the layout (does not overwrite)
L check                         # errors and warnings
L status                        # counts, and the class of every summary
L show ID...                    # a record, summary or marker with its fingerprint
L anchor ID...                  # record what a summary or marker was written against
L fingerprints                  # JSON {id: fingerprint} for other harnesses ([evidence.<ns>])
L search-diff SEARCH NEW_IDS    # ids added and removed since the recorded search
L queue [--marked]              # what to read next, marked items first
L compare RECORD [-n N]         # nearest records by the key roles, and the roles and conditions that differ
L bib [--out FILE]              # bibliography from the source cards
L items-import FILE [--type T] [--src SRC]   # names, one per line or R's printed vector
L html [--route R] [--out DIR]  # local pages
L read [--route R] [--out DIR]  # the reading page of a route: statements in reading order, with the glue
L terms                         # the words this project explains, where they are read, and what is still bare
L read-point [--id PID] [--out DIR]  # the reader of a 言いたいこと: thin main text, then 付録 A–D
L leak-check --source DIR... [--min-run 12] [--min-chars 30] [--reading-only]  # runs of a source text in our own text
L impact ID...                  # what cites this record or statement, and whether it was anchored to it as it is now
L closure ID...                 # what a statement rests on: records, their sources and terms, and its searches
L serve [--port 8766]           # pages on this machine; comments saved to reviews/comments/
L groups-import TABLE --set S [--item-col C] [--group-col G] [--src SRC]   # items into groups, with records
L highlights-from-records --set S --kind K --field F [--depth N] [--names-field NF]   # a highlight set from record fields
L descriptions-import TABLE... --src SRC --name-col C [--target-col C] [--text-col C] [--id-col C --id-db NAME]
L items-repair [--dry-run]      # [[import.repair]] rules applied to the items' names
python3 <skill>/scripts/search.py --root <project> --id S (--query TEXT [--filter F] | --seed SRC --direction backward|forward) [--items ID...] [--terms SRC]
python3 <skill>/scripts/pubmed.py --root <project> --id S --query TERM [--items ID...] [--terms SRC]
python3 <skill>/scripts/resolve_items.py --root <project> [--src SRC] [--thorough] [--targets] [--refresh] [--offline]
python3 <skill>/scripts/pmc.py --root <project> --pmc PMC123 --id src-name [--figures] [--offline]
python3 <skill>/scripts/vendor_pages.py --root <project> [--dir FOLDER] [--src SRC]
python3 <skill>/scripts/vendor_browser.py --root <project> [--items ID...] [--limit N] [--delay S] [--refresh]
python3 <skill>/scripts/fetch.py --root <project> [--only CLASS...] [--offline] [--markers-only] [--diagrams]
```

`--root` comes before the command.

Project layout:

```
harness.toml          [project] title, intro, today; [paths] cache, out; [schema]; [marks.labels];
                      [evidence.<ns>] command; [gap] max_age_days; [fetch] delay, activity_cap, compounds_per_class
src/<id>.md           source cards
pool/items.yaml       the list: items with names, aliases, database ids or why unresolved
pool/marks.yaml       a mark per item: label, by (user | records), claims, note
pool/relations.yaml   relations between works
pool/records/*.yaml   records (lists)
pool/claims/<id>.md   summary statements (kind: claim) and gap statements (kind: gap)
pool/classes.yaml     target classes and members (atlas)
pool/markers.yaml     staining or pathway markers (inference chains)
pool/map.yaml         overview map: nodes, bands, edges with a basis
pool/vocab.yaml       canonical names and aliases per field
pool/anchors.yaml     fingerprints each summary, marker, point or route section was written against
pool/points/*.md      言いたいこと: one line, its sections, their prose and the statements each places
pool/terms/*.md       用語: one word explained in our own words, with where we read it
route/<slug>/route.yaml  sections and items of one question; `lead`/`after` are the glue, `diagram` draws one
search/<id>.yaml      search ledger, with a local ids file
coverage/*.yaml       coverage ledger of each paper
```

## Schema

```toml
[schema]
roles = ["problem", "hypotheses", "result", "measure"]   # the keys of a record's about
key = ["problem", "result"]       # records with equal key values are compared (conflicts, compare)
subject = "problem"               # the role that holds an item of items.yaml
context = "hypotheses"            # supports in several contexts make a summary 共通
required = ["problem", "hypotheses"]   # warned about when missing from a record with a direction
directions = ["holds", "fails", "open"]
matrix = ["problem", "result"]    # rows and columns of the table on the survey page
[schema.direction_labels]
holds = "成り立つ"
[marks.labels]
settled = "解決済み"
```

The default is the experimental schema (intervention, target, system, readout; down, up, none, mixed).
Undeclared roles in a record are `ROLE` warnings; an unknown direction is an error.

## Other harnesses

```toml
[evidence.method]
command = ["{python}", "<skills>/method-harness/scripts/method.py", "--root", "<dir>", "fingerprints"]
[evidence.own]
command = ["{python}", "<skills>/writing-harness/scripts/cards.py", "--root", "<dir>", "fingerprints"]
```

A record, claim or relation cites `ext: [ns:id]` (a relation's ends may be `ns:id` too). `anchor ID`
records the fingerprints; a change on the other side is `STALE`, an unknown id or failing command `EXT`.
This is the contract of writing-harness `[evidence.<ns>]`, which cites this harness the same way.

## Source cards

```yaml
---
id: src-paper-a
kind: source
type: paper            # paper | preprint | review | book | database | list | own
title: A fictional paper
authors: [A. Author]   # authors, year, doi, journal, bibkey: for `bib`
year: 2026
doi: 10.0000/example
access: open           # list and own sources: access own; anything else is NOT-OPEN
depth: records         # bib | abstract | skim | records | method (method: names the [evidence] ns)
url: https://example.org/paper-a
license: CC BY 4.0
license_url: https://creativecommons.org/licenses/by/4.0/
terms_url: https://example.org/terms
checked: 2026-01-01
release: "v2"          # version of record, preprint version, or database release
state: current         # current | corrected | retracted | superseded
coverage: coverage/paper-a.yaml
substitute: "why this replaces a paywalled original (only for substitutes)"
substitute_confirmed: 2026-01-02
---
## 書誌
```

Original PDFs, OCR, page images and fetched files stay in the cache outside every pushed Git; a card
holds locators, never source text. `edition` is read as `release` (the book-harness source record uses
`edition`). Without `depth`, a paper with a coverage ledger counts as `records` and one without as `bib`;
databases, lists and own sources count as `records`.

## Records

```yaml
- id: a-1
  kind: effect              # free; the atlas uses potency | protein | pathways | location | compound | modification | diagram
  src: src-paper-a
  src_release: "v2"         # the source release the record was taken from
  loc: "Fig. 2B"
  extraction: figure-read   # text | table | source-data | figure-read | database
  reading: {method: "pixel measurement", calibration: "axis ticks 0 and 100", error: "±2 % of axis"}
  provenance: primary       # primary | cited (needs origin.ref) | database | method-reading (needs ext)
  ext: [method:thm-2]       # cards of other harnesses this record was taken from
  about: {intervention: compound-q, target: KINA, system: cell-line-x, readout: phospho-SUBA}
  conditions: {concentration: "1 µM", time: "1 h", comparator: vehicle}
  direction: down           # down | up | none | mixed
  raw: {value: 10, unit: nM}
  value: 8.0
  unit: p
  conversion: "p = -log10(M)"
  n: {biological: 3, technical: 2}
  error: {type: SD}
  same_data_as: other-record-id
```

The keys of `about` are the declared roles. `raw` is the value and unit as printed. A converted value names its `conversion`; molar to `p` is
checked numerically. Units outside the table (`M` … `pM`, `%`, `fold`, `mg/kg`, `p`, `count`, `ratio`,
`a.u.`) are warned about. Conflicts are found by the key (intervention, target, system, readout): opposite
directions are `CONFLICT`; `conflicts(P)` also lists potency spreads wider than one log unit, and
`condition_diff` lists the condition fields that differ.

## Families of keys

A source often names a family where the records name members (a protein family for its isoforms, a method
for its variants). Declare families in `pool/vocab.yaml` under the key role, with the members they stand for:

```yaml
target:
  kin-family: {keys: [KINA1, KINA2, KINA3], aliases: ["kinase A family"]}
```

A record then names what its source named, and `as_written` keeps the source's wording. `P.key_members`
expands a family wherever keys are compared (verdicts, highlight groups). `KEY-NARROW` warns when a record
names fewer keys than `as_written` says, so a source's family is not quietly recorded as one of its members. Values of
the key role need no vocabulary entry (keys are an open set) unless the project declares classes with
members.

## Summary statements

```yaml
---
id: cl-down
kind: claim
class: cls-a                   # the atlas section that shows it (optional)
scope: {system: [cell-line-x, cell-line-y]}
supports: [a-1, b-1]
against: []
null: []
relations: {b-1: supports-narrower}   # supports | supports-narrower | claim-broader | contradicts | null | not-comparable | unchecked
---
## 文
細胞株 x と y で、compound-q は SUBA のリン酸化を下げる。
## 注
```

Each scope value must be covered by a supporting record's `about` or `conditions`, or the statement is
`GENERALIZES`. The class is computed: 食い違い when `against` is not empty; 単独 when the supports come
from one source (records with `same_data_as` count once); 共通 when they come from several sources and
several values of the context role (or several sources when no context role is declared); 条件つき
otherwise. A support from a source read only as bib, abstract or skim is `SHALLOW`.

## Gap statements

```yaml
---
id: gap-b
kind: gap
scope: {problem: eq-b, result: existence}
searches: [s-b, s-b-cited]
---
## 文
方程式 B の解の存在を扱った研究は、検索 s-b と s-b-cited では見つからなかった。
```

A gap rests on searches: each must exist and be screened (`GAP-SCREEN`); a record with a direction whose
`about` and `conditions` fall in the scope makes it `GAP-FILLED`; a search older than `[gap].max_age_days`
(365) is `GAP-OLD`; the search's fingerprint covers its query, date, ids and decisions, so a rerun or a
changed decision makes the gap STALE.

## Relations between works

```yaml
- id: rel-1
  from: src-beta            # a source, record, claim, item, or ns:id
  to: src-alpha
  type: extends             # extends | specializes | same-method | uses | improves | reproduces | contradicts | compares | other
  diff: "the case p = 2 added"
  src: src-beta             # where the relation is stated
  loc: "Introduction p2"
```

## Items and marks

```yaml
# pool/items.yaml
- {id: it-toy-a, name: Toy A, type: compound, src: src-list, ids: {chembl: CHEMBL0}, aliases: [toy-a]}
- {id: it-toy-b, name: Toy B hydrate, src: src-list, same_as: it-toy-b0}
- {id: it-toy-c, name: TC-0, src: src-list, unresolved: "no database entry under this name"}
# pool/marks.yaml
it-toy-a: {label: suppresses, by: records, claims: [cl-a]}
it-toy-c: {label: suppresses, by: user, note: "seen in a talk; to check"}
```

An item without ids or a reason is `ITEM-RESOLVE`. A mark's label comes from `[marks.labels]`; a mark
`by: records` cites claims and is anchored to them. `queue` orders the included search hits: marked items
first, then 読む (a card exists, read less than records), 取り込む (no card yet), 済み.

## Markers (inference chains)

```yaml
- id: mk-a
  class: cls-a
  stain: "phospho-SUBA (Ser5)"
  readout: "KINA phosphorylates SUBA S5"
  direction: down            # expected direction when the subject acts
  sites: [{protein: SUBA, site: S5, offset: 1, by: [KINA]}]   # offset: database numbering minus usual numbering
  chain: [ptm-SUBA-S5]
  kind: inference
  status: open               # with a note when records are missing
  note: "..."
```

`fetch.py` turns each site into a `modification` record from the database entry: the annotation at that
position and whether it names the enzyme (`by_found`); when nothing is at the position it lists the
residues whose annotation names the enzyme (`candidates`), so the numbering can be corrected.

## Coverage ledger

```yaml
'Results p1': {records: [a-1], fp: 1a2b3c4d}
'Fig. 2B': {records: [a-1], fp: 5e6f7a8b}
'Discussion p1': {none: "authors' interpretation", fp: 9c0d1e2f}
```

Every unit is taken into records or excluded with a reason; every record of the source lies in some unit;
`fp` is the fingerprint of the unit's text, so a changed text can be detected without storing it.

## Search ledger

```yaml
database: ToyIndex
query: '"compound-q" AND KINA'      # or seed: src-paper-a, direction: backward | forward
filters: "open access"
date: 2026-01-01
count: 3
ids_file: search/s1-ids.txt
ids_fp: 0a1b2c3d
items: [it-toy-a]                   # the items this search serves
terms: src-toyindex                 # source card of the service and its terms
hits: {PMID:1: {title: ..., year: 2020, doi: ..., oa: true, license: cc-by}}
decisions:
  PMID:1: {decision: include, src: src-paper-a}
  PMID:3: {decision: exclude, reason: "review article"}
```

`search.py` (OpenAlex) and `pubmed.py` (PubMed; `pmc` is the PMC id when listed, which is not an open
licence) write searches in this form with every hit undecided and keep earlier decisions on a rerun. A search without `terms` is warned about.

## Diagrams

```yaml
title: Toy cascade
size: [900, 560]            # minimum; the drawing grows to hold every element
auto_interventions: true    # items on the nodes their mechanism / target-activity records name
marks_max: 6                # marks shown per node; the rest behind a "+N" mark that opens the node
nodes:
  KINA: {xy: [150, 150], label: KINA, genes: [KINA], marks: left}   # marks: side for intervention marks
  OUT: {xy: [400, 300], label: Toy readout, kind: readout}          # entity | readout | ext
edges:
- {id: e1, from: KINA, to: OUT, type: phosphorylates, claim: cl-a}  # solid, coloured by the claim's class
- {id: e2, from: KINA, to: SUBA, pathway: PW-1}                     # dashed; check: PW-1 holds genes of both ends
interventions:
- {id: x1, item: it-q, at: KINA, claim: cl-q, side: top}
markers:
- {id: m1, at: OUT, label: p-SUBA S5, prefix: "染色：", claim: cl-b}   # or marker: mk-a (inference), basis: [records]
```

Edge types: activates, inhibits (drawn with a bar), phosphorylates, binds, produces, precedes, uses,
extends, implements, improves, other. Checks: `DIAGRAM` (ends, ids, items), `DIAGRAM-BASIS` (claim, records,
marker, a named set holding both ends, or `status: unverified`). `fetch.py --diagram-genes` writes the
pathway records of the diagram genes; choose an edge's set by reading the names of the shared ones.

Keys are generic: a node, group or item holds `keys` (alias `genes`); records name a key under
`[schema].key_role` (default `target`). An edge's `within: SET` (alias `pathway`) is checked against records
of kind `[diagram].set_kind` (default `pathways`) whose value lists named sets and whose key role names the
key; a proof map can use `set_kind = "modules"` and lemma keys in the same way.

More drawing: `lanes: [{label, y: [y0, y1], fill}]` (bands such as membrane, nucleus), node `shape` (box,
pill, ellipse, hex, diamond, outcome), `phospho: true` (a P badge), multi-line labels, edge `via` (waypoints),
`edge_labels: false`, `marks_max` and `focus_marks_max`. An arrow without basis may be drawn grey with
`status: unverified`; it is counted and named as unverified everywhere. Each arrow's panel starts with one
sentence: the author's `desc`, or 'A が B を…する' generated with how it is known (paper, database, unverified).

Selecting a group of the active highlight set lights its nodes, the arrows one step upstream and everything
downstream (`diagram_data.focus_map`), shows only that group's intervention marks and its item list (with
agreement between the group and the database targets), and dims the rest.

The reading text (`story`) is a list of paragraphs `{id, title?, text, refs: [element ids], groups: [group ids]?}`
shown beside the drawing in reading type (the layout differs from the shared single-column reading page
because the drawing stays in view): hovering a paragraph lights its elements; clicking an element marks
its paragraphs. Paragraphs with `groups` appear when one of those groups is selected; the others are the
general reading. Checks: `STORY` (refs and groups exist), `STORY-UNCOVERED` (an arrow or marker no
paragraph reads), `STORY-HEDGE` (a paragraph citing only database or unverified elements says so).

## Highlight sets and links

```yaml
# pool/highlights/<set>.yaml
title: Toy classes
groups:
- {id: ka, label: Kinase A, color: "#d62728", genes: [KINA]}
- {id: other, label: Other, color: "#7f7f7f", genes: [], scope: undefined}
```

```toml
[highlight]
default = "toy-set"
[links.shop]
label = "Toy shop"
url = "https://shop.example/search?q={base}"   # {name}, {base} (salt words dropped), {id.<db>}
```

An item belongs to a group when the group lists it or one of its genes (given by hand, or from its
mechanisms and measured-activity targets). Nodes take the colour of the active set; the reader switches
sets on the diagram page and filters items by group on the survey page.

## Sources of an item's targets

| record kind | label | from |
|---|---|---|
| `classification` | 分類 | `lit.py groups-import TABLE --set SET --item-col C --group-col G --src SRC` (value: group, keys) |
| `description` | 説明 | pages the user saved (`vendor.html`, or `vendor_pages.py`; value: keys, values, text_fp, file) |
| `mechanism`, `target-activity` | 測定 | `resolve_items.py --targets [--refresh]` (every measured target, all result pages; `target.main`, `target.classes`, `target.class_names`) |
| `effect` | 論文 | records from papers |

`lit.assignment_review(P, item)` returns the keys per source, a verdict per source against the class
(`by_source`) and an overall verdict: the sharpest disagreement any source raises, so a source that agrees
cannot hide one that does not. A source with no keys stays silent (insufficient). Automatic marks carry `sources` and `main`; the page has switches per source (分類, 説明,
測定（主）, 測定（他）, 論文). `[vendor].sections` names the description headings and `[vendor].names` adds
name → keys pairs to the vocabulary used to find targets in the text.

`lit.py highlights-from-records --set S --kind target-activity --field target.classes --depth 4` writes a
highlight set with one group per class path cut at that depth. Labels come from the readable names beside
the field (`--names-field`, default `<field>_names`, so `target.classes` → `target.class_names`); a last name
shared by two parents gets the parent in brackets, and the short code path stays in `code`.

## A catalogue or a table as the description

When the user holds the vendor's own catalogue (or any table naming what each item acts on), nothing needs
saving page by page:

```sh
L descriptions-import TABLE... --src SRC --name-col C --target-col C --text-col C [--id-col C --id-db NAME]
```

One `description` record per item (id `desc-<item>`): `keys` read from the description text, `target`/`target_keys` from the
table's own class column (kept apart — that column is usually the very classification the description is
compared against, so mixing them in would always agree), the text, the potency values and `as_written`.
With `--id-col`/`--id-db` the table's own number goes into the item's ids, so `[links.<name>]` can build a
direct product URL (`{id.<db>}`, with `{slug}` and `{base_slug}` for the name).

A table may carry a systematic corruption from a bad find-and-replace upstream. Declare the repair instead
of editing by hand; the original is kept in `as_written`, and `lit.py items-repair [--dry-run]` applies the
same rules to the items' names (the old name stays as an alias):

```toml
[[import.repair]]
pattern = "\\b([A-Za-z]{1,6})(\\d)K(?![a-zA-Z])"
to = "\\1K\\2"
note = "K and the digit after it were transposed in the source table"
```

## Pages from a site that refuses automated access

Nothing is fetched: the user's browser opens the pages. With

```toml
[vendor]
dir = "input/vendor"      # saved pages, local only
src = "src-vendor-pages"  # the source card
link = "shop"             # which [links.<name>] opens an item's page
label = "Shop"
```

`lit.py html` writes `vendor.html`: every item in the order worth doing (not yet saved, in the default
highlight set, verdict ずれ → データ不足 → 広い → 一致), a link that opens the item's page, and a box.
Under `lit.py serve`, pasting the copied page saves it in `[vendor].dir`, rewrites the records from the
saved pages and moves to the next item (`POST /api/vendor-page`, guarded by the token, which is kept in the
cache folder so it survives a restart). The page also offers a bookmarklet that posts the page the browser
is on. `[vendor].map` draws the project's diagram beside the list: the nodes the current item acts on light
up and the rest fade, so the reader sees where it acts while going through them.

When a plain HTTP client cannot reach the site but a browser can, `vendor_browser.py [--items ID...]
[--limit N] [--delay 2.0] [--refresh]` opens each item's page with Playwright's WebKit and saves the text
into `[vendor].dir`. It is a real browser asking for pages the user can open, one at a time with a pause,
not a disguise: read the site's robots.txt and its terms first and record in the source card what they say,
and do not use it when either forbids automated reading. It resumes (a page already saved with a
description heading is left alone) and starts a fresh browser when a long run loses one.

`[vendor].sections` names the description headings and `[vendor].stop_sections` the headings that end it; a
page often repeats its headings in a menu, so every occurrence is tried and the fullest body wins.
`[vendor].vocab_sets` says which highlight sets may name a target (the default set alone otherwise): a set
generated from records has groups like a whole protein family, and reading one as a target name would turn
a single word into hundreds of keys.

`[vendor].id_pattern` (a regex capturing the vendor's own number, matched against the items' `ids`) decides
which item each part of a page belongs to, so a search-results page listing several products is split and
filed correctly whatever row was in hand. Without it the page is filed by its title, or by the row, and a
warning is shown when the text does not name that item. A page record supersedes the catalogue line for the
same item (`supersedes`), so the table stays on record and the page is what counts; `P.live_records()`
leaves superseded records out. A record whose description heading was not found is marked
`from_heading: false` and warned about — usually a search-results page saved in place of a product page. `vendor_pages.py` does the same from the
command line for files already in the folder. Never disguise the client to get past a site's refusal.

## Taking in an open-access article

`pmc.py --pmc PMC… --id src-… [--figures]` reads the article's licence from its JATS XML and refuses an
article without an open licence; it writes the source card (`depth: skim`), a coverage ledger with every
results paragraph, figure and table (`todo` until decided) and, with `--figures`, the figure images into the
cache. A record shows a figure (`figure: {file, caption}`) only when the source is CC BY, CC0 or public
domain (`FIGURE-LICENSE`). Raise `depth` to `records` when the ledger has no `todo` left.

## Comments

`lit.py serve [--port 8766]` builds and serves the pages on this machine; the first URL carries a token.
Selecting text (on the diagram page, inside the panel of an element) adds a comment labelled with the
element; "save" appends the comments to `reviews/comments/<date>.md`. Without the server the comments can
be copied or exported as text.

## Atlas from public databases

`classes.yaml` lists classes with `members` (gene symbols), an optional `compounds` list of database ids
to include, `note` on how the members were chosen, `scope: undefined` for a class that is not taken in, and
`pathway: {id, reason}`, the pathway whose diagram represents the class (`id: null` with the reason when no
pathway fits). `check` verifies that a chosen pathway holds a member (`CLASS-PATHWAY`). Without a choice,
`fetch.py --diagrams` takes, among the pathways holding the most members, the one whose exported diagram is
smallest; this mechanical choice is often unrepresentative, so choose by reading the candidates.
For each member `fetch.py` records the protein entry and function text (UniProt), the lowest-level pathways
(Reactome), the subcellular location and the representative immunofluorescence image (Human Protein
Atlas), and for the class the inhibitors: compounds listed in the database's mechanism table first by
phase, then tool compounds by the number of documents that report pChEMBL ≥ 6 in a capped sample
(`activity_cap`), with median potency against every member. Salt and solvate forms are replaced by their
parent compound, which carries the activities. A compound record is per class (`cpd-<class>-<id>`); the
page marks a compound that appears in other classes, a sign of low selectivity. The selection rule and its sampling bias are
shown on the page. Potency values are cited values (`provenance: cited`); they are not checked against
the original papers.

`map.yaml` places classes (and external nodes `ext-…`) on an overview drawn by the harness; each edge
names a `basis`, a pathway that contains members of both ends, which `check` verifies against the pathway
records. The overview is the harness's own drawing; database diagrams are exported unchanged with their
license shown.

The pages are Japanese and local. Without classes, `index.html` is the survey page: items and marks (a
switch shows only marked items; hand marks are dashed), the subject × measure table from `[schema].matrix`
(an empty cell means no record, not "not studied"), summaries and gaps with their searches, relations,
the reading queue and the search ledger. With classes, `index.html` is the atlas (overview and one folded
section per class, closed at first and opened from the overview, the list or a link with `#<section>`) and
the survey is `survey.html`. Then `records.html`, `sources.html` (with depth) and `checks.html`. Each image
carries its source and license.


## The reading route

`route/<slug>/route.yaml` is the order in which a reader should meet the statements, and the glue that
carries one to the next:

```yaml
title: …            # the page's title
cover: claims       # optional: warn about statements placed in no section
intro: …            # glue before the first section
sections:
- id: s1
  title: …
  lead: |           # glue before the statements; [[id]] links to one
  items: [cl-…, cl-…]      # statements (and markers, classes, items, searches) in reading order
  diagram: dg-…     # optional: the diagram of this section, drawn in place
  after: |          # glue after the statements
```

**Glue states no new fact.** It names statements by id; the facts, numbers and directions stay in the
statements. `check` flags a number with a unit in the glue that no cited statement (or the records it
cites) carries (`GLUE-NEW-FACT`), glue with nothing cited (`GLUE-ALONE`), a statement placed twice
(`ROUTE-TWICE`) and, with `cover: claims`, statements placed nowhere (`ROUTE-UNPLACED`). A section is
anchored to the statements it places (`anchor <route>/<section>`), so rewording a statement makes the
glue around it STALE.

`read` writes `read-<slug>.html`: the glue in a serif reading column, each statement with its class, its
scope and its records folded underneath, the section's diagram in place, and a STALE mark on a statement
whose wording changed since the glue was written. The page carries the shared comment layer.

## Keeping the text our own

`leak-check --source DIR` reads every source text in a directory (in name order, as one stream, so a run
across a page break is found) and reports our own texts that share a long run with it: statements, route
glue, notes on items, and the text a record carries. English runs are counted in words (12 by default),
Japanese in characters (30). Only our own words are printed, never the source's. The report separates
**texts a reader is shown** (statements, glue, notes) from **records**, where a vendor's or an author's
sentence is often held on purpose as a quotation; `--reading-only` shows the first kind alone.

## What cites this, and what does this rest on

`impact ID...` lists everything written against an id — statements, marks, markers, diagram elements,
route sections, a record that supersedes it — and whether each was anchored to the id as it is now
(`最新`, `読み直し`, `指紋なし`). Run it before changing a record or rewording a statement.
`closure ID...` goes the other way for a statement: its records with source, locator and direction, each
source's licence, depth and terms, and for a gap statement the searches with their date and screening.


## 言いたいこと and its reader

```yaml
---
id: pt-…
kind: point
sections:
- id: s1
  title: …
  main: [cl-…, cl-…]   # key statements: at most [reader].max_main_per_section
  also: [cl-…]         # the rest; only in 付録 A
  read:                # the order the reader meets things; without it, the key statements alone
  - text: |-           # our own words. [[tm-…]] opens a word, [[cl-…]] names a statement
      …
  - {diagram: dg-…, refs: [NODE, e-…], title: …}   # a figure of its own; refs crop it
  - {claim: cl-…}      # a key statement of this section, with its own cropped figure
  - {term: tm-…}       # a word explained on its own line
against: [cl-…]        # optional: statements that cut against the point
---
## 言いたいこと
one line.

## なぜそう言えるか
optional glue; states no fact the cited statements do not carry.

## 注
optional; needed when a cited statement has records against it.
```

Say what a figure shows and what a word means before the statement that needs them: `DIAGRAM-UNREAD`
flags a figure or statement with no sentence reading it, `POINT-READ` a statement or figure that is not
this section's and a key statement left unplaced, and `POINT-NEW-FACT` runs per section over the prose as
the reader sees it (`[[id|書き方]]` leaves only the 書き方).

A statement carries `## 要点` — one sentence on what does the work in it. It is a property of the
statement, so it is written once; a point only chooses which statements are key.

`L read-point` (or `html`) writes `point-<id>.html`: the main text with one cropped figure per key
statement, then 付録 A (the map and the detailed reading), 付録 B (said against done, typed, ending with
everything not 一致), 付録 C (how the sources relate) and 付録 D (sources and terms).

### 用語: words the reader may not have

```yaml
---
id: tm-…
kind: term
title: ブロモドメイン          # the word as the reader meets it
aliases: [bromodomain, …]     # other ways it is written
covers: [BET, BRD3]           # vocabulary entries this card explains
sources: [src-…, …]           # where we read it: an open database entry or a paper taken in
---
## 説明
two or three sentences: what the thing is, and what it does in this project's story.

## もっと言うと
optional: the part only some readers want.
```

`[[tm-id]]` or `[[tm-id|書き方]]` anywhere in our text opens the explanation in place; 付録 D lists the
same cards with their long form and their source. `TERM-TEXT` (no 説明), `TERM-SOURCE` (no source, or one
that is neither a source card nor a record), `TERM-TWICE` (two cards claiming one word), `TERM-LINK` (a
link inside an explanation, which does not open), `TERM-UNDEFINED` (a word of the project's vocabulary
used with no card) and `TERM-UNLINKED` (a card the reading never opens). `[reader].explain_roles` chooses
which roles of `pool/vocab.yaml` are watched (all of them by default) and `[reader].require_terms = false`
turns the last two off. `L terms` lists the cards, where they are read, and the words still without one.

### Rows of 付録 B

| type | meaning | where it comes from |
| --- | --- | --- |
| 一致 | the sentence and the record name the same thing | the record's readout appears in the statement |
| 代理 | something else was measured in its place | the readout does not appear in the statement |
| 選択 | the experiment fixed what the sentence leaves open | every `conditions` entry; the context role |
| 外 | the sentence does not cover it | no `n`; provenance other than primary; `same_data_as` |

Add rows by hand in a statement's `## 対応` table (`言っていること | 実際にやったこと | 型 | 注`).
`[schema.role_labels]` gives the roles and condition keys their names in the reader's language.
