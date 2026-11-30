# -*- coding: utf-8 -*-
"""The intake page for a vendor's product pages (vendor.html): every item in the order worth doing, a link
that opens the item's page on the vendor's site, and a box where the copied page is pasted. Pasting saves
the text through `lit.py serve` (POST /api/vendor-page), rewrites the description records and moves on to
the next item. A bookmarklet does the same from the vendor's page in one click. Nothing is fetched by the
harness: the user's browser opens the pages."""
import html as H
import json

import diagram_svg
import lit
from adapters import vendor_pages as VP

e = H.escape
VERDICT_RANK = {"differ": 0, "insufficient": 1, "broad": 2, "agree": 3}

CSS = """
.vq{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;margin:12px 0}
.vnow{border:2px solid #1f5f8b;border-radius:8px;padding:12px 14px;background:#f5f9fc}
.vnow h3{margin:0 0 6px;font-size:1.15rem}
.vnow textarea{width:100%;height:5.5em;box-sizing:border-box;font:inherit;border:1px dashed #1f5f8b;border-radius:6px;padding:8px}
.vnow .row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:6px 0}
.vbtn{display:inline-block;padding:6px 12px;border-radius:6px;background:#1f5f8b;color:#fff !important;text-decoration:none;border:0;font:inherit;cursor:pointer}
.vbtn.light{background:#e8f1f8;color:#1f5f8b !important}
.vmsg{min-height:1.4em}.vmsg.ok{color:#2a7a2a}.vmsg.warn{color:#a05a00}.vmsg.err{color:#b02020}
table.vt{border-collapse:collapse;width:100%;font-size:.92rem}
table.vt td,table.vt th{border-bottom:1px solid #e3e6ea;padding:4px 6px;text-align:left;vertical-align:top}
table.vt td:first-child{width:2.5em;color:#777}
table.vt td:nth-child(2){min-width:9em}
table.vt td:last-child,table.vt th:last-child{width:4em;white-space:nowrap;text-align:right}
table.vt td:nth-child(4),table.vt td:nth-child(5){white-space:nowrap}
table.vt tr.cur{background:#fff6dd}table.vt tr.done td{color:#777}table.vt tr.extra td{color:#555}
table.vt tr{cursor:pointer}
.bm{display:inline-block;padding:4px 10px;border:1px solid #1f5f8b;border-radius:14px;text-decoration:none}
@media (max-width:600px){table.vt .wide{display:none}}
.vmap{border:1px solid #e3e6ea;border-radius:8px;padding:8px;margin:10px 0;overflow:auto;max-height:46vh}
.vmap svg{max-width:100%;height:auto}
.vmap .el{opacity:.12;transition:opacity .15s}
.vmap .el.lit,.vmap .el.grp{opacity:1}
.vmap .el.lit .shape{stroke-width:3.2}
.vmap .mk,.vmap .marks-group{display:none}
.vcur{font-size:.92rem;margin:6px 0}
.vcur .was{color:#777}
.vtbar{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.vtbar button{font-size:12.5px;border-radius:12px;border:1px solid #d7dce2;background:#fff;padding:2px 10px;cursor:pointer}
.vtbar button.cur{outline:2px solid #d97706}
.vtbar button i{display:inline-block;width:10px;height:10px;border-radius:5px;margin-right:4px;vertical-align:middle}
.vtbar button.none{color:#999}
"""

