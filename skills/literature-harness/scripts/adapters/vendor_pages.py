# -*- coding: utf-8 -*-
"""Adapter: descriptions of items from pages the user saved by hand (a vendor's product pages, datasheets
as text), for a site that does not allow automated access. Nothing is fetched.

Each file (HTML or plain text) is matched to an item by its title or file name; the description section
(headings in [vendor].sections, default "Biological Activity" and "Description") is read; target names are
matched against the project's vocabulary (key symbols, protein names from records, group labels and their
aliases, [vendor].names); potency values (IC50, Ki, Kd, EC50) are extracted with their units. One
`description` record per item cites the file and holds the targets, the values and the text's fingerprint;
the text itself stays in the user's folder (local only).

    python3 <skill>/scripts/vendor_pages.py --root <project> --dir <folder> --src <source card>
"""
import html as H
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lit  # noqa: E402

VALUE_RE = re.compile(r"\b(IC50|IC₅₀|Ki|Kd|EC50|EC₅₀)\s*(?:values?\s*)?(?:of|=|~|≈|:)?\s*(?:are\s*)?([\d.]+)\s*(-|–|to|and|,)?\s*([\d.]+)?\s*(pM|nM|µM|μM|uM|mM)",
                      re.I)


def key(s):
    return re.sub(r"[\s\-‐–_/(),.]+", "", str(s)).lower()


def page_text(path):
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    if Path(path).suffix.lower() in (".html", ".htm"):
        title = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
        raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
        raw = re.sub(r"<(h[1-6]|p|div|li|br|tr|section)[^>]*>", "\n", raw, flags=re.I)
        text = H.unescape(re.sub(r"<[^>]+>", " ", raw))
        return (H.unescape(title.group(1)).strip() if title else ""), re.sub(r"[ \t]+", " ", text)
    return "", raw


def section(text, headings, stop=None):
    """Text under a heading, up to the next short line that looks like a heading. A page may repeat the
    heading in a table of contents or a navigation bar, so every occurrence is tried and the fullest body
    wins; a line that only names the heading among others (separated by "|") is not one."""
    lines = [x.strip() for x in text.splitlines()]
    best = ""
    for h in headings:
        for i, line in enumerate(lines):
            if not line.lower().startswith(h.lower()) or "|" in line:
                continue
            body = []
            for nxt in lines[i + 1:]:
                if stop and any(nxt.lower().startswith(x.lower()) for x in stop):
                    break
                if nxt == "|" or (nxt and "|" in nxt and len(nxt) < 60):
                    continue
                if body and nxt and len(nxt) < 40 and not nxt.endswith(".") and nxt[:1].isupper() \
                        and not re.search(r"\d", nxt):
                    break
                if nxt:
                    body.append(nxt)
            if len(" ".join(body)) > len(best):
                best = " ".join(body).strip()
        if best:
            return best
    return best


CHROME = re.compile(r"^(skip to|home$|products$|sign in|search for|having trouble|select a category|sort by|"
                    r"best match|view (condensed|pricing)|compare \(|catalog #|citations \(|product documents|"
                    r"alternate names|chemical name|purity|popular products|company information|support$|"
                    r"stay connected|follow |privacy policy|© |clear all|\d+ results? for)", re.I)


def first_sentence(text, least=25):
    """The first line that reads like a statement, with the page's navigation dropped: what a search-results
    page gives when it carries no description heading."""
    for line in (x.strip() for x in str(text).splitlines()):
        if len(line) >= least and not CHROME.match(line) and not line.endswith(":"):
            return line
    return ""


def vocab_sets(P):
    """Highlight sets whose group names may be read as target names: [vendor].vocab_sets, else the default
    set alone. A set built from records (a protein-class tree) has groups like "Protein Kinase" that stand
    for hundreds of keys; reading those as a target would turn one word into the whole family."""
    want = (P.cfg.get("vendor") or {}).get("vocab_sets")
    if want:
        return [P.highlights[s] for s in want if s in P.highlights]
    _, hs = P.highlight_set(None)
    return [hs] if hs else []


