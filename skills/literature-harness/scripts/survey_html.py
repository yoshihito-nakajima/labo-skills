# -*- coding: utf-8 -*-
"""The survey page of a literature-harness project, for any kind of item: the items with their marks
(a switch shows only the marked ones), the item × measure table, summary and gap statements, relations
between works, the reading queue and the search ledger. Built from the records; nothing is fetched."""
import atlas_html as A
import lit

e = A.e

FILTER_JS = """<script>
function sortBy(th){var tb=th.closest('table'),i=Array.prototype.indexOf.call(th.parentNode.children,th);
var rows=Array.prototype.slice.call(tb.querySelectorAll('tr[data-marked]'));var d=th.dataset.dir==='1'?1:-1;th.dataset.dir=d===1?'-1':'1';
rows.sort(function(a,b){var x=parseFloat(a.children[i].textContent)||0,y=parseFloat(b.children[i].textContent)||0;return d*(x-y);});
rows.forEach(function(r){r.parentNode.appendChild(r);});}
function filt(){var m=document.getElementById('f-marked'),h=document.getElementById('f-hits'),g=document.getElementById('f-group');
document.querySelectorAll('tr[data-marked]').forEach(function(r){var hide=(m&&m.checked&&r.dataset.marked==='0')||
(h&&h.checked&&r.dataset.hits==='0')||(g&&g.value&&(' '+(r.dataset.groups||'')+' ').indexOf(' '+g.value+' ')<0);r.style.display=hide?'none':'';});}
function onlyMarked(v){var m=document.getElementById('f-marked');if(m){m.checked=v;}filt();}
</script>"""


def mark_chip(P, m):
    if not isinstance(m, dict) or not m.get("label"):
        return ""
    labels = (P.cfg.get("marks") or {}).get("labels") or {}
    text = labels.get(m["label"], m["label"])
    if m.get("by", "user") == "records":
        return f'<span class="chip ok" title="まとめの文に支えられた印">{e(text)}</span>'
    return f'<span class="chip hand" title="手で付けた印（まだ記録に支えられていない）">{e(text)}・手</span>'


def hit_url(hid):
    hid = str(hid)
    if hid.startswith("PMID:"):
        return "https://pubmed.ncbi.nlm.nih.gov/" + hid[5:] + "/"
    if hid.startswith("W"):
        return "https://openalex.org/" + hid
    return None


def hit_list(P, iid, limit=12):
    """The search hits of an item, folded: title, year, journal, PMC or OA, decision."""
    out = []
    for sid, s in P.searches.items():
        if iid not in (s.get("items") or []):
            continue
        dec = s.get("decisions") or {}
        if s.get("note"):
            out.append(f'<li class="warn">{e(s["note"])}</li>')
        hits = sorted((s.get("hits") or {}).items(), key=lambda kv: str((kv[1] or {}).get("year") or ""), reverse=True)
        for hid, h in hits[:limit]:
            h = h or {}
            url = hit_url(hid)
            flag = ' <span class="chip ok">PMC</span>' if h.get("pmc") else (' <span class="chip ok">OA</span>' if h.get("oa") else "")
            d = (dec.get(hid) or {}).get("decision")
            mark = {"include": " ✓", "exclude": " ✗"}.get(d, "")
            title = f'<a href="{e(url)}">{e(h.get("title") or hid)}</a>' if url else e(h.get("title") or hid)
            out.append(f'<li>{title}{mark}<span class="note"> {e(h.get("year"))} {e(h.get("journal"))}</span>{flag}</li>')
        if len(hits) > limit:
            out.append(f'<li class="note">ほか {len(hits) - limit} 件（search/{e(sid)}.yaml）</li>')
    if not out:
        return ""
    return f'<details><summary class="note">結果を見る</summary><ul class="hits">{"".join(out)}</ul></details>'


def group_select(P):
    _, hs = P.highlight_set()
    groups = [g for g in hs.get("groups") or [] if isinstance(g, dict) and g.get("id")]
    if not groups:
        return ""
    opts = "".join(f'<option value="{e(g["id"])}">{e(g.get("label"))}</option>' for g in groups)
    return f'<label>組：<select id="f-group" onchange="filt()"><option value="">すべて</option>{opts}</select></label>'


