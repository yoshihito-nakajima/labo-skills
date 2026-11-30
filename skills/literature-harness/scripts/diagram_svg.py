# -*- coding: utf-8 -*-
"""Drawing of a diagram as SVG: layers, boxes, arrows, intervention marks (all, and per group), markers.
The drawing grows to hold every element; styles follow each element's state (lit.element_state)."""
import html as H
import json
import shutil

import lit

e = lambda s: H.escape("" if s is None else str(s))  # noqa: E731

CLASS_COLOR = {"common": "#2e7d32", "conditional": "#1f5f8b", "single": "#8a6d00", "conflict": "#a12a2a"}
INFERRED = "#8a939c"
UNVERIFIED = "#b3bac2"


def tw(s):
    """Approximate text width at 12.5px: wide characters count about twice."""
    return sum(12.5 if ord(c) > 0x2E80 else 7.2 for c in str(s))


def node_box(n, nid):
    label = str(n.get("label") or nid)
    lines = label.split("\n")
    w = max(70, max(tw(x) for x in lines) + 24)
    return label, w, 18 + 15 * len(lines)


def shape_svg(shape, x, y, hw, hh, fill, stroke, dash):
    a = f'class="shape" fill="{fill}" stroke="{stroke}"{dash}'
    if shape == "pill":
        return f'<rect x="{x - hw:.1f}" y="{y - hh:.1f}" width="{2 * hw:.1f}" height="{2 * hh:.1f}" rx="{hh:.1f}" {a}/>'
    if shape == "ellipse":
        return f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{hw + 6:.1f}" ry="{hh + 2:.1f}" {a}/>'
    if shape == "hex":
        k = min(12, hw / 3)
        pts = [(x - hw, y), (x - hw + k, y - hh), (x + hw - k, y - hh), (x + hw, y), (x + hw - k, y + hh), (x - hw + k, y + hh)]
        return f'<polygon points="{" ".join(f"{px:.1f},{py:.1f}" for px, py in pts)}" {a}/>'
    if shape == "diamond":
        pts = [(x - hw - 8, y), (x, y - hh - 6), (x + hw + 8, y), (x, y + hh + 6)]
        return f'<polygon points="{" ".join(f"{px:.1f},{py:.1f}" for px, py in pts)}" {a}/>'
    if shape == "outcome":
        return f'<rect x="{x - hw:.1f}" y="{y - hh:.1f}" width="{2 * hw:.1f}" height="{2 * hh:.1f}" rx="2" {a}/>'
    return f'<rect x="{x - hw:.1f}" y="{y - hh:.1f}" width="{2 * hw:.1f}" height="{2 * hh:.1f}" rx="7" {a}/>'


def clip(ax, ay, bx, by, hw, hh):
    """Point where the segment from the centre (ax, ay) towards (bx, by) leaves a box of half sizes hw, hh."""
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return ax, ay
    t = min(hw / abs(dx) if dx else 1e9, hh / abs(dy) if dy else 1e9)
    return ax + dx * t, ay + dy * t


def mark_label(P, item):
    m = (P.marks or {}).get(item)
    if not isinstance(m, dict):
        return None
    return ((P.cfg.get("marks") or {}).get("labels") or {}).get(m.get("label"), m.get("label"))


def all_interventions(P, dg):
    return list(dg.get("interventions") or []) + lit.auto_interventions(P, dg)


