# -*- coding: utf-8 -*-
"""The reader of a 言いたいこと, laid out the way a method paper is read: a thin main text — per section
at most a few key statements, each with its point and **its own figure, zoomed on that one statement** —
and the長い part in appendices. 付録 A is the whole map and the detailed reading (every statement of the
section with the records behind it). 付録 B is what the statements say against what was actually done,
row by row and typed, ending with everything the reading does not say outright. 付録 C draws how the
sources relate to each other. 付録 D is the sources and their terms.

The order is the only thing a paper would have given for free: here it comes from the point itself, so
the same cards make a different reader for every point. Built from the project; nothing is fetched."""
import html as H
import math
import re

import diagram_svg
import lit
import prose
import walk_html

e = H.escape

CSS = """
.rdr{max-width:860px;margin:0 auto}
.rdr .say{font-family:"Noto Serif JP","Hiragino Mincho ProN",serif;font-size:20px;line-height:1.9}
.rdr .why{font-size:14.5px;line-height:1.95;margin-top:8px}
.pointcard{background:#fff;border:1px solid #d7a04a;border-left:5px solid #d7a04a;border-radius:8px;padding:14px 18px;margin:12px 0}
.against{background:#fff6f6;border:1px solid #e3c6c6;border-radius:8px;padding:10px 14px;margin:10px 0;font-size:13px}
.against b{color:var(--bad)}
.rdr h3.sec{font-size:17px;margin:28px 0 8px;border-bottom:1px solid var(--line);padding-bottom:5px}
.key{margin:14px 0 20px}
.key .fx{border:1px solid var(--line);border-radius:8px;background:#fff;padding:4px}
.key .fx svg.dg{width:100%;height:auto}
.key .fx svg.dg .el,.key .fx svg.dg .node{opacity:.12}
.key .fx svg.dg .on{opacity:1}
.key .fx svg.dg .mk{display:none}.key .fx svg.dg .mk.on{display:inline}
.key .no{font-size:12.5px;color:var(--mute)}
.key .txt{font-family:"Noto Serif JP","Hiragino Mincho ProN",serif;font-size:16px;line-height:1.95;margin:4px 0}
.key .pt{font-size:13.5px;color:#444;background:#f7f9fb;border-left:3px solid var(--acc);padding:6px 10px;margin:6px 0}
.key .go{font-size:12px;color:var(--mute)}
details.app{background:#fff;border:1px solid var(--line);border-radius:8px;margin:12px 0;padding:0 16px}
details.app>summary{cursor:pointer;padding:12px 0;font-size:16px;font-weight:600;list-style:none}
details.app>summary::-webkit-details-marker{display:none}
details.app>summary:before{content:"▸ ";color:var(--mute)}details.app[open]>summary:before{content:"▾ "}
table.corr{border-collapse:collapse;width:100%;font-size:12.5px;margin:4px 0 12px}
table.corr th,table.corr td{border-bottom:1px solid var(--line);padding:4px 6px;vertical-align:top;text-align:left}
table.corr td.k{white-space:nowrap;width:4em}
.k-proxy{color:#8a6d00}.k-choice{color:#1f5f8b}.k-outside{color:var(--bad);font-weight:600}.k-match{color:#2e7d32}
.srcmap svg{width:100%;height:auto;background:#fff;border:1px solid var(--line);border-radius:8px}
.srcmap .lg span{font-size:12px;margin-right:12px}
.rec{border-top:1px dotted var(--line);padding:5px 0;font-size:12.5px}
figure.dgb{margin:14px 0}
figure.dgb .fx{border:1px solid var(--line);border-radius:8px;background:#fff;padding:4px}
figure.dgb svg.dg{width:100%;height:auto}
figure.dgb figcaption{margin-top:4px}
.terms dt{font-weight:600;margin-top:12px}
.terms dd{margin:2px 0 0 0;font-size:13.5px;line-height:1.85;color:#333}
.terms dd.more{color:#444;background:#f7f9fb;border-left:3px solid var(--acc);padding:6px 10px;margin-top:4px}
""" + prose.CSS

KIND_ORDER = ["outside", "proxy", "choice", "match"]


