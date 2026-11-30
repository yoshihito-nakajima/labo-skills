# -*- coding: utf-8 -*-
"""Adapter: take an open-access article from PubMed Central into a project.

The JATS XML comes from NCBI E-utilities (efetch, db=pmc) and stays in the local cache with the figure
images (from the PMC article datasets on AWS). The licence is read from the article itself
(<permissions>/<license>); the source card records it, and figures are only shown later when it is
CC BY, CC0 or public domain. A coverage ledger skeleton lists every paragraph of the results, every
figure and every table with a fingerprint of its text, marked `todo` until it is taken into records
or excluded with a reason. No text of the article goes into the card or the ledger.

    python3 <skill>/scripts/pmc.py --root <project> --pmc PMC123 --id src-name [--figures] [--offline]
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lit  # noqa: E402
from adapters.http import Fetcher, q  # noqa: E402

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com"
TOOL = "labo-literature-harness"
XLINK = "{http://www.w3.org/1999/xlink}href"
RESULT_TITLES = re.compile(r"result|finding", re.I)


def text_of(el):
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def jats(F, pmcid):
    num = str(pmcid).upper().replace("PMC", "")
    return F.get(f"{EUTILS}/efetch.fcgi?{q({'db': 'pmc', 'id': num, 'retmode': 'xml', 'tool': TOOL})}")


def licence_label(url, text):
    u = (url or "").lower()
    m = re.search(r"creativecommons\.org/licenses/([a-z-]+)/([\d.]+)", u)
    if m:
        return f"CC {m.group(1).upper()} {m.group(2)}"
    if "publicdomain/zero" in u:
        return "CC0 1.0"
    t = (text or "").lower()
    if "creative commons attribution" in t and "non" not in t:
        return "CC BY (stated in the text)"
    return None


def parse(xml):
    root = ET.fromstring(xml)
    art = root.find(".//article") if root.tag != "article" else root
    if art is None:
        raise ValueError("no <article> in the response")
    meta = art.find("front/article-meta")
    ids = {i.get("pub-id-type"): i.text for i in meta.findall("article-id")}
    authors = []
    for c in meta.findall(".//contrib[@contrib-type='author']"):
        sn, gn = c.findtext("name/surname"), c.findtext("name/given-names")
        if sn:
            authors.append(f"{sn}, {gn}" if gn else sn)
    year = None
    for d in meta.findall("pub-date"):
        year = year or d.findtext("year")
    lic = meta.find("permissions/license")
    lic_url = None
    if lic is not None:
        lic_url = lic.get(XLINK)
        for el in lic.iter():
            if el.tag.endswith("license_ref") and el.text:
                lic_url = el.text.strip()
            if el.tag == "ext-link" and not lic_url:
                lic_url = el.get(XLINK)
    lic_text = text_of(lic)
    out = {"title": text_of(meta.find("title-group/article-title")), "authors": authors, "year": int(year) if year else None,
           "journal": art.findtext("front/journal-meta/journal-title-group/journal-title")
           or art.findtext("front/journal-meta/journal-title"),
           "doi": ids.get("doi"), "pmid": ids.get("pmid"), "pmcid": "PMC" + str(ids.get("pmc") or ids.get("pmcid") or "").replace("PMC", ""),
           "license_url": lic_url, "license": licence_label(lic_url, lic_text), "license_text": lic_text[:300]}
    units = []
    body = art.find("body")
    for sec in (body.findall("sec") if body is not None else []):
        title = sec.findtext("title") or ""
        if not RESULT_TITLES.search(title):
            continue
        for sub in [sec] + sec.findall(".//sec"):
            st = (sub.findtext("title") or title).strip()
            for k, p in enumerate(sub.findall("p"), 1):
                units.append((f"{st[:60]} ¶{k}", text_of(p)))
    for f in art.iter("fig"):
        label = (f.findtext("label") or f.get("id") or "Fig").strip()
        g = f.find(".//graphic")
        units.append((label, text_of(f.find("caption")), g.get(XLINK) if g is not None else None))
    for tw in art.iter("table-wrap"):
        label = (tw.findtext("label") or tw.get("id") or "Table").strip()
        units.append((label, text_of(tw.find("caption")) + " " + text_of(tw.find("table"))))
    out["units"] = units
    return out


def figure_files(F, pmcid, hrefs, cache_dir):
    """Download figure images from the PMC article datasets; returns {href: path relative to the cache}."""
    listing = F.get(f"{S3}/?{q({'list-type': '2', 'prefix': pmcid + '.'})}")
    keys = re.findall(r"<Key>([^<]+)</Key>", listing)
    got = {}
    for h in hrefs:
        if not h:
            continue
        base = h.rsplit("/", 1)[-1]
        cand = [k for k in keys if k.rsplit("/", 1)[-1].startswith(base.rsplit(".", 1)[0])
                and k.lower().endswith((".jpg", ".jpeg", ".png", ".gif"))]
        if not cand:
            continue
        cand.sort(key=lambda k: k.split("/")[0], reverse=True)   # the latest version first
        data = F.get(f"{S3}/{cand[0]}", binary=True)
        rel = Path("pmc") / pmcid / cand[0].rsplit("/", 1)[-1]
        (cache_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (cache_dir / rel).write_bytes(data)
        got[h] = str(rel)
    return got


CARD = """---
id: {id}
kind: source
type: paper
title: {title}
authors: {authors}
year: {year}
journal: {journal}
doi: {doi}
pmid: "{pmid}"
pmcid: {pmcid}
access: open
url: https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/
license: {license}
license_url: {license_url}
terms_url: https://www.ncbi.nlm.nih.gov/home/about/policies/
checked: {checked}
release: "{pmcid} (PMC, {checked})"
state: current
depth: skim
coverage: coverage/{id}.yaml
---
## 書誌
{cite}

