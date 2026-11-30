# -*- coding: utf-8 -*-
"""A reading assembled on the spot: the reader picks what it should be about (a target, a compound, a
direction, a system, a mark) and the page puts the statements that match in an order, one step each.
A step is a **figure zoomed on that one statement** — the nodes its target sits on, the mark of the
compound that acts there, the arrow it supports — with the statement as its caption and its records
folded underneath. Nothing is fixed: another pick gives another reading, and the route written by hand
(if there is one) is only one of the orders on offer. Built from the project; nothing is fetched."""
import html as H
import json

import diagram_svg
import lit
import prose

e = H.escape

CSS = """
.wk{display:grid;grid-template-columns:minmax(0,1fr) minmax(320px,0.95fr);gap:20px;align-items:start}
@media (max-width:980px){.wk{grid-template-columns:1fr}.wk .fig{position:static !important}}
.wk .fig{position:sticky;top:86px}
.wk .fig svg.dg{width:100%;height:auto;background:#fff;border:1px solid var(--line);border-radius:8px}
.wk .fig svg.dg .el,.wk .fig svg.dg .node{opacity:.1;transition:opacity .25s}
.wk .fig svg.dg .on{opacity:1}
.wk .fig svg.dg .mk{display:none}.wk .fig svg.dg .mk.on{display:inline}
.wk .fig .cap{font-size:12.5px;color:var(--mute);margin:4px 2px}
.step{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 16px;margin:0 0 14px;cursor:pointer}
.step.on{border-color:#d97706;box-shadow:0 0 0 2px #fdf0da}
.step .txt{font-family:"Noto Serif JP","Hiragino Mincho ProN",serif;font-size:16px;line-height:1.95}
.step .facets{margin-top:6px;font-size:12px;color:var(--mute)}
.step .facets b{font-weight:600;color:#444}
.step details{margin-top:6px}.step details summary{cursor:pointer;color:var(--mute);font-size:12.5px}
.step .rec{border-top:1px dotted var(--line);padding:5px 0;font-size:12.5px}
.pick{background:#fff;border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:10px 0}
.pick h4{margin:8px 0 4px;font-size:13px;color:var(--mute);font-weight:600}
.pick .row{display:flex;flex-wrap:wrap;gap:6px}
.pick button{font-size:12.5px;border-radius:12px;border:1px solid var(--line);background:#fff;padding:2px 10px;cursor:pointer}
.pick button.on{background:#1f5f8b;color:#fff;border-color:#1f5f8b}
.pick select{font:inherit;font-size:13px;padding:2px 6px}
.wkcount{font-size:13px;color:var(--mute);margin:6px 2px}
.point{background:#fff;border:1px solid #d7a04a;border-left:5px solid #d7a04a;border-radius:8px;padding:12px 16px;margin:10px 0}
.point .say{font-family:"Noto Serif JP","Hiragino Mincho ProN",serif;font-size:19px;line-height:1.9}
.point .why{font-size:14px;line-height:1.9;margin-top:6px}
.against{background:#fff6f6;border:1px solid #e3c6c6;border-radius:8px;padding:10px 14px;margin:10px 0;font-size:13px}
.against b{color:var(--bad)}
#wkcard{width:100%;height:9em;font:12.5px/1.5 ui-monospace,monospace;display:none;margin-top:6px}
"""