JS = r"""
(function(){
var all=[].slice.call(document.querySelectorAll('table.vt tr[data-item]'));
var extra=document.getElementById('vextra'), rows=all;
var GROUPS=window.LIT_GROUPS||{}, grp='';
function inGrp(r){ return !grp||(GROUPS[grp]&&GROUPS[grp].items.indexOf(r.dataset.item)>=0); }
function shown(r){ return (extra.checked||!r.classList.contains('extra'))&&inGrp(r); }
function setRows(){ rows=all.filter(shown);
  all.forEach(function(r){ r.style.display=shown(r)?'':'none'; });
  document.getElementById('vtotal').textContent=rows.length;
  cnt.textContent=rows.filter(function(r){return r.classList.contains('done');}).length; }
extra.addEventListener('change',function(){ setRows(); if(cur&&cur.style.display==='none')setCur(next()); });
var cur=null, token=window.LIT_TOKEN||'';
var box=document.getElementById('vbox'), msg=document.getElementById('vmsg'), name=document.getElementById('vname');
var open=document.getElementById('vopen'), auto=document.getElementById('vauto'), cnt=document.getElementById('vcount');
var map=document.getElementById('vmap'), now=document.getElementById('vnow');
function litNodes(keys){ if(!map)return;
  map.querySelectorAll('.el').forEach(function(e){e.classList.remove('lit');});
  if(!keys||!keys.length)return;
  map.querySelectorAll('[data-keys]').forEach(function(e){
    var ks=(e.dataset.keys||'').split(','); if(ks.some(function(k){return keys.indexOf(k)>=0;}))e.classList.add('lit');});
}
function setCur(tr){ if(cur)cur.classList.remove('cur'); cur=tr; if(!tr){name.textContent='すべて保存しました';open.style.display='none';litNodes([]);return;}
  tr.classList.add('cur'); name.textContent=tr.dataset.name; open.href=tr.dataset.url||'#'; open.style.display=tr.dataset.url?'':'none';
  box.value='';
  var keys=(tr.dataset.keys||'').split(',').filter(Boolean); litNodes(keys);
  if(now)now.innerHTML=(tr.dataset.src==='page'?'<b>製品ページ</b>':'<span class="was">カタログ</span>')+'：'+
    (tr.dataset.text?esc(tr.dataset.text):'<span class="was">なし</span>')+
    (keys.length?' <span class="was">／ 効く先：'+esc(keys.join(', '))+'</span>':'');
}
function esc(t){var d=document.createElement('div');d.textContent=t;return d.innerHTML;}
function setGrp(g){ grp=(grp===g?'':g);
  document.querySelectorAll('.vtbar button').forEach(function(b){b.classList.toggle('cur',b.dataset.g===grp);});
  if(map){ map.querySelectorAll('.el,.node').forEach(function(e){e.classList.remove('grp');});
    var ks=(grp&&GROUPS[grp]?GROUPS[grp].keys:[])||[];
    if(ks.length)map.querySelectorAll('[data-keys]').forEach(function(e){
      var kk=(e.dataset.keys||'').split(',');
      if(kk.some(function(k){return ks.indexOf(k)>=0;}))e.classList.add('grp');});}
  setRows();
  setCur(rows.filter(function(r){return !r.classList.contains('done');})[0]||rows[0]||null); }
function next(){ var i=rows.indexOf(cur); for(var k=1;k<=rows.length;k++){var r=rows[(i+k)%rows.length]; if(!r.classList.contains('done'))return r;} return null; }
all.forEach(function(tr){ tr.addEventListener('click',function(ev){ if(ev.target.tagName==='A')return; setCur(tr); box.focus(); }); });
document.querySelectorAll('.vtbar button').forEach(function(b){ b.addEventListener('click',function(){ setGrp(b.dataset.g); }); });
setRows();
setCur(rows.filter(function(r){return !r.classList.contains('done');})[0]||null);
if(!token){ msg.className='vmsg warn'; msg.textContent='保存するには、lit.py serve が表示した URL（?t= つき）からこのページを開いてください。'; }
function send(text){
  if(!cur||!text.trim())return;
  var tr=cur; msg.className='vmsg'; msg.textContent='保存しています…';
  fetch('/api/vendor-page?t='+encodeURIComponent(token),{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({item:tr.dataset.item,text:text})}).then(function(r){return r.json();}).then(function(d){
    if(!d.ok){ msg.className='vmsg err'; msg.textContent='保存できませんでした：'+(d.error||''); return; }
    tr.classList.add('done'); tr.querySelector('.st').textContent='製品ページ';
    tr.querySelector('.ks').textContent=(d.keys||[]).join(', ');
    tr.dataset.keys=(d.keys||[]).join(','); tr.dataset.src='page'; tr.dataset.text=d.text||'';
    cnt.textContent=rows.filter(function(r){return r.classList.contains('done');}).length;
    msg.className='vmsg '+(d.warning?'warn':'ok');
    msg.textContent=tr.dataset.name+'：保存しました（読めた標的：'+((d.keys||[]).join(', ')||'なし')+'）'+(d.warning?' — '+d.warning:'');
    var n=next(); setCur(n); if(n&&auto.checked&&n.dataset.url) window.open(n.dataset.url,'_blank');
  }).catch(function(e){ msg.className='vmsg err'; msg.textContent='保存できませんでした（serve が動いていない？）'; });
}
box.addEventListener('paste',function(ev){ var t=(ev.clipboardData||window.clipboardData).getData('text'); ev.preventDefault(); send(t); });
document.getElementById('vsend').addEventListener('click',function(){ send(box.value); });
var bm=document.getElementById('vbm');
if(bm&&token){ var src="(function(){var f=document.createElement('form');f.method='POST';f.target='_blank';f.acceptCharset='utf-8';"+
  "f.action='"+location.origin+"/api/vendor-page?t="+token+"';"+
  "[['title',document.title],['url',location.href],['text',document.body.innerText]].forEach(function(p){var i=document.createElement('textarea');i.name=p[0];i.value=p[1];f.appendChild(i);});"+
  "document.body.appendChild(f);f.submit();})()";
  bm.href='javascript:'+encodeURIComponent(src); bm.parentNode.style.display=''; }
})();
"""


