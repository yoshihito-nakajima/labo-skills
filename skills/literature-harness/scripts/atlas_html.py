# -*- coding: utf-8 -*-
"""Local Japanese pages for a literature-harness project: the survey page (items, marks, item table,
summary and gap statements, relations, reading queue, searches), the atlas when the project has classes
(overview map, then one folded section per class: targets, pathway, compounds, markers, summaries), the
record list, sources and terms, and the check report. Images come from the local cache; nothing is
fetched."""
import html as H
import json
import shutil
from pathlib import Path

import lit

try:   # the reader comment layer shared with method-harness and writing-harness
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
    from labo_tools.reading_page import comment_script as _comment_script
except Exception:   # noqa: BLE001  pages work without it
    _comment_script = None

CSS = """
:root{--ink:#1d232a;--mute:#5b6673;--line:#d9dee4;--bg:#fbfbfa;--acc:#1f5f8b;--warn:#a1540b;--bad:#a12a2a}
*{box-sizing:border-box}body{margin:0;font:15px/1.65 -apple-system,"Hiragino Sans","Noto Sans JP",sans-serif;color:var(--ink);background:var(--bg)}
header{padding:14px 20px;border-bottom:1px solid var(--line);background:#fff;position:sticky;top:0;z-index:5}
header h1{font-size:18px;margin:0 0 4px}nav a{margin-right:14px;color:var(--acc);text-decoration:none;font-size:14px}
main{max-width:1180px;margin:0 auto;padding:16px 20px 60px}
details.sec{background:#fff;border:1px solid var(--line);border-radius:8px;margin:14px 0;padding:0 16px}
details.sec>summary{cursor:pointer;padding:12px 0;font-size:17px;font-weight:600;list-style:none}
details.sec>summary::-webkit-details-marker{display:none}details.sec>summary:before{content:"▸ ";color:var(--mute)}
details.sec[open]>summary:before{content:"▾ "}
h3{font-size:15px;margin:18px 0 6px;border-left:3px solid var(--acc);padding-left:8px}
.note{color:var(--mute);font-size:13px}.chip{display:inline-block;font-size:12px;padding:0 7px;border-radius:9px;border:1px solid var(--line);margin-left:6px;color:var(--mute)}
.chip.inf{border-color:#c9a227;color:#8a6d00}.chip.hand{border-style:dashed;border-color:#8a6d00;color:#8a6d00}.chip.open{border-color:var(--bad);color:var(--bad)}.chip.ok{border-color:#2e7d32;color:#2e7d32}
.scroll{overflow-x:auto}table{border-collapse:collapse;font-size:13.5px;margin:4px 0 8px}
th,td{border-bottom:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}th{font-weight:600;background:#f3f5f7}th.sort{cursor:pointer;white-space:nowrap}ul.hits{text-align:left;min-width:320px;max-width:560px;margin:4px 0;padding-left:18px;font-size:12.5px}td.item{min-width:220px;max-width:520px}td.item code{color:var(--mute)}td.item ul.hits{min-width:0}
td.p{text-align:center;font-variant-numeric:tabular-nums;min-width:54px}
.fig{display:flex;flex-wrap:wrap;gap:12px}.fig figure{margin:0;width:200px}.fig img{width:200px;height:200px;object-fit:cover;border-radius:4px;border:1px solid var(--line)}
figcaption{font-size:12px;color:var(--mute);line-height:1.4}
.pw img{max-width:100%;border:1px solid var(--line);border-radius:4px;background:#fff}
.mol svg{width:150px;height:110px}
svg.map{width:100%;height:auto;background:#fff;border:1px solid var(--line);border-radius:8px}
svg.map a:hover rect{stroke:var(--acc);stroke-width:2}
.warn{color:var(--warn)}.bad{color:var(--bad)}code{font-size:12.5px}
@media (max-width:600px){main{padding:10px}details.sec{padding:0 10px}.fig figure{width:150px}.fig img{width:150px;height:150px}}
"""