def svg(P, did, dg):
    nodes = dg.get("nodes") or {}
    W, Hh = (dg.get("size") or [900, 560])
    geo = {}
    for nid, n in nodes.items():
        label, w, h = node_box(n, nid)
        geo[nid] = (float(n["xy"][0]), float(n["xy"][1]), w / 2, h / 2, label)
    box = [0.0, 0.0, float(W), float(Hh)]

    def grow(x0, y0, x1, y1):
        box[0], box[1] = min(box[0], x0), min(box[1], y0)
        box[2], box[3] = max(box[2], x1), max(box[3], y1)
    out = ['@@SVGOPEN@@',
           '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
           '<path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>'
           '<marker id="tb" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
           '<path d="M5,0 L5,10" stroke="context-stroke" stroke-width="2.4"/></marker></defs>']

    def style(el):
        st = lit.element_state(P, el)
        if st == "supported":
            return CLASS_COLOR[lit.classify(P, P.claims[el["claim"]].fm)], ""
        if st == "conflict":
            return CLASS_COLOR["conflict"], ""
        if st == "unverified":
            return UNVERIFIED, ' stroke-dasharray="2 4"'
        return INFERRED, ' stroke-dasharray="6 4"'

    for lane in dg.get("lanes") or []:
        y0, y1 = float(lane["y"][0]), float(lane["y"][1])
        grow(0, y0, W, y1)
        out.append(f'<rect x="0" y="{y0:.1f}" width="{W}" height="{y1 - y0:.1f}" fill="{e(lane.get("fill", "#f6f8fa"))}" '
                   f'stroke="{e(lane.get("stroke", "none"))}"/>'
                   f'<text x="8" y="{y0 + 16:.1f}" fill="#5b6673" style="font-weight:600">{e(lane.get("label"))}</text>')

    for el in dg.get("edges") or []:
        a, b = geo.get(el.get("from")), geo.get(el.get("to"))
        if not a or not b:
            continue
        via = [tuple(map(float, v)) for v in el.get("via") or []]
        first = via[0] if via else (b[0], b[1])
        last = via[-1] if via else (a[0], a[1])
        x1, y1 = clip(a[0], a[1], first[0], first[1], a[2] + 3, a[3] + 3)
        x2, y2 = clip(b[0], b[1], last[0], last[1], b[2] + 6, b[3] + 6)
        col, dash = style(el)
        mk = "tb" if el.get("type") == "inhibits" else "ah"
        lab = el.get("label") if el.get("label") is not None else (
            "" if dg.get("edge_labels") is False else lit.EDGE_TYPES_JA.get(el.get("type", "activates"), ""))
        pts = [(x1, y1)] + via + [(x2, y2)]
        mx, my = via[len(via) // 2] if via else ((x1 + x2) / 2, (y1 + y2) / 2)
        if lab:
            grow(mx, my - 18, mx + 6 + tw(lab), my)
        d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        out.append(f'<g class="el" tabindex="0" data-el="{e(el["id"])}" data-dg="{e(did)}">'
                   f'<path class="ln" d="{d}" fill="none" stroke="{col}" stroke-width="2"{dash} marker-end="url(#{mk})"/>'
                   f'<path d="{d}" fill="none" stroke="transparent" stroke-width="14"/>'
                   + (f'<text x="{mx + 6:.1f}" y="{my - 5:.1f}" fill="#5b6673">{e(lab)}</text>' if lab else "") + '</g>')
    for nid, (x, y, hw, hh, label) in geo.items():
        grow(x - hw, y - hh, x + hw, y + hh)
        n = nodes[nid]
        kind = n.get("kind", "entity")
        fill = {"entity": "#eef4f9", "readout": "#f4f1e6", "ext": "#ffffff"}.get(kind, "#eef4f9")
        dash = ' stroke-dasharray="4 3"' if kind == "ext" else ""
        genes = lit.keys_of(n)
        clickable = bool(n.get("claim") or n.get("basis") or genes)
        cls = " ".join(f"hl-{e(s)}-{e(g['id'])}" for s in P.highlights for gg in genes for g in P.groups_of_gene(gg, s))
        keys_attr = f' data-keys="{e(",".join(genes))}"' if genes else ""
        open_ = (f'<g class="el node {cls}" tabindex="0" data-el="{e(nid)}" data-dg="{e(did)}"{keys_attr}>' if clickable
                 else f'<g class="node {cls}" data-el="{e(nid)}" data-dg="{e(did)}"{keys_attr}>')
        fill = n.get("fill") or fill
        lines = str(label).split("\n")
        txt = "".join(f'<text x="{x:.1f}" y="{y + 4.5 + 15 * (i - (len(lines) - 1) / 2):.1f}" text-anchor="middle"'
                      f'{" style=\"font-weight:600\"" if i == 0 and len(lines) > 1 else ""}>{e(s)}</text>' for i, s in enumerate(lines))
        badge = (f'<circle cx="{x + hw - 2:.1f}" cy="{y - hh + 2:.1f}" r="8" fill="#f2d9a6" stroke="#b07d1a"/>'
                 f'<text x="{x + hw - 2:.1f}" y="{y - hh + 6:.1f}" text-anchor="middle" style="font-size:10px">P</text>'
                 if n.get("phospho") else "")
        out.append(f'{open_}{shape_svg(n.get("shape", "box"), x, y, hw, hh, fill, "#7d8a97", dash)}{txt}{badge}</g>')
    # interventions, stacked on a side of their node
    def draw_marks(marks, max_marks, layer, group=""):
        stacks = {}
        for el in marks:
            side = el.get("side") or ((nodes.get(el.get("at")) or {}).get("marks") or "top")
            stacks.setdefault((el.get("at"), side), []).append(el)
        res = [f'<g class="{layer}" data-group="{e(group)}">']
        per_row = int(dg.get("marks_per_row", 3))
        for (at, side), els in stacks.items():
            if at not in geo:
                continue
            x, y, hw, hh, _ = geo[at]
            explicit = [el for el in els if not el.get("auto")]
            rest = [el for el in els if el.get("auto")]
            shown = (explicit + rest)[:max(max_marks, len(explicit))]
            hidden = len(els) - len(shown)
            if hidden > 0:
                shown = shown + [{"id": at, "more": hidden, "at": at}]
            names = []
            for el in shown:
                it = P.item(el.get("item")) or {}
                nm = f'他 {el["more"]} 件' if el.get("more") else (el.get("label") or it.get("name") or el.get("item"))
                names.append(nm if len(nm) <= 18 else nm[:17] + "…")
            step = max(7 * len(nm) + 26 for nm in names) + 10
            els = shown
            for i, el in enumerate(els):
                name = names[i]
                w = 7 * len(name) + 26
                row, col = divmod(i, per_row)
                n_in_row = min(per_row, len(els) - row * per_row)
                if side == "top":
                    cx, cy = x + (col - (n_in_row - 1) / 2) * step, y - hh - 30 - 26 * row
                elif side == "bottom":
                    cx, cy = x + (col - (n_in_row - 1) / 2) * step, y + hh + 30 + 26 * row
                elif side == "left":
                    cx, cy = x - hw - 80 - step * col, y + (row - (len(els) - 1) // per_row / 2) * 26
                else:
                    cx, cy = x + hw + 80 + step * col, y + (row - (len(els) - 1) // per_row / 2) * 26
                tx, ty = clip(x, y, cx, cy, hw + 6, hh + 6)
                grow(cx - w / 2, cy - 12, cx + w / 2, cy + 12)
                if el.get("more"):
                    res.append(f'<g class="el" tabindex="0" data-el="{e(at)}" data-dg="{e(did)}">'
                               f'<rect x="{cx - w / 2:.1f}" y="{cy - 11:.1f}" width="{w:.1f}" height="22" rx="11" fill="#f3f5f7" stroke="{INFERRED}"/>'
                               f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle" fill="#5b6673">{e(name)}</text></g>')
                    continue
                col, dash = style(el)
                ml = mark_label(P, el.get("item"))
                srcs = list(el.get("sources") or (["literature"] if el.get("claim") else ["class"]))
                fill = "#fff"
                if el.get("auto"):        # the strongest source decides the look
                    if "description" in srcs:
                        col, dash, fill = "#1f5f8b", "", "#e8f1f8"
                    elif "measured" in srcs:
                        col, dash = ("#5b6673", ' stroke-dasharray="5 3"') if el.get("main", True) else ("#9aa3ad", ' stroke-dasharray="2 3"')
                    else:
                        col, dash = "#b07d1a", ' stroke-dasharray="1 3"'
                border = ' stroke="#d97706" stroke-width="2.5"' if ml else f' stroke="{col}"'
                sx, sy = clip(cx, cy, x, y, w / 2, 11)
                res.append(f'<g class="el mk" tabindex="0" data-el="{e(el["id"])}" data-dg="{e(did)}" data-item="{e(el.get("item"))}" '
                           f'data-src="{e(" ".join(srcs))}" data-main="{1 if el.get("main", True) else 0}">'
                           f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="{col}" stroke-width="2"{dash} marker-end="url(#tb)"/>'
                           f'<rect x="{cx - w / 2:.1f}" y="{cy - 11:.1f}" width="{w:.1f}" height="22" rx="11" fill="{fill}"{border}{dash}/>'
                           f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle" fill="{col}">⊣ {e(name)}</text></g>')
        res.append("</g>")
        return res

    all_marks = all_interventions(P, dg)
    out.extend(draw_marks(all_marks, int(dg.get("marks_max", 6)), "marks-all"))
    _, hs_ = P.highlight_set()
    for g in hs_.get("groups") or []:
        if not isinstance(g, dict) or not g.get("items"):
            continue
        mine = [el for el in all_marks if el.get("item") in set(g["items"])]
        if mine:
            out.extend(draw_marks(mine, int(dg.get("focus_marks_max", 12)), "marks-group", g["id"]))
    for el in dg.get("markers") or []:
        if el.get("at") not in geo:
            continue
        x, y, hw, hh, _ = geo[el["at"]]
        side = el.get("side", "bottom")
        label = str(el.get("prefix", "染色：")) + str(el.get("label") or "")
        w = 8 * len(label) + 20
        dx, dy = {"bottom": (0, hh + 40), "top": (0, -hh - 40), "left": (-hw - w / 2 - 30, 0),
                  "right": (hw + w / 2 + 30, 0)}.get(side, (0, hh + 40))
        cx, cy = x + dx + float(el.get("shift", 0)), y + dy
        grow(cx - w / 2, cy - 12, cx + w / 2, cy + 12)
        col, dash = style(el)
        out.append(f'<g class="el" tabindex="0" data-el="{e(el["id"])}" data-dg="{e(did)}">'
                   f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x + float(el.get("shift", 0)) * 0.3:.1f}" y2="{y:.1f}" stroke="{col}" stroke-dasharray="2 3"/>'
                   f'<rect x="{cx - w / 2:.1f}" y="{cy - 11:.1f}" width="{w:.1f}" height="22" rx="4" fill="#fffbea" stroke="{col}"{dash}/>'
                   f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{e(label)}</text></g>')
    out.append("</svg>")
    m = 14
    vb = (box[0] - m, box[1] - m, box[2] - box[0] + 2 * m, box[3] - box[1] + 2 * m)
    out[0] = (f'<svg class="dg" viewBox="{vb[0]:.0f} {vb[1]:.0f} {vb[2]:.0f} {vb[3]:.0f}" role="img" '
              f'aria-label="{e(dg.get("title"))}">')
    return "".join(out)