## 使い方
PMC の全文（JATS XML、E-utilities）と図（PMC の記事データセット）を、この Mac のキャッシュにだけ置く。ライセンスは記事の permissions から読んだ：{license_text}
"""


def intake(P, F, pmcid, sid, figures=False):
    meta = parse(jats(F, pmcid))
    card = P.root / "src" / f"{sid}.md"
    if not meta["license"]:
        print(f"{pmcid}: no open licence found in the article ({meta['license_text'][:80]!r}); not taken in")
        return None
    first = meta["authors"][0].split(",")[0] if meta["authors"] else ""
    cite = f"{first} et al. ({meta['year']}). {meta['title']}. {meta['journal']}. doi:{meta['doi']}"
    if not card.exists():
        card.write_text(CARD.format(id=sid, title=yaml.safe_dump(meta["title"], allow_unicode=True, width=1000).strip().removesuffix("...").strip(),
                                    authors=yaml.safe_dump(meta["authors"], allow_unicode=True, default_flow_style=True, width=1000).strip(),
                                    year=meta["year"], journal=yaml.safe_dump(meta["journal"], allow_unicode=True, width=1000).strip().removesuffix("...").strip(),
                                    doi=meta["doi"], pmid=meta["pmid"], pmcid=meta["pmcid"], license=meta["license"],
                                    license_url=meta["license_url"], checked=F.today, cite=cite,
                                    license_text=meta["license_text"][:200]), encoding="utf-8")
    cov = P.root / "coverage" / f"{sid}.yaml"
    old = lit.load_yaml(cov, {}) if cov.exists() else {}
    figs = {}
    if figures:
        figs = figure_files(F, meta["pmcid"], [u[2] for u in meta["units"] if len(u) > 2], P.path("cache", "cache"))
    ledger = {}
    for u in meta["units"]:
        name, txt = u[0], u[1]
        fp = lit.sha8(lit.norm(txt))
        entry = dict(old.get(name) or {"todo": True})
        if entry.get("fp") and entry["fp"] != fp:
            entry["changed"] = f"text changed from {entry['fp']}"
        entry["fp"] = fp
        if len(u) > 2 and u[2] in figs:
            entry["image"] = figs[u[2]]
        ledger[name] = entry
    cov.parent.mkdir(parents=True, exist_ok=True)
    cov.write_text(yaml.safe_dump(ledger, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    return meta


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="pmc.py")
    ap.add_argument("--root", default=".")
    ap.add_argument("--pmc", required=True)
    ap.add_argument("--id", required=True, help="source card id, e.g. src-author-2023")
    ap.add_argument("--figures", action="store_true")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    P = lit.Project(a.root)
    F = Fetcher(P.path("cache", "cache"), offline=a.offline, delay=0.4)
    meta = intake(P, F, a.pmc, a.id, a.figures)
    if meta:
        print(f"{a.id}: {meta['license']}, {len(meta['units'])} units in coverage/{a.id}.yaml")
    return 0
