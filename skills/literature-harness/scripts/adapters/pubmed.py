# -*- coding: utf-8 -*-
"""Adapter: PubMed searches through NCBI E-utilities, written into the search ledger.

ESearch gives the count and the PMIDs (up to `cap`); ESummary gives one line of bibliographic facts per
hit (title, year, journal, DOI, and whether a PMC id is listed — a PMC id is not the same as an open
licence: check the article's licence before taking it in). Abstracts are not stored. NCBI asks for no more
than three requests a second and for series of more than 100 requests on weekends or at night (US Eastern);
the client sends `tool` with a generic name and no e-mail address.

    python3 <skill>/scripts/pubmed.py --root <project> --id S --query TEXT [--items ID ...] [--terms SRC]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lit  # noqa: E402
from adapters.http import Fetcher, q  # noqa: E402
from adapters.openalex import write_ledger  # noqa: E402,F401  (same ledger form)

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TOOL = "labo-literature-harness"


def esearch(F, term, cap=200):
    data = F.json(f"{EUTILS}/esearch.fcgi?{q({'db': 'pubmed', 'term': term, 'retmax': cap, 'retmode': 'json', 'tool': TOOL})}")
    res = data.get("esearchresult") or {}
    return list(res.get("idlist") or []), int(res.get("count") or 0)


def esummary(F, pmids):
    out = {}
    for i in range(0, len(pmids), 200):
        batch = pmids[i:i + 200]
        data = F.json(f"{EUTILS}/esummary.fcgi?{q({'db': 'pubmed', 'id': ','.join(batch), 'retmode': 'json', 'tool': TOOL})}")
        res = data.get("result") or {}
        for pmid in batch:
            r = res.get(pmid) or {}
            ids = {a.get("idtype"): a.get("value") for a in r.get("articleids") or []}
            out[pmid] = {"title": r.get("title"), "year": (r.get("pubdate") or "")[:4] or None,
                         "journal": r.get("source"), "doi": ids.get("doi"), "pmc": ids.get("pmc"),
                         "types": r.get("pubtype") or []}
    return out


def search(F, term, cap=200):
    """Results in the form write_ledger takes (id, metadata), and the reported count."""
    pmids, count = esearch(F, term, cap)
    meta = esummary(F, pmids) if pmids else {}
    return [{"id": f"PMID:{p}", "_meta": meta.get(p, {})} for p in pmids], count


def ledger(P, sid, term, today, items=(), terms=None, cap=200, F=None):
    res, count = search(F, term, cap)
    import yaml
    ids = [r["id"] for r in res]
    ids_file = f"search/{sid}-ids.txt"
    (P.root / "search").mkdir(parents=True, exist_ok=True)
    (P.root / ids_file).write_text("\n".join(ids) + ("\n" if ids else ""), encoding="utf-8")
    old = P.searches.get(sid) or {}
    led = {"database": "PubMed", "query": term, "date": today, "count": len(ids), "reported_total": count,
           "ids_file": ids_file, "ids_fp": lit.sha8("\n".join(ids))}
    if items:
        led["items"] = list(items)
    if terms:
        led["terms"] = terms
    led["hits"] = {r["id"]: r["_meta"] for r in res}
    led["decisions"] = {k: v for k, v in (old.get("decisions") or {}).items() if k in led["hits"]}
    if old.get("note"):
        led["note"] = old["note"]
    (P.root / "search" / f"{sid}.yaml").write_text(yaml.safe_dump(led, allow_unicode=True, sort_keys=False, width=110),
                                                    encoding="utf-8")
    return led


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="pubmed.py")
    ap.add_argument("--root", default=".")
    ap.add_argument("--id", required=True)
    ap.add_argument("--query", required=True)
    ap.add_argument("--items", nargs="*", default=[])
    ap.add_argument("--terms")
    ap.add_argument("--cap", type=int, default=200)
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    P = lit.Project(a.root)
    F = Fetcher(P.path("cache", "cache"), offline=a.offline, delay=max(0.34, (P.cfg.get("fetch") or {}).get("delay", 0.34)))
    led = ledger(P, a.id, a.query, F.today, a.items, a.terms, a.cap, F=F)
    print(f"{a.id}: {led['count']} hits (reported {led['reported_total']}); screen them in search/{a.id}.yaml")
    return 0