def focused_svg(P, did, refs):
    """The diagram drawn once, with only this statement's elements bright and the view cropped to them."""
    dg = P.diagrams.get(did) or {}
    svg = diagram_svg.svg(P, did, dg)
    for rid in refs:
        svg = re.sub(r'(<g class="[^"]*)("[^>]*data-el="' + re.escape(str(rid)) + r'")',
                     r"\1 on\2", svg)
    nodes = dg.get("nodes") or {}
    pts = [nodes[r]["xy"] for r in refs if r in nodes and isinstance(nodes[r].get("xy"), list)]
    if pts:
        pad = 130
        x1 = min(p[0] for p in pts) - pad; x2 = max(p[0] for p in pts) + pad
        y1 = min(p[1] for p in pts) - pad * 0.7; y2 = max(p[1] for p in pts) + pad * 0.7
        w, h = x2 - x1, y2 - y1
        if w / h < 1.7:                     # a tall crop would fill the page; widen it instead
            grow = (1.7 * h - w) / 2
            x1, w = x1 - grow, 1.7 * h
        svg = re.sub(r'viewBox="[^"]*"', f'viewBox="{x1:.0f} {y1:.0f} {w:.0f} {h:.0f}"', svg, count=1)
    return f'<div class="fx">{svg}</div>'


def key_block(P, cid, label, steps):
    """A key statement in the main text: its figure, the statement, its point, and where the rest is."""
    c = P.claims[cid]
    d = steps.get(cid) or {}
    fig = focused_svg(P, d["diagram"], d["refs"]) if d.get("diagram") and d.get("refs") else ""
    point = c.secs.get("要点") or c.secs.get("Point") or ""
    n = len([r for r in (P.deps(cid) or []) if r in P.records])
    return (f'<div class="key" id="key-{e(cid)}">{fig}'
            f'<div class="no">文 {e(label)}　<span class="chip">{lit.CLASS_JA[lit.classify(P, c.fm)]}</span>'
            f' <code>{e(cid)}</code></div>'
            f'<div class="txt">{e(c.secs.get("文") or c.secs.get("Statement"))}</div>'
            + (f'<div class="pt">要点：{e(point)}</div>' if point else "")
            + f'<div class="go">詳しい読みと記録 {n} 件は付録 A、言っていることと実際にやったことの対応は付録 B。</div></div>')


def figure_block(P, did, refs, title=None):
    dg = P.diagrams.get(did) or {}
    fig = focused_svg(P, did, refs) if refs else (
        f'<div class="fx">{diagram_svg.svg(P, did, dg)}</div>')
    cap = title or dg.get("title") or did
    return (f'<figure class="dgb" id="dg-{e(did)}">{fig}'
            f'<figcaption class="no">図　{e(cap)}　<code>{e(did)}</code></figcaption></figure>')


def claim_href(s, cid):
    """A statement named in the text: to its place in the main text if it is read there, else to 付録 A."""
    return f"#key-{cid}" if cid in s["main"] else f"#a-{cid}"


def read_block(P, s, i, steps):
    """A section read in the order it was written: our text, the statements where they are needed, and
    the figures we have just put into words."""
    out, j = [], 0
    for it in s["read"]:
        if it.get("text"):
            out.append(prose.html(P, it["text"], set(P.claims), href=lambda i: claim_href(s, i)))
        if it.get("diagram"):
            out.append(figure_block(P, it["diagram"], list(it.get("refs") or []), it.get("title")))
        if it.get("term") and it["term"] in P.terms:
            out.append(f'<p class="pr">{prose.term_html(P, it["term"])}</p>')
        if it.get("claim") and it["claim"] in P.claims:
            j += 1
            out.append(key_block(P, it["claim"], f"{i}-{j}", steps))
    return "".join(out)


def main_text(P, pid, steps):
    pt = P.points[pid]
    out = []
    for i, s in enumerate(lit.point_sections(P, pt), 1):
        out.append(f'<h3 class="sec" id="sec-{e(s["id"])}">{i}. {e(s["title"] or s["id"])}</h3>')
        if s["read"]:
            out.append(read_block(P, s, i, steps))
        else:
            for j, cid in enumerate(s["main"], 1):
                if cid in P.claims:
                    out.append(key_block(P, cid, f"{i}-{j}", steps))
        if s["also"]:
            names = "、".join(f'<a href="#a-{e(c)}">{e((P.claims[c].secs.get("文") or c)[:22])}…</a>'
                              for c in s["also"] if c in P.claims)
            out.append(f'<p class="note">この節はほかに {len(s["also"])} 件の文で支えられている（付録 A）：{names}</p>')
    return "".join(out)