OPEN_JS = """<script>
function openTarget(){var id=decodeURIComponent(location.hash.slice(1));if(!id)return;var el=document.getElementById(id);
if(el&&el.tagName==='DETAILS'){el.open=true;el.scrollIntoView();}}
window.addEventListener('hashchange',openTarget);openTarget();
function setAll(v){document.querySelectorAll('details.sec').forEach(function(d){d.open=v;});}
</script>"""
NAV_ATLAS = [("index.html", "図鑑"), ("survey.html", "調べ"), ("records.html", "記録"),
             ("sources.html", "資料と利用条件"), ("checks.html", "検査")]
NAV_SURVEY = [("index.html", "調べ"), ("records.html", "記録"), ("sources.html", "資料と利用条件"), ("checks.html", "検査")]
NAV = NAV_ATLAS


def e(s):
    return H.escape("" if s is None else str(s))


EXTRA_NAV = []


def page(title, body, project_title, nav=None):
    nav = "".join(f'<a href="{h}">{t}</a>' for h, t in (nav or NAV) + EXTRA_NAV)
    comments = _comment_script("ja") if _comment_script else ""
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>{CSS}</style></head>'
            f'<body><header><h1>{e(project_title)}</h1><nav>{nav}</nav></header><main>{body}</main>{OPEN_JS}{comments}</body></html>')


def ink(p):
    return "#ffffff" if p is not None and float(p) >= 7.6 else "#1d232a"


def heat(p):
    if p is None:
        return "#f3f5f7"
    t = max(0.0, min(1.0, (float(p) - 5.0) / 5.0))   # pChEMBL 5 → light, 10 → dark
    r, g, b = int(239 - t * 208), int(246 - t * 151), int(251 - t * 112)
    return f"rgb({r},{g},{b})"


def legend():
    cells = "".join(f'<span style="display:inline-block;width:34px;text-align:center;background:{heat(v)};color:{ink(v)}">{v}</span>'
                    for v in (5, 6, 7, 8, 9, 10))
    return f'<p class="note">色の目安（pChEMBL）：{cells}　（6 ≈ 1 µM、9 ≈ 1 nM）</p>'


def mol_svg(smiles):
    if not smiles:
        return ""
    try:
        from rdkit import Chem
        from rdkit.Chem.Draw import rdMolDraw2D
    except ImportError:
        return f"<code>{e(smiles)}</code>"
    m = Chem.MolFromSmiles(smiles)
    if m is None:
        return f"<code>{e(smiles)}</code>"
    d = rdMolDraw2D.MolDraw2DSVG(300, 220)
    d.drawOptions().clearBackground = False
    d.DrawMolecule(m)
    d.FinishDrawing()
    svg = d.GetDrawingText()
    return svg[svg.find("<svg"):]


class Assets:
    def __init__(self, P, out):
        self.out = out / "assets"
        self.out.mkdir(parents=True, exist_ok=True)
        cache = P.path("cache", "cache")
        idx = cache / "index.json"
        self.cache = cache
        self.index = json.loads(idx.read_text()) if idx.exists() else {}

    def local(self, url, name):
        ent = self.index.get(url)
        if not ent or not (self.cache / ent["file"]).exists():
            return None
        dst, src = self.out / name, self.cache / ent["file"]
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            shutil.copyfile(src, dst)
        return f"assets/{name}"


def by_kind(P, kind):
    return [r for r in P.records.values() if r.get("kind") == kind]


def rec_index(P):
    idx = {}
    for r in P.records.values():
        a = r.get("about") or {}
        idx[(r.get("kind"), a.get("target") or a.get("intervention"))] = r
    return idx