def items_section(P):
    subject = P.schema["subject"]
    n_rec, n_hit, n_all, n_oa = {}, {}, {}, {}
    for r in P.records.values():
        v = (r.get("about") or {}).get(subject)
        n_rec[v] = n_rec.get(v, 0) + 1
    for s in P.searches.values():
        inc = sum(1 for d in (s.get("decisions") or {}).values() if isinstance(d, dict) and d.get("decision") == "include")
        hits = s.get("hits") or {}
        oa = sum(1 for h in hits.values() if isinstance(h, dict) and (h.get("oa") or h.get("pmc")))
        for it in s.get("items") or []:
            n_hit[it] = n_hit.get(it, 0) + inc
            n_all[it] = n_all.get(it, 0) + int(s.get("count") or 0)
            n_oa[it] = n_oa.get(it, 0) + oa
    rows = []
    items = [it for it in P.items or [] if isinstance(it, dict)]
    if ((P.cfg.get("survey") or {}).get("order")) == "hits":
        items.sort(key=lambda it: (not (P.marks or {}).get(it["id"]), -n_all.get(it["id"], 0)))
    for it in items:
        m = (P.marks or {}).get(it["id"])
        ids = ", ".join(f"{k}:{v}" for k, v in (it.get("ids") or {}).items()) or \
            (f'<span class="note" title="{e(it.get("unresolved"))}">未解決（理由は指を置くと出る）</span>'
             if it.get("unresolved") else "")
        what = "、".join(sorted({x.get("what") for x in it.get("mechanisms") or [] if x.get("what")}))
        if what:
            ids = e(ids) + f'<br><span class="note">{e(what)}</span>'
        elif "<span" not in ids:
            ids = e(ids)
        if it.get("same_as"):
            ids += f'<br><span class="note">{e(it["same_as"])} と同じ化合物</span>'
        grs = P.groups_of_item(it)
        chips = "".join(f'<span class="chip" style="border-color:{e(g.get("color"))};background:{e(g.get("color"))}22">'
                        f'{e(g.get("label"))}</span>' for g in grs)
        links = " ".join(f'<a class="chip" href="{e(l["url"])}" target="_blank" rel="noopener">{e(l["label"])}</a>'
                         for l in P.links_of_item(it))
        rows.append(f'<tr id="item-{e(it["id"])}" data-marked="{1 if m else 0}" data-hits="{n_all.get(it["id"], 0)}" '
                    f'data-groups="{e(" ".join(g["id"] for g in grs))}">'
                    f'<td class="item">{e(it.get("name"))} <code>{e(it["id"])}</code><br>{links} {chips}{hit_list(P, it["id"])}</td><td>{e(it.get("type"))}</td><td>{ids}</td>'
                    f'<td>{mark_chip(P, m)}<br><span class="note">{e((m or {}).get("note"))}</span></td>'
                    f'<td class="p">{n_all.get(it["id"], 0)}</td><td class="p">{n_oa.get(it["id"], 0)}</td>'
                    f'<td class="p">{n_hit.get(it["id"], 0)}</td><td class="p">{n_rec.get(it["id"], 0)}</td></tr>')
    if not rows:
        return ""
    n_marked = sum(1 for it in P.items or [] if isinstance(it, dict) and (P.marks or {}).get(it["id"]))
    return (f'<h2 id="items">項目と印</h2><p class="note">項目 {len(rows)} 件、印 {n_marked} 件。'
            '「手」の付いた印は手で付けたもので、まだまとめの文に支えられていない。数の列の見出しを押すと並べ替わる。'
            '<label><input type="checkbox" id="f-marked" onchange="filt()"> 印のあるものだけ</label> '
            '<label><input type="checkbox" id="f-hits" onchange="filt()"> 検索結果のあるものだけ</label> '
            + group_select(P) + '</p>'
            '<div class="scroll"><table><tr><th>項目</th><th>種類</th><th>データベースの ID と作用</th><th>印</th>'
            '<th class="sort" onclick="sortBy(this)">検索結果 ⇅</th><th class="sort" onclick="sortBy(this)">うち OA・PMC ⇅</th>'
            '<th class="sort" onclick="sortBy(this)">採った ⇅</th><th class="sort" onclick="sortBy(this)">記録 ⇅</th></tr>'
            f'{"".join(rows)}</table></div>')


STATE_JA = {"agree": "一致", "broad": "広い", "differ": "ずれ", "insufficient": "データ不足"}


