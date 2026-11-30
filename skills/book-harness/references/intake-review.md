# Review and close a card route

Use normal review for any route, with a route-wide check at the book boundary. An explicit hard review is a
separate task.

## When to call an independent reviewer

Self-check new or changed work inside the production unit. Send ordinary independent reviews once a coherent
section or group of units has stabilized. Freeze the new or changed material and give the reviewer its direct
prerequisites and relevant source passages. Carry forward valid reviews for unchanged versions and inputs.
Group related repairs and recheck the changed mathematics and affected uses. Handle requested output checks at
coherent build boundaries.

Bring a bounded review forward when the next work relies on a decisive new proof or a serious issue in a
direct prerequisite puts that work in doubt. Hold only the dependent work and continue other units. At the
book boundary, close
remaining required reviews and check the assembled route. For sizing and budget, use the
[course handoff guidance](../../course-authoring/references/production-handoff.md#まとまった範囲で提出する).

## 1. Self-check (producer)

For every new or changed fact card: hypotheses and quantifier order stated; boundary cases handled; every notion
used defined earlier or borrowed (entrance `borrows`); every proof step justified and the cites equal to `requires`;
exercise solutions worked. Where using sources, check the wording, locators and relations, and record C2 source
coverage for material being taken in. Mark `self-checked` for the actual scope checked.

## 2. Mechanical gates

```sh
book check --route R                      # no errors; read the warnings
book list --route R --legacy              # none among the new cards (or recorded as pending)
book list --route R --stale               # none, or reread and anchor
book deps --route R                       # imported cards: promote real prerequisites, reject mentions
book leak-check --route R --source-text <dir of the sources' local text> [--source-text ...]
```

When taking source material in, `leak-check` must scan every source the relevant C2 rows name, and it fails
when nothing was scanned. It reports card ids, run lengths and the card's own words; fix by rewriting the card,
then rerun. A clean result covers English runs of at least 12 words outside math. Check paraphrase and translation
as part of the producer's reading.

## 3. Independent review

```sh
book review-input --route R --unreviewed math --out local/review/<case>/input [--section N | --cards a,b | --closure X]
```

writes frozen packets (`manifest.json` with each card's id and fingerprint, `cards.md`, a reader note); an existing
folder is never overwritten. Hand a packet to [reading-book-math-review](../../reading-book-math-review/SKILL.md)
(a fresh context with the [capability required by the work](rounds.md#roles-and-model-capability)). For a check
needed before a dependent unit, use `--cards` for the exact claims and proofs. If an independent reviewer is
unavailable, record the unchecked range in the project's progress.

For a unit borrowing earlier material, send its exact target cards, direct prerequisite statements and
versioned evidence references. Open the owning proof or deeper prerequisites where the application,
a changed version or a finding requires them. The `--max-chars` target covers the whole `cards.md`:
target text, direct prerequisite excerpts, and the statement of a proof's claim if it is outside the packet.
Shared excerpts occur once per packet. A single target that exceeds the limit with its context stays intact
and is marked in the packet README. Include separately supplied proofs and source passages when assessing
whether a reviewer can cover the assignment. Split oversized assignments at a dependency-safe boundary
with the evidence needed to check each part.

Direct exercise prerequisites include the question; examples include the setting and verification.
For a cited proof, include its claim and a pointer to the frozen proof. Open the frozen version of an
exercise solution or proof when the applying step uses its argument. If a legacy card has too little
structured text for an excerpt, use its frozen card to recover the premise before checking the application.
For an exercise that proves a named theorem by another route, add `--compare EXERCISE_ID=THEOREM_ID`
when making the review input. The theorem statement is included in CONTEXT and may also be assigned
for full REVIEW when needed. Compare the hypotheses and conclusion, and use the exercise's `requires`
for the results actually used by its proof.

## 4. Returned report

Triage every finding: for each real one `book new D1 <id> --route R --target <card> --severity major|minor --summary
"..."` (it records the target's fingerprint); repair the cards; `book anchor` the cards that read them; `book check`.
Take structured targets from the review receipt's `finding_ids`. For older results without exact IDs,
derive them from the full report and frozen manifest, and check the live target versions before repair.
Use the exact changed card IDs from the fixed before-and-after versions with `book impact ID... --format json`.
The `ids` include the changed cards and their dependent claims. The `reread` IDs are cards with anchors to that
set, including source mappings and route prose. Compare both graphs when dependency edges changed. Use the
lists to locate affected formulas, proofs and references, and group C2 work by row and anchor even when
several diagnostic codes report the same change. Record the evidence checked before updating anchors.
After a mathematical repair, run `book review-delta` on the full affected C2 scope against the current
mathematical versions. Carry the still-valid source receipts and send only the recheck IDs in a new blind packet.
For a proof-only change that affects a claim's prerequisites or how the claim can be used, include the
owning claim in the impact query alongside the proof.
Group related repairs. Before making the recheck packets, save the decided REVIEW scope as one card ID per
line, including the affected uses and owning proofs that require independent confirmation. Record why each
addition is in scope. Generate the packets from that list; use the general queue to discover the next
unit. Keep a stable input path for this attempt. With `--reuse`, identical versioned packets are
reused after checking the recorded text, scope, comparisons and evidence versions. A changed input
needs a new freeze. Check any source attachments before each new dispatch.

```sh
book review-input --route <route> --exact --reuse --cards-file <scope file> --out <input folder>
book review-scope --route <route> --cards-file <scope file> --input <input folder>
book record-review --manifest <packet>/manifest.json --report <report file> [--ids ...]
```

`review-scope` detects missing, extra, duplicate and changed REVIEW IDs across the supplied packets.
Before dispatching a new independent review, add `--blind` to `review-scope`. New `review-input` removes
old verdicts and workflow status from the review display while retaining the original card SHA in the manifest.
Supply the reviewer with the checked `cards.md` and any additional frozen proof or solution excerpts needed for
the scope. Confirm those excerpts and verified source locators are available before dispatch. Reviewers use only
the frozen material and cited source PDFs, and request missing evidence from the coordinator. Keep canonical
cards and previous verdicts with the coordinator. Record a review exposed to prior verdicts as an invalid attempt.
Use multiple `--input` arguments when there are multiple input folders. Match each independently checked
ID to its manifest at receipt.
New manifests also pin each target's direct prerequisites and explicitly included comparison statements.
Both scope checking and ordinary intake check those versions. Intake leaves an affected target
unrecorded and shows which evidence changed. Unaffected targets may still be recorded. For an older
manifest without evidence versions, use the existing frozen files to check prerequisites before recording.

For source-backed packets with a JSON source plan, add `--source-plan PATH --source C1_ID` to the
scope check. Use the resulting verified source paths in the handoff. To verify a path already named in
the handoff, pass `--source 'C1_ID=path to the PDF'`. Repeat for each assigned source. This checks the
C1 hash, registered path and file bytes. The independent source check still determines which part
of a claim the specified passage supports.
Output packets with C2 cards include `anchors.md`. It lists the stored and frozen target fingerprints
and distinguishes missing and mismatched anchors. The mapped mathematical cards and their chosen proofs or
solutions are included as CONTEXT in `cards.md`, with their versions pinned. Compare those bodies with the cited
source passage. For repeated findings on one mapping, review the related source definitions, statement, proof and
corollaries together before repairing the row and deciding the exact scope of the next check.

For attribution or locator-only findings, compare the before-and-after statements, proofs and the exact
prerequisites they use. When this evidence preserves the checked mathematics, record the source finding
and its independent C2 confirmation separately and carry forward the exact matching math evidence.
Verify the changed locator and the part of the claim it supports. If the reader-visible references change,
recheck the affected output. A change to the mathematical scope or an unresolved version mismatch
calls for a mathematical recheck of the affected uses.

For a math recheck, first identify the complete affected scope with the impact check above. Pass that scope
and the registered prior math receipts to `book review-delta --kind math` before making a new packet.
A carried pass matches the statement or proof, its frozen direct evidence and its chosen proof or solution.
An older statement packet can establish the proof version when the same receipt covers the unchanged proof.
A later registered finding on a matching proof or direct premise reopens uses that rely on it.
Include the IDs produced in the recheck file as REVIEW and supply inherited prerequisites as CONTEXT.
Record carried and rechecked counts separately.

For math, source and output rechecks, keep the complete review scope and registered receipts. After the repair, calculate
which cards still need independent checking:

```sh
book review-delta --route <route> --kind math --cards-file <complete scope> \
  --prior <previous math manifest> <registered report> --recheck-file <new scope> --format json
```

Use `--kind output` (the default) for source and output receipts. Repeat `--prior` oldest first when using
several receipts. Save the JSON with the intake record. A card carries an output PASS only with a registered
receipt and matching packet, evidence, prerequisites, source editions and anchors. The latest supplied finding for unchanged evidence reopens the card.
Use the resulting IDs for full REVIEW; pass unchanged statement evidence as CONTEXT where needed.
Keep the altered mapping entries and any affected rows in the brief within each selected C2 card.
At receipt, combine prior and new evidence by running the delta again against the complete scope.

Both intake commands use the report footer. For `RESULT: findings CHECKED: a,b,c FINDINGS: b`,
record findings for b and pass for a and c. An ID outside CHECKED stays pending. Use `--ids`
to restrict an intake to a checked subset. An explicit `--result` must agree with the selected
verdicts, and remains available for unstructured legacy reports. Review stamps are keyed by report
hash, kind, verdict and card fingerprint, so retrying the same intake keeps one stamp per verdict.
When correcting a historical blanket verdict, use the original report and confirm the frozen card
and premise versions before recording the checked, unflagged subset. Keep the original findings
and review history. `check` warns when a card marked `independent` no longer matches a review.
In both footer fields, use card IDs from the fixed manifest. Put issue labels, severity and reasons
in the body. Before returning, run `book record-review --check-only --manifest ... --report ...`
against the saved report; the command validates the IDs and versions without recording a verdict.

For a PDF comment, keep the reviewed artifact and route version, physical page and label or card ID, and the
issue. Repair reader text in the card. Record a common build defect once with representative locations and
the affected scope. Distinguish the author's repair and regeneration from a checked repair of the new version.

## 5. Route closure

- **Scope and reading order.** Compare the route to the agreed plan. Check each unit, stated prerequisites and
  borrows, definition order, proof obligations and joins between sources or sections. Check the requested
  transitions or lecture structure. Run `book check` and resolve errors and relevant findings.
- **Mathematics.** New and changed fact cards use the appropriate templates and carry current independent
  reviews. Reused reviews apply to the recorded fingerprint and its prerequisites. Use `book impact` after a
  change to reread affected cards and prose and reopen the relevant confirmation. Report remaining unchecked
  work and carried-over legacy cards with their actual coverage.
- **Sources.** Resolve the C2 rows for the assigned source scope and run the verbatim check for material taken in.
- **Requested output.** For a reader-facing PDF, check representative card text, references, colors and
  indexes at the first assembled preview. Later checks follow coherent build boundaries and cover changes
  and their effects, with wider coverage after a shared build change. Record the route, build settings and PDF
  identity for [output review](../../reading-book-output-review/SKILL.md). Carry forward relevant math review
  evidence while the mathematical content and prerequisites are unchanged.

The current `book status` prints `complete` for source mappings and `taken in` for source coverage plus review of
in-scope non-legacy fact cards. It reports carried-over legacy separately. To close an assembled route, record the
reading-order and scope check against the plan, including for routes with no new C2 rows. Report written,
self-checked and independently reviewed ranges with their versions.