JS = r"""
(function(){
var D=JSON.parse(document.getElementById('wk-data').textContent);
var steps=[].slice.call(document.querySelectorAll('.step'));
var figs=[].slice.call(document.querySelectorAll('.fig svg.dg'));
var pick={target:new Set(),item:new Set(),direction:new Set(),system:new Set(),mark:new Set()};
var cur=null, order=(document.getElementById('wkcount').dataset.order||'flow');
function vis(s){ var d=D[s.dataset.id];
  for(var k in pick){ if(!pick[k].size) continue;
    var have=(d[k]||[]); var ok=false;
    pick[k].forEach(function(v){ if(have.indexOf(v)>=0) ok=true; });
    if(!ok) return false; }
  return true; }
function sortKey(d){
  if(order==='flow') return [d.dgi, d.y, d.id];
  if(order==='direction') return [({down:0,up:1,mixed:2,none:3})[(d.direction||[])[0]]||9, d.dgi, d.y];
  if(order==='system') return [(d.system||[])[0]||'~', d.dgi, d.y];
  return [d.route==null?9999:d.route, d.dgi, d.y]; }
function relayout(){
  var shown=steps.filter(vis);
  shown.sort(function(a,b){ var x=sortKey(D[a.dataset.id]), y=sortKey(D[b.dataset.id]);
    return x<y?-1:(x>y?1:0); });
  steps.forEach(function(s){ s.style.display='none'; });
  shown.forEach(function(s,i){ s.style.display=''; s.style.order=i; s.querySelector('.no').textContent=(i+1)+'/'+shown.length; });
  document.getElementById('wkcount').textContent=shown.length+' 段（まとめの文 '+steps.length+' 件のうち）';
  focus(shown[0]||null); }
function bbox(svg,ids){ var x1=1e9,y1=1e9,x2=-1e9,y2=-1e9,n=0;
  ids.forEach(function(id){ var g=svg.querySelector('[data-el="'+id+'"]'); if(!g)return;
    var b; try{ b=g.getBBox(); }catch(err){ return; }
    if(!b||!b.width&&!b.height) return; n++;
    x1=Math.min(x1,b.x);y1=Math.min(y1,b.y);x2=Math.max(x2,b.x+b.width);y2=Math.max(y2,b.y+b.height); });
  return n?[x1,y1,x2,y2]:null; }
function focus(step){
  steps.forEach(function(s){ s.classList.toggle('on', s===step); });
  cur=step; if(!step) return;
  var d=D[step.dataset.id];
  if(!d.diagram||!(d.refs||[]).length){
    document.getElementById('wkcap').textContent='この文にあたる箱は、いまの図にない（図は前の段のまま）';
    return; }
  figs.forEach(function(f){ f.style.display = (f.dataset.dg===d.diagram)?'':'none';
    f.querySelectorAll('.on').forEach(function(x){ x.classList.remove('on'); }); });
  var svg=figs.filter(function(f){return f.dataset.dg===d.diagram;})[0];
  if(!svg) return;
  var found=0;
  (d.refs||[]).forEach(function(id){ svg.querySelectorAll('[data-el="'+id+'"]').forEach(function(x){ x.classList.add('on'); found++; }); });
  if(!found){ svg.setAttribute('viewBox', svg.dataset.full);
    document.getElementById('wkcap').textContent='この文にあたる要素は図に描かれていない（印が多く省かれた可能性）'; return; }
  var b=bbox(svg,d.refs||[]);
  var full=svg.dataset.full.split(' ').map(Number);
  if(b&&document.getElementById('wkzoom').checked){
    var pad=60, x=Math.max(full[0],b[0]-pad), y=Math.max(full[1],b[1]-pad);
    var w=Math.min(full[2]-(x-full[0]), b[2]-b[0]+2*pad), h=Math.min(full[3]-(y-full[1]), b[3]-b[1]+2*pad);
    if(w>40&&h>40) svg.setAttribute('viewBox', x+' '+y+' '+w+' '+h);
  } else svg.setAttribute('viewBox', full.join(' '));
  document.getElementById('wkcap').textContent=d.caption;
}
var card=document.getElementById('wkcard'), mk=document.getElementById('wkmake');
if(mk) mk.addEventListener('click',function(){
  var ids=steps.filter(function(s){return s.style.display!=='none';})
               .sort(function(a,b){return (+a.style.order)-(+b.style.order);})
               .map(function(s){return s.dataset.id;});
  card.style.display='block';
  card.value='---\nid: pt-<名前>\nkind: point\norder: given\nsays: ['+ids.join(', ')+']\n---\n\n'+
    '## 言いたいこと\n（ここに一行で書く）\n\n## なぜそう言えるか\n（任意。新しい事実は書かない）\n';
  card.select(); });
document.querySelectorAll('.pick button[data-facet]').forEach(function(b){
  b.addEventListener('click',function(){ var s=pick[b.dataset.facet];
    if(s.has(b.dataset.value)) s.delete(b.dataset.value); else s.add(b.dataset.value);
    b.classList.toggle('on'); relayout(); }); });
document.getElementById('wkorder').addEventListener('change',function(){ order=this.value; relayout(); });
document.getElementById('wkzoom').addEventListener('change',function(){ focus(cur); });
document.getElementById('wkclear').addEventListener('click',function(){
  for(var k in pick) pick[k].clear();
  document.querySelectorAll('.pick button.on').forEach(function(b){b.classList.remove('on');}); relayout(); });
steps.forEach(function(s){ s.addEventListener('click',function(ev){ if(ev.target.tagName==='SUMMARY')return; focus(s); }); });
if('IntersectionObserver' in window){
  var io=new IntersectionObserver(function(es){ es.forEach(function(x){
    if(x.isIntersecting && x.target!==cur) focus(x.target); }); }, {rootMargin:'-45% 0px -45% 0px'});
  steps.forEach(function(s){ io.observe(s); }); }
relayout();
})();
"""

