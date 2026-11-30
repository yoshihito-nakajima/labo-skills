---
name: literature-harness
description: Survey what the literature says about the items of a list (compounds, genes, materials, equations, methods, anything) — collect conditional results from papers and openly licensed public databases as sourced records under roles the project declares; state summaries that cite them, classified as common, conditional, conflicting or single-source, and gap statements backed by a search ledger; keep relations between works, marks on items, depth of reading and a reading queue; cite and be cited by method-harness and writing-harness through fingerprints; export .bib; build local Japanese survey and atlas pages. Use for prior-work investigation and cross-paper evidence tables; read one mathematical method paper deeply with method-harness instead.
---

# Literature harness

Keep evidence as **records** and let every statement cite them. A record is one result, about the roles
the project declares, taken from one place in one source. Summaries, gap statements, marks, relations and
pages are built from records and searches and become STALE when what they cite changes. The mechanics
follow [method-harness](../method-harness/SKILL.md) (cards, fingerprints, anchors, STALE,
`fingerprints`) and the pool-and-route idea of [book-harness](../book-harness/SKILL.md). See
[the harness reference](references/harness.md).

## Division of work

| harness | role | unit |
|---|---|---|
| method-harness | read one paper deeply: proofs, code | theorem, proof and code cards |
| literature-harness | read many works widely and without omission: prior work, effects across papers | records, relations, summaries, gaps |
| writing-harness | the author writes | the author's statements and theorem cards |

Every harness prints `{id: fingerprint}` with `fingerprints`; a citing harness declares the other as
`[evidence.<ns>]` in `harness.toml` and cites `ns:id` with an anchor. A paper read in method-harness is a
source here with `depth: method`; its records cite the method cards (`provenance: method-reading`,
`ext`). The author's own results enter as records of a `type: own` source citing writing-harness cards,
so that `compare` lists the nearest prior results and where they part. writing-harness cites this
harness's summaries and gap statements the same way. Book projects may join later on the same contract.

## Start or resume

1. Find the project (`harness.toml`). Create one with `lit.py --root <dir> init` (`--root` comes before
   the command) and declare `[schema]`: the roles a record is about, the `key` that finds conflicts, the
   `subject` role holding an item, the `context` role whose variety makes a summary 共通, the `required`
   roles, the `directions` and their labels; and `[marks.labels]`. Keep fetched data, PDFs, OCR and images
   in local storage outside every pushed Git (`[paths].cache`).
2. Run `check` and `status`. Report errors, STALE items, unscreened search results, shallow sources,
   open markers and conflicts before new work.

## The list and marks

