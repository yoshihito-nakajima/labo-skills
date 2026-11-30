# -*- coding: utf-8 -*-
"""Data behind a diagram: what each element shows when clicked (statement, records, sources, figures,
other harnesses, related hits, keys and their descriptions), and what selecting a group lights up."""
import html as H
import json
import shutil

import lit

e = lambda s: H.escape("" if s is None else str(s))  # noqa: E731
from diagram_svg import all_interventions  # noqa: E402


def record_view(P, rid, assets):
    r = P.records.get(rid) or {}
    s = P.sources.get(r.get("src"))
    v = {"id": rid, "src": r.get("src"), "loc": r.get("loc"), "extraction": lit.EXTRACTION_JA.get(r.get("extraction")),
         "about": r.get("about") or {}, "conditions": r.get("conditions") or {},
         "direction": P.direction_ja(r.get("direction")) if r.get("direction") else None,
         "value": r.get("value") if not isinstance(r.get("value"), (dict, list)) else None, "unit": r.get("unit"),
         "raw": r.get("raw"), "n": r.get("n"), "note": r.get("note")}
    if s is not None:
        au = s.get("authors") or []
        v["source"] = {"title": s.get("title"), "year": s.get("year"), "url": s.get("url"),
                       "first": (au[0] if isinstance(au, list) and au else au), "license": s.get("license"),
                       "depth": lit.DEPTH_JA.get(P.depth(s.id)), "type": s.get("type")}
    fig = r.get("figure")
    if isinstance(fig, dict) and fig.get("file") and s is not None and lit.OPEN_FIGURE_LICENSES.match(str(s.get("license") or "")):
        src = P.path("cache", "cache") / fig["file"]
        if src.is_file():
            dst = assets / ("fig-" + src.name)
            if not dst.exists() or dst.read_bytes() != src.read_bytes():
                shutil.copyfile(src, dst)
            v["figure"] = {"url": "assets/" + dst.name, "caption": fig.get("caption"), "license": s.get("license")}
    if isinstance(r.get("value"), dict) and r.get("kind") in ("modification",):
        v["value_text"] = r["value"].get("description")
    return v


def related_hits(P, el, limit=8):
    sids = list(el.get("searches") or [])
    if el.get("item"):
        sids += [sid for sid, s in P.searches.items() if el["item"] in (s.get("items") or []) and sid not in sids]
    out = []
    for sid in sids:
        s = P.searches.get(sid) or {}
        dec = s.get("decisions") or {}
        hits = sorted((s.get("hits") or {}).items(), key=lambda kv: str((kv[1] or {}).get("year") or ""), reverse=True)
        for hid, h in hits:
            d = (dec.get(hid) or {}).get("decision")
            if d == "exclude":
                continue
            h = h or {}
            out.append({"id": hid, "title": h.get("title"), "year": h.get("year"), "journal": h.get("journal"),
                        "pmc": bool(h.get("pmc") or h.get("oa")), "decision": d, "search": sid,
                        "url": ("https://pubmed.ncbi.nlm.nih.gov/" + hid[5:] + "/") if str(hid).startswith("PMID:") else None})
            if len(out) >= limit:
                return out
    return out


def node_data(P, nid, n, dg):
    genes = lit.keys_of(n)
    acting = [el for el in all_interventions(P, dg) if el.get("at") == nid]
    groups = []
    for s, hs in P.highlights.items():
        for g in genes:
            for gr in P.groups_of_gene(g, s):
                lab = f'{hs.get("title")}：{gr.get("label")}'
                if lab not in groups:
                    groups.append(lab)
    pw = []
    for r in P.records.values():
        if r.get("kind") == (P.cfg.get("diagram") or {}).get("set_kind", "pathways") and \
                (r.get("about") or {}).get(P.schema.get("key_role", "target")) in genes:
            for x in (r.get("value") or [])[:6]:
                if x.get("name") not in pw:
                    pw.append(x.get("name"))
    prot = []
    for g in genes:
        r = P.records.get(f"up-{g}")
        if r and isinstance(r.get("value"), dict):
            prot.append({"gene": g, "name": r["value"].get("name"), "function": r["value"].get("function"),
                         "acc": r["value"].get("accession")})
    return {"title": str(n.get("label") or nid).replace("\n", " "), "kind": "nodes", "state": "node", "genes": genes,
            "groups": groups, "proteins": prot, "desc": n.get("desc"),
            "acting": [{"item": el["item"], "name": (P.item(el["item"]) or {}).get("name"),
                        "links": P.links_of_item(P.item(el["item"]) or {}), "auto": el.get("auto", False)} for el in acting],
            "pathways": pw[:12], "note": n.get("note")}