def vocabulary(P):
    """name -> keys, from keys themselves, protein names in records, group labels and aliases, and
    [vendor].names."""
    role = P.schema.get("key_role", "target")
    keys = {}   # a name that is itself a key stands for that key only (EGFR is EGFR, not its group)
    for r in P.records.values():
        k = (r.get("about") or {}).get(role)
        if k and len(P.key_members(k)) == 1:
            keys[key(k)] = k
    for hs in vocab_sets(P):
        for g in hs.get("groups") or []:
            for k in lit.keys_of(g) if isinstance(g, dict) else []:
                keys[key(k)] = k
    names = {kk: {k} for kk, k in keys.items()}

    def add(name, ks):
        if name and key(name) not in keys:
            names.setdefault(key(name), set()).update(ks)
    for canon, info in ((P.vocab or {}).get(role) or {}).items():   # families and their aliases, from vocab.yaml
        if isinstance(info, dict):
            for n in [canon] + list(info.get("aliases") or []):
                add(n, P.key_members(canon))
    for hs in vocab_sets(P):
        for g in hs.get("groups") or []:
            if isinstance(g, dict):
                ks = lit.keys_of(g)
                if ks:
                    for n in [g.get("label")] + list(g.get("aliases") or []):
                        add(n, ks)
    for r in P.records.values():
        v = r.get("value") if isinstance(r.get("value"), dict) else {}
        k = (r.get("about") or {}).get(P.schema.get("key_role", "target"))
        if k and v.get("name"):
            add(v["name"], [k])
    for n, ks in ((P.cfg.get("vendor") or {}).get("names") or {}).items():
        add(n, ks if isinstance(ks, list) else [ks])
    return names


def find_targets(text, names):
    """Keys whose names occur in the text as whole words (longest names first). A word joined by a hyphen
    or a slash is tried whole and in parts, so "EGFR-kinase", "VEGFR-2" and "Akt/PKB" are all found."""
    # "+" is kept in a word so an ion ("Ca2+") is not read as the gene of the same letters
    words = re.findall(r"[A-Za-z0-9α-ωΑ-Ω][A-Za-z0-9α-ωΑ-Ω\-/+]*", text)
    split = [w for word in words for w in re.split(r"[-/]", word) if w and not w.endswith("+")]
    found = []
    for seq in (words, split) if split != words else (words,):
        spans = []
        for size in (4, 3, 2, 1):          # windows of up to 4 words, longest first
            for i in range(len(seq) - size + 1):
                if any(i < e and i + size > s for s, e in spans):
                    continue
                k = key(" ".join(seq[i:i + size]))
                if k in names:
                    spans.append((i, i + size))
                    for g in sorted(names[k]):
                        if g not in found:
                            found.append(g)
    return found


SALT = re.compile(r"\s+(hydrochloride|dihydrochloride|mesylate|maleate|citrate|malate|succinate|camsylate|"
                  r"trifluoroacetate|acetate)$", re.I)


def item_names(P):
    """normalised name -> item id; the name without its salt too, but an exact name always wins (a list
    holding both "X" and "X hydrochloride" must not send "X" to the salt), and so does the parent of a
    `same_as` pair."""
    items = [it for it in P.items or [] if isinstance(it, dict) and it.get("name")]
    by_name = {}
    for it in items:                                   # salt stripped first: exact names overwrite them
        k = key(SALT.sub("", it["name"]))
        if k not in by_name or not it.get("same_as"):
            by_name.setdefault(k, it["id"])
            if not it.get("same_as"):
                by_name[k] = it["id"]
    for it in items:
        by_name[key(it["name"])] = it["id"]
    return by_name


def match_item(P, *names):
    by_name = item_names(P)
    for n in names:
        if n and by_name.get(key(str(n).split("|")[0])):
            return by_name[key(str(n).split("|")[0])]
    return None


def ids_in(P, text):
    """(vendor id, position) pairs found in the text by [vendor].id_pattern, which must capture the id.
    A search-results page lists several products; each is filed to its own item."""
    pat = (P.cfg.get("vendor") or {}).get("id_pattern")
    if not pat:
        return []
    return [(m.group(1).strip(), m.start()) for m in re.finditer(pat, text or "")]


def items_by_vendor_id(P):
    db = (P.cfg.get("vendor") or {}).get("link") or "vendor"
    out = {}
    for it in P.items or []:
        if isinstance(it, dict) and (it.get("ids") or {}).get(db):
            out.setdefault(str(it["ids"][db]).lstrip("0") or "0", it["id"])
    return out