- Import the list with `items-import FILE` (one name per line or R's printed vector), citing a
  `type: list` source (`access: own`). Resolve each item to database ids or record why not
  (`unresolved`); keep variants apart unless they are the same thing (`same_as`). For compound names,
  `resolve_items.py` looks the names up in ChEMBL exactly (salt words dropped), never guesses between
  several parents, and lists the mechanisms.
- A mark is a label from `[marks.labels]` on an item. `by: user` is the reader's judgement and is shown as
  such; `by: records` cites the summary statements that support it and goes STALE with them.

## Sources, depth and terms

- Take in only sources that are openly accessible and whose terms were read on the official page
  (`access: open`, `url`, `license`, `license_url`, `terms_url`, `checked`, `release`); the user's own
  list and results are `access: own` and are never pushed. Paywalled, private, login-gated or unclear
  sources are not taken in; free viewing alone does not establish reuse. A substitute names why the
  original was replaced and stays `SUBSTITUTE-UNCONFIRMED` until the user confirms it. Follow
  [literature intake](../reading-reference/references/literature-intake.md).
- Record how far each source was read (`depth`: bib, abstract, skim, records, method). A statement that
  rests on a source read only as abstract or skim is `SHALLOW`. A source taken into records keeps a
  coverage ledger: every results paragraph, figure panel, table and supplement item is taken in or
  excluded with a reason, with a fingerprint of its text.
- Keep `authors`, `year` and `doi` on paper cards; `bib` writes the bibliography from them, with the
  version, and leaves retracted works out.
- Identify the client to services only by a generic name; never send the user's name or address.

## Records

- Record what the source reports, in its form: `about` under the declared roles, `conditions`, the
  direction (null results included), the value and unit as printed (`raw`) with any `conversion`, `n`
  and error. Every record has `src`, `loc` and `extraction`; a `figure-read` value records the method,
  calibration and error. Separate measurements (`primary`), cited values (`cited`, `origin.ref`),
  database content and method readings; mark re-reported data with `same_data_as`.
- Use `vocab.yaml` and the items for canonical names; conflicts are found by exact keys.

## Statements, gaps and relations

- A summary (`kind: claim`) states its scope and cites `supports`, `against`, `null`. A scope value no
  supporting record covers is `GENERALIZES` — the overstatement of prior work that an introduction must
  avoid. The harness classifies it as 共通, 条件つき, 食い違い or 単独; for conflicts it lists the
  condition fields that differ, and an explanation drawn from them is labelled as a guess.
- A gap statement (`kind: gap`, "no work found on …") cites searches, not records. Its searches must be
  fully screened; a record inside its scope is `GAP-FILLED`; a search older than `[gap].max_age_days` is
  `GAP-OLD`; a changed search makes it STALE. Show the query and date beside it.
- A relation between works (extends, specializes, same-method, uses, improves, reproduces, contradicts,
  compares) names the source and locator where it is stated (`src`, `loc`) and what differs (`diff`).
  Comparing hypotheses (narrower, wider, incomparable) is the reader's judgement with its locator; the
  harness does not decide it.
- A marker built from database annotations is an **inference** (`kind: inference`), not an observation;
  it stays out of summaries until literature records support it.

## Searches and the queue

Record each search in `search/<id>.yaml`: database, verbatim query or seed and direction for a citation
walk, filters, date, count, a local ids file with its fingerprint, the items it serves, the source card
of the service's terms (`terms`), and a decision with a reason for every hit (`src` once a card exists).
`pubmed.py` (NCBI E-utilities) and `search.py` (OpenAlex keyword and citation searches) write
searches into the ledger with one line of bibliographic facts per hit and no abstracts; confirm the
service's terms and its limits first (NCBI: three requests a second, long series at weekends or at night;
OpenAlex without a key: a small shared daily budget), and do not register an e-mail address or key in
the user's name without asking. `search-diff` compares a rerun. `queue [--marked]` lists what to read next, marked items first.

## Diagrams over the literature

A diagram (`pool/diagrams/<id>.yaml`) is a map of statements, not a picture: every box, arrow, intervention
mark and readout marker cites a summary statement (`claim`, drawn solid and coloured by its class) or only
database records, a shared pathway (`pathway`, checked to hold genes of both ends) or an inference (drawn
dashed). An element without a basis is an error. Clicking an element shows beside the drawing the
statement, the supporting and opposite records with source, locator, conditions and values, figures of
openly licensed sources, cards of other harnesses and related search hits not yet read; the panel is
where the reader comments. With `auto_interventions`, items are placed on the nodes whose genes their
mechanism or measured-activity records name. Keep the database skeleton dashed until papers are read;
the drawing then shows how far the reading has come. Lay out boxes by hand for readability.

Highlight sets (`pool/highlights/<set>.yaml`: groups with a label, a colour and genes or items) colour
the nodes and the items on every page; the reader switches sets on the page, so a different grouping (a
vendor's catalogue classes, a pathway, one's own list) needs only another file. Every page also splits by
one group of the set: the diagram shows that group's marks alone, and the intake page leaves that group's
items in the list and lights its keys on the map, so one target can be worked through at a time. `[links.<name>]` url
templates (`{name}`, `{base}`, `{id.<db>}`) give each item links to outside pages; they are links only,
and nothing from those pages is copied unless its terms allow it.