def appendix_a(P, pid, steps):
    """The map, then every statement of every section with the records behind it."""
    did = (P.cfg.get("vendor") or {}).get("map") or next(iter(P.diagrams), None)
    parts = []
    if did:
        parts.append(f'<p class="note">{e((P.diagrams[did] or {}).get("title"))}：この通読の全体。'
                     '本文は要の文だけを出しているので、つながりはここで見る。</p>'
                     f'<div class="fx" style="border:1px solid var(--line);border-radius:8px;background:#fff;padding:4px">'
                     f'{diagram_svg.svg(P, did, P.diagrams[did])}</div>')
    for i, s in enumerate(lit.point_sections(P, P.points[pid]), 1):
        parts.append(f'<h4>{i}. {e(s["title"] or s["id"])}</h4>')
        for cid in s["main"] + s["also"]:
            c = P.claims.get(cid)
            if c is None:
                continue
            recs = [r for r in (P.deps(cid) or []) if r in P.records]
            rows = "".join(
                f'<div class="rec"><b>{e((P.sources.get(P.records[r].get("src")) or {}).get("title") or P.records[r].get("src"))}</b>'
                f' <span class="note">{e(P.records[r].get("loc"))}</span>'
                + (f'　向き：<b>{e((P.schema.get("direction_labels") or {}).get(P.records[r].get("direction"), P.records[r].get("direction")))}</b>'
                   if P.records[r].get("direction") else "")
                + (f'　{e(P.records[r].get("value_text"))}' if P.records[r].get("value_text") else "")
                + (f'<br><span class="note">条件：'
                   + "、".join(f"{e(k)}={e(v)}" for k, v in (P.records[r].get("conditions") or {}).items()) + "</span>"
                   if P.records[r].get("conditions") else "")
                + f'<br><code class="note">{e(r)}</code></div>' for r in recs)
            note = c.secs.get("注") or c.secs.get("Note")
            parts.append(f'<div class="key" id="a-{e(cid)}"><div class="txt">{e(c.secs.get("文") or cid)}</div>'
                         + (f'<div class="pt">要点：{e(c.secs.get("要点") or c.secs.get("Point"))}</div>'
                            if (c.secs.get("要点") or c.secs.get("Point")) else "")
                         + (f'<p class="note">{e(note)}</p>' if note else "")
                         + rows + f'<div class="go"><a href="#key-{e(cid)}">本文へ</a>　<code>{e(cid)}</code></div></div>')
    return "".join(parts)


def role_label(P, key):
    return ((P.schema.get("role_labels") or {}).get(key) or key)


def appendix_b(P, pid):
    """What the statements say against what was actually done, by source and by record, then everything
    the reading does not say outright."""
    cids = lit.point_claims(P, pid)
    by_src = {}
    for cid in cids:
        for r in lit.correspondence(P, cid):
            by_src.setdefault(r["src"] or "—", {}).setdefault(r["record"] or "—", []).append((cid, r))
    parts = ['<p class="note">左が文の言い方、右が実際にやったこと。型は '
             '<span class="k-match">一致</span>（同じもの）・<span class="k-proxy">代理</span>（別のもので測った）・'
             '<span class="k-choice">選択</span>（文が決めていないことを実験が決めた）・'
             '<span class="k-outside">外</span>（文が引き受けていない）。</p>']
    for k, (sid, recs) in enumerate(sorted(by_src.items()), 1):
        s = P.sources.get(sid) or {}
        parts.append(f'<h4>B.{k}　{e(s.get("title") or sid)}'
                     + (f' <span class="note">{e(s.get("license"))}</span>' if s.get("license") else "") + "</h4>")
        for j, (rid, rows) in enumerate(sorted(recs.items()), 1):
            r = P.records.get(rid) or {}
            parts.append(f'<p class="note">B.{k}.{j}　{e(r.get("loc") or rid)}　<code>{e(rid)}</code>'
                         f'（{e("・".join(sorted({c for c, _ in rows})))}）</p>')
            parts.append('<table class="corr"><tr><th>言っていること</th><th>実際にやったこと</th><th>型</th><th></th></tr>'
                         + "".join(f'<tr><td>{e(role_label(P, row["says"]))}</td><td>{e(row["did"])}</td>'
                                   f'<td class="k k-{row["kind"]}">{lit.ROW_JA.get(row["kind"], row["kind"])}</td>'
                                   f'<td class="note">{e(row["note"])}</td></tr>' for _, row in rows)
                         + "</table>")
    out = lit.outside_rows(P, cids)
    groups = {}
    for row in out:
        groups.setdefault(row["kind"], []).append(row)
    parts.append('<h4>この通読で言い切れていないこと</h4>'
                 f'<p class="note">一致でない行を全部ここに集めた（{len(out)} 行）。'
                 'まとめを読んだ人が最初に疑うことが、先にここに並んでいる。</p>')
    for kind in KIND_ORDER:
        rows = groups.get(kind) or []
        if not rows:
            continue
        seen = {}
        for row in rows:
            k = (row["says"], row["did"])
            seen.setdefault(k, []).append(row)
        lis = [f'<li>{e(role_label(P, k[0]))} → {e(k[1])}'
               + (f' <span class="note">×{len(v)}</span>' if len(v) > 1 else "")
               + f' <span class="note">{e(v[0]["note"])} <code>{e(v[0]["claim"])}</code>'
               + (f' ほか {len({x["claim"] for x in v}) - 1} 文' if len({x["claim"] for x in v}) > 1 else "")
               + "</span></li>" for k, v in seen.items()]
        parts.append(f'<p><b class="k-{kind}">{lit.ROW_JA[kind]}</b>（{len(lis)} 種）</p><ul>{"".join(lis)}</ul>')
    return "".join(parts)