def split_by_id(P, text):
    """[(item id, that product's part of the text)] when the page names catalogue numbers we know."""
    found = ids_in(P, text)
    if not found:
        return []
    by_id, out, prev_end = items_by_vendor_id(P), [], 0
    for n, (vid, pos) in enumerate(found):
        end = found[n + 1][1] if n + 1 < len(found) else len(text)
        # a product's name sits just above its number; never reach back into the product before it
        start = max(prev_end, text.rfind("\n", 0, max(0, pos - 120)) + 1)
        prev_end = end
        iid = by_id.get(str(vid).lstrip("0") or "0")
        if iid is not None:
            out.append((iid, text[start:end]))
    return out


def config(P):
    """[vendor]: dir (folder of saved pages), src (source card), link (which [links.<name>] opens an item's
    page), label (the vendor's name)."""
    v = P.cfg.get("vendor") or {}
    return {"dir": P.root / v["dir"] if v.get("dir") else None, "src": v.get("src"), "link": v.get("link"),
            "label": v.get("label") or v.get("link") or "vendor"}


def file_name(name):
    return re.sub(r"[^\w\-+(). ]+", "_", str(name)).strip()[:120] or "page"


def save_page(P, item_id, text, title="", url=""):
    """Save text the user copied from a page (or sent from a bookmarklet) as <item name>.txt in [vendor].dir,
    then rewrite the description records. Returns {item, file, keys, warning}."""
    cf = config(P)
    if cf["dir"] is None or not cf["src"]:
        raise ValueError("[vendor] dir and src are not set in harness.toml")
    cf["dir"].mkdir(parents=True, exist_ok=True)
    head = "".join(f"{k}: {v}\n" for k, v in (("Title", title), ("URL", url)) if v)
    parts = split_by_id(P, text)          # the page's own catalogue numbers decide, not the row in hand
    by_number = bool(parts)
    if not parts:
        iid = match_item(P, title) or item_id
        if iid is None:
            return {"item": None, "warning": "どの項目のページか、題名からも番号からも分からなかった"}
        parts = [(iid, text)]
    written = []
    for iid, part in parts:
        it = P.item(iid) or {}
        f = cf["dir"] / f"{file_name(it.get('name') or iid)}.txt"
        f.write_text(head + ("\n" if head else "") + part, encoding="utf-8")
        written.append((iid, it.get("name"), f.name))
    recs = write_records(P)
    by_item = {(r.get("about") or {}).get(P.schema["subject"]): r for r in recs}
    first = written[0]
    warn = None
    if not by_number:                 # filed on trust: say so when the text does not name the item
        it = P.item(first[0]) or {}
        names = {key(it.get("name")), key(SALT.sub("", it.get("name") or ""))} - {""}
        if not any(n in key(text) for n in names):
            warn = f"貼った文に「{it.get('name')}」の名前が見当たらない（別の化合物のページかもしれない）"
    if not warn and any(not ((by_item.get(w[0]) or {}).get("value") or {}).get("from_heading") for w in written):
        warn = (f"説明の見出し（{'・'.join(headings_of(P))}）が無かった。検索結果のページかもしれない"
                "（製品ページを開いて保存すると、長い説明が入る）")
    if item_id and item_id not in [w[0] for w in written]:
        asked = (P.item(item_id) or {}).get("name") or item_id
        warn = (f"このページは「{asked}」ではなく「{'、'.join(w[1] for w in written)}」のものだった（番号で振り分けた）"
                + (f"。{warn}" if warn else ""))
    return {"item": first[0], "name": first[1], "file": first[2],
            "keys": (by_item.get(first[0]) or {}).get("value", {}).get("keys", []),
            "text": ((by_item.get(first[0]) or {}).get("value") or {}).get("text", ""),
            "saved": [{"item": w[0], "name": w[1], "keys": (by_item.get(w[0]) or {}).get("value", {}).get("keys", [])}
                      for w in written],
            "warning": warn}


PAGES_FILE = "pool/records/descriptions-pages.yaml"


def dedupe(P, recs):
    """One record per item. A product page may name other products' numbers (related items, a comparison),
    so the same item can be read from two files; the file saved for that item itself wins."""
    best = {}
    for r in recs:
        iid = (r.get("about") or {}).get(P.schema["subject"])
        own = key(Path((r.get("value") or {}).get("file") or "").stem) == key((P.item(iid) or {}).get("name") or "")
        cur = best.get(r["id"])
        if cur is None or (own and not cur[0]):
            best[r["id"]] = (own, r)
    return [r for _, r in best.values()]