def element_data(P, did, dg, assets):
    data = {}
    nodes = dg.get("nodes") or {}
    ns_urls = {ns: c.get("url") for ns, c in (P.cfg.get("evidence") or {}).items() if isinstance(c, dict)}
    for nid, n in nodes.items():
        if lit.keys_of(n) and not (n.get("claim") or n.get("basis")):
            data[nid] = node_data(P, nid, n, dg)
    for eid, kind, el in lit.diagram_elements(dg, P):
        if kind == "edges":
            a, b = nodes.get(el.get("from"), {}), nodes.get(el.get("to"), {})
            title = f'{a.get("label") or el.get("from")} → {b.get("label") or el.get("to")}（{lit.EDGE_TYPES_JA.get(el.get("type", "activates"))}）'
        elif kind == "interventions":
            it = P.item(el.get("item")) or {}
            title = f'{it.get("name") or el.get("item")} ⊣ {(nodes.get(el.get("at")) or {}).get("label") or el.get("at")}'
        elif kind == "markers":
            title = f'{str(el.get("prefix", "染色：")).rstrip("：")}の目印：{el.get("label")}（{(nodes.get(el.get("at")) or {}).get("label") or el.get("at")}）'
        else:
            title = el.get("label") or eid
        d = {"title": title, "kind": kind, "state": lit.element_state(P, el), "note": el.get("note"), "desc": el.get("desc")}
        if kind == "edges":
            d["desc"] = edge_sentence(P, dg, el)
        if kind == "interventions":
            it = P.item(el.get("item")) or {}
            d["links"] = P.links_of_item(it)
            rv = lit.assignment_review(P, el.get("item"))
            on_map = {k for n in nodes.values() for k in lit.keys_of(n)}
            d["assign"] = {"sources": rv["sources"], "verdict": rv["verdict_ja"], "by_source": rv["by_source_ja"],
                           "offmap": sorted({k for ks in rv["sources"].values() for k in ks} - on_map)}
            d["placed_by"] = el.get("sources") or []
            d["mechanisms"] = [m.get("what") for m in it.get("mechanisms") or [] if m.get("what")]
            dr = next((r for r in P.live_records("description").values()
                       if (r.get("about") or {}).get(P.schema["subject"]) == el.get("item")), None)
            if dr and isinstance(dr.get("value"), dict):
                v = dr["value"]
                d["vendor"] = {"text": v.get("text"), "target": v.get("target"), "loc": dr.get("loc"),
                               "repaired": bool(v.get("repaired")), "as_written": (v.get("as_written") or {}).get("text")}
        if kind == "edges" and lit.edge_set(el):
            sid_ = lit.edge_set(el)
            _, set_names = lit.set_membership(P)
            summ = next((r for r in P.records.values() if r.get("kind") == "pathway-summary"
                         and (r.get("value") or {}).get("id") == sid_), {})
            d["pathway"] = {"id": sid_, "name": set_names.get(sid_),
                            "summary": (summ.get("value") or {}).get("summary")}
        cid = el.get("claim")
        if cid in P.claims:
            c = P.claims[cid]
            d["claim"] = {"id": cid, "text": c.secs.get("文") or c.secs.get("Statement"),
                          "class": lit.CLASS_JA[lit.classify(P, c.fm)], "scope": c.get("scope"), "note": c.secs.get("注")}
            d["records"] = [record_view(P, r, assets) for r in c.get("supports", []) if r in P.records]
            d["against"] = [record_view(P, r, assets) for r in c.get("against", []) if r in P.records]
            d["null"] = [record_view(P, r, assets) for r in c.get("null", []) if r in P.records]
            ids = [r for r in list(c.get("supports", [])) + list(c.get("against", [])) if r in P.records]
            d["differ"] = lit.condition_diff(P, ids) if len(ids) > 1 else {}
            ext = list(c.get("ext") or [])
            for r in ids:
                ext += [x for x in P.records[r].get("ext") or [] if x not in ext]
            d["ext"] = [{"ref": x, "url": (ns_urls.get(x.split(":")[0]) or "").replace("{id}", x.split(":", 1)[1]) or None}
                        for x in ext]
        basis = list(el.get("basis") or [])
        if el.get("marker") and P.marker(el["marker"]):
            m = P.marker(el["marker"])
            d["inference"] = {"stain": m.get("stain"), "readout": m.get("readout"), "note": m.get("note")}
            basis += [r for r in m.get("chain") or [] if r not in basis]
        d["basis"] = [record_view(P, r, assets) for r in basis if r in P.records]
        d["related"] = related_hits(P, el)
        data[eid] = d
    return data


