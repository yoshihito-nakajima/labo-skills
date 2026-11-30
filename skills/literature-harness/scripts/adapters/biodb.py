#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Adapter: atlas records from openly licensed biological databases (UniProt, Reactome, Human Protein
Atlas, ChEMBL), driven by pool/classes.yaml and pool/markers.yaml. Optional: the core of the harness
works without it. Records carry the database release they were taken from.

    python3 <skill>/scripts/fetch.py --root <project> [--only CLASS ...] [--offline]
"""
import argparse
import datetime
import hashlib
import json
import statistics
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lit  # noqa: E402
from adapters.http import UA, Fetcher, q  # noqa: E402,F401
UNIPROT = "https://rest.uniprot.org/uniprotkb"
REACTOME = "https://reactome.org/ContentService"
HPA = "https://www.proteinatlas.org"
CHEMBL = "https://www.ebi.ac.uk/chembl/api/data"
INHIBITING = {"INHIBITOR", "NEGATIVE ALLOSTERIC MODULATOR", "ANTAGONIST", "BLOCKER"}


# ---------------------------------------------------------------- releases
def releases(F):
    out = {}
    try:
        F.get(f"{UNIPROT}/search?{q({'query': 'accession:P04637', 'fields': 'accession', 'format': 'json'})}")
        rel = [v.get("release") for v in F.index.values() if v.get("release")]
        out["uniprot"] = rel[-1] if rel else None
    except Exception as e:   # noqa: BLE001
        out["uniprot"] = f"unknown ({e})"
    for name, url, pick in (("reactome", f"{REACTOME}/data/database/version", lambda t: t.strip()),
                            ("chembl", f"{CHEMBL}/status.json", lambda t: json.loads(t).get("chembl_db_version"))):
        try:
            out[name] = pick(F.get(url))
        except Exception as e:   # noqa: BLE001
            out[name] = f"unknown ({e})"
    return out


# ---------------------------------------------------------------- adapters
def uniprot_gene(F, gene, organism=9606):
    url = f"{UNIPROT}/search?" + q({"query": f"gene_exact:{gene} AND organism_id:{organism} AND reviewed:true",
                                     "fields": "accession,gene_names,protein_name,cc_function,ft_mod_res,xref_ensembl",
                                     "format": "json", "size": 5})
    res = F.json(url).get("results") or []
    for r in res:
        names = [g.get("geneName", {}).get("value") for g in r.get("genes") or []]
        if gene in names:
            return r, url
    return (res[0], url) if res else (None, url)


def uniprot_function(entry):
    for c in entry.get("comments") or []:
        if c.get("commentType") == "FUNCTION":
            return " ".join(t.get("value", "") for t in c.get("texts") or [])
    return ""


def uniprot_name(entry):
    pd = entry.get("proteinDescription") or {}
    rec = pd.get("recommendedName") or {}
    return (rec.get("fullName") or {}).get("value", "")


def reactome_pathways(F, acc):
    url = f"{REACTOME}/data/mapping/UniProt/{acc}/pathways?species=9606"
    try:
        rows = F.json(url)
    except Exception:   # noqa: BLE001
        return [], url
    return [{"id": r["stId"], "name": r["displayName"], "diagram": bool(r.get("hasDiagram"))} for r in rows], url


def reactome_diagram(F, st_id, flags):
    url = f"{REACTOME}/exporter/diagram/{st_id}.png?" + q({"flg": ",".join(flags), "quality": 6, "margin": 4})
    try:
        F.get(url, binary=True)
        return url
    except Exception:   # noqa: BLE001
        return None


def hpa_summary(F, gene):
    url = f"{HPA}/api/search_download.php?" + q({"search": gene, "format": "json", "columns": "g,eg,up,scml,scal",
                                                "compress": "no"})
    try:
        rows = F.json(url)
    except Exception:   # noqa: BLE001
        return None, url
    for r in rows or []:
        if r.get("Gene") == gene:
            return r, url
    return None, url


def hpa_if_image(F, ensg):
    """The image HPA marks as selected for its ICC/IF summary, with the summary, reliability, locations
    and the HPA version of the entry."""
    url = f"{HPA}/{ensg}.xml"
    try:
        root = ET.fromstring(F.get(url))
    except Exception:   # noqa: BLE001
        return None, url
    entry = root.find("entry")
    version = entry.get("version") if entry is not None else None
    for ce in root.iter("cellExpression"):
        if ce.get("technology") != "ICC/IF":
            continue
        img = next((i for i in ce.findall("image") if i.get("imageType") == "selected" and i.findtext("imageUrl")), None)
        if img is None:
            img = next((i for i in ce.iter("image") if i.get("imageType") == "selected" and i.findtext("imageUrl")), None)
        if img is None:
            continue
        ver = ce.find("verification")
        return {"url": img.findtext("imageUrl"), "summary": (ce.findtext("summary") or "").strip(),
                "reliability": ver.text if ver is not None else None,
                "locations": [f"{loc.text} ({loc.get('status')})" for loc in ce.iter("location") if loc.text],
                "hpa_version": version}, url
    return None, url


def chembl_target(F, acc):
    url = f"{CHEMBL}/target.json?" + q({"target_components__accession": acc, "target_type": "SINGLE PROTEIN",
                                        "organism": "Homo sapiens"})
    ts = F.json(url).get("targets") or []
    return (ts[0]["target_chembl_id"] if ts else None), url


def chembl_mechanisms(F, tid):
    url = f"{CHEMBL}/mechanism.json?" + q({"target_chembl_id": tid, "limit": 200})
    rows = F.json(url).get("mechanisms") or []
    return [r for r in rows if r.get("action_type") in INHIBITING], url


def chembl_activity_sample(F, tid, cap=3000, min_p=6):
    rows, offset, urls = [], 0, []
    while offset < cap:
        url = f"{CHEMBL}/activity.json?" + q({"target_chembl_id": tid, "pchembl_value__gte": min_p,
                                              "standard_type__in": "IC50,Ki,Kd", "limit": 1000, "offset": offset,
                                              "only": "molecule_chembl_id,pchembl_value,document_chembl_id"})
        d = F.json(url)
        urls.append(url)
        rows += d.get("activities") or []
        if not (d.get("page_meta") or {}).get("next"):
            break
        offset += 1000
    return rows, urls


def chembl_molecules(F, ids):
    out = {}
    for i in range(0, len(ids), 40):
        chunk = ids[i:i + 40]
        url = f"{CHEMBL}/molecule.json?" + q({"molecule_chembl_id__in": ",".join(chunk), "limit": 100,
                                              "only": "molecule_chembl_id,pref_name,max_phase,molecule_structures,molecule_hierarchy"})
        for m in F.json(url).get("molecules") or []:
            out[m["molecule_chembl_id"]] = {"name": m.get("pref_name"), "max_phase": m.get("max_phase"),
                                            "smiles": (m.get("molecule_structures") or {}).get("canonical_smiles"),
                                            "parent": (m.get("molecule_hierarchy") or {}).get("parent_chembl_id")}
    return out


def chembl_pair_activities(F, mol, tids):
    url = f"{CHEMBL}/activity.json?" + q({"molecule_chembl_id": mol, "target_chembl_id__in": ",".join(tids),
                                          "pchembl_value__isnull": "false", "limit": 1000,
                                          "only": "target_chembl_id,pchembl_value,standard_type,document_chembl_id,assay_type"})
    return F.json(url).get("activities") or [], url


# ---------------------------------------------------------------- selection
def molecule_stats(rows):
    per = {}
    for r in rows:
        try:
            p = float(r["pchembl_value"])
        except (TypeError, ValueError, KeyError):
            continue
        s = per.setdefault(r["molecule_chembl_id"], {"p": [], "docs": set()})
        s["p"].append(p)
        s["docs"].add(r.get("document_chembl_id"))
    return {m: {"median": statistics.median(s["p"]), "docs": len(s["docs"]), "n": len(s["p"])} for m, s in per.items()}


def select_compounds(mechs, stats, explicit=(), limit=8, max_mech=4, tool_min_p=7.0):
    """Explicit compounds first; then inhibitors from ChEMBL's mechanism table by phase; then tool
    compounds by the number of documents reporting pChEMBL >= 6 (median >= tool_min_p)."""
    chosen, why = [], {}
    for m in explicit:
        if m not in chosen:
            chosen.append(m); why[m] = "指定"
    mech_sorted = sorted(mechs.items(), key=lambda kv: (-(kv[1] or 0), -stats.get(kv[0], {}).get("docs", 0), kv[0]))
    n_mech = 0
    for m, phase in mech_sorted:
        if len(chosen) >= limit or n_mech >= max_mech:
            break
        if m not in chosen:
            chosen.append(m); why[m] = f"作用機序表(段階 {phase})"; n_mech += 1
    tools = sorted(((m, s) for m, s in stats.items() if s["median"] >= tool_min_p),
                   key=lambda kv: (-kv[1]["docs"], -kv[1]["median"], kv[0]))
    for m, s in tools:
        if len(chosen) >= limit:
            break
        if m not in chosen:
            chosen.append(m); why[m] = f"文献数 {s['docs']}"
    return chosen, why


# ---------------------------------------------------------------- record building
def build_class(F, cls, rel, cfg):
    recs, gene_acc, gene_tid = [], {}, {}
    members = cls.get("members") or []
    for g in members:
        entry, url = uniprot_gene(F, g)
        if entry is None:
            recs.append({"id": f"up-{g}", "kind": "protein", "src": "src-uniprot", "loc": url, "extraction": "database",
                         "provenance": "database", "about": {"target": g}, "value": None, "note": "not found"})
            continue
        acc = entry["primaryAccession"]
        gene_acc[g] = acc
        fn = uniprot_function(entry)
        recs.append({"id": f"up-{g}", "kind": "protein", "src": "src-uniprot", "src_release": rel.get("uniprot"),
                     "loc": f"UniProtKB {acc}", "extraction": "database", "provenance": "database",
                     "about": {"target": g}, "value": {"accession": acc, "name": uniprot_name(entry)},
                     "function": fn[:600] + ("…" if len(fn) > 600 else ""), "function_fp": lit.sha8(fn)})
        pws, url = reactome_pathways(F, acc)
        recs.append({"id": f"rx-{g}", "kind": "pathways", "src": "src-reactome", "src_release": rel.get("reactome"),
                     "loc": f"Reactome mapping UniProt:{acc} (Homo sapiens, lowest level)", "extraction": "database",
                     "provenance": "database", "about": {"target": g}, "value": pws})
        hs, url = hpa_summary(F, g)
        if hs:
            img, _ = hpa_if_image(F, hs["Ensembl"]) if cfg.get("hpa_images", True) else (None, None)
            if img:
                try:
                    F.get(img["url"], binary=True)
                    img["cached"] = True
                except Exception:   # noqa: BLE001
                    img["cached"] = False
            recs.append({"id": f"hpa-{g}", "kind": "location", "src": "src-hpa", "src_release": (img or {}).get("hpa_version"), "loc": f"HPA {hs['Ensembl']} subcellular",
                         "extraction": "database", "provenance": "database", "about": {"target": g, "readout": "subcellular location"},
                         "value": {"ensembl": hs["Ensembl"], "main": hs.get("Subcellular main location") or [],
                                   "additional": hs.get("Subcellular additional location") or [], "image": img}})
        if cfg.get("chembl", True):
            tid, _ = chembl_target(F, acc)
            if tid:
                gene_tid[g] = tid
    # compounds
    if not gene_tid:
        return recs
    mechs, stats_all = {}, {}
    for g, tid in gene_tid.items():
        for m in chembl_mechanisms(F, tid)[0]:
            mechs[m["molecule_chembl_id"]] = max(mechs.get(m["molecule_chembl_id"]) or 0, m.get("max_phase") or 0)
        rows, _ = chembl_activity_sample(F, tid, cap=cfg.get("activity_cap", 3000))
        for m, s in molecule_stats(rows).items():
            cur = stats_all.get(m)
            if cur is None or s["docs"] > cur["docs"]:
                stats_all[m] = s
    chosen, why = select_compounds(mechs, stats_all, cls.get("compounds") or [], cfg.get("compounds_per_class", 8))
    # Salt and solvate forms carry no activities in ChEMBL: use the parent compound and keep one entry.
    forms = chembl_molecules(F, chosen)
    parents = []
    for m in chosen:
        par = (forms.get(m) or {}).get("parent") or m
        if par != m:
            why[par] = why.get(par) or why.get(m)
            why[par] = f"{why[par]}、{forms[m].get('name') or m} の親化合物"
        if par not in parents:
            parents.append(par)
    chosen = parents
    mols = chembl_molecules(F, chosen)
    tid_gene = {t: g for g, t in gene_tid.items()}
    for m in chosen:
        info = mols.get(m, {})
        recs.append({"id": f"cpd-{cls['id']}-{m}", "kind": "compound", "src": "src-chembl", "src_release": rel.get("chembl"),
                     "loc": f"ChEMBL {m}", "extraction": "database", "provenance": "database",
                     "about": {"intervention": m, "class": cls["id"]}, "value": info, "selected_by": why.get(m)})
        acts, url = chembl_pair_activities(F, m, list(gene_tid.values()))
        per = {}
        for r in acts:
            g = tid_gene.get(r.get("target_chembl_id"))
            try:
                p = float(r["pchembl_value"])
            except (TypeError, ValueError, KeyError):
                continue
            s = per.setdefault(g, {"p": [], "docs": set(), "types": set(), "assay": set()})
            s["p"].append(p); s["docs"].add(r.get("document_chembl_id"))
            s["types"].add(r.get("standard_type")); s["assay"].add(r.get("assay_type"))
        for g, s in sorted(per.items()):
            recs.append({"id": f"pot-{m}-{g}", "kind": "potency", "src": "src-chembl", "src_release": rel.get("chembl"),
                         "loc": f"ChEMBL activities {m} × {gene_tid[g]}", "extraction": "database", "provenance": "cited",
                         "origin": {"ref": "ChEMBL documents", "documents": sorted(d for d in s["docs"] if d)[:12]},
                         "about": {"intervention": m, "target": g, "system": "ChEMBL assays " + "/".join(sorted(x for x in s["assay"] if x)),
                                   "readout": "pChEMBL"},
                         "value": round(statistics.median(s["p"]), 2), "unit": "p",
                         "range": [min(s["p"]), max(s["p"])], "n_values": len(s["p"]), "n_docs": len(s["docs"]),
                         "types": sorted(x for x in s["types"] if x)})
    return recs


def build_markers(F, markers, rel, members=()):
    recs, seen_hpa = [], set(members)
    for mk in markers or []:
        for step in mk.get("sites") or []:
            prot, site, by = step.get("protein"), step.get("site"), step.get("by")
            entry, url = uniprot_gene(F, prot)
            rid = f"ptm-{prot}-{site}"
            if any(r["id"] == rid for r in recs):
                continue
            if entry is None:
                recs.append({"id": rid, "kind": "modification", "src": "src-uniprot", "loc": url, "extraction": "database",
                             "provenance": "database", "about": {"target": prot}, "value": None, "note": "entry not found"})
                continue
            pos = int("".join(ch for ch in str(site) if ch.isdigit()) or 0) + int(step.get("offset", 0))
            feats = [f for f in entry.get("features") or []
                     if f.get("type") == "Modified residue" and f["location"]["start"]["value"] == pos]
            feat = feats[0] if feats else None
            desc = " / ".join(f.get("description") or "" for f in feats) or None
            byl = [by] if isinstance(by, str) else list(by or [])
            near = [f"{f['location']['start']['value']} {f.get('description')}" for f in entry.get("features") or []
                    if f.get("type") == "Modified residue" and any(b in (f.get("description") or "") for b in byl)]
            recs.append({"id": rid, "kind": "modification", "src": "src-uniprot", "src_release": rel.get("uniprot"),
                         "loc": f"UniProtKB {entry['primaryAccession']} Modified residue {pos}", "extraction": "database",
                         "provenance": "database", "about": {"target": prot, "readout": f"{prot} {site}"},
                         "value": {"position": pos, "description": desc,
                                   "by_found": bool(desc and byl and any(b in desc for b in byl))},
                         **({} if feat else {"candidates": near[:8]})})
            if prot not in seen_hpa:
                seen_hpa.add(prot)
                hs, _ = hpa_summary(F, prot)
                if hs:
                    img, _ = hpa_if_image(F, hs["Ensembl"])
                    if img:
                        try:
                            F.get(img["url"], binary=True); img["cached"] = True
                        except Exception:   # noqa: BLE001
                            img["cached"] = False
                    recs.append({"id": f"hpa-{prot}", "kind": "location", "src": "src-hpa", "src_release": (img or {}).get("hpa_version"), "loc": f"HPA {hs['Ensembl']} subcellular",
                                 "extraction": "database", "provenance": "database",
                                 "about": {"target": prot, "readout": "subcellular location"},
                                 "value": {"ensembl": hs["Ensembl"], "main": hs.get("Subcellular main location") or [],
                                           "additional": hs.get("Subcellular additional location") or [], "image": img}})
    return recs


def build_diagrams(F, P):
    """One Reactome diagram per class: the pathway (lowest level, or its diagram-bearing parent) that holds
    the most class members, exported with those members flagged."""
    recs = []
    for cls in P.classes or []:
        members = cls.get("members") or []
        counts = {}
        for g in members:
            r = P.records.get(f"rx-{g}")
            for pw in (r or {}).get("value") or []:
                counts.setdefault((pw["id"], pw["name"]), set()).add(g)
        # Candidates: the pathways holding the most members (up to six). A subpathway without its own
        # diagram is drawn inside its parent's, so the smallest exported image is the most focused one.
        chosen = cls.get("pathway") or {}
        if "id" in chosen:
            if chosen["id"] is None:
                continue
            gs = next((g for (pid, _), g in counts.items() if pid == chosen["id"]), set())
            name = next((n for (pid, n) in counts if pid == chosen["id"]), chosen["id"])
            url = reactome_diagram(F, chosen["id"], sorted(gs))
            if url:
                recs.append({"id": f"diagram-{cls['id']}", "kind": "diagram", "src": "src-reactome",
                             "loc": f"Reactome exporter {chosen['id']}", "extraction": "database", "provenance": "database",
                             "about": {"class": cls["id"]}, "value": {"id": chosen["id"], "name": name, "flags": sorted(gs), "url": url},
                             "selected_by": f"指定：{chosen.get('reason', '')}"})
            continue
        ranked = sorted(counts.items(), key=lambda kv: (-len(kv[1]), kv[0][1]))[:6]
        best = None
        for (pid, name), gs in ranked:
            url = reactome_diagram(F, pid, sorted(gs))
            f = F.file_of(url) if url else None
            if f is None or not f.exists():
                continue
            size = f.stat().st_size
            if best is None or len(gs) > len(best[2]) or (len(gs) == len(best[2]) and size < best[4]):
                best = (pid, name, gs, url, size)
        if best:
            pid, name, gs, url, size = best
            recs.append({"id": f"diagram-{cls['id']}", "kind": "diagram", "src": "src-reactome",
                         "loc": f"Reactome exporter {pid}", "extraction": "database", "provenance": "database",
                         "about": {"class": cls["id"]}, "value": {"id": pid, "name": name, "flags": sorted(gs), "url": url},
                         "selected_by": f"標的を最も多く含む経路のうち、書き出した図が最も小さいもの（候補 {len(ranked)}）"})
    return recs


def pathway_records(F, genes, rel):
    """Lowest-level Reactome pathways of each gene (human, reviewed UniProt entry), as atlas records."""
    recs = []
    for g in genes:
        try:
            entry, _ = uniprot_gene(F, g)
        except Exception:   # noqa: BLE001
            entry = None
        if not entry:
            continue
        acc = entry.get("primaryAccession")
        fn = uniprot_function(entry)
        recs.append({"id": f"up-{g}", "kind": "protein", "src": "src-uniprot", "src_release": str(rel.get("uniprot")),
                     "loc": f"UniProtKB {acc}", "extraction": "database", "provenance": "database", "about": {"target": g},
                     "value": {"accession": acc, "name": uniprot_name(entry),
                               "function": fn[:700] + ("…" if len(fn) > 700 else ""), "function_fp": lit.sha8(fn)}})
        pws, _ = reactome_pathways(F, acc)
        recs.append({"id": f"rx-{g}", "kind": "pathways", "src": "src-reactome", "src_release": str(rel.get("reactome")),
                     "loc": f"Reactome mapping UniProt:{acc}", "extraction": "database", "provenance": "database",
                     "about": {"target": g}, "value": [{"id": p["id"], "name": p["name"]} for p in pws]})
    return recs


def pathway_summaries(F, ids, rel):
    """Reactome's summary text of each pathway (data CC0), with the tags stripped, as records."""
    import re as _re
    recs = []
    for pid in ids:
        try:
            d = F.json(f"{REACTOME}/data/query/{pid}")
        except Exception:   # noqa: BLE001
            continue
        txt = " ".join(s.get("text", "") for s in d.get("summation") or [])
        txt = _re.sub(r"<[^>]+>", " ", txt)
        txt = _re.sub(r"\s+", " ", txt).strip()
        recs.append({"id": f"rxs-{pid}", "kind": "pathway-summary", "src": "src-reactome", "src_release": str(rel.get("reactome")),
                     "loc": f"Reactome {pid}", "extraction": "database", "provenance": "database",
                     "about": {}, "value": {"id": pid, "name": d.get("displayName"),
                                            "summary": txt[:900] + ("…" if len(txt) > 900 else "")}})
    return recs