def order(P):
    """Items in the order worth doing: the user's own table first, in its own row order (a classification
    record keeps the row); then the rest by verdict and name. Saved items fall to the end of their part."""
    saved = VP.saved_items(P)
    rows = []
    for it in P.items or []:
        if not isinstance(it, dict) or it.get("same_as"):
            continue
        cls = next((r for r in P.records.values() if r.get("kind") == "classification"
                    and (r.get("about") or {}).get(P.schema["subject"]) == it["id"]), None)
        row = (cls.get("value") or {}).get("row") if cls else None
        rv = lit.assignment_review(P, it["id"])
        rows.append({"listed": cls is not None, "row": row if row is not None else 10 ** 6,
                     "saved": it["id"] in saved, "rank": VERDICT_RANK[rv["verdict"]],
                     "item": it, "review": rv,
                     "group": (cls.get("value") or {}).get("as_written") if cls else None})
    rows.sort(key=lambda r: (not r["listed"], r["saved"], r["row"], r["rank"], str(r["item"].get("name")).lower()))
    return rows, saved


def groups_of(P):
    """The groups of the page's highlight set that hold items: each one's keys, items and colour. The page
    splits the list and the map by these, so one target can be worked through at a time."""
    sid, hs = P.highlight_set()
    out = [{"id": g["id"], "label": g.get("label") or g["id"], "color": g.get("color") or "#888888",
            "keys": lit.keys_of(g), "items": list(g["items"])}
           for g in (hs.get("groups") or []) if isinstance(g, dict) and g.get("items")]
    return sid, out


def target_bar(rows, groups):
    """A button per target group, with how many of the listed items it holds; plus the groups as data."""
    if not groups:
        return "", ""
    here = {r["item"]["id"] for r in rows if r["listed"]}
    btn = ['<button class="cur" data-g="">すべて</button>']
    for g in groups:
        n = len(set(g["items"]) & here)
        cls = "" if n else ' class="none"'
        btn.append(f'<button data-g="{e(g["id"])}"{cls}><i style="background:{e(g["color"])}"></i>'
                   f'{e(g["label"])} <span class="note">{n}</span></button>')
    bar = ('<p class="note">標的ごとに分ける：押すと、その標的の化合物だけが残り、地図もその標的だけが光る'
           '（もう一度押すと戻る）。</p>'
           f'<div class="vtbar" role="group" aria-label="標的を選ぶ">{"".join(btn)}</div>')
    return bar, "<script>window.LIT_GROUPS=" + json.dumps({g["id"]: g for g in groups}, ensure_ascii=False) + ";</script>"


def map_css(sid, groups):
    """Each target group keeps its own colour on the map, so the targets stay apart by eye."""
    return "\n".join(f'.vmap .hl-{sid}-{g["id"]} .shape{{fill:{g["color"]}2e;stroke:{g["color"]}}}' for g in groups)


def map_html(P):
    """The project's map, drawn once: as the reader moves through the items, the nodes the current item
    acts on light up and the rest fade. Which diagram is [vendor].map, else the first one."""
    did = (P.cfg.get("vendor") or {}).get("map") or next(iter(P.diagrams), None)
    dg = P.diagrams.get(did) if did else None
    if not dg:
        return ""
    return (f'<div class="vmap" id="vmap"><p class="note">{e(str(dg.get("title") or ""))}'
            '：今の化合物が効く先が色つき。</p>' + diagram_svg.svg(P, did, dg) + '</div>')