def overview_svg(P):
    mp = P.map or {}
    nodes, edges, bands = mp.get("nodes") or {}, mp.get("edges") or [], mp.get("bands") or []
    titles = {c["id"]: c.get("short") or c.get("title") for c in P.classes or [] if isinstance(c, dict)}
    pw_names = {}
    for r in by_kind(P, "pathways"):
        for pw in r.get("value") or []:
            pw_names[pw["id"]] = pw["name"]
    W, Hh, cw, ch = mp.get("width", 1000), mp.get("height", 640), 128, 34
    out = [f'<svg class="map" viewBox="0 0 {W} {Hh}" role="img" aria-label="分類の位置の概観図">',
           '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
           '<path d="M0,0L10,5L0,10z" fill="#7b8794"/></marker></defs>']
    for b in bands:
        out.append(f'<rect x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" rx="10" fill="{b.get("fill", "#f4f6f8")}"/>'
                   f'<text x="{b["x"] + 10}" y="{b["y"] + 18}" font-size="13" fill="#5b6673">{e(b["label"])}</text>')
    for ed in edges:
        a, b = nodes.get(ed["from"]), nodes.get(ed["to"])
        if not a or not b:
            continue
        x1, y1, x2, y2 = a[0], a[1], b[0], b[1]
        if abs(y2 - y1) > abs(x2 - x1):
            y1 += ch / 2 if y2 > y1 else -ch / 2
            y2 += -ch / 2 - 2 if y2 > y1 else ch / 2 + 2
        else:
            x1 += cw / 2 if x2 > x1 else -cw / 2
            x2 += -cw / 2 - 2 if x2 > x1 else cw / 2 + 2
        tip = f'{ed.get("label", "")}（根拠: Reactome {ed["basis"]} {pw_names.get(ed["basis"], "")}）'
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#7b8794" stroke-width="1.6" '
                   f'{'marker-end="url(#ar)"' if ed.get("arrow", True) else 'stroke-dasharray="5 4"'}><title>{e(tip)}</title></line>')
    for nid, (x, y) in nodes.items():
        label = titles.get(nid) or (mp.get("labels") or {}).get(nid, nid)
        ext = str(nid).startswith("ext-")
        dash = 'stroke-dasharray="4 3"' if ext else ""
        fill, stroke = ("#ffffff", "#b8c0c8") if ext else ("#e7f0f7", "#1f5f8b")
        box = (f'<rect x="{x - cw / 2}" y="{y - ch / 2}" width="{cw}" height="{ch}" rx="6" '
               f'fill="{fill}" stroke="{stroke}" {dash}/>'
               f'<text x="{x}" y="{y + 5}" font-size="13" text-anchor="middle" fill="#1d232a">{e(label)}</text>')
        out.append(box if ext else f'<a href="#cls-{e(nid)}">{box}</a>')
    out.append("</svg>")
    return "".join(out)