REL_COLOR = {"同じデータ": "#b02020", "食い違い": "#d97706", "関係": "#1f5f8b", "同じものを見ている": "#c9ced4"}


def source_edges(P, srcs):
    """How the sources relate: the same data reported twice, a stated relation between works, records
    that contradict each other, and sources that simply look at the same thing."""
    out = []
    for rid, r in P.records.items():
        o = P.records.get(r.get("same_data_as") or "")
        if o is not None and r.get("src") != o.get("src"):
            out.append((r["src"], o["src"], "同じデータ", rid))
    for rel in P.relations or []:
        if isinstance(rel, dict) and rel.get("from") in srcs and rel.get("to") in srcs:
            out.append((rel["from"], rel["to"], "関係", rel.get("type", "")))
    for c in lit.conflicts(P):
        if c["kind"] != "direction":
            continue
        ss = sorted({P.records[i].get("src") for i in c["records"]} - {None})
        for a in range(len(ss)):
            for b in range(a + 1, len(ss)):
                out.append((ss[a], ss[b], "食い違い", str(c["key"])))
    sub = P.schema["subject"]
    by_item = {}
    for r in P.records.values():
        it = (r.get("about") or {}).get(sub)
        if it and r.get("src") in srcs:
            by_item.setdefault(it, set()).add(r["src"])
    pairs = {}
    for it, ss in by_item.items():
        ss = sorted(ss)
        for a in range(len(ss)):
            for b in range(a + 1, len(ss)):
                pairs.setdefault((ss[a], ss[b]), []).append(it)
    for (a, b), items in pairs.items():
        out.append((a, b, "同じものを見ている", "、".join(items[:3])))
    return [o for o in out if o[0] in srcs and o[1] in srcs and o[0] != o[1]]


def appendix_c(P, pid):
    """A figure of the sources themselves: who repeats whom, who contradicts whom, who looks at the same
    thing. The map of the pathway says nothing about this; a survey lives or dies on it."""
    cids = lit.point_claims(P, pid)
    srcs = []
    for cid in cids:
        for rid in P.deps(cid) or []:
            s = (P.records.get(rid) or {}).get("src")
            if s and s not in srcs:
                srcs.append(s)
    if len(srcs) < 2:
        return '<p class="note">この通読が使った資料は一つなので、関係の図はない。</p>'
    edges = source_edges(P, set(srcs))
    n = len(srcs)
    rx, ry = max(150, 30 * n), max(70, 16 * n)      # a flat ellipse: few sources should not fill the page
    cx, cy = rx + 170, ry + 60
    pos = {s: (cx + rx * math.cos(2 * math.pi * i / n - math.pi / 2),
               cy + ry * math.sin(2 * math.pi * i / n - math.pi / 2)) for i, s in enumerate(srcs)}
    parts = [f'<svg viewBox="0 0 {2 * (rx + 170):.0f} {2 * (ry + 60):.0f}" role="img" aria-label="資料どうしの関係">']
    for a, b, kind, why in edges:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        w = 2.4 if kind != "同じものを見ている" else 1
        dash = ' stroke-dasharray="4 4"' if kind == "同じものを見ている" else ""
        parts.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="{REL_COLOR[kind]}" '
                     f'stroke-width="{w}"{dash}><title>{e(kind)}：{e(why)}</title></line>')
    for s in srcs:
        x, y = pos[s]
        c = P.sources.get(s) or {}
        lab = (c.get("authors") or [s])[0]
        lab = str(lab).split(",")[0] + (f" {c.get('year')}" if c.get("year") else "")
        parts.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="7" fill="#fff" stroke="#1f5f8b" stroke-width="2">'
                     f'<title>{e(c.get("title") or s)}</title></circle>'
                     f'<text x="{x:.0f}" y="{y - 12:.0f}" text-anchor="middle" style="font:11px sans-serif">{e(lab)}</text>')
    parts.append("</svg>")
    lg = "".join(f'<span style="color:{v}">— {e(k)}</span>' for k, v in REL_COLOR.items())
    return (f'<div class="srcmap">{"".join(parts)}<p class="lg note">{lg}</p>'
            '<p class="note">線に触れると理由が出る。「同じデータ」が多ければ、独立した裏づけは見かけより少ない。</p></div>')