DIRECTION_ORDER = ["down", "up", "mixed", "none"]


def claim_facets(P, cid):
    """What a statement is about, as the reader would pick it: targets, compounds, directions, systems."""
    c = P.claims[cid]
    scope = c.get("scope") or {}
    out = {"target": [], "item": [], "direction": [], "system": [], "mark": []}

    def add(key, v):
        for x in (v if isinstance(v, list) else [v]):
            if x and str(x) not in out[key]:
                out[key].append(str(x))
    sub, ctx = P.schema["subject"], P.schema.get("context")
    add("item", scope.get(sub) or [])
    add("system", scope.get(ctx) or [])
    add("target", scope.get(P.schema.get("key_role", "target")) or [])
    for rid in P.deps(cid) or []:
        r = P.records.get(rid)
        if not r:
            continue
        ab = r.get("about") or {}
        add("item", ab.get(sub))
        add("system", ab.get(ctx))
        add("target", ab.get(P.schema.get("key_role", "target")))
        add("direction", r.get("direction"))
    marks = P.marks or {}
    for i in out["item"]:
        m = marks.get(i)
        if isinstance(m, dict) and m.get("label"):
            add("mark", m["label"])
    out["direction"].sort(key=lambda d: DIRECTION_ORDER.index(d) if d in DIRECTION_ORDER else 9)
    return out


def claim_focus(P, cid, facets):
    """Which diagram a statement belongs on, and which of its elements are this statement: the elements
    that cite it, the nodes its targets sit on, and the marks of its compounds **on those nodes**. A
    compound's other marks are left alone — they are about other targets and would light the wrong box."""
    keys = {k for t in facets["target"] for k in P.key_members(t)} | set(facets["target"])
    items = set(facets["item"])
    best = None
    for did, dg in P.diagrams.items():
        nodes = dg.get("nodes") or {}
        core = [nid for nid, n in nodes.items()
                if keys & (set(lit.keys_of(n)) or {nid, str(n.get("label") or "")})]
        refs, cited = list(core), 0
        for eid, kind, el in lit.diagram_elements(dg, P):
            if el.get("claim") == cid:
                refs.append(eid); cited += 1
            elif kind in ("interventions", "markers") and el.get("at") in core and (
                    kind == "markers" or el.get("item") in items):
                refs.append(eid)
        if not core and not cited:
            continue
        ys = [float(nodes[r]["xy"][1]) for r in refs if r in nodes]
        score = (cited, len(core), len(refs))
        if best is None or score > best[0]:
            best = (score, did, sorted(set(refs)), min(ys) if ys else 1e6)
    if best is None:
        return None, [], 1e6
    return best[1], best[2], best[3]


def walk_data(P):
    """One step per statement: its facets, the figure it belongs on and what to light there."""
    dgi = {did: i for i, did in enumerate(P.diagrams)}
    route_pos = {}
    for rt in P.routes.values():
        for s in rt.get("sections") or []:
            for i, cid in enumerate(s.get("items") or []):
                route_pos.setdefault(cid, len(route_pos))
    steps = {}
    for cid, c in P.claims.items():
        f = claim_facets(P, cid)
        did, refs, y = claim_focus(P, cid, f)
        steps[cid] = {"id": cid, "diagram": did, "refs": refs, "y": y, "dgi": dgi.get(did, 99),
                      "route": route_pos.get(cid), "caption": (P.diagrams.get(did) or {}).get("title", ""),
                      **f}
    return steps


