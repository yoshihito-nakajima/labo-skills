# -*- coding: utf-8 -*-
"""The reading page of a route: the statements of the project in the order a reader should meet them,
with the glue that carries one to the next. Glue states no new fact — it names statements by id and the
check flags a number in it that no cited statement carries. Each statement shows its class, what it
rests on (folded: records with source, locator, conditions and direction) and whether the reader should
reread it because a record changed. Built from the project; nothing is fetched."""
import html as H
import re

import atlas_html
import diagram_svg
import lit
import prose

e = atlas_html.e

CSS = """
.rd{max-width:760px;margin:0 auto}
.rd h2{font-size:20px;margin:34px 0 10px;border-bottom:1px solid var(--line);padding-bottom:6px}
.rd .glue{font-family:"Noto Serif JP","Hiragino Mincho ProN","Yu Mincho",serif;font-size:16.5px;line-height:2;margin:12px 0}
.rd .glue.after{color:#333}
.st{background:#fff;border:1px solid var(--line);border-left:3px solid var(--acc);border-radius:6px;padding:10px 14px;margin:12px 0}
.st .txt{font-size:15.5px;line-height:1.85}
.st .meta{margin-top:6px}
.st.gap{border-left-color:#8a6d00;background:#fffdf5}
.st.stale{border-left-color:var(--bad)}
.st details{margin-top:6px}.st details summary{cursor:pointer;color:var(--mute);font-size:13px}
.st .rec{border-top:1px dotted var(--line);padding:5px 0;font-size:13px}
.rdtoc{background:#fff;border:1px solid var(--line);border-radius:8px;padding:10px 16px}
.rdtoc ol{margin:4px 0;padding-left:20px}.rdtoc a{color:var(--acc);text-decoration:none}
.rd figure.dg{margin:10px 0;border:1px solid var(--line);border-radius:8px;background:#fff;padding:6px;overflow:auto}
.rd figure.dg svg{max-width:100%;height:auto}
.rd .miss{color:var(--bad)}
@media (max-width:600px){.rd .glue{font-size:15.5px;line-height:1.9}}
""" + prose.CSS

LINK = re.compile(r"\[\[([^\]]+)\]\]")   # [[id]] or [[id|書き方]]


def inline(P, text, known):
    """Escaped text in which [[id]] became a link to that statement, or a term that opens where it
    stands; an id we do not have is marked."""
    def sub(m):
        i, shown = m.group(1).split("|")[0].strip(), (m.group(1).split("|") + [""])[1].strip()
        if i in P.terms:
            return prose.term_html(P, i, shown or None)
        return (f'<a href="#{e(i)}">{e(shown or short(P, i))}</a>' if i in known
                else f'<span class="miss">[[{e(i)}]]</span>')
    return LINK.sub(sub, e(str(text or "")))


def glue_html(P, text, known):
    """Glue as paragraphs; [[id]] becomes a link to the statement or opens a term."""
    return "".join(f"<p>{inline(P, para, known)}</p>"
                   for para in re.split(r"\n{2,}", str(text or "")) if para.strip())


def short(P, cid):
    c = P.claims.get(cid)
    t = (c.secs.get("文") or c.secs.get("Statement") or cid) if c else cid
    return (t[:24] + "…") if len(t) > 25 else t


def rec_html(P, rid):
    r = P.records.get(rid)
    if r is None:
        return f'<div class="rec miss">{e(rid)} は記録にない</div>'
    s = P.sources.get(r.get("src")) or {}
    about = "、".join(f"{k}={v}" for k, v in (r.get("about") or {}).items())
    cond = "、".join(f"{k}={v}" for k, v in (r.get("conditions") or {}).items())
    val = r.get("value_text") or (f'{r.get("value")} {r.get("unit") or ""}' if r.get("value") is not None else "")
    return (f'<div class="rec"><b>{e(s.get("title") or r.get("src"))}</b> <span class="note">{e(r.get("loc"))}</span>'
            + (f'<br>向き：<b>{e(P.schema.get("direction_labels", {}).get(r.get("direction"), r.get("direction")))}</b>'
               if r.get("direction") else "")
            + (f'　{e(val)}' if val else "")
            + (f'<br><span class="note">{e(about)}</span>' if about else "")
            + (f'<br><span class="note">条件：{e(cond)}</span>' if cond else "")
            + f'<br><code class="note">{e(rid)}</code></div>')