def appendix_d(P, pid):
    cids = lit.point_claims(P, pid)
    srcs = []
    for cid in cids:
        for rid in P.deps(cid) or []:
            s = (P.records.get(rid) or {}).get("src")
            if s and s not in srcs:
                srcs.append(s)
    rows = "".join(
        f'<tr><td><b>{e((P.sources.get(s) or {}).get("title") or s)}</b><br><code class="note">{e(s)}</code></td>'
        f'<td>{e((P.sources.get(s) or {}).get("license"))}</td>'
        f'<td>{e(lit.DEPTH_JA.get(P.depth(s), P.depth(s)))}</td>'
        f'<td class="note">{e((P.sources.get(s) or {}).get("terms_url"))}</td></tr>' for s in srcs)
    return (terms_html(P, pid)
            + '<h4>資料</h4><table class="corr"><tr><th>資料</th><th>利用条件</th><th>読みの深さ</th>'
              '<th>条件の出どころ</th></tr>' + rows + "</table>")


def terms_html(P, pid):
    """The words this reading explains, in full: the short form opens in the text, the long form is here."""
    pt = P.points[pid]
    text = lit.read_texts(lit.point_sections(P, pt)) + "\n" + "\n".join(str(v) for v in pt.secs.values())
    used = [t for t in P.terms if t in {m.group(1).strip() for m in lit.LINK_RE.finditer(text)}]
    if not used:
        return ""
    parts = ['<h4>用語</h4><p class="note">本文では語のところで開く。ここは同じ説明の一覧で、'
             '読んだ先と、もっと言うとどうなるかを付けてある。</p><dl class="terms">']
    for tid in used:
        t = P.terms[tid]
        srcs = [s for s in list(t.get("sources") or []) + ([t.get("src")] if t.get("src") else [])]
        where = "、".join((P.sources.get(s) or {}).get("title") or
                          ((P.sources.get((P.records.get(s) or {}).get("src")) or {}).get("title") or s)
                          for s in srcs)
        parts.append(f'<dt id="d-{e(tid)}">{e(t.get("title") or tid)}</dt>'
                     f'<dd>{e(t.secs.get("説明") or "")}</dd>'
                     + (f'<dd class="more">{e(t.secs.get("もっと言うと"))}</dd>'
                        if t.secs.get("もっと言うと") else "")
                     + (f'<dd class="note">読んだ先：{e(where)}</dd>' if where else ""))
    return "".join(parts) + "</dl>"


def body(P, pid):
    pt = P.points[pid]
    steps = walk_html.walk_data(P)
    mains = {c for s in lit.point_sections(P, pt) for c in s["main"]}
    head, _says = walk_html.point_head(
        P, pid, href=lambda i: f"#key-{i}" if i in mains else f"#a-{i}")
    cids = lit.point_claims(P, pid)
    return (f"<style>{CSS}</style><div class=\"rdr\">" + head
            + main_text(P, pid, steps)
            + f'<details class="app" id="app-a"><summary>付録 A　全体の地図と、詳しい読み</summary>{appendix_a(P, pid, steps)}</details>'
            + f'<details class="app" id="app-b"><summary>付録 B　言っていること と 実際にやったこと'
              f'（{len(lit.outside_rows(P, cids))} 行が一致でない）</summary>{appendix_b(P, pid)}</details>'
            + f'<details class="app" id="app-c"><summary>付録 C　資料どうしの関係</summary>{appendix_c(P, pid)}</details>'
            + f'<details class="app" id="app-d"><summary>付録 D　資料と利用条件</summary>{appendix_d(P, pid)}</details>'
            + "</div>")


def build(P, out):
    import atlas_html
    out.mkdir(parents=True, exist_ok=True)
    title = (P.cfg.get("project") or {}).get("title") or "literature-harness"
    pages = []
    for pid, pt in P.points.items():
        f = out / f"point-{pid}.html"
        f.write_text(atlas_html.page((pt.secs.get("言いたいこと") or pid)[:40], body(P, pid), title), encoding="utf-8")
        pages.append(f)
    return pages