def chips(title, facet, values, labels=None):
    if not values:
        return ""
    row = "".join(f'<button data-facet="{facet}" data-value="{e(v)}">{e((labels or {}).get(v, v))}</button>'
                  for v in values)
    return f'<h4>{e(title)}</h4><div class="row">{row}</div>'


def point_head(P, pid, href=None):
    """The point itself, and what cuts against the statements it leans on."""
    pt = P.points[pid]
    says = [c for c in lit.point_claims(P, pid) if c in P.claims]
    recs, others = [], []
    for cid in says:
        r, o = lit.against_of(P, cid)
        recs += r
        others += [x for x in o if x not in says]
    for cid in pt.get("against", []) or []:
        if cid in P.claims and cid not in others:
            others.append(cid)
    head = (f'<div class="point"><div class="say">{prose.html(P, pt.secs.get("言いたいこと") or pt.secs.get("Point"), set(P.claims), href=href)}</div>'
            + (f'<div class="why">{prose.html(P, pt.secs.get("なぜそう言えるか"), set(P.claims), href=href)}</div>'
               if pt.secs.get("なぜそう言えるか") else "")
            + (f'<div class="why note">{prose.html(P, pt.secs.get("注"), set(P.claims), href=href)}</div>'
               if pt.secs.get("注") else "")
            + f'<p class="note"><code>{e(pid)}</code>　引いた文 {len(says)} 件。'
              '一段ずつ、その点に寄った図といっしょに読む。</p></div>')
    if recs or others:
        bits = "".join(
            f'<li><b>逆の記録</b> {e(P.records[r].get("src"))} / {e(P.records[r].get("loc"))}'
            f'（向き：{e((P.schema.get("direction_labels") or {}).get(P.records[r].get("direction"), P.records[r].get("direction")))}）'
            f' <code class="note">{e(r)}</code></li>' for r in dict.fromkeys(recs))
        rest = [o for o in dict.fromkeys(others)]
        bits += "".join(f'<li><b>逆を言う文</b> {e(P.claims[o].secs.get("文") or o)} <code class="note">{e(o)}</code></li>'
                        for o in rest[:8])
        if len(rest) > 8:
            bits += f'<li class="note">ほか {len(rest) - 8} 件</li>'
        head += (f'<div class="against"><b>この言い分に逆らうもの</b>（{len(set(recs)) + len(set(others))} 件）'
                 f'<ul>{bits}</ul>都合のよい札だけを並べていないか、ここで確かめる。</div>')
    return head, says