def class_section(P, cls, A, idx, markers, claims):
    cid, members = cls["id"], cls.get("members") or []
    parts = [f'<details class="sec" id="cls-{e(cid)}"><summary>{e(cls.get("title"))}'
             f'<span class="chip">{e(", ".join(members))}</span></summary>']
    if cls.get("note"):
        parts.append(f'<p class="note">標的の範囲：{e(cls["note"])}（この図鑑の選び方）</p>')
    # targets
    rows, figs = [], []
    for g in members:
        up, hpa = idx.get(("protein", g)), idx.get(("location", g))
        acc = ((up or {}).get("value") or {}).get("accession")
        name = ((up or {}).get("value") or {}).get("name")
        loc = (hpa or {}).get("value") or {}
        rows.append(f'<tr><td><b>{e(g)}</b></td><td>{e(name)}<br><span class="note">UniProt {e(acc)}</span></td>'
                    f'<td>{e("、".join(loc.get("main") or []))}'
                    f'{"<br><span class=note>副: " + e("、".join(loc.get("additional") or [])) + "</span>" if loc.get("additional") else ""}</td></tr>')
        img = loc.get("image")
        if img and img.get("cached"):
            src = A.local(img["url"], f"hpa-{g}.jpg")
            if src:
                figs.append(f'<figure><a href="{src}"><img loading="lazy" src="{src}" alt="{e(g)} の免疫蛍光"></a>'
                            f'<figcaption>{e(g)}（緑）・HPA の信頼度 {e(img.get("reliability"))}<br>'
                            f'HPA v{e(img.get("hpa_version"))}, CC BY 4.0</figcaption></figure>')
    parts.append('<h3>標的と細胞内の局在</h3><div class="scroll"><table><tr><th>遺伝子</th><th>蛋白（UniProt）</th>'
                 '<th>局在（HPA の主な局在）</th></tr>' + "".join(rows) + "</table></div>")
    if figs:
        parts.append('<p class="note">HPA が代表に選んだ免疫蛍光の画像。蛋白の全体を染めたもので、リン酸化型ではない。'
                     '画像を押すと拡大。</p><div class="fig">' + "".join(figs) + "</div>")
    # pathway
    dg = next((r for r in by_kind(P, "diagram") if (r.get("about") or {}).get("class") == cid), None)
    counts = {}
    for g in members:
        for pw in (idx.get(("pathways", g)) or {}).get("value") or []:
            counts.setdefault((pw["id"], pw["name"]), set()).add(g)
    top = sorted(counts.items(), key=lambda kv: (-len(kv[1]), kv[0][1]))[:8]
    parts.append("<h3>経路の中の位置</h3>")
    if dg and dg.get("value", {}).get("url"):
        src = A.local(dg["value"]["url"], f"reactome-{cid}.png")
        if src:
            v = dg["value"]
            parts.append(f'<div class="pw"><a href="{src}"><img loading="lazy" src="{src}" alt="Reactome {e(v["name"])}"></a></div>'
                         f'<p class="note">Reactome「{e(v["name"])}」（{e(v["id"])}）の経路図。強調は {e(", ".join(v.get("flags") or []))}。'
                         f'Reactome, CC BY 4.0、改変なし。Reactome は小さな経路を親の図の中に描くので、図は親の図全体で、選んだ経路の部分が強調される。'
                         f'縮小では細部が読めないので、図を押して原寸で見る。</p>')
    reason = (cls.get("pathway") or {}).get("reason")
    if dg is None and reason:
        parts.append(f'<p class="note">経路図なし：{e(reason)}。</p>')
    elif dg is not None and reason:
        parts.append(f'<p class="note">この経路を選んだ理由：{e(reason)}（この図鑑の判断）。</p>')
    if top:
        parts.append('<div class="scroll"><table><tr><th>Reactome の経路（最下層）</th><th>含まれる標的</th></tr>' +
                     "".join(f'<tr><td>{e(n)} <span class="note">{e(i)}</span></td><td>{e(", ".join(sorted(gs)))}</td></tr>'
                             for (i, n), gs in top) + "</table></div>")
    # compounds
    cpds = [r for r in by_kind(P, "compound") if (r.get("about") or {}).get("class") == cid]
    seen_in = {}
    for r in by_kind(P, "compound"):
        seen_in.setdefault(r["about"]["intervention"], []).append(r["about"]["class"])
    short = {c["id"]: c.get("short") or c.get("title") for c in P.classes or [] if isinstance(c, dict)}
    if cpds:
        head = "".join(f"<th>{e(g)}</th>" for g in members)
        def others(m):
            o = [short.get(x, x) for x in seen_in.get(m, []) if x != cid]
            return (f'<br><span class="chip open">ほかの {len(o)} 分類にも出る</span><br><span class="note">{e("、".join(o))}</span>'
                    if o else "")
        body = []
        for c in cpds:
            m, v = c["about"]["intervention"], c.get("value") or {}
            cells = []
            for g in members:
                pr = P.records.get(f"pot-{m}-{g}")
                if pr:
                    cells.append(f'<td class="p" style="background:{heat(pr["value"])};color:{ink(pr["value"])}" title="中央値 {pr["value"]}、'
                                 f'範囲 {pr["range"][0]}–{pr["range"][1]}、値 {pr["n_values"]} 件、文献 {pr["n_docs"]} 件">'
                                 f'{pr["value"]:.1f}<br><span style="font-size:12px">{pr["n_docs"]}報</span></td>')
                else:
                    cells.append('<td class="p note">—</td>')
            phase = v.get("max_phase")
            body.append(f'<tr><td class="mol">{mol_svg(v.get("smiles"))}</td><td><b>{e(v.get("name") or m)}</b><br>'
                        f'<span class="note">{e(m)}<br>開発段階 {e(phase if phase is not None else "—")}<br>'
                        f'選んだ理由：{e(c.get("selected_by"))}</span>{others(m)}</td>{"".join(cells)}</tr>')
        parts.append('<h3>化合物と効力</h3><p class="note">数字は ChEMBL の pChEMBL（IC50・Ki・Kd などを −log₁₀ M にした値）の'
                     '中央値で、下は報告した文献の数。色が濃いほど強い。ChEMBL が原著から抜き出した値で、原著とは照合していない。'
                     '「—」は記録なし（効かないという意味ではない）。</p>' + legend() + '<div class="scroll"><table><tr><th>構造</th><th>化合物</th>'
                     + head + "</tr>" + "".join(body) + "</table></div>")
    # markers
    ms = [m for m in markers if m.get("class") == cid]
    if ms:
        parts.append("<h3>染色で見る目印</h3>")
        for m in ms:
            st = m.get("status", "stated")
            chip = '<span class="chip open">未確認</span>' if st == "open" else '<span class="chip inf">推論</span>'
            steps = []
            for rid in m.get("chain") or []:
                r = P.records.get(rid)
                if r is None:
                    steps.append(f'<li class="bad">{e(rid)}：記録がない</li>'); continue
                if r.get("kind") == "modification":
                    v = r.get("value") or {}
                    ok = v.get("by_found")
                    steps.append(f'<li>{e(r["about"].get("readout"))}：UniProt「{e(v.get("description"))}」'
                                 f'<span class="chip {"ok" if ok else "open"}">{"注釈に酵素名あり" if ok else "注釈に酵素名なし"}</span>'
                                 f' <span class="note">{e(r.get("loc"))}</span></li>')
                elif r.get("kind") == "protein":
                    steps.append(f'<li>{e(r["about"].get("target"))} の機能（UniProt）：<span class="note">{e(r.get("function"))}</span></li>')
                else:
                    steps.append(f'<li>{e(rid)}</li>')
            figs = []
            for s in m.get("sites") or []:
                hp = P.records.get(f'hpa-{s["protein"]}')
                img = ((hp or {}).get("value") or {}).get("image")
                if img and img.get("cached"):
                    src = A.local(img["url"], f'hpa-{s["protein"]}.jpg')
                    if src and src not in "".join(figs):
                        figs.append(f'<figure><a href="{src}"><img loading="lazy" src="{src}" alt="{e(s["protein"])}"></a>'
                                    f'<figcaption>{e(s["protein"])}（全蛋白）・{e(", ".join(hp["value"].get("main") or []))}・'
                                    f'信頼度 {e(img.get("reliability"))}<br>HPA, CC BY 4.0</figcaption></figure>')
            parts.append(f'<p><b>{e(m.get("stain"))}</b>{chip}<span class="chip">{e(P.direction_ja(m.get("direction")))}</span><br>'
                         f'{e(m.get("readout"))}</p><ul>{"".join(steps)}</ul>'
                         + (f'<p class="note">{e(m["note"])}</p>' if m.get("note") else "")
                         + (f'<div class="fig">{"".join(figs)}</div>' if figs else ""))
        parts.append('<p class="note">「推論」は、データベースの注釈（修飾部位を誰がリン酸化するか、酵素の機能）から'
                     '組み立てた期待で、実験の記録ではない。文献の記録で確かめるまで、まとめの文には使わない。</p>')
    cl = [c for c in claims.values() if c.get("class") == cid]
    if cl:
        parts.append("<h3>まとめの文</h3>")
        for c in cl:
            parts.append(f'<p>{e(c.secs.get("文"))}<span class="chip">{lit.CLASS_JA[lit.classify(P, c.fm)]}</span></p>'
                         f'<p class="note">支える記録：{e(", ".join(c.get("supports", [])))}</p>')
    parts.append("</details>")
    return "".join(parts)