def groups_section(P):
    sid, review = lit.group_review(P)
    if not any(r["rows"] for r in review):
        return ""
    _, hs = P.highlight_set()
    tot = {"agree": 0, "broad": 0, "differ": 0, "insufficient": 0}
    for r in review:
        for x in r["rows"]:
            x["state"] = lit.assignment_review(P, x["item"])["verdict"]
    blocks, summary = [], []
    for r in review:
        g, rows = r["group"], r["rows"]
        if not rows:
            continue
        cnt = {s: sum(1 for x in rows if x["state"] == s) for s in tot}
        for s in tot:
            tot[s] += cnt[s]
        color = e(g.get("color"))
        summary.append(f'<tr><td><a href="#grp-{e(g["id"])}"><span class="chip" style="border-color:{color};background:{color}22">'
                       f'{e(g.get("label"))}</span></a></td><td class="p">{len(rows)}</td><td class="p">{cnt["agree"]}</td>'
                       f'<td class="p">{cnt["broad"]}</td><td class="p">{cnt["differ"]}</td><td class="p">{cnt["insufficient"]}</td>'
                       f'<td class="note">{e(", ".join(lit.keys_of(g)))}</td></tr>')
        lis = []
        for x in rows:
            it = P.item(x["item"]) or {}
            links = " ".join(f'<a class="chip" href="{e(l["url"])}" target="_blank" rel="noopener">{e(l["label"])}</a>'
                             for l in P.links_of_item(it))
            st = STATE_JA[x["state"]]
            cls = {"agree": "ok", "differ": "bad", "broad": "inf", "insufficient": ""}[x["state"]]
            why = ("名前がデータベースで見つからない" if x["unresolved"] else "分類のほかに言い分がない") \
                if x["state"] == "insufficient" else ", ".join(x["keys"][:8])
            lis.append(f'<li><a href="#item-{e(x["item"])}">{e(x["name"])}</a> <span class="chip {cls}">{st}</span> '
                       f'<span class="note">{e(why)}</span> {links}</li>')
        blocks.append(f'<details class="grp" id="grp-{e(g["id"])}"><summary><span class="chip" style="border-color:{color};'
                      f'background:{color}22">{e(g.get("label"))}</span> {len(rows)} 件</summary><ul>{"".join(lis)}</ul></details>')
    src = hs.get("items_src")
    return (f'<h2 id="groups">組と化合物（{e(hs.get("title"))}）</h2>'
            f'<p class="note">組の割り当ては{("資料 " + e(src) + " から") if src else "手で付けたもの"}。'
            '主な標的（説明、なければ測定の主、なければ論文）が分類の中なら「一致」、中と外の両方なら「広い」、外なら「ずれ」、'
            f'分類のほかに言い分がなければ「データ不足」。合計：一致 {tot["agree"]}、広い {tot["broad"]}、ずれ {tot["differ"]}、'
            f'データ不足 {tot["insufficient"]}。</p><div class="scroll"><table><tr><th>組</th><th>化合物</th><th>一致</th><th>広い</th>'
            f'<th>ずれ</th><th>データ不足</th><th>組の鍵</th></tr>{"".join(summary)}</table></div>' + "".join(blocks))


def matrix_section(P):
    row_role, col_role = (P.schema.get("matrix") or [P.schema["subject"], P.schema["roles"][-1]])[:2]
    cells, rows, cols = {}, [], []
    for rid, r in P.records.items():
        if r.get("direction") is None or r.get("same_data_as"):
            continue
        a = r.get("about") or {}
        rv, cv = a.get(row_role), a.get(col_role)
        if rv is None or cv is None:
            continue
        cells.setdefault((rv, cv), []).append(rid)
        if rv not in rows:
            rows.append(rv)
        if cv not in cols:
            cols.append(cv)
    if not cells:
        return ""
    head = "".join(f"<th>{e(c)}</th>" for c in cols)
    body = []
    for rv in rows:
        tds = []
        for cv in cols:
            ids = cells.get((rv, cv), [])
            if not ids:
                tds.append('<td class="p note">—</td>'); continue
            dirs = sorted({P.records[i].get("direction") for i in ids})
            cls = "bad" if {"up", "down"} <= set(dirs) else ""
            links = " ".join(f'<a href="records.html#{e(i)}">{e(i)}</a>' for i in ids)
            tds.append(f'<td class="{cls}">{e("・".join(P.direction_ja(d) for d in dirs))}<br>'
                       f'<span class="note">{links}</span></td>')
        body.append(f"<tr><th>{e(rv)}</th>{''.join(tds)}</tr>")
    return (f'<h2 id="matrix">{e(row_role)} × {e(col_role)}</h2><p class="note">マスは記録の向き。赤は向きが逆の記録を含む。'
            '「—」は記録がないことで、「調べられていない」ことではない（それは空白の文が探し方の台帳で示す）。</p>'
            f'<div class="scroll"><table><tr><th></th>{head}</tr>{"".join(body)}</table></div>')