def write_records(P):
    """Records from the saved pages, in their own file: a page record supersedes the catalogue line for the
    same item, so the table stays on record and the page is what counts."""
    cf = config(P)
    recs, _ = read_pages(P, cf["dir"], cf["src"])
    recs = dedupe(P, recs)
    (P.root / "pool/records").mkdir(parents=True, exist_ok=True)
    (P.root / PAGES_FILE).write_text(
        yaml.safe_dump(recs, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    return recs


def saved_items(P):
    """Items a saved page has been read for: the records say so, not the file names (a page may be filed
    under one name and belong, by its own numbers, to another)."""
    return {(r.get("about") or {}).get(P.schema["subject"]) for rid, r in P.records.items()
            if rid.startswith("desc-page-")} - {None}


def values_in(text):
    """Potency values with their units; "IC50 values are 5 and 40 nM" gives two values, "5 - 40 nM" a range."""
    values = []
    for m in VALUE_RE.finditer(text or ""):
        v = {"measure": m.group(1).replace("₅₀", "50"), "value": float(m.group(2)),
             "unit": m.group(5).replace("μ", "µ").replace("uM", "µM")}
        if m.group(4) and m.group(3) in ("and", ","):     # two values (often for two targets, in order)
            values += [v, {**v, "value": float(m.group(4))}]
        else:
            values.append({**v, "upper": float(m.group(4))} if m.group(4) else v)
    return values


def headings_of(P):
    return (P.cfg.get("vendor") or {}).get("sections") or ["Biological Activity", "Description"]


def stops_of(P):
    """Headings that end a description section (the page's next block)."""
    return (P.cfg.get("vendor") or {}).get("stop_sections") or []


def read_pages(P, folder, src):
    headings = headings_of(P)
    names = vocabulary(P)
    by_name = item_names(P)
    recs, unmatched = [], []
    for f in sorted(Path(folder).iterdir()):
        if f.suffix.lower() not in (".html", ".htm", ".txt"):
            continue
        title, text = page_text(f)
        if not title and text.startswith("Title: "):
            title = text.split("\n", 1)[0][7:]
        own = next((by_name.get(key(c)) for c in (title.split("|")[0], f.stem.replace("_", " "))
                    if by_name.get(key(c))), None)
        pieces = split_by_id(P, text)
        if not pieces:
            if own is None:
                unmatched.append(f.name); continue
            pieces = [(own, text)]
        for iid, part in pieces:
            r = one_record(P, iid, part, headings, names, src, f)
            # a page lists other products' numbers (related items, a comparison); such a piece carries no
            # description heading and is not the page's own product, so it is a mention, not a description
            if not r["value"]["from_heading"] and own is not None and iid != own:
                continue
            recs.append(r)
    return recs, unmatched


def one_record(P, iid, text, headings, names, src, f):
    """One description record for an item, from its part of a saved page."""
    desc, from_heading = section(text, headings, stops_of(P)), True
    if not desc:                      # no heading: a search-results page, or a page saved as plain text
        desc, from_heading = first_sentence(text) or text.strip()[:600], False
    values = values_in(desc)
    older = f"desc-{iid}" if f"desc-{iid}" in P.records else None
    return {"id": f"desc-page-{iid}", "kind": "description", "src": src, "loc": f"{f.name}: {headings[0]}",
            **({"supersedes": older} if older else {}),
            "extraction": "text", "provenance": "primary", "about": {P.schema["subject"]: iid},
            "value": {"keys": find_targets(desc, names), "text": desc[:600], "values": values,
                      "from_heading": from_heading, "text_fp": lit.sha8(lit.norm(desc)), "file": str(f)}}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="vendor_pages.py")
    ap.add_argument("--root", default=".")
    ap.add_argument("--dir", help="default [vendor].dir")
    ap.add_argument("--src", help="default [vendor].src")
    a = ap.parse_args(argv)
    P = lit.Project(a.root)
    cf = config(P)
    _, unmatched = read_pages(P, a.dir or cf["dir"], a.src or cf["src"])
    recs = write_records(P)
    print(f"{len(recs)} descriptions from saved pages -> {PAGES_FILE}; "
          f"files not matched to an item: {unmatched or '-'}")
    return 0