def body(P, point=None):
    if not P.diagrams or not P.claims:
        return ""
    data = walk_data(P)
    head, only = ("", None)
    if point:
        head, only = point_head(P, point)
        data = {k: v for k, v in data.items() if k in set(only)}
        pos = {c: i for i, c in enumerate(only)}
        for k in data:
            data[k]["route"] = pos.get(k)
    order = (sorted(data.values(), key=lambda d: pos.get(d["id"], 0)) if point
             else sorted(data.values(), key=lambda d: (d["dgi"], d["y"], d["id"])))
    names = {str(i.get("id")): str(i.get("name") or i.get("id")) for i in P.items or [] if isinstance(i, dict)}
    dlab = P.schema.get("direction_labels") or {}
    facets = {k: [] for k in ("target", "item", "direction", "system", "mark")}
    for d in order:
        for k in facets:
            for v in d[k]:
                if v not in facets[k]:
                    facets[k].append(v)
    steps = []
    for n, d in enumerate(order, 1):
        c = P.claims[d["id"]]
        recs = [r for r in (P.deps(d["id"]) or []) if r in P.records]
        kls = lit.CLASS_JA[lit.classify(P, c.fm)]
        fac = " ".join(filter(None, [
            ("<b>標的</b> " + "、".join(map(e, d["target"]))) if d["target"] else "",
            ("<b>化合物</b> " + "、".join(e(names.get(i, i)) for i in d["item"])) if d["item"] else "",
            ("<b>系</b> " + "、".join(map(e, d["system"]))) if d["system"] else "",
            ("<b>向き</b> " + "、".join(e(dlab.get(x, x)) for x in d["direction"])) if d["direction"] else ""]))
        folded = "".join(
            f'<div class="rec"><b>{e((P.sources.get(P.records[r].get("src")) or {}).get("title") or P.records[r].get("src"))}</b>'
            f' <span class="note">{e(P.records[r].get("loc"))}</span>'
            + (f'　{e(P.records[r].get("value_text"))}' if P.records[r].get("value_text") else "")
            + f'<br><code class="note">{e(r)}</code></div>' for r in recs)
        steps.append(
            f'<div class="step" data-id="{e(d["id"])}" data-comment-label="通読：{e(d["id"])}">'
            f'<div class="note"><span class="no"></span> <span class="chip">{kls}</span> <code>{e(d["id"])}</code></div>'
            f'<div class="txt">{e(c.secs.get("文") or c.secs.get("Statement"))}</div>'
            f'<div class="facets">{fac}</div>'
            + (f'<details><summary>支える記録 {len(recs)} 件</summary>{folded}</details>' if recs else "")
            + "</div>")
    figs = []
    for did, dg in P.diagrams.items():
        svg = diagram_svg.svg(P, did, dg)
        vb = svg.split('viewBox="', 1)[1].split('"', 1)[0] if 'viewBox="' in svg else "0 0 1000 800"
        figs.append(svg.replace('<svg class="dg"', f'<svg class="dg" data-dg="{e(did)}" data-full="{e(vb)}"', 1))
    picker = ('<div class="pick"' + (' hidden' if point else '') + '>'
              + ("" if point else '<p class="note">読みたいものを選ぶ。選ばなければ全部。選び直すたびに通読は組み直される。</p>')
              + chips("標的", "target", facets["target"])
              + chips("化合物", "item", facets["item"], names)
              + chips("向き", "direction", facets["direction"], dlab)
              + chips("系", "system", facets["system"])
              + chips("印", "mark", facets["mark"])
              + '<h4>並び</h4><div class="row"><select id="wkorder">'
              '<option value="flow">経路の上流から</option><option value="direction">向きごと</option>'
              '<option value="system">系ごと</option>'
              + ('<option value="route">書いた順（読み物の筋）</option>' if P.routes else "")
              + '</select> <label class="note"><input type="checkbox" id="wkzoom" checked> その段に寄る</label>'
              ' <button id="wkclear">選び直す</button>'
              ' <button id="wkmake">この組み合わせを「言いたいこと」にする</button></div>'
              '<textarea id="wkcard" readonly></textarea></div>')
    intro = (head if point else
             '<h2>通読を組む</h2><p class="note">言いたいことが決まっていないときは、ここで札を選んで並べ、'
             'よい組み合わせが見つかったら「言いたいこと」にする。段を押すか画面を流すと、右の図がその段に寄る。</p>')
    return (f"<style>{CSS}</style>" + intro + picker
            + f'<p class="wkcount" id="wkcount" data-order="{"route" if point else "flow"}"></p>'
            + '<div class="wk"><div class="steps">' + "".join(steps) + "</div>"
            + f'<div class="fig">{"".join(figs)}<p class="cap" id="wkcap"></p></div></div>'
            + f'<script type="application/json" id="wk-data">{json.dumps(data, ensure_ascii=False).replace("</", "<\\/")}</script>'
            + f"<script>{JS}</script>")


def build(P, out):
    """walk.html (pick a combination) and one page per 言いたいこと."""
    import atlas_html
    title = (P.cfg.get("project") or {}).get("title") or "literature-harness"
    pages = []
    if not (P.diagrams and P.claims):
        return pages
    out.mkdir(parents=True, exist_ok=True)
    (out / "walk.html").write_text(atlas_html.page("通読を組む", body(P), title), encoding="utf-8")
    pages.append(out / "walk.html")
    import reader_html
    return pages + reader_html.build(P, out)