def claims_section(P):
    rows = []
    for cid, c in P.claims.items():
        k = lit.classify(P, c.fm)
        basis = (", ".join(c.get("searches", [])) if c.kind == "gap"
                 else ", ".join(c.get("supports", [])) + (f"（逆：{', '.join(c.get('against', []))}）" if c.get("against") else ""))
        extra = ""
        if c.kind == "gap":
            ss = [P.searches.get(s) or {} for s in c.get("searches", [])]
            extra = "<br>" + "<br>".join(f'<span class="note">{e(s.get("database"))}「{e(s.get("query") or s.get("seed"))}」'
                                         f'{e(s.get("date"))}、{e(s.get("count"))} 件</span>' for s in ss)
        rows.append(f'<tr id="{e(cid)}"><td>{e(c.secs.get("文") or c.secs.get("Statement"))}{extra}</td>'
                    f'<td><span class="chip">{lit.CLASS_JA[k]}</span></td><td class="note">{e(basis)}</td></tr>')
    if not rows:
        return ""
    return ('<h2 id="claims">まとめの文と空白の文</h2><p class="note">空白の文は「探して見つからなかった」ことの記録で、'
            '根拠は記録ではなく探し方の台帳。検索の語と日付を横に出す。</p>'
            f'<div class="scroll"><table><tr><th>文</th><th>分類</th><th>根拠</th></tr>{"".join(rows)}</table></div>')


def relations_section(P):
    rows = []
    for r in P.relations or []:
        if not isinstance(r, dict):
            continue
        rows.append(f'<tr><td>{e(r.get("from"))}</td><td>{e(lit.WORK_RELATIONS_JA.get(r.get("type"), r.get("type")))}</td>'
                    f'<td>{e(r.get("to"))}</td><td>{e(r.get("diff"))}</td>'
                    f'<td class="note">{e(r.get("src"))}、{e(r.get("loc"))}</td></tr>')
    if not rows:
        return ""
    return ('<h2 id="relations">研究どうしの関係</h2><p class="note">どの関係も、それが書かれている資料と位置を持つ。</p>'
            '<div class="scroll"><table><tr><th>から</th><th>関係</th><th>へ</th><th>違い</th><th>根拠</th></tr>'
            f'{"".join(rows)}</table></div>')


def queue_section(P):
    rows = [f'<tr data-marked="{1 if q["marks"] else 0}"><td>{e(q["state"])}</td><td>{e(q["id"])}<br>'
            f'<span class="note">{e(q["title"])}</span></td><td>{e(", ".join(q["items"]))}</td>'
            f'<td>{e(", ".join(q["marks"]))}</td><td>{e(q["src"] or "")}<br><span class="note">'
            f'{e(lit.DEPTH_JA.get(q["depth"], ""))}</span></td><td>{e(q["search"])}</td></tr>' for q in lit.queue(P)]
    if not rows:
        return ""
    return ('<h2 id="queue">読む順</h2><p class="note">検索で採った結果。印のある項目が先、次に「読む」（カードはあるが'
            '記録にしていない）、「取り込む」（カードがまだない）。</p><div class="scroll"><table><tr><th>状態</th><th>結果</th>'
            f'<th>項目</th><th>印</th><th>資料カードと読みの深さ</th><th>検索</th></tr>{"".join(rows)}</table></div>')


def searches_section(P):
    rows = []
    for sid, s in P.searches.items():
        dec = s.get("decisions") or {}
        inc = sum(1 for d in dec.values() if isinstance(d, dict) and d.get("decision") == "include")
        exc = sum(1 for d in dec.values() if isinstance(d, dict) and d.get("decision") == "exclude")
        what = s.get("query") or f'{s.get("seed")} の{"引用文献" if s.get("direction") == "backward" else "被引用"}'
        rows.append(f'<tr><td><code>{e(sid)}</code></td><td>{e(s.get("database"))}</td><td>{e(what)}</td>'
                    f'<td>{e(s.get("date"))}</td><td class="p">{e(s.get("count"))}</td><td class="p">{inc}</td>'
                    f'<td class="p">{exc}</td><td class="note">{e(s.get("note"))}</td></tr>')
    if not rows:
        return ""
    return (f'<h2 id="searches">探し方の台帳</h2><details><summary class="note">検索 {len(rows)} 件を見る</summary>'
            '<div class="scroll"><table><tr><th>ID</th><th>データベース</th>'
            '<th>検索語・たどり方</th><th>日付</th><th>件数</th><th>採った</th><th>除いた</th><th>注</th></tr>'
            f'{"".join(rows)}</table></div></details>')


def body(P):
    intro = (P.cfg.get("project") or {}).get("intro", "")
    parts = [f"<p>{e(intro)}</p>" if intro else "", groups_section(P), items_section(P), matrix_section(P), claims_section(P),
             relations_section(P), queue_section(P), searches_section(P)]
    parts = [x for x in parts if x]
    if len(parts) <= (1 if intro else 0):
        parts.append('<p class="note">まだ項目も、向きのある記録もない。</p>')
    return "".join(parts) + FILTER_JS