def write_records(path, recs):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(recs, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch.py")
    ap.add_argument("--root", default=".")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--markers-only", action="store_true")
    ap.add_argument("--diagrams", action="store_true")
    ap.add_argument("--diagram-genes", action="store_true", help="Reactome pathway records for the genes of pool/diagrams")
    a = ap.parse_args(argv)
    P = lit.Project(a.root)
    cfg = P.cfg.get("fetch") or {}
    F = Fetcher(P.path("cache", "cache"), offline=a.offline, delay=cfg.get("delay", 0.3))
    if a.diagram_genes:
        genes = []
        for dg in P.diagrams.values():
            for n in (dg.get("nodes") or {}).values():
                for g in lit.keys_of(n):
                    if g not in genes:
                        genes.append(g)
        rel = releases(F)
        recs = pathway_records(F, genes, rel)
        pids = sorted({el["pathway"] for dg in P.diagrams.values() for el in dg.get("edges") or [] if el.get("pathway")})
        recs += pathway_summaries(F, pids, rel)
        write_records(P.root / "pool/records" / "diagram-pathways.yaml", recs)
        print(f"diagram genes: {sum(r['kind'] == 'pathways' for r in recs)} of {len(genes)} with pathway records; "
              f"{sum(r['kind'] == 'pathway-summary' for r in recs)} pathway summaries")
        return 0
    rel = releases(F)
    (P.path("cache", "cache") / "releases.json").write_text(json.dumps(rel, indent=1))
    print("releases", rel)
    if not a.markers_only:
        for cls in P.classes or []:
            if a.only and cls.get("id") not in a.only:
                continue
            if cls.get("scope") == "undefined":
                continue
            t0 = time.time()
            recs = build_class(F, cls, rel, cfg)
            write_records(P.root / "pool/records" / f"{cls['id']}.yaml", recs)
            print(f"{cls['id']}: {len(recs)} records ({time.time() - t0:.0f}s)", flush=True)
    if a.diagrams:
        P = lit.Project(a.root)
        recs = build_diagrams(F, P)
        write_records(P.root / "pool/records" / "diagrams.yaml", recs)
        print(f"diagrams: {len(recs)} records")
        return 0
    members = {g for c in P.classes or [] for g in c.get("members") or []}
    recs = build_markers(F, P.markers, rel, members)
    write_records(P.root / "pool/records" / "markers.yaml", recs)
    print(f"markers: {len(recs)} records")
    return 0


if __name__ == "__main__":
    sys.exit(main())
