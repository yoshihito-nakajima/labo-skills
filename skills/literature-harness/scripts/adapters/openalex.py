# -*- coding: utf-8 -*-
"""Adapter: literature search through OpenAlex (data CC0), written into the search ledger.

A keyword search or a citation walk (backward: the works a seed cites; forward: the works citing it) is
saved as search/<id>.yaml with the verbatim query, date, count, the ids file and its fingerprint, and
one line of bibliographic metadata per hit (title, year, DOI, open-access state and license as OpenAlex
reports them). Screening stays with the reader: every hit starts undecided. Before live use, confirm the
service's current terms and record them in a source card for OpenAlex (`terms` of the search).

    python3 <skill>/scripts/search.py --root <project> --id S --query TEXT [--items ID ...] [--filter F]
    python3 <skill>/scripts/search.py --root <project> --id S --seed SRC --direction backward|forward
"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lit  # noqa: E402
from adapters.http import Fetcher, q  # noqa: E402

API = "https://api.openalex.org"


def short(wid):
    return str(wid).rsplit("/", 1)[-1]


def hit_meta(w):
    oa = w.get("open_access") or {}
    loc = w.get("best_oa_location") or w.get("primary_location") or {}
    return {"title": w.get("display_name") or w.get("title"), "year": w.get("publication_year"),
            "doi": w.get("doi"), "oa": oa.get("is_oa"), "oa_status": oa.get("oa_status"),
            "license": loc.get("license")}


def works(F, params, cap=200):
    """Up to `cap` works for a query (first page only without a key; cap ≤ 200)."""
    params = dict(params)
    params.setdefault("per-page", min(cap, 200))
    data = F.json(f"{API}/works?{q(params)}")
    return (data.get("results") or [])[:cap], (data.get("meta") or {}).get("count")


def seed_work(F, src_card):
    """The OpenAlex work of a source card: its `openalex` id, or a lookup by DOI."""
    wid = src_card.get("openalex")
    if wid:
        return F.json(f"{API}/works/{short(wid)}")
    doi = src_card.get("doi")
    if not doi:
        raise LookupError(f"{src_card.id}: no openalex id or doi to start a citation search from")
    doi = str(doi).replace("https://doi.org/", "")
    return F.json(f"{API}/works/doi:{doi}")


def keyword_search(F, query, filters=None, cap=200):
    params = {"search": query}
    if filters:
        params["filter"] = filters
    return works(F, params, cap)


def citation_search(F, src_card, direction, cap=200):
    w = seed_work(F, src_card)
    if direction == "backward":
        refs = [short(x) for x in w.get("referenced_works") or []][:cap]
        if not refs:
            return [], 0
        out = []
        for i in range(0, len(refs), 50):
            batch, _ = works(F, {"filter": "openalex:" + "|".join(refs[i:i + 50])}, cap=50)
            out += batch
        return out, len(refs)
    return works(F, {"filter": f"cites:{short(w.get('id'))}"}, cap)


def write_ledger(P, sid, results, count, today, query=None, filters=None, seed=None, direction=None,
                 items=(), terms=None, database="OpenAlex"):
    ids = [short(w.get("id")) for w in results]
    ids_file = f"search/{sid}-ids.txt"
    (P.root / "search").mkdir(parents=True, exist_ok=True)
    (P.root / ids_file).write_text("\n".join(ids) + ("\n" if ids else ""), encoding="utf-8")
    led = {"database": database, "date": today, "count": len(ids), "reported_total": count,
           "ids_file": ids_file, "ids_fp": lit.sha8("\n".join(ids))}
    if query:
        led["query"] = query
    if filters:
        led["filters"] = filters
    if seed:
        led["seed"], led["direction"] = seed, direction
    if items:
        led["items"] = list(items)
    if terms:
        led["terms"] = terms
    led["hits"] = {short(w.get("id")): hit_meta(w) for w in results}
    led["decisions"] = {}
    old = P.searches.get(sid)
    if old:   # keep earlier decisions for hits that are still there
        led["decisions"] = {k: v for k, v in (old.get("decisions") or {}).items() if k in led["hits"]}
        if old.get("note"):
            led["note"] = old["note"]
    (P.root / "search" / f"{sid}.yaml").write_text(yaml.safe_dump(led, allow_unicode=True, sort_keys=False, width=110),
                                                    encoding="utf-8")
    return led


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="search.py")
    ap.add_argument("--root", default=".")
    ap.add_argument("--id", required=True)
    ap.add_argument("--query")
    ap.add_argument("--filter")
    ap.add_argument("--seed")
    ap.add_argument("--direction", choices=["backward", "forward"])
    ap.add_argument("--items", nargs="*", default=[])
    ap.add_argument("--terms", help="source card of the search service with its terms")
    ap.add_argument("--cap", type=int, default=200)
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    P = lit.Project(a.root)
    F = Fetcher(P.path("cache", "cache"), offline=a.offline, delay=(P.cfg.get("fetch") or {}).get("delay", 0.3))
    if a.seed:
        if a.seed not in P.sources or not a.direction:
            raise SystemExit("--seed names a source card and needs --direction")
        res, count = citation_search(F, P.sources[a.seed], a.direction, a.cap)
    elif a.query:
        res, count = keyword_search(F, a.query, a.filter, a.cap)
    else:
        raise SystemExit("--query or --seed")
    led = write_ledger(P, a.id, res, count, F.today, query=a.query, filters=a.filter, seed=a.seed,
                       direction=a.direction, items=a.items, terms=a.terms)
    print(f"{a.id}: {led['count']} hits (reported {count}); screen them in search/{a.id}.yaml")
    return 0