## Where an item acts: sources and verdicts

A catalogue's class for an item can differ from what its description, the measurements or the papers say.
Keep each as its own records: `classification` (a class from the user's table, `groups-import`),
`description` (a vendor's or author's statement, from pages the user saved, `vendor_pages.py`),
`mechanism` and `target-activity` (database; every measured target is kept, the strongest human ones marked
`main`) and `effect` (papers). `assignment_review` compares them with the class: 一致 (the main targets lie
in the class), 広い (in the class and outside), ずれ (outside), データ不足 (no source beside the class); the
main targets are the description's, else the main measured ones, else the papers'. It decides nothing about
which source is right. Diagrams draw each mark in the style of the strongest source that placed it, the
reader chooses which sources to show, and the panel lists every source, the verdict and the targets that
are not on the map. A record names what its source named: declare families of keys in `vocab.yaml`
(`fam: {keys: [K1, K2, …]}`) and keep the wording in `as_written`, so a paper's family is not recorded as one
member (`KEY-NARROW`). Keep all data; filtering is the reader's: highlight sets can be built from any record
field (`highlights-from-records`, for example protein classes at a chosen depth).

## What you want to say, and the reading it makes

A survey is not a pile of statements: it is **one thing a person wants to say**, and the statements are
what makes that case. `pool/points/<id>.md` (`kind: point`) holds that one line, the sections it runs in,
and the statements each section places — at most `[reader].max_main_per_section` (default 2) as **key
statements** in the main text, the rest only in the appendix. A statement carries its own **`## 要点`**:
one sentence saying what does the work in it (which record, which condition), written once and the same
wherever it appears; which of them are key is the point's choice, not the statement's. The checks keep
the point honest: it cites statements (`POINT-CITES`), states no number they do not carry
(`POINT-NEW-FACT`), keeps the main text thin (`POINT-MAIN-MAX`), does not place a statement twice
(`POINT-TWICE`), gives every key statement a 要点 (`CLAIM-POINT`) and does not hide what cuts against it
(`POINT-AGAINST`, with the opposing records and the statements that disagree always drawn beside it).

The reader of a point is laid out as a method paper is read, and the order — the one thing a paper gives
for free — comes from the point, so the same cards make a different reading for every point:

- **main text**: our own running text, with the key statements and the figures inside it. A section's
  `read` is the order the reader meets things: `text` (what we say in our own words), `claim` (a key
  statement, drawn with **its own figure cropped to that one statement** — the nodes its targets sit on,
  the marks of its items, the arrows that cite it — then the statement and its 要点), `diagram` (a figure
  of its own) and `term`. Explain what a word means, where the pathway runs and what the figure shows
  **before** the statement that needs it; a section with no `read` falls back to the key statements alone.
  The checks hold the text to the records: `DIAGRAM-UNREAD` for a figure or statement with no sentence
  reading it, `POINT-READ` for a statement or figure that is not this section's or a key statement left
  unplaced, and `POINT-NEW-FACT` per section for a number no statement it places carries.
- **付録 A**: the whole map, then every statement of every section with the records behind it.
- **付録 B**: what the statements say against **what was actually done**, row by row and typed —
  一致 (the same thing), 代理 (a stand-in was measured), 選択 (the experiment fixed what the sentence
  leaves open), 外 (the sentence does not cover it) — grouped by source (B.k) and record (B.k.j), and
  ending with **everything the reading does not say outright**: every row that is not 一致. Rows are
  derived from the roles, conditions, `n` and provenance the records already carry; a statement may add
  rows by hand in a `## 対応` table.
- **付録 C**: the sources themselves as a figure — the same data reported twice (`same_data_as`), stated
  relations between works, records that contradict each other, and sources that merely look at the same
  thing. A survey's weight depends on this and the pathway map says nothing about it.
- **付録 D**: the words this reading explains, in full, and the sources — their licences, how deeply they
  were read and where their terms were checked.

`read-point` writes these pages; `walk.html` is the workbench for finding a point: pick a target, a compound, a direction, a system or a
mark, reorder, and when a combination reads well, turn it into a point card.

### Words the reader may not have

`pool/terms/<id>.md` (`kind: term`) explains one word in our own words: `## 説明` (two or three sentences:
what the thing is and what it does in this project's story) and an optional `## もっと言うと` for the part
only some readers want. The card declares the ways the word is written (`title`, `aliases`) and the
vocabulary entries it stands for (`covers`), and `sources` says where we read it — an openly licensed
database entry or a paper we have taken in; a card with no source is warned about (`TERM-SOURCE`), one
with no explanation is an error (`TERM-TEXT`), and two cards claiming the same word collide
(`TERM-TWICE`). `[[tm-id]]` or `[[tm-id|書き方]]` in any of our text — a point's prose, a route's glue, a
statement's note — **opens the explanation where the word stands**, and 付録 D lists the same explanations
with their long form and where they came from. The check reads the prose as the reader sees it: a word of
the project's own vocabulary used with no card is `TERM-UNDEFINED`, and a word that has a card the reading
never opens is `TERM-UNLINKED` (`[reader].explain_roles` chooses which roles' vocabulary is watched,
`[reader].require_terms = false` turns both off). `terms` lists the cards, where they are read and the
words still without one.

## The reading route and keeping the text our own

A project's statements become a text a person reads through `route/<slug>/route.yaml`: sections that place
statements in reading order with **glue** between them. Glue carries the reader from one statement to the
next and states no new fact — it names statements by id, and `check` flags a number in it that no cited
statement carries, glue that cites nothing, a statement placed twice and (with `cover: claims`) statements
placed nowhere. A section is anchored to what it places, so rewording a statement marks its glue STALE.
`read` writes that page, with each statement's class, scope and records folded underneath and the
section's diagram in place. `leak-check` compares everything we would show a reader against the source
texts and reports long verbatim runs, separating statements and glue (which must be our own words) from
records, where a quotation is often held on purpose. `impact` lists what cites a record or a statement and
whether it was anchored to it as it is now; `closure` lists what a statement rests on, with each source's
licence, depth and terms. See [the harness reference](references/harness.md#the-reading-route).

## Pages and adapters

`lit.py html` writes the diagram page when diagrams exist, the survey page (items and marks with a switch for marked items, the item × measure
table, summaries and gaps, relations, queue, searches), the records, sources with depth and terms, and
the check report. Adapters under `scripts/adapters/` are optional: `biodb` builds an atlas of target
classes from biological databases (`fetch.py`; the index page then shows the atlas), `openalex` searches
the literature, `pubmed` searches PubMed, `chem_items` resolves compound names and their targets (curated
mechanisms and measured activities), `pmc` takes an open-access article in (licence read from the article,
coverage skeleton, figures to the local cache), `vendor_pages` reads pages the user saved by hand from a
site a plain HTTP client cannot reach, and `vendor_browser` opens them with a browser engine once the
site's robots.txt and terms have been read and recorded (never disguise the client to get past a refusal; with `[vendor]`
set, `vendor.html` under `serve` takes a pasted page or a bookmarklet click per item and files it). When the
user holds the catalogue itself, `descriptions-import` reads the descriptions straight out of the table, and
`[[import.repair]]` writes down a systematic corruption in it rather than editing names by hand. The core needs none of them. `lit.py serve` serves the
pages on this machine and saves the reader's comments to `reviews/comments/`, as writing-harness does;
read new comment files at the start of each turn.

## Checks and reporting

Run `check` after every change and `anchor ID` after rereading what an item cites. Report the sources
and their terms, depth and coverage, the search ledger and gaps with their dates, marks and what supports
them, conflicts, and what the pages show only as inference.