def focus_map(P, dg, set_id=None):
    """For each group of a highlight set: the nodes holding its keys, the arrows into them (one step
    upstream) and everything reachable downstream from them, the markers on those nodes, and the group's
    items. Selecting the group on the page lights these and dims the rest."""
    _, hs = P.highlight_set(set_id)
    nodes = dg.get("nodes") or {}
    edges = [el for el in dg.get("edges") or [] if isinstance(el, dict) and el.get("id")]
    out = {}
    for g in hs.get("groups") or []:
        if not isinstance(g, dict) or not g.get("id"):
            continue
        keys = set(lit.keys_of(g))
        core = [nid for nid, n in nodes.items() if keys & set(lit.keys_of(n))]
        if not core:
            continue
        on_nodes, on_edges = set(core), []
        for el in edges:                      # one step upstream
            if el.get("to") in core and el["id"] not in on_edges:
                on_edges.append(el["id"])
                on_nodes.add(el.get("from"))
        frontier = list(core)                 # everything downstream
        while frontier:
            n = frontier.pop()
            for el in edges:
                if el.get("from") == n and el["id"] not in on_edges:
                    on_edges.append(el["id"])
                    if el.get("to") not in on_nodes:
                        on_nodes.add(el.get("to"))
                        frontier.append(el.get("to"))
        markers = [m["id"] for m in dg.get("markers") or [] if isinstance(m, dict) and m.get("at") in on_nodes]
        out[g["id"]] = {"core": core, "nodes": sorted(on_nodes, key=list(nodes).index), "edges": on_edges,
                        "markers": markers, "items": list(g.get("items") or [])}
    return out


VERB_JA = {"activates": "を活性化する", "inhibits": "を抑える", "phosphorylates": "をリン酸化する", "binds": "と結びつく",
           "produces": "を生む", "precedes": "に先立つ", "uses": "を使う", "extends": "を拡張する",
           "implements": "を実装する", "improves": "を改善する", "other": "とかかわる"}


def edge_sentence(P, dg, el):
    """One sentence for an arrow: the author's `desc`, else 'A が B を…する' with how it is known."""
    if el.get("desc"):
        return el["desc"]
    nodes = dg.get("nodes") or {}
    a = str((nodes.get(el.get("from")) or {}).get("label") or el.get("from")).split("\n")[0]
    b = str((nodes.get(el.get("to")) or {}).get("label") or el.get("to")).split("\n")[0]
    s = f'{a} は {b} {VERB_JA.get(el.get("type", "activates"), "とかかわる")}'
    st = lit.element_state(P, el)
    if st == "supported":
        return s + "（論文の記録による）。"
    if st == "inferred":
        return s + "とされる（データベースによる。論文ではまだ確かめていない）。"
    if st == "unverified":
        return s + "と考えて図に置いたが、未確認。"
    return s + "。"