def claim_html(P, cid, stale, known=None):
    known = set(P.claims) if known is None else known
    c = P.claims.get(cid)
    if c is None:
        return f'<div class="st miss">{e(cid)} は見つからない</div>'
    k = lit.classify(P, c.fm)
    deps = [d for d in (P.deps(cid) or []) if d in P.records]
    note = c.secs.get("注") or c.secs.get("Note")
    scope = "、".join(f"{kk}={vv if not isinstance(vv, list) else '・'.join(map(str, vv))}"
                     for kk, vv in (c.get("scope") or {}).items())
    cls = "st gap" if c.kind == "gap" else ("st stale" if stale else "st")
    body = [f'<div class="{cls}" id="{e(cid)}" data-comment-label="{e(cid)}">',
            f'<div class="txt">{inline(P, c.secs.get("文") or c.secs.get("Statement"), known)}</div>',
            f'<div class="meta note"><span class="chip">{lit.CLASS_JA[k]}</span>',
            f' <code>{e(cid)}</code>' + (f'　範囲：{e(scope)}' if scope else "")]
    if stale:
        body.append(' <span class="chip open">読み直し（引いた記録が変わった）</span>')
    body.append("</div>")
    if note:
        body.append(f'<p class="note">{inline(P, note, known)}</p>')
    if c.kind == "gap":
        for sid in c.get("searches", []) or []:
            s = P.searches.get(sid) or {}
            ids = lit.read_ids(P, s) or []
            body.append(f'<div class="rec"><b>{e(s.get("database"))}</b>「{e(s.get("query") or s.get("seed"))}」'
                        f'<br><span class="note">{e(s.get("date"))}、{len(ids)} 件を全件選別</span></div>')
    elif deps:
        body.append(f'<details><summary>支える記録 {len(deps)} 件</summary>'
                    + "".join(rec_html(P, r) for r in deps) + "</details>")
    body.append("</div>")
    return "".join(body)


def stale_ids(P, route):
    """Statements a section was written against that have since changed."""
    out = set()
    for sec in (P.routes.get(route) or {}).get("sections") or []:
        an = (P.anchors or {}).get(f"{route}/{sec.get('id')}") or {}
        for cid in sec.get("items") or []:
            if an.get(cid) and P.fingerprint(cid) and an[cid] != P.fingerprint(cid):
                out.add(cid)
    return out


def body(P, route):
    rt = P.routes.get(route) or {}
    known = set(P.claims)
    stale = stale_ids(P, route)
    secs = [s for s in rt.get("sections") or [] if isinstance(s, dict)]
    toc = "".join(f'<li><a href="#sec-{e(s.get("id"))}">{e(s.get("title") or s.get("id"))}</a></li>' for s in secs)
    out = [f'<style>{CSS}</style><div class="rd">',
           f'<h2 style="border:0;margin-top:8px">{e(rt.get("title") or route)}</h2>']
    if rt.get("intro"):
        out.append(f'<div class="glue">{glue_html(P, rt["intro"], known)}</div>')
    out.append(f'<div class="rdtoc note">この文章の並び<ol>{toc}</ol>'
               '文の下の「支える記録」を開くと、その文が何に支えられているかが出る。'
               'つなぎの文は新しい事実を言わない決まりで、引いた文にない数値があれば検査が知らせる。</div>')
    for s in secs:
        sid = s.get("id")
        out.append(f'<h2 id="sec-{e(sid)}">{e(s.get("title") or sid)}</h2>')
        if s.get("lead"):
            out.append(f'<div class="glue">{glue_html(P, s["lead"], known)}</div>')
        if s.get("diagram") and s["diagram"] in P.diagrams:
            dg = P.diagrams[s["diagram"]]
            out.append(f'<figure class="dg">{diagram_svg.svg(P, s["diagram"], dg)}'
                       f'<figcaption class="note">{e(dg.get("title"))}'
                       f'（<a href="diagrams.html#dg-{e(s["diagram"])}">図のページで見る</a>）</figcaption></figure>')
        for cid in s.get("items") or []:
            if cid in P.claims:
                out.append(claim_html(P, cid, cid in stale, known))
        if s.get("after"):
            out.append(f'<div class="glue after">{glue_html(P, s["after"], known)}</div>')
    left = [c for c, v in P.claims.items() if v.kind == "claim"
            and c not in {i for s in secs for i in (s.get("items") or [])}]
    if left:
        out.append(f'<p class="note">この文章にまだ置いていないまとめの文が {len(left)} 件ある'
                   f'（<a href="survey.html#claims">一覧</a>）。</p>')
    out.append("</div>")
    return "".join(out)


def build(P, out, route=None):
    """One page per route (or the named one). Returns the paths written."""
    names = [route] if route else list(P.routes)
    pages = []
    for name in names:
        if name not in P.routes:
            continue
        f = out / f"read-{name}.html"
        title = (P.cfg.get("project") or {}).get("title") or "literature-harness"
        f.write_text(atlas_html.page((P.routes[name] or {}).get("title") or name, body(P, name), title),
                     encoding="utf-8")
        pages.append(f)
    return pages