def body(P):
    cf = VP.config(P)
    rows, saved = order(P)
    desc = {r["about"].get(P.schema["subject"]): r for r in P.live_records("description").values()}
    trs = []
    listed = sum(1 for r in rows if r["listed"])
    for n, r in enumerate(rows, 1):
        it, done = r["item"], r["saved"]
        d = desc.get(it["id"]) or {}
        dv = d.get("value") if isinstance(d.get("value"), dict) else {}
        from_page = str(d.get("id", "")).startswith("desc-page-")
        link = next((x for x in P.links_of_item(it) if x["name"] == cf["link"]), None)
        # the group's own label, not the table's wording (which may carry a corruption the repair fixed)
        groups = "、".join(g.get("label", "") for g in P.groups_of_item(it)) or (r["group"] or "")
        keys = ", ".join(((desc.get(it["id"]) or {}).get("value") or {}).get("keys") or [])
        cls = " ".join(x for x in ("done" if done else "", "" if r["listed"] else "extra") if x)
        trs.append(f'<tr data-item="{e(it["id"])}" data-name="{e(str(it.get("name")))}" data-url="{e(link["url"]) if link else ""}"'
                   f' data-keys="{e(",".join(dv.get("keys") or []))}" data-src="{"page" if from_page else "catalogue"}"'
                   f' data-text="{e(str(dv.get("text") or ""))}"'
                   f'{f" class=\"{cls}\"" if cls else ""}><td>{n}</td><td>{e(str(it.get("name")))}</td>'
                   f'<td class="wide">{e(groups)}</td><td>{e(r["review"]["verdict_ja"])}</td>'
                   f'<td class="st">{"製品ページ" if from_page else ("保存済み" if done else "カタログ")}</td>'
                   f'<td class="ks wide">{e(keys)}</td>'
                   f'<td>{f"<a href=\"{e(link["url"])}\" target=\"_blank\" rel=\"noopener\">開く</a>" if link else ""}</td></tr>')
    sid, groups = groups_of(P)
    bar, gdata = target_bar(rows, groups)
    label = e(cf["label"])
    src = P.sources.get(next((r.get("src") for r in P.records.values() if r.get("kind") == "classification"), ""), {})
    tbl = e(str(src.get("title") or "一覧")) if src else "一覧"
    return (f'<style>{CSS}\n{map_css(sid, groups)}</style>{gdata}<h2>{label} のページを保存する</h2>'
            f'<p>保存済み <b id="vcount">{len(saved & {r["item"]["id"] for r in rows if r["listed"]})}</b>'
            f' / <b id="vtotal">{listed}</b>。'
            f'並びは{tbl}のとおり（保存したものは後ろへ）。'
            f'ページの文はこの Mac の <code>{e(str(cf["dir"]))}</code> にだけ置く。</p>'
            f'<p><label><input type="checkbox" id="vextra"> 一覧にない {len(rows) - listed} 件も出す</label></p>'
            '<ol class="note"><li>「開く」で ' + label + ' のページを開く（検索結果なら、その化合物を押す）。</li>'
            '<li>そのページで ⌘A（すべて選択）→ ⌘C（コピー）。タブを閉じてここに戻る。</li>'
            '<li>下の枠に ⌘V。保存され、次の化合物に進む（「次を開く」がオンなら、次のページも開く）。</li></ol>'
            '<p style="display:none">もっと速く：<a class="bm" id="vbm" href="#">' + label + ' に保存</a> をブックマークバーへドラッグ。'
            + label + ' のページでそれを押すと、そのページが保存される（題名から化合物を当てる）。</p>'
            + bar + map_html(P) +
            '<div class="vq"><div class="vnow"><h3 id="vname"></h3><p class="vcur" id="vnow"></p><div class="row">'
            '<a class="vbtn" id="vopen" target="_blank" rel="noopener" href="#">' + label + ' で開く</a>'
            '<label><input type="checkbox" id="vauto" checked> 貼ったら次を開く</label></div>'
            '<textarea id="vbox" placeholder="ここに ⌘V（ページ全体を貼ってよい）"></textarea>'
            '<div class="row"><button class="vbtn light" id="vsend" type="button">この文で保存</button>'
            '<span class="vmsg" id="vmsg"></span></div></div></div>'
            '<table class="vt"><thead><tr><th>#</th><th>化合物</th><th class="wide">色の組</th><th>判定</th><th>状態</th>'
            '<th class="wide">読めた標的</th><th></th></tr></thead><tbody>' + "".join(trs) + '</tbody></table>'
            f'<script>{JS}</script>')


def bookmarklet_reply(P, result):
    """The page shown after the bookmarklet posts a page: what was saved, or a choice of item."""
    if result.get("item"):
        w = f'<p style="color:#a05a00">{e(result["warning"])}</p>' if result.get("warning") else ""
        return (f'<p>「{e(result["name"])}」を保存しました。読めた標的：{e(", ".join(result.get("keys") or []) or "なし")}</p>{w}'
                '<p>このタブは閉じてかまいません。</p>')
    rows, _ = order(P)
    opts = "".join(f'<option value="{e(it["id"])}">{e(str(it.get("name")))}</option>' for done, *_, it, _ in rows if not done)
    return (f'<p>{e(result.get("warning") or "")}。どの化合物のページですか？</p>'
            f'<form method="POST" action="/api/vendor-page?t={e(result.get("token", ""))}" accept-charset="utf-8">'
            f'<select name="item">{opts}</select><textarea name="text" hidden>{e(result.get("text", ""))}</textarea>'
            f'<input type="hidden" name="title" value="{e(result.get("title", ""))}">'
            f'<input type="hidden" name="url" value="{e(result.get("url", ""))}"> <button>保存</button></form>')


def token_script(token):
    return f"<script>window.LIT_TOKEN={json.dumps(token)};</script>"