def build(P, out, route=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    A = Assets(P, out)
    title = (P.cfg.get("project") or {}).get("title") or "literature-harness"
    idx = rec_index(P)
    markers = [m for m in P.markers or [] if isinstance(m, dict)]
    classes = [c for c in P.classes or [] if isinstance(c, dict)]
    if route and route in P.routes:
        order = [it for s in P.routes[route].get("sections") or [] for it in s.get("items") or []]
        classes = [c for c in classes if c["id"] in order]
    intro = (P.cfg.get("project") or {}).get("intro", "")
    skipped = [c for c in classes if c.get("scope") == "undefined"]
    body = [f'<p>{e(intro)}</p>' if intro else "",
            "<h2>概観図</h2>", overview_svg(P),
            '<p class="note">箱は分類（押すとその節へ）、点線の箱は分類の外のもの。矢印は、両端の標的がともに含まれる'
            'Reactome の経路を根拠にした大まかな向き。点線は向きのない「同じ経路で一緒に働く」関係。線に触れると根拠の経路が出る。この概観図はこの図鑑で描いたもの'
            '（Reactome の図ではない）。</p>']
    toc = []
    for c in classes:
        if c.get("scope") == "undefined":
            continue
        st = "、".join(m.get("stain", "") for m in markers if m.get("class") == c["id"])
        toc.append(f'<tr><td><a href="#cls-{e(c["id"])}">{e(c.get("title"))}</a></td><td>{e(", ".join(c.get("members") or []))}</td>'
                   f'<td>{e(st)}</td></tr>')
    body.append('<h2>分類の一覧</h2><div class="scroll"><table><tr><th>分類</th><th>標的</th><th>染色の目印（推論）</th></tr>'
                + "".join(toc) + "</table></div>")
    body.append('<p class="note">各分類の節は閉じてある。概観図の箱か一覧の名前を押すと開く。'
                '<button onclick="setAll(true)">すべて開く</button> <button onclick="setAll(false)">すべて閉じる</button></p>')
    body += [class_section(P, c, A, idx, markers, P.claims) for c in classes if c.get("scope") != "undefined"]
    if skipped:
        body.append('<p class="note">取り込まなかった分類：' + "、".join(f'{e(c["title"])}（{e(c.get("note"))}）' for c in skipped) + "</p>")
    import diagram_html
    import survey_html
    pages = []
    global NAV
    EXTRA_NAV[:] = ([(f"point-{p}.html", (P.points[p].secs.get("言いたいこと") or p)[:14] + "…") for p in P.points]) + \
        ([("walk.html", "通読を組む")] if P.diagrams and P.claims else []) + \
        ([(f"read-{n}.html", "読み物" if len(P.routes) == 1 else f"読み物：{n}") for n in P.routes]) + \
        ([("diagrams.html", "図")] if P.diagrams else []) + \
        ([("vendor.html", "保存")] if (P.cfg.get("vendor") or {}).get("dir") else [])
    dg_stale = out / "diagrams.html"
    if P.diagrams:
        dg_body = diagram_html.body(P, out)
    if classes:
        NAV = NAV_ATLAS
        (out / "index.html").write_text(page(title, "".join(body), title), encoding="utf-8"); pages.append(out / "index.html")
        (out / "survey.html").write_text(page("調べ", survey_html.body(P), title), encoding="utf-8")
        pages.append(out / "survey.html")
    else:
        NAV = NAV_SURVEY
        stale = out / "survey.html"
        if stale.exists():
            stale.unlink()
        (out / "index.html").write_text(page(title, survey_html.body(P), title), encoding="utf-8")
        pages.append(out / "index.html")
    if P.diagrams:
        (out / "diagrams.html").write_text(page("図", dg_body, title), encoding="utf-8")
        pages.append(out / "diagrams.html")
    elif dg_stale.exists():
        dg_stale.unlink()
    if (P.cfg.get("vendor") or {}).get("dir"):
        import vendor_html
        (out / "vendor.html").write_text(page("保存", vendor_html.body(P), title), encoding="utf-8")
        pages.append(out / "vendor.html")
    if P.routes:
        import read_html
        pages += read_html.build(P, out)
    if P.diagrams and P.claims:
        import walk_html
        pages += walk_html.build(P, out)
    # records
    rows = []
    for rid, r in sorted(P.records.items(), key=lambda kv: (P.record_file[kv[0]].name, kv[0])):
        v = r.get("value")
        if r.get("kind") == "pathways":
            v = f"{len(v or [])} 経路"
        elif isinstance(v, dict):
            v = ", ".join(f"{k}={x}" for k, x in v.items() if k not in ("image", "smiles") and x not in (None, [], ""))
        rows.append(f'<tr id="{e(rid)}"><td><code>{e(rid)}</code></td><td>{e(r.get("kind"))}</td>'
                    f'<td>{e(json.dumps(r.get("about") or {}, ensure_ascii=False))}</td><td>{e(str(v)[:160])}{" " + e(r.get("unit")) if r.get("unit") else ""}</td>'
                    f'<td>{e(r.get("src"))}<br><span class="note">{e(r.get("loc"))}</span></td>'
                    f'<td>{e(lit.EXTRACTION_JA.get(r.get("extraction")))}</td><td><code>{P.fingerprint(rid)}</code></td></tr>')
    rec = (f'<p>記録 {len(P.records)} 件。各行は一つの資料の一つの箇所から取ったもの。指紋が変わると、それを引く目印と'
           f'まとめの文に読み直しの印が出る。</p><div class="scroll"><table><tr><th>ID</th><th>種類</th><th>何について</th>'
           f'<th>値</th><th>資料と位置</th><th>取り出し方</th><th>指紋</th></tr>{"".join(rows)}</table></div>')
    (out / "records.html").write_text(page("記録", rec, title), encoding="utf-8"); pages.append(out / "records.html")
    # sources
    srows = "".join(f'<tr><td><b>{e(s.get("title"))}</b><br><code>{e(sid)}</code></td><td>{e(s.get("license"))}</td>'
                    f'<td><a href="{e(s.get("terms_url"))}">{e(s.get("terms_url"))}</a></td><td>{e(s.get("checked"))}</td>'
                    f'<td>{e(s.get("release") or s.get("edition"))}</td><td>{e(lit.DEPTH_JA.get(P.depth(sid)))}</td>'
                    f'<td>{e(s.secs.get("使い方"))}</td></tr>' for sid, s in P.sources.items())
    src = ('<p>このプロジェクトが使った資料。利用者自身の一覧と結果を除き、どれも公開されていて、利用条件を公式のページで'
           '確かめたもの。原典と取得したデータは、この Mac の中だけにある。</p><div class="scroll"><table><tr><th>資料</th>'
           f'<th>ライセンス</th><th>利用条件</th><th>確認日</th><th>版</th><th>読みの深さ</th><th>使い方</th></tr>{srows}</table></div>')
    (out / "sources.html").write_text(page("資料と利用条件", src, title), encoding="utf-8"); pages.append(out / "sources.html")
    # checks
    E = lit.check(P)
    crow = "".join(f'<tr><td class="{"bad" if x[0] == "ERR" else "warn"}">{e(x[0])}</td><td>{e(x[1])}</td><td><code>{e(x[2])}</code></td>'
                   f'<td>{e(x[3])}</td></tr>' for x in E)
    nerr = sum(1 for x in E if x[0] == "ERR")
    chk = (f'<p>エラー {nerr} 件、警告 {len(E) - nerr} 件（ページを作った時点）。</p>'
           f'<div class="scroll"><table><tr><th></th><th>符号</th><th>対象</th><th>内容</th></tr>{crow}</table></div>')
    (out / "checks.html").write_text(page("検査", chk, title), encoding="utf-8"); pages.append(out / "checks.html")
    return pages
