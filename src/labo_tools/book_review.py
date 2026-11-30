"""Intake review of cards: frozen review packets, recorded reviews bound to fingerprints, and a verbatim check.

A review packet is a list of card ids with fingerprints plus the cards' text; it never contains source text.
A recorded review applies only to a card whose fingerprint still equals the packet's: a changed card is not
reviewed.  The verbatim check compares card text with local source-text files and reports card ids, run lengths
and the card's own words, never the source's.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import stat
import tempfile
from collections import Counter, deque
from pathlib import Path

import yaml

from .book import FRONT_RE, BookError, Book, anchor_targets, book_lock, dump_card, proof_self_premise

README = """# Review packet {n} of {total}

Route: {route}.  Kind of review: {kind}.  Cards: {count} ({chars} characters).
{size_note}
Read `cards.md` and judge only the listed cards (marked REVIEW).  CONTEXT excerpts give the prerequisites and
comparison statements.  C2 packets also include the frozen bodies of mapped cards and their chosen proofs or
solutions.  `manifest.json` fixes their versions.  Read the verified source PDFs at the cited locators.
Ask the coordinator for a frozen extract if evidence is missing.  Do not open live cards or old review records.

Return: a report with, for each finding, the card id, the location in the card, what is wrong, severity (major or
minor) and the smallest repair; and the list of card ids you checked completely.  Do not edit cards, the manifest
or anything outside your result folder.  Do not copy source text into the report.
"""

CARD_SEPARATOR = "\n\n---\n\n"
REVIEW_MARKER = re.compile(r"^<!-- REVIEW (\S+) fingerprint [0-9a-f]+ -->\n", re.M)
REVIEW_HISTORY_FIELDS = {"reviews", "status"}
CONTEXT_SECTIONS = {
    "A4": {"setting", "verification", "lesson", "body"},
    "A5": {"question", "body"},
    "A6": {"convention", "scope", "body"},
}
STATEMENT_SECTIONS = {"definition", "hypotheses", "conclusion", "quantifiers", "convention", "body"}


def _sha(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def select(book: Book, route: str, *, cards: list | None = None, section: int | str | None = None,
           closure: str | None = None, unreviewed: str | None = None, exact: bool = False) -> list:
    data = book.load_route(route)
    seq = book.sequence(data)
    order = list(dict.fromkeys(e["id"] for e in seq if e["id"] in book.cards))
    pool = [i for i in order if book.cards[i].kind in ("A1", "A2", "A3", "A4", "A5", "A6")]
    if exact and (not cards or section is not None or closure is not None or unreviewed is not None):
        raise BookError("exact review input requires an explicit nonempty card list and no other selector")
    if cards:
        unknown = [c for c in cards if c not in book.cards]
        if unknown:
            raise BookError(f"unknown cards: {', '.join(unknown)}")
        want = set(cards)
        if not exact:
            want.update(p.id for c in cards for p in book.proofs_of(c))
        return [i for i in pool if i in want] + [c for c in cards if c not in pool]
    if section is not None:
        if isinstance(section, str):
            if section.isdecimal():
                section = int(section)
            else:
                indexes = [i for i, row in enumerate(data["sections"]) if row["id"] == section]
                if len(indexes) != 1:
                    raise BookError(f"route {route}: section id {section!r} must identify one section")
                section = indexes[0]
        return [e["id"] for e in seq if e["section"] == section and e["id"] in pool]
    if closure:
        if closure not in book.cards:
            raise BookError(f"unknown card {closure}")
        keep = set(book.closure([closure]))
        keep |= {book.chosen_proof(x) for x in list(keep) if book.cards[x].kind in ("A1", "A2", "A5")}
        return [i for i in pool if i in keep]
    if unreviewed:
        return [i for i in pool if not book.cards[i].reviewed_current(unreviewed)]
    return pool


def _context_block(card, *, full: bool = False) -> str:
    if full:
        return f"<!-- CONTEXT {card.id} [{card.kind}] frozen body -->\n{card.body}"
    sections = CONTEXT_SECTIONS.get(card.kind, STATEMENT_SECTIONS)
    if card.kind == "A3" and card.meta.get("proves"):
        excerpt = f"Proof of [[{card.meta['proves']}]]. Open the frozen proof if the application needs it."
    else:
        excerpt = "\n".join(f"## {key}\n{value}" for key, value in card.sections.items()
                            if key in sections and value)
    if not excerpt:
        excerpt = "Open this card in the frozen material for the premise used here."
    return f"<!-- CONTEXT {card.id} [{card.kind}] statement only -->\n{excerpt}"


def _evidence_version(book: Book, cid: str, kind: str, versions: dict) -> str:
    key = (kind, cid)
    if key in versions:
        return versions[key]
    card = book.cards[cid]
    if kind == "math":
        keys = {"requires", "references", "proves", "owner", "illustrates", "conventions", "well_defined"}
        meta = {key: value for key, value in card.meta.items() if key in keys}
        text = card.fingerprint(full=True)
    else:
        meta = {key: value for key, value in card.meta.items() if key not in ("status", "reviews", "anchors")}
        text = card.body
    owner = book.chosen_proof(cid) if card.kind in ("A1", "A2", "A5") else None
    evidence = json.dumps([text, meta, owner], sort_keys=True, ensure_ascii=False, default=str)
    version = hashlib.sha256(evidence.encode("utf-8")).hexdigest()
    versions[key] = version
    return version


def math_owner_version(book: Book, card, versions: dict) -> dict | None:
    if card.kind in ("A1", "A2", "A5") and (owner := book.chosen_proof(card.id)):
        return {"id": owner, "version": _evidence_version(book, owner, "math", versions)}
    return None


def _output_anchors(book: Book, card, versions: dict) -> dict:
    stored = card.meta.get("anchors") or {}
    evidence = {}
    for cid in sorted(set(stored) | set(anchor_targets(card))):
        target = book.cards.get(cid)
        evidence[cid] = {
            "stored": stored.get(cid),
            "current": target.fingerprint() if target else None,
            "version": _evidence_version(book, cid, "output", versions) if target else None,
        }
    return evidence


def _output_sources(book: Book, card) -> dict:
    evidence = {}
    for ref in card.meta.get("sources") or []:
        cid = ref.get("src") if isinstance(ref, dict) else None
        if cid:
            source = book.cards.get(cid)
            evidence[cid] = {
                "edition": source.meta.get("edition") if source and source.kind == "C1" else None,
                "sha256": source.meta.get("sha256") if source and source.kind == "C1" else None,
            }
    return evidence


def changed_review_evidence(book: Book, entry: dict, kind: str, versions: dict) -> list[str]:
    """Identify stale evidence for one REVIEW card, including its selected context."""
    cid = entry["id"]
    changed = []
    if (cid not in book.cards or book.cards[cid].fingerprint() != entry["fp"]
            or ("evidence_version" in entry and _evidence_version(book, cid, kind, versions) != entry["evidence_version"])):
        changed.append(cid)
    changed.extend(prior for prior, version in entry.get("context_versions", {}).items()
                   if prior not in book.cards or _evidence_version(book, prior, kind, versions) != version)
    if cid in book.cards and "anchor_versions" in entry:
        pinned = entry["anchor_versions"]
        current = _output_anchors(book, book.cards[cid], versions)
        changed.extend(r for r in pinned.keys() | current.keys() if pinned.get(r) != current.get(r))
    if cid in book.cards and "source_versions" in entry:
        pinned = entry["source_versions"]
        current = _output_sources(book, book.cards[cid])
        changed.extend(r for r in pinned.keys() | current.keys() if pinned.get(r) != current.get(r))
    return sorted(set(changed))


def _anchor_summary(group: list[str], book: Book, entries: dict) -> str:
    blocks = []
    for cid in group:
        if book.cards[cid].kind != "C2" or "anchor_versions" not in entries[cid]:
            continue
        rows = []
        for target, anchor in entries[cid]["anchor_versions"].items():
            stored, current = anchor["stored"], anchor["current"]
            state = "missing target" if current is None else "missing anchor" if stored is None else (
                "match" if stored == current else "differs")
            rows.append(f"| `{target}` | {stored or '—'} | {current or '—'} | {state} |")
        if rows:
            blocks.append(f"## {cid}\n\n| Target card | Stored anchor | Frozen fingerprint | Status |\n"
                          "| --- | --- | --- | --- |\n" + "\n".join(rows))
    return "\n\n".join(["# C2 anchor fingerprints", *blocks]) + "\n" if blocks else ""


def packet_files_match(manifest: Path, data: dict) -> None:
    for key, name in (("cards_sha256", "cards.md"), ("anchors_sha256", "anchors.md")):
        if key in data:
            path = manifest.with_name(name)
            if not path.is_file() or _sha(path) != data[key]:
                raise BookError(f"frozen review text hash differs at {path}")


def review_input(book: Book, route: str, out: Path, kind: str = "math", max_chars: int = 60000,
                 *, comparisons: dict[str, list[str]] | None = None, reuse: bool = False, **selection) -> list:
    """Write frozen packets sized by the complete cards.md, including context."""
    ids = list(dict.fromkeys(select(book, route, **selection)))
    if not ids:
        raise BookError("nothing to review: the selection is empty")
    if out.exists() and not reuse:
        raise BookError(f"{out} exists; review inputs are immutable, choose a new folder")

    comparisons = comparisons or {}
    for target, references in comparisons.items():
        if target not in ids:
            raise BookError(f"comparison target is outside the review: {target}")
        for cid in references:
            card = book.cards.get(cid)
            if card is None or card.kind not in ("A1", "A2", "A4", "A5", "A6") or cid == target:
                raise BookError(f"invalid comparison statement for {target}: {cid}")
    if out.exists():
        scope = review_scope(book, route, [out], ids)
        if scope["kind"] != kind:
            raise BookError(f"review kind differs from the fixed input at {out}")
        manifests = sorted(out.glob("packet-*/manifest.json"))
        if not manifests:
            raise BookError(f"use the full packet input folder to reuse review input: {out}")
        for manifest in manifests:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            if "cards_sha256" not in data or any("context_versions" not in e for e in data["cards"]):
                raise BookError(f"reuse needs versioned review evidence at {manifest}")
            for entry in data["cards"]:
                if set(entry.get("comparisons", [])) != set(comparisons.get(entry["id"], [])):
                    raise BookError(f"review comparisons differ for {entry['id']}")
        return [manifest.parent for manifest in manifests]

    mapped_context = {}
    if kind == "output":
        for cid in ids:
            if book.cards[cid].kind != "C2":
                continue
            targets = [r for r in anchor_targets(book.cards[cid])
                       if r in book.cards and book.cards[r].kind in ("A1", "A2", "A3", "A4", "A5", "A6")]
            statements = [book.cards[r].meta["proves"] for r in targets
                          if book.cards[r].kind == "A3" and book.cards[r].meta.get("proves") in book.cards]
            proofs = [book.chosen_proof(r) for r in targets if book.cards[r].kind in ("A1", "A2", "A5")]
            mapped_context[cid] = [r for r in (*targets, *statements, *proofs) if r in book.cards]
    full_context = {r for refs in mapped_context.values() for r in refs}

    versions = {}
    review_text, review_entries, context_text, prerequisites = {}, {}, {}, {}
    for cid in ids:
        card = book.cards[cid]
        source = card.path.read_bytes()
        text = source.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if REVIEW_HISTORY_FIELDS & card.meta.keys():
            # The original bytes are still pinned in the manifest.
            meta = {key: value for key, value in card.meta.items() if key not in REVIEW_HISTORY_FIELDS}
            text = dump_card(meta, card.body)
        fp = card.fingerprint()
        review_text[cid] = f"<!-- REVIEW {cid} fingerprint {fp} -->\n{text}"
        refs = book.node_requires(cid) if card.kind in ("A1", "A2", "A5") else card.requires
        if card.kind == "A3" and card.meta.get("proves"):
            refs = [card.meta["proves"], *refs]
        owners = [book.cards[r].meta.get("proves") for r in refs
                  if r in book.cards and book.cards[r].kind == "A3"]
        compare = comparisons.get(cid, [])
        depends = [*refs, *owners, *compare, *mapped_context.get(cid, [])]
        requires = [r for r in dict.fromkeys(depends) if r in book.cards and r != cid]
        prerequisites[cid] = requires
        version = _evidence_version(book, cid, kind, versions)
        review_entries[cid] = {"id": cid, "fp": fp, "file_sha256": hashlib.sha256(source).hexdigest(),
                               "evidence_version": version,
                               "context_versions": {r: _evidence_version(book, r, kind, versions) for r in requires}}
        if kind == "math" and (owner := math_owner_version(book, card, versions)):
            review_entries[cid]["owner_proof"] = owner
        if kind == "output":
            review_entries[cid]["anchor_versions"] = _output_anchors(book, card, versions)
            review_entries[cid]["source_versions"] = _output_sources(book, card)
        if compare:
            review_entries[cid]["comparisons"] = list(dict.fromkeys(compare))
        for r in requires:
            if r in context_text:
                continue
            context_text[r] = _context_block(book.cards[r], full=r in full_context)

    separator_size = len(CARD_SEPARATOR)
    context_sizes = {cid: len(text) + separator_size for cid, text in context_text.items()}
    limit = max_chars + separator_size  # count one separator per block, including the last
    packets = []
    group, context, size = {}, {}, 0
    for cid, block in review_text.items():
        requires = prerequisites[cid]
        additions = [r for r in requires if r not in group and r not in context]
        review_size = len(block) + separator_size
        projected = size + review_size + sum(context_sizes[r] for r in additions)
        if cid in context:
            projected -= context_sizes[cid]
        if group and projected > limit:
            packets.append((list(group), list(context)))
            group, context = {}, {}
            additions = requires
            projected = review_size + sum(context_sizes[r] for r in additions)
        group[cid] = None
        context.pop(cid, None)
        context.update(dict.fromkeys(additions))
        size = projected
    packets.append((list(group), list(context)))

    dirs = []
    for k, (group, context) in enumerate(packets, 1):
        d = out / f"packet-{k:02d}"
        d.mkdir(parents=True)
        body = CARD_SEPARATOR.join([review_text[cid] for cid in group] + [context_text[cid] for cid in context])
        body_bytes = body.encode("utf-8")
        (d / "cards.md").write_bytes(body_bytes)
        manifest = {"route": route, "kind": kind, "packet": k, "of": len(packets),
                    "created": _dt.date.today().isoformat(),
                    "cards_sha256": hashlib.sha256(body_bytes).hexdigest(),
                    "cards": [review_entries[cid] for cid in group], "context": context}
        anchors = _anchor_summary(group, book, review_entries)
        if anchors:
            anchor_bytes = anchors.encode("utf-8")
            (d / "anchors.md").write_bytes(anchor_bytes)
            manifest["anchors_sha256"] = hashlib.sha256(anchor_bytes).hexdigest()
        (d / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        size_note = (f"\nThis single-card packet exceeds the {max_chars}-character target with its required context.\n"
                     if len(body) > max_chars else "")
        if anchors:
            size_note += "\nSee anchors.md for frozen C2 anchor fingerprints and mismatches.\n"
        (d / "README.md").write_text(README.format(n=k, total=len(packets), route=route, kind=kind, count=len(group),
                                                  chars=len(body), size_note=size_note), encoding="utf-8")
        dirs.append(d)
    return dirs


def _check_blind_review_text(manifest: Path, data: dict) -> None:
    path = manifest.with_name("cards.md")
    if "cards_sha256" not in data:
        raise BookError(f"blind review needs versioned review text at {path}")
    blocks = REVIEW_MARKER.split(path.read_text(encoding="utf-8"))
    expected = Counter(entry["id"] for entry in data["cards"])
    if Counter(blocks[1::2]) != expected:
        raise BookError(f"REVIEW text IDs do not match the manifest at {path}")
    for cid, body in zip(blocks[1::2], blocks[2::2]):
        front = FRONT_RE.match(body)
        try:
            meta = yaml.safe_load(front[1]) if front else None
        except yaml.YAMLError as exc:
            raise BookError(f"invalid review card metadata for {cid} at {path}") from exc
        if not isinstance(meta, dict) or meta.get("id") != cid:
            raise BookError(f"review card metadata does not identify {cid} at {path}")
        if REVIEW_HISTORY_FIELDS & meta.keys():
            raise BookError(f"review history is visible for {cid} at {path}")


def review_scope(book: Book, route: str, inputs: list[Path], expected: list[str], *, blind: bool = False) -> dict:
    """Check the exact current REVIEW scope and, on request, the reviewer-facing metadata."""
    if not expected or len(expected) != len(set(expected)):
        raise BookError("the expected review scope must contain distinct IDs")
    seen = Counter()
    changed, versions = set(), {}
    kind = None
    for path in inputs:
        manifest = path / "manifest.json"
        manifests = [manifest] if manifest.is_file() else sorted(path.glob("packet-*/manifest.json"))
        if not manifests:
            raise BookError(f"no review manifests at {path}")
        for manifest in manifests:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            packet_files_match(manifest, data)
            if blind:
                _check_blind_review_text(manifest, data)
            packet_kind = data.get("kind", "math")
            if data["route"] != route or (kind is not None and packet_kind != kind):
                raise BookError(f"review route or kind differs at {manifest}")
            kind = packet_kind
            for entry in data["cards"]:
                cid = entry["id"]
                seen[cid] += 1
                changed.update(changed_review_evidence(book, entry, packet_kind, versions))
    if blind and kind == "math":
        proof_ids = set(seen)
        for cid in seen:
            card = book.cards.get(cid)
            if card and card.kind in ("A1", "A2", "A5") and (owner := book.chosen_proof(cid)):
                proof_ids.add(owner)
        circular = sorted(cid for cid in proof_ids if cid in book.cards and proof_self_premise(book.cards[cid]))
        if circular:
            raise BookError("PROOF-SELF-PREMISE: " + ", ".join(circular))
    problems = {
        "missing": set(expected) - seen.keys(),
        "unexpected": seen.keys() - set(expected),
        "duplicated": {cid for cid, count in seen.items() if count > 1},
        "changed since freeze": changed,
    }
    issues = [f"{label}: {', '.join(sorted(ids))}" for label, ids in problems.items() if ids]
    if issues:
        raise BookError("review scope mismatch: " + "; ".join(issues))
    return {"route": route, "kind": kind, "ids": expected}


def review_sources(book: Book, workspace: Path, plan: Path, sources: dict[str, Path | None]) -> dict:
    """Resolve C1 records to the registered PDF and verify its bytes before dispatch."""
    records = json.loads(plan.read_text(encoding="utf-8"))["sources"]
    result = {}
    for cid, supplied in sources.items():
        card = book.cards.get(cid)
        if card is None or card.kind != "C1" or not card.meta.get("sha256"):
            raise BookError(f"no C1 record with a source hash: {cid}")
        digest = card.meta["sha256"]
        paths = {(workspace / row["path"]).resolve() for row in records if row.get("sha256") == digest and row.get("path")}
        if len(paths) != 1:
            raise BookError(f"{cid}: the C1 hash must resolve to one registered source path")
        registered, = paths
        if supplied is not None and supplied.resolve() != registered:
            raise BookError(f"{cid}: supplied source path differs from the registered PDF: {registered}")
        if not registered.is_file() or _sha(registered) != digest:
            raise BookError(f"{cid}: registered source file is missing or its SHA-256 differs: {registered}")
        result[cid] = {"path": str(registered), "sha256": digest, "edition": card.meta.get("edition")}
    return result


def record_review(root: Path, manifest: Path, report: Path, result: str, kind: str | None = None,
                  ids: list | None = None, promote: bool = True, flagged: list | None = None,
                  *, report_digest: str | None = None, check_only: bool = False) -> dict:
    """Record a returned review on the cards of a packet whose fingerprints still match.

    `result` is pass (no defect found in the checked cards) or findings.  Only a `pass` of a math review lifts a
    card to status `independent`.  Reports are referenced by hash, not copied.
    """
    if result not in ("pass", "findings"):
        raise BookError("result must be pass or findings")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    kind = kind or data.get("kind", "math")
    report_hash = report_digest or _sha(report)
    done, stale, skipped, changed_evidence = [], [], [], {}
    with book_lock(root):
        book = Book(root, use_cache=False)
        versions = {}
        for entry in data["cards"]:
            cid = entry["id"]
            if ids is not None and cid not in ids:
                skipped.append(cid)
                continue
            changed = changed_review_evidence(book, entry, data.get("kind", "math"), versions)
            if changed:
                stale.append(cid)
                changed_evidence[cid] = changed
                continue
            card = book.cards[cid]
            # a report that lists the cards with findings passes the other checked cards
            own = "findings" if result == "findings" and (flagged is None or cid in flagged) else "pass"
            if not check_only:
                write_card_review(card, kind, own, report_hash, entry["fp"], promote=promote, retry_safe=True)
            done.append(cid)
    out = {"recorded": done, "changed_since_packet": stale, "not_listed": skipped}
    if changed_evidence:
        out["changed_evidence"] = changed_evidence
    return out


def atomic_text(path: Path, content: str) -> None:
    """Replace one file intact, including if the process is interrupted before the rename."""
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content)
            handle.close()
            if path.exists():
                temporary.chmod(stat.S_IMODE(path.stat().st_mode))
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_card_review(card, kind: str, result: str, report: str, fp: str, *,
                      promote: bool, retry_safe: bool = False) -> None:
    """Write one card while the caller holds the book lock."""
    meta = dict(card.meta)
    reviews = list(meta.get("reviews") or [])
    stamp = {"kind": kind, "result": result, "report": report, "fp": fp}
    if retry_safe and any(isinstance(review, dict) and
                          all(review.get(key) == value for key, value in stamp.items()) for review in reviews):
        return
    meta["reviews"] = reviews + [{**stamp, "date": _dt.date.today().isoformat()}]
    if promote and result == "pass" and kind == "math" and meta.get("status") in ("drafted", "self-checked"):
        meta["status"] = "independent"
    text = dump_card(meta, card.body)
    if retry_safe:
        atomic_text(card.path, text)
    else:
        card.path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- verbatim check

MATH = re.compile(r"\$\$.*?\$\$|\$.*?\$|\\\[.*?\\\]|\\\(.*?\\\)|\\begin\{(equation|align|gather|multline)\*?\}.*?\\end\{\1\*?\}", re.S)
TEXCMD = re.compile(r"\\[A-Za-z]+\*?|\\.")
WORD = re.compile(r"[a-z]+")


def words(text: str, drop_math: bool = True) -> list:
    if drop_math:
        text = MATH.sub(" ", text)
    return WORD.findall(TEXCMD.sub(" ", text).lower())


def leak_check(book: Book, source_dirs: list, *, route: str | None = None, ngram: int = 8, min_run: int = 12,
               stats: dict | None = None) -> list:
    """Cards sharing a run of >= `min_run` consecutive English words with a source text (math ignored).

    Source files are read in name order, one directory at a time, so a run across a page break is found.
    Results contain card ids, run lengths and the card's own words; source text is never reported.
    """
    ids = {e["id"] for e in book.sequence(book.load_route(route))} if route else None
    table: dict = {}
    cardwords: dict = {}
    for c in book.cards.values():
        if (ids is not None and c.id not in ids) or c.kind not in ("A1", "A2", "A3", "A4", "A5", "A6", "B1", "B2", "B3", "B4", "B5", "C2"):
            continue
        w = words("\n".join(c.sections.values()))
        if len(w) < ngram:
            continue
        cardwords[c.id] = w
        for i in range(len(w) - ngram + 1):
            window = w[i:i + ngram]
            # strings of letters such as "a b a b a b" say nothing about copying
            if len(set(window)) < max(4, ngram // 2) or sum(len(x) for x in window) < 2.5 * ngram:
                continue
            table.setdefault(hash(" ".join(window)), []).append((c.id, i))
    hits: dict = {}
    for d in source_dirs:
        d = Path(d)
        files = sorted(d.rglob("*.txt")) if d.is_dir() else [d]
        window: deque = deque(maxlen=ngram)
        for f in files:
            if stats is not None:
                stats["files"] = stats.get("files", 0) + 1
            for word in words(f.read_text(encoding="utf-8", errors="ignore"), drop_math=False):
                if stats is not None:
                    stats["words"] = stats.get("words", 0) + 1
                window.append(word)
                if len(window) == ngram:
                    for cid, pos in table.get(hash(" ".join(window)), ()):
                        hits.setdefault(cid, set()).add(pos)
    report = []
    for cid, positions in hits.items():
        run = best = best_start = 0
        prev = None
        start = 0
        for p in sorted(positions):
            if prev is not None and p == prev + 1:
                run += 1
            else:
                run, start = 1, p
            prev = p
            if run > best:
                best, best_start = run, start
        words_in_run = best + ngram - 1
        if words_in_run >= min_run:
            report.append({"id": cid, "run_words": words_in_run, "matching_ngrams": len(positions),
                           "card_words": " ".join(cardwords[cid][best_start:best_start + min(words_in_run, 16)])})
    return sorted(report, key=lambda r: (-r["run_words"], r["id"]))
