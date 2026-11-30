#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""literature-harness: collect conditional results about the items of a list (compounds, genes,
problems, methods, anything) from papers and public databases as records; state summaries and gap
statements that cite them; keep relations between works, marks on items, a search ledger and a reading
queue; and check provenance, terms of use, coverage, depth of reading and staleness.

What a record is about is declared per project ([schema] in harness.toml: the roles, the key that finds
conflicts, the context role and the direction labels). Records are canonical; HTML and .bib are
generated. Source text is not stored, only locators and fingerprints. Other harnesses are cited as
`ns:id` through [evidence.<ns>] commands that print {id: fingerprint}, the contract of writing-harness.
Card parsing and fingerprints follow method-harness/scripts/method.py (copied; method-harness is the
reference copy for those parts).

    python3 <skill>/scripts/lit.py --root <project> <command>

commands: init check status show fingerprints anchor search-diff queue compare bib items-import html serve
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import yaml

try:
    import tomllib
except ImportError:   # pragma: no cover
    tomllib = None

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent

STATUS = ["stated", "traced", "reproduced", "checked"]
STATUS_JA = {"stated": "写した", "traced": "原典と照合", "reproduced": "元データで再計算", "checked": "独立に確認"}
EXTRACTION = {"text", "table", "source-data", "figure-read", "database"}
EXTRACTION_JA = {"text": "本文", "table": "表", "source-data": "元データ", "figure-read": "図から読み取り",
                 "database": "データベース"}
PROVENANCE = {"primary", "cited", "database", "method-reading"}
RELATIONS = {"supports", "supports-narrower", "claim-broader", "contradicts", "null", "not-comparable", "unchecked"}
SOURCE_STATES = {"current", "corrected", "retracted", "superseded"}
SOURCE_TYPES = {"paper", "preprint", "review", "book", "database", "list", "own"}
ACCESS_OWN_TYPES = {"list", "own"}          # the user's own list or results: never pushed, not a third-party source
DEPTHS = ["bib", "abstract", "skim", "records", "method"]
DEPTH_JA = {"bib": "書誌だけ", "abstract": "要旨", "skim": "拾い読み", "records": "記録にした", "method": "精読（method-harness）"}
WORK_RELATIONS = {"extends", "specializes", "same-method", "uses", "improves", "reproduces", "contradicts",
                  "compares", "other"}
WORK_RELATIONS_JA = {"extends": "拡張する", "specializes": "特殊化する", "same-method": "同じ手法を別の設定で使う",
                     "uses": "結果を使う", "improves": "評価を改善する", "reproduces": "再現する",
                     "contradicts": "食い違う", "compares": "比べる", "other": "その他"}
MARK_BY = {"user", "records"}
EDGE_TYPES = {"activates", "inhibits", "phosphorylates", "binds", "produces", "precedes", "uses", "extends",
              "implements", "improves", "other"}
EDGE_TYPES_JA = {"activates": "活性化する", "inhibits": "抑える", "phosphorylates": "リン酸化する", "binds": "結合する",
                 "produces": "生む", "precedes": "先立つ", "uses": "使う", "extends": "拡張する", "implements": "実装する",
                 "improves": "改善する", "other": "その他"}
OPEN_FIGURE_LICENSES = re.compile(r"^\s*(CC\s*BY(?!-N)|CC0|public domain)", re.I)   # figures shown only under these
DEFAULT_SCHEMA = {
    "roles": ["intervention", "target", "system", "readout"],
    "key": ["intervention", "target", "system", "readout"],
    "subject": "intervention",      # the role that holds an item of pool/items.yaml
    "context": "system",            # independent contexts make a summary 共通 rather than 条件つき
    "required": [],                 # roles every record with a direction must name
    "directions": ["down", "up", "none", "mixed"],
    "direction_labels": {"down": "下がる", "up": "上がる", "none": "変わらない", "mixed": "系による"},
    "matrix": ["intervention", "readout"],   # rows and columns of the item table on the survey page
    "key_role": "target",           # the role whose values are keys (what diagram nodes and groups hold)
}

# Sources that say where an item acts, strongest last. kind -> label. `classification` names a group;
# `description` is a vendor's or author's statement; `target-activity` and `mechanism` are measured or
# curated database records (`target.main` marks the strongest); `effect` is a paper's record.
ASSIGNMENT_SOURCES = [("classification", "分類"), ("description", "説明"), ("mechanism", "測定"),
                      ("target-activity", "測定"), ("effect", "論文")]
VERDICT_JA = {"agree": "一致", "broad": "広い", "differ": "ずれ", "insufficient": "データ不足"}
DIRECTIONS = set(DEFAULT_SCHEMA["directions"])
MOLAR = {"M": 1.0, "mM": 1e-3, "uM": 1e-6, "µM": 1e-6, "μM": 1e-6, "nM": 1e-9, "pM": 1e-12}
OTHER_UNITS = {"%", "fold", "mg/kg", "p", "count", "ratio", "a.u."}
KEY_FIELDS = tuple(DEFAULT_SCHEMA["key"])
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9._-]*$")


# ---------------------------------------------------------------- reading (after method.py)
class Card:
    def __init__(self, path, fm, secs):
        self.path, self.fm, self.secs = path, fm, secs
        self.id = fm.get("id")
        self.kind = fm.get("kind")

    def get(self, k, d=None):
        v = self.fm.get(k, d)
        return d if v is None else v


def parse(path):
    raw = Path(path).read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n?(.*)\Z", raw, re.S)
    if not m:
        raise ValueError("front matter (---) not found")
    fm = yaml.safe_load(m.group(1)) or {}
    if not isinstance(fm, dict):
        raise ValueError("front matter is not a mapping")
    secs, cur, buf = {}, None, []
    for line in m.group(2).split("\n"):
        h = re.match(r"^## (.+?)\s*$", line)
        if h:
            if cur is not None:
                secs[cur] = "\n".join(buf).strip()
            cur, buf = h.group(1), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        secs[cur] = "\n".join(buf).strip()
    return Card(Path(path), fm, secs)


def sha8(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:8]


def norm(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def fp_obj(obj, skip=("status", "note")):
    """Fingerprint of a record or item: canonical JSON without bookkeeping fields."""
    if isinstance(obj, dict):
        obj = {k: v for k, v in obj.items() if k not in skip}
    return sha8(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str))


FAST_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)   # libyaml when present; the same safe subset


def load_yaml(path, default):
    if not path.exists():
        return default
    v = yaml.load(path.read_text(encoding="utf-8"), Loader=FAST_LOADER)
    return default if v is None else v


class Project:
    """A literature-harness project: harness.toml, src/, pool/, route/, search/."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        cfg = self.root / "harness.toml"
        if not cfg.exists():
            raise SystemExit(f"harness.toml not found: {self.root} (run init)")
        self.cfg = tomllib.loads(cfg.read_text(encoding="utf-8")) if tomllib else {}
        self.schema = dict(DEFAULT_SCHEMA)
        self.schema.update(self.cfg.get("schema") or {})
        self.errors = []
        self.sources, self.claims = {}, {}
        for p in sorted(self.root.glob("src/*.md")):
            self._card(p, self.sources, ("source",))
        for p in sorted(self.root.glob("pool/claims/*.md")):
            self._card(p, self.claims, ("claim", "gap"))
        self.points = {}      # 言いたいこと: a point to be made, citing statements rather than records
        for p in sorted(self.root.glob("pool/points/*.md")):
            self._card(p, self.points, ("point",))
        self.terms = {}       # 用語: a word the reader may not have, explained in our own words
        for p in sorted(self.root.glob("pool/terms/*.md")):
            self._card(p, self.terms, ("term",))
        self.records, self.record_file = {}, {}
        for p in sorted(self.root.glob("pool/records/*.yaml")):
            try:
                rows = load_yaml(p, [])
            except yaml.YAMLError as e:
                self.errors.append(("ERR", "PARSE", p.name, str(e))); continue
            if not isinstance(rows, list):
                self.errors.append(("ERR", "PARSE", p.name, "a records file holds a list")); continue
            for r in rows:
                rid = r.get("id") if isinstance(r, dict) else None
                if not rid:
                    self.errors.append(("ERR", "PARSE", p.name, f"record without id: {r!r}"[:120])); continue
                if rid in self.records:
                    self.errors.append(("ERR", "DUPLICATE-ID", rid, f"{p.name} and {self.record_file[rid].name}"))
                    continue
                self.records[rid], self.record_file[rid] = r, p
        # a record may replace an older one for the same thing (a page read in place of a catalogue line)
        self.superseded = {r["supersedes"] for r in self.records.values() if isinstance(r, dict) and r.get("supersedes")}
        self.classes = load_yaml(self.root / "pool/classes.yaml", [])
        self.markers = load_yaml(self.root / "pool/markers.yaml", [])
        self.map = load_yaml(self.root / "pool/map.yaml", {})
        self.vocab = load_yaml(self.root / "pool/vocab.yaml", {})
        self.anchors = load_yaml(self.root / "pool/anchors.yaml", {})
        self.items = load_yaml(self.root / "pool/items.yaml", [])
        self.marks = load_yaml(self.root / "pool/marks.yaml", {})
        self.relations = load_yaml(self.root / "pool/relations.yaml", [])
        self.highlights = {}
        for hf in sorted(self.root.glob("pool/highlights/*.yaml")):
            try:
                self.highlights[hf.stem] = load_yaml(hf, {}) or {}
            except yaml.YAMLError as e:
                self.errors.append(("ERR", "PARSE", hf.name, str(e)))
        self.diagrams = {}
        for df in sorted(self.root.glob("pool/diagrams/*.yaml")):
            try:
                self.diagrams[df.stem] = load_yaml(df, {}) or {}
            except yaml.YAMLError as e:
                self.errors.append(("ERR", "PARSE", df.name, str(e)))
        self._ext = {}
        self.routes = {}
        for rf in sorted(self.root.glob("route/*/route.yaml")):
            self.routes[rf.parent.name] = load_yaml(rf, {})
        self.searches = {}
        for sf in sorted(self.root.glob("search/*.yaml")):
            self.searches[sf.stem] = load_yaml(sf, {})

    def _card(self, p, into, kinds):
        try:
            c = parse(p)
        except Exception as e:   # noqa: BLE001
            self.errors.append(("ERR", "PARSE", p.stem, str(e))); return
        if c.kind not in kinds:
            self.errors.append(("ERR", "BAD-KIND", p.stem, f"kind {c.kind!r}, expected {' or '.join(kinds)}")); return
        if c.id != p.stem:
            self.errors.append(("ERR", "ID-FILE", p.stem, f"id {c.id!r} differs from the file name"))
        into[c.id] = c

    def path(self, key, default):
        v = (self.cfg.get("paths") or {}).get(key, default)
        p = Path(v)
        return p if p.is_absolute() else (self.root / p).resolve()

    # ---- schema
    def key_of(self, r):
        a = r.get("about") or {}
        return tuple(a.get(k) for k in self.schema["key"])

    def directions(self):
        return set(self.schema["directions"])

    def direction_ja(self, d):
        return (self.schema.get("direction_labels") or {}).get(d, d)

    def live_records(self, kind=None):
        """Records still in force: a record another one supersedes is left out."""
        return {rid: r for rid, r in self.records.items()
                if rid not in self.superseded and (kind is None or r.get("kind") == kind)}

    def item(self, iid):
        for it in self.items or []:
            if isinstance(it, dict) and it.get("id") == iid:
                return it
        return None

    # ---- genes, highlight sets and links
    def item_genes(self, it):
        """Keys an item acts on: given by hand (keys / genes) or from its mechanisms and measured targets."""
        if isinstance(it, str):
            it = self.item(it) or {}
        keys = keys_of(it)
        for m in list(it.get("mechanisms") or []) + list(it.get("activity_targets") or []):
            for g in keys_of(m):
                if g not in keys:
                    keys.append(g)
        return keys

    item_keys = item_genes

    def highlight_set(self, sid=None):
        sid = sid or (self.cfg.get("highlight") or {}).get("default") or next(iter(self.highlights), None)
        return sid, (self.highlights.get(sid) or {})

    def groups_of_gene(self, gene, sid=None):
        _, hs = self.highlight_set(sid)
        return [g for g in hs.get("groups") or [] if gene in keys_of(g)]

    def groups_of_item(self, it, sid=None):
        if isinstance(it, str):
            it = self.item(it) or {}
        _, hs = self.highlight_set(sid)
        genes = set(self.item_genes(it))
        out = []
        for g in hs.get("groups") or []:
            if it.get("id") in (g.get("items") or []) or genes & set(keys_of(g)):
                out.append(g)
        return out

    def links_of_item(self, it):
        """Links built from [links.<name>] url templates with {name}, {base} or {id.<db>}."""
        import urllib.parse as U
        out = []
        for name, conf in (self.cfg.get("links") or {}).items():
            if not isinstance(conf, dict) or not conf.get("url"):
                continue
            url = conf["url"]
            base = re.sub(r"\s+(hydrochloride|dihydrochloride|mesylate|maleate|citrate|malate|succinate|camsylate|"
                          r"trifluoroacetate|acetate)$", "", str(it.get("name") or ""), flags=re.I)
            vals = {"name": it.get("name") or "", "base": base,
                    "slug": re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", str(it.get("name") or "").lower())).strip("-"),
                    "base_slug": re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", base.lower())).strip("-")}
            for db, v in (it.get("ids") or {}).items():
                vals[f"id.{db}"] = v
            try:
                filled = re.sub(r"\{([^}]+)\}", lambda m: str(vals[m.group(1)]) if m.group(1).endswith("slug")
                                else U.quote(str(vals[m.group(1)])), url)
            except KeyError:
                continue
            out.append({"name": name, "label": conf.get("label", name), "url": filled})
        return out

    def depth(self, sid):
        """How far a source has been read; databases count as taken in."""
        s = self.sources.get(sid)
        if s is None:
            return None
        if s.get("depth"):
            return s.get("depth")
        if s.get("type") in ("database", "list", "own"):
            return "records"
        return "records" if s.get("coverage") else "bib"

    # ---- other harnesses: [evidence.<ns>] command printing {id: fingerprint}
    def ext_fingerprints(self, ns):
        if ns not in self._ext:
            conf = (self.cfg.get("evidence") or {}).get(ns)
            if not isinstance(conf, dict) or not isinstance(conf.get("command"), list):
                self._ext[ns] = (None, f"no [evidence.{ns}] command in harness.toml")
            else:
                import subprocess
                cmd = [str(x).replace("{python}", sys.executable) for x in conf["command"]]
                try:
                    out = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True, timeout=300)
                    self._ext[ns] = ((json.loads(out.stdout), None) if out.returncode == 0 else
                                     (None, f"evidence source {ns} failed: {out.stderr.strip()[-200:]}"))
                except (OSError, ValueError, subprocess.TimeoutExpired) as e:
                    self._ext[ns] = (None, f"evidence source {ns} failed: {e}")
        return self._ext[ns]

    # ---- fingerprints
    def fingerprint(self, item_id):
        item_id = str(item_id)
        if ":" in item_id:
            ns, _, rid = item_id.partition(":")
            fps, err = self.ext_fingerprints(ns)
            return None if err else fps.get(rid)
        if item_id in self.records:
            return fp_obj(self.records[item_id])
        if item_id in self.claims:
            c = self.claims[item_id]
            body = "\0".join(f"{k}\0{norm(v)}" for k, v in c.secs.items() if k != "注")
            return sha8(json.dumps({k: c.fm.get(k) for k in ("kind", "scope", "supports", "against", "null", "relations",
                                                              "searches")},
                                   sort_keys=True, default=str) + body)
        if item_id in self.points:
            c = self.points[item_id]
            return sha8(json.dumps({k: c.fm.get(k) for k in ("kind", "says", "against", "order", "scope")},
                                   sort_keys=True, default=str)
                        + "\0".join(f"{k}\0{norm(v)}" for k, v in c.secs.items()))
        if item_id in self.searches:
            s = dict(self.searches[item_id])
            ids = read_ids(self, s)
            s["_ids"] = sha8("\n".join(ids)) if ids is not None else None
            return fp_obj(s, skip=("note",))
        m = self.marker(item_id)
        if m is not None:
            return fp_obj(m)
        for rel in self.relations or []:
            if isinstance(rel, dict) and rel.get("id") == item_id:
                return fp_obj(rel)
        return None

    def marker(self, mid):
        for m in self.markers or []:
            if isinstance(m, dict) and m.get("id") == mid:
                return m
        return None

    def all_fingerprints(self):
        out = {rid: self.fingerprint(rid) for rid in self.records}
        out.update({cid: self.fingerprint(cid) for cid in self.claims})
        out.update({m["id"]: self.fingerprint(m["id"]) for m in self.markers or [] if isinstance(m, dict) and m.get("id")})
        out.update({r["id"]: self.fingerprint(r["id"]) for r in self.relations or [] if isinstance(r, dict) and r.get("id")})
        out.update({s: self.fingerprint(s) for s in self.searches})
        return out

    def deps(self, item_id):
        """What an item was written against: cited records, searches and other harnesses' cards."""
        if item_id in self.claims:
            c = self.claims[item_id]
            return (list(c.get("supports", [])) + list(c.get("against", [])) + list(c.get("null", []))
                    + list(c.get("searches", [])) + list(c.get("ext", [])))
        if self.marker(item_id) is not None:
            return list(self.marker(item_id).get("chain") or [])
        if item_id in self.records:
            return list(self.records[item_id].get("ext") or [])
        for rel in self.relations or []:
            if isinstance(rel, dict) and rel.get("id") == item_id:
                return [x for x in (rel.get("from"), rel.get("to")) if x and ":" in str(x)] + list(rel.get("ext") or [])
        if item_id in (self.marks or {}):
            return list((self.marks[item_id] or {}).get("claims") or [])
        if item_id in self.points:
            pt = self.points[item_id]
            says = [c for s in point_sections(self, pt) for c in s["main"] + s["also"]]
            return list(dict.fromkeys(says + list(pt.get("against", []))))
        sec = self.route_section(item_id)
        if sec is not None:            # the glue of a section is written against the statements it places
            return list(sec.get("items") or [])
        return None

    def route_section(self, item_id):
        """A section of a route, named <route>/<section id>; its glue is anchored to what it places."""
        name, _, sid = str(item_id).partition("/")
        for sec in (self.routes.get(name) or {}).get("sections") or []:
            if sid and sec.get("id") == sid:
                return sec
        return None

    def key_members(self, v):
        """The keys a value of the key role stands for: a family declared in vocab.yaml under the key role
        ({keys: [...]}, reached by its name or an alias) stands for its members; any other value for itself."""
        if not v:
            return []
        fams = (self.vocab or {}).get(self.schema.get("key_role", "target")) or {}
        for canon, info in fams.items():
            if isinstance(info, dict) and info.get("keys") and (v == canon or v in (info.get("aliases") or [])):
                return list(info["keys"])
        return [v]

    def known_names(self):
        """Canonical names and their aliases from vocab.yaml, the items, and the class members."""
        names = {}
        for it in self.items or []:
            if isinstance(it, dict) and it.get("id"):
                d = names.setdefault(self.schema["subject"], {})
                d[it["id"]] = it["id"]
                for a in it.get("aliases") or []:
                    d[a] = it["id"]
        for field, entries in (self.vocab or {}).items():
            for canon, info in (entries or {}).items():
                names.setdefault(field, {})[canon] = canon
                for a in (info or {}).get("aliases", []) if isinstance(info, dict) else []:
                    names[field][a] = canon
        for c in self.classes or []:
            for g in c.get("members", []) if isinstance(c, dict) else []:
                names.setdefault("target", {})[g] = g
        for m in self.markers or []:
            for s in (m.get("sites") or []) if isinstance(m, dict) else []:
                if s.get("protein"):
                    names.setdefault("target", {})[s["protein"]] = s["protein"]
        return names


# ---------------------------------------------------------------- checks
def to_molar(value, unit):
    f = MOLAR.get(unit)
    return None if f is None or value is None else float(value) * f


def check_sources(P, E):
    evidence = set((P.cfg.get("evidence") or {}).keys())
    for sid, s in P.sources.items():
        typ = s.get("type")
        if typ not in SOURCE_TYPES:
            E.append(("ERR", "SOURCE-TYPE", sid, f"type {typ!r} (one of {sorted(SOURCE_TYPES)})"))
        own = typ in ACCESS_OWN_TYPES
        if own:
            if s.get("access") != "own":
                E.append(("ERR", "NOT-OPEN", sid, f"a {typ} source is the user's own material: access own"))
        elif s.get("access") != "open":
            E.append(("ERR", "NOT-OPEN", sid, f"access {s.get('access')!r}: only openly accessible sources are taken in"))
        for f in (() if own else ("url", "license", "terms_url", "checked")):
            if not s.get(f):
                E.append(("ERR", "SOURCE-TERMS", sid, f"missing {f}"))
        depth = P.depth(sid)
        if depth not in DEPTHS:
            E.append(("ERR", "SOURCE-DEPTH", sid, f"depth {depth!r} (one of {DEPTHS})"))
        if depth == "method":
            ns = str(s.get("method") or "")
            if not ns:
                E.append(("ERR", "SOURCE-DEPTH", sid, "a source read with method-harness names it (method: <ns>)"))
            elif ns not in evidence:
                E.append(("ERR", "SOURCE-DEPTH", sid, f"method: {ns} has no [evidence.{ns}] command in harness.toml"))
        if typ in ("paper", "preprint", "review", "book"):
            missing = [f for f in ("authors", "year") if not s.get(f)]
            if not (s.get("doi") or s.get("url")):
                missing.append("doi or url")
            if missing:
                E.append(("WARN", "BIB-FIELDS", sid, f"for the bibliography: missing {', '.join(missing)}"))
        if s.get("state", "current") not in SOURCE_STATES:
            E.append(("ERR", "SOURCE-STATE", sid, f"state {s.get('state')!r}"))
        if s.get("substitute") is not None and not str(s.get("substitute")).strip():
            E.append(("ERR", "SUBSTITUTE", sid, "a substitute needs the reason the original was replaced"))
        if s.get("substitute") and not s.get("substitute_confirmed"):
            E.append(("WARN", "SUBSTITUTE-UNCONFIRMED", sid, "substitute in use without the user's confirmation"))
        if not own and "書誌" not in s.secs and "Bibliography" not in s.secs:
            E.append(("WARN", "SOURCE-BIB", sid, "no ## 書誌 section"))


def check_records(P, E):
    names = P.known_names()
    for rid, r in P.records.items():
        if not ID_RE.match(rid):
            E.append(("ERR", "BAD-ID", rid, "ids are letters, digits, '.', '_' and '-'"))
        src = P.sources.get(r.get("src"))
        if src is None:
            E.append(("ERR", "REC-SOURCE", rid, f"src {r.get('src')!r} is not a source card")); continue
        if not r.get("loc"):
            E.append(("ERR", "REC-LOC", rid, "no locator (loc)"))
        ex = r.get("extraction")
        if ex not in EXTRACTION:
            E.append(("ERR", "REC-EXTRACT", rid, f"extraction {ex!r} (one of {sorted(EXTRACTION)})"))
        if ex == "figure-read":
            rd = r.get("reading") or {}
            for f in ("method", "calibration", "error"):
                if not rd.get(f):
                    E.append(("ERR", "FIGURE-READ", rid, f"a value read from a figure needs reading.{f}"))
        if r.get("provenance", "primary") not in PROVENANCE:
            E.append(("ERR", "REC-PROVENANCE", rid, f"provenance {r.get('provenance')!r}"))
        if r.get("provenance") == "cited" and not (r.get("origin") or {}).get("ref"):
            E.append(("WARN", "CITED-ORIGIN", rid, "a cited value names the original (origin.ref)"))
        if r.get("provenance") == "method-reading" and not r.get("ext"):
            E.append(("ERR", "REC-EXT", rid, "a record taken from a method-harness reading cites its cards (ext: [ns:id])"))
        if r.get("supersedes") and r["supersedes"] not in P.records:
            E.append(("WARN", "SUPERSEDES", rid, f"supersedes {r['supersedes']}, which is not in the records"))
        if r.get("same_data_as") and r["same_data_as"] not in P.records:
            E.append(("ERR", "SAME-DATA", rid, f"same_data_as {r['same_data_as']} not found"))
        if r.get("src_release") and src.get("release") and str(r["src_release"]) != str(src.get("release")):
            E.append(("WARN", "STALE-SOURCE", rid, f"{src.id} is now {src.get('release')}, record taken from {r['src_release']}"))
        if r.get("direction") is not None and r["direction"] not in P.directions():
            E.append(("ERR", "DIRECTION", rid, f"direction {r['direction']!r} (one of {sorted(P.directions())})"))
        about = r.get("about") or {}
        allowed = list(P.schema["roles"]) + (["class"] if P.classes else [])   # the atlas files records by class
        unknown = [k for k in about if k not in allowed]
        if unknown:
            E.append(("WARN", "ROLE", rid, f"about names {unknown}, which [schema].roles does not declare"))
        if r.get("direction") is not None:
            missing = [k for k in P.schema.get("required") or [] if not about.get(k)]
            if missing:
                E.append(("WARN", "ROLE-MISSING", rid, f"no {', '.join(missing)} (required by [schema])"))
        check_ext(P, rid, r.get("ext"), E)
        role = P.schema.get("key_role", "target")
        if r.get("as_written") and about.get(role):
            said = P.key_members(names.get(role, {}).get(r["as_written"], r["as_written"]))
            got = P.key_members(about[role])
            if len(said) > 1 and set(got) < set(said):
                E.append(("WARN", "KEY-NARROW", rid, f"{role} {about[role]!r} is narrower than the source's "
                          f"wording {r['as_written']!r} ({', '.join(said)})"))
        for field, val in about.items():
            known = names.get(field)
            if field == role and not P.classes:
                continue   # keys are an open set unless classes list their members; vocab.yaml declares families
            if known and isinstance(val, str) and val not in known:
                E.append(("WARN", "VOCAB", rid, f"{field} {val!r} is not in vocab.yaml"))
        fig = r.get("figure")
        if fig:
            if not isinstance(fig, dict) or not fig.get("file"):
                E.append(("ERR", "FIGURE", rid, "figure: {file (under the cache), caption}"))
            elif not OPEN_FIGURE_LICENSES.match(str(src.get("license") or "")):
                E.append(("ERR", "FIGURE-LICENSE", rid, f"{src.id} is {src.get('license')!r}: show its figures only "
                          "under CC BY, CC0 or public domain; keep the locator instead"))
            elif not (P.path("cache", "cache") / fig["file"]).is_file():
                E.append(("WARN", "FIGURE", rid, f"figure file {fig['file']} not in the cache"))
        check_value(rid, r, E)


def check_value(rid, r, E):
    raw = r.get("raw")
    if raw is None:
        unit = r.get("unit")
        if unit and unit not in MOLAR and unit not in OTHER_UNITS:
            E.append(("WARN", "UNIT", rid, f"unit {unit!r} is not in the unit table"))
        return
    if not isinstance(raw, dict) or "value" not in raw or "unit" not in raw:
        E.append(("ERR", "UNIT", rid, "raw holds the source's value and unit")); return
    if raw["unit"] not in MOLAR and raw["unit"] not in OTHER_UNITS:
        E.append(("WARN", "UNIT", rid, f"unit {raw['unit']!r} is not in the unit table"))
    if r.get("unit") == "p" and raw["unit"] in MOLAR:
        if not r.get("conversion"):
            E.append(("ERR", "CONVERSION", rid, "a converted value records its conversion"))
        m = to_molar(raw["value"], raw["unit"])
        if m and r.get("value") is not None and abs(-math.log10(m) - float(r["value"])) > 0.05:
            E.append(("ERR", "CONVERSION", rid, f"p = {r['value']} but -log10({raw['value']} {raw['unit']}) = {-math.log10(m):.2f}"))


def record_key(r, P=None):
    if P is not None:
        return P.key_of(r)
    a = r.get("about") or {}
    return tuple(a.get(k) for k in KEY_FIELDS)


def check_ext(P, item, refs, E):
    """References to other harnesses (ns:id): the namespace answers, the id exists, the anchor is current."""
    if not refs:
        return
    if not isinstance(refs, list):
        E.append(("ERR", "EXT", item, "ext is a list of ns:id")); return
    an = (P.anchors or {}).get(item) or {}
    for ref in refs:
        ns, _, rid = str(ref).partition(":")
        if not rid:
            E.append(("ERR", "EXT", item, f"{ref}: ext references are ns:id")); continue
        fps, err = P.ext_fingerprints(ns)
        if err:
            E.append(("ERR", "EXT", item, err)); continue
        if rid not in fps:
            E.append(("ERR", "EXT", item, f"{ref} not found")); continue
        if ref not in an:
            E.append(("WARN", "NO-ANCHOR", item, f"{ref} not anchored (run anchor {item})"))
        elif an[ref] != fps[rid]:
            E.append(("WARN", "STALE", item, f"{ref} changed since this was written; reread and anchor"))


def conflicts(P, spread=1.0):
    """Opposite directions under the same key, and potency spread wider than `spread` log units."""
    by_key, out = {}, []
    for rid, r in P.records.items():
        if r.get("same_data_as"):
            continue
        by_key.setdefault(P.key_of(r), []).append(rid)
    for key, ids in sorted(by_key.items(), key=lambda kv: str(kv[0])):
        dirs = {P.records[i].get("direction") for i in ids} - {None}
        if {"up", "down"} <= dirs:
            out.append({"kind": "direction", "key": key, "records": ids})
        vals = [float(P.records[i]["value"]) for i in ids if P.records[i].get("unit") == "p" and P.records[i].get("value") is not None]
        if len(vals) >= 2 and max(vals) - min(vals) > spread:
            out.append({"kind": "spread", "key": key, "records": ids, "range": [min(vals), max(vals)]})
    return out


def condition_diff(P, ids):
    """Condition fields that differ among the records: candidate explanations, not conclusions."""
    fields = {}
    for i in ids:
        for k, v in (P.records[i].get("conditions") or {}).items():
            fields.setdefault(k, set()).add(json.dumps(v, sort_keys=True, ensure_ascii=False))
    return {k: sorted(v) for k, v in fields.items() if len(v) > 1}


def classify(P, claim):
    """共通 / 条件つき / 食い違い / 単独 from the cited records."""
    sup = [i for i in claim.get("supports", []) if i in P.records]
    against = [i for i in claim.get("against", []) if i in P.records]
    if claim.get("kind") == "gap":
        return "gap"
    sources = {P.records[i].get("src") for i in sup if not P.records[i].get("same_data_as")}
    ctx = P.schema.get("context")
    contexts = {(P.records[i].get("about") or {}).get(ctx) for i in sup} if ctx else set()
    if against:
        return "conflict"
    if len(sources) <= 1:
        return "single"
    if not ctx or len(contexts) >= 2:
        return "common"
    return "conditional"


CLASS_JA = {"common": "共通", "conditional": "条件つき", "conflict": "食い違い", "single": "単独", "gap": "空白"}


def check_claims(P, E):
    for cid, c in P.claims.items():
        if c.kind == "gap":
            check_gap(P, cid, c, E); continue
        sup, against, null = c.get("supports", []), c.get("against", []), c.get("null", [])
        if not sup and not against and not null:
            E.append(("ERR", "CLAIM-CITES", cid, "a summary statement cites records"))
        for rid in list(sup) + list(against) + list(null):
            if rid not in P.records:
                E.append(("ERR", "CLAIM-CITES", cid, f"record {rid} not found"))
        for rid, rel in (c.get("relations") or {}).items():
            if rel not in RELATIONS:
                E.append(("ERR", "RELATION", cid, f"{rid}: relation {rel!r}"))
        if "文" not in c.secs and "Statement" not in c.secs:
            E.append(("ERR", "CLAIM-TEXT", cid, "no ## 文 section"))
        scope = c.get("scope") or {}
        for field, allowed in scope.items():
            allowed = allowed if isinstance(allowed, list) else [allowed]
            seen = {(P.records[i].get("about") or {}).get(field) for i in sup if i in P.records}
            seen |= {(P.records[i].get("conditions") or {}).get(field) for i in sup if i in P.records}
            wider = [v for v in allowed if v not in seen]
            if wider:
                E.append(("WARN", "GENERALIZES", cid, f"scope {field} includes {wider}, which no supporting record covers"))
        for rid in sup:
            src = P.sources.get((P.records.get(rid) or {}).get("src"))
            if src is not None and src.get("state") == "retracted":
                E.append(("ERR", "RETRACTED", cid, f"supported by {rid} from retracted {src.id}"))
            if src is not None and P.depth(src.id) in ("bib", "abstract", "skim"):
                E.append(("WARN", "SHALLOW", cid, f"{rid} comes from {src.id}, read only as {P.depth(src.id)}"))
        anchored(P, cid, list(sup) + list(against) + list(null), E)
        check_ext(P, cid, c.get("ext"), E)


def matches(scope, r):
    """A record falls in a scope when every scope role is named by the record with an allowed value."""
    a = dict(r.get("conditions") or {})
    a.update(r.get("about") or {})
    for field, allowed in (scope or {}).items():
        allowed = allowed if isinstance(allowed, list) else [allowed]
        if a.get(field) not in allowed:
            return False
    return True


def today(P):
    t = (P.cfg.get("project") or {}).get("today")
    return datetime.date.fromisoformat(str(t)) if t else datetime.date.today()


def check_gap(P, cid, c, E):
    """A gap statement ("no work found on ...") rests on searches, not on records."""
    if "文" not in c.secs and "Statement" not in c.secs:
        E.append(("ERR", "CLAIM-TEXT", cid, "no ## 文 section"))
    if not c.get("scope"):
        E.append(("ERR", "GAP-SCOPE", cid, "a gap names the cell it is about (scope)"))
    searches = c.get("searches") or []
    if not searches:
        E.append(("ERR", "GAP-SEARCH", cid, "a gap statement cites the searches that found nothing"))
    max_age = int((P.cfg.get("gap") or {}).get("max_age_days", 365))
    for sid in searches:
        s = P.searches.get(sid)
        if s is None:
            E.append(("ERR", "GAP-SEARCH", cid, f"search {sid} not found")); continue
        ids = read_ids(P, s) or []
        if any(i not in (s.get("decisions") or {}) for i in ids):
            E.append(("WARN", "GAP-SCREEN", cid, f"search {sid} has unscreened results"))
        try:
            age = (today(P) - datetime.date.fromisoformat(str(s.get("date")))).days
        except ValueError:
            age = None
        if age is not None and age > max_age:
            E.append(("WARN", "GAP-OLD", cid, f"search {sid} is {age} days old; search again before relying on it"))
    filled = [rid for rid, r in P.records.items() if not r.get("same_data_as") and r.get("direction") is not None
              and matches(c.get("scope"), r)]
    if filled:
        E.append(("ERR", "GAP-FILLED", cid, f"records fall in the gap: {', '.join(filled)}"))
    anchored(P, cid, list(searches), E)


def anchored(P, item, deps, E):
    an = (P.anchors or {}).get(item) or {}
    for d in deps:
        live = P.fingerprint(d)
        if live is None:
            continue
        if d not in an:
            E.append(("WARN", "NO-ANCHOR", item, f"{d} not anchored (run anchor {item})"))
        elif an[d] != live:
            E.append(("WARN", "STALE", item, f"{d} changed since this was written; reread and anchor"))


def check_markers(P, E):
    class_ids = {c.get("id") for c in P.classes or [] if isinstance(c, dict)}
    for m in P.markers or []:
        mid = m.get("id") if isinstance(m, dict) else None
        if not mid:
            E.append(("ERR", "MARKER", "?", "a marker needs an id")); continue
        if m.get("class") not in class_ids:
            E.append(("ERR", "MARKER", mid, f"class {m.get('class')!r} not in classes.yaml"))
        if m.get("direction") not in P.directions():
            E.append(("ERR", "MARKER", mid, f"expected direction (one of {sorted(P.directions())})"))
        chain = m.get("chain") or []
        if not chain and m.get("status", "open") != "open":
            E.append(("ERR", "MARKER-CHAIN", mid, "a marker without supporting records stays open"))
        for rid in chain:
            if rid not in P.records:
                E.append(("ERR", "MARKER-CHAIN", mid, f"record {rid} not found"))
        if m.get("status") == "open" and not m.get("note"):
            E.append(("WARN", "MARKER-OPEN", mid, "an open marker says what is missing (note)"))
        anchored(P, mid, chain, E)


def check_map(P, E):
    nodes = (P.map or {}).get("nodes") or {}
    class_ids = {c.get("id") for c in P.classes or [] if isinstance(c, dict)}
    pathways = {}
    for r in P.records.values():
        if r.get("kind") == "pathways":
            tgt = (r.get("about") or {}).get("target")
            for pw in r.get("value") or []:
                pathways.setdefault(pw.get("id"), set()).add(tgt)
    members = {c["id"]: set(c.get("members", [])) for c in P.classes or [] if isinstance(c, dict) and c.get("id")}
    for c in P.classes or []:
        chosen = (c.get("pathway") or {}) if isinstance(c, dict) else {}
        if "id" not in chosen:
            continue
        if not chosen.get("reason"):
            E.append(("ERR", "CLASS-PATHWAY", c["id"], "a chosen pathway (or none) gives its reason"))
        elif chosen["id"] and not (members.get(c["id"], set()) & pathways.get(chosen["id"], set())):
            E.append(("ERR", "CLASS-PATHWAY", c["id"], f"no member of the class is in {chosen['id']}"))
    for n in nodes:
        if n not in class_ids and not str(n).startswith("ext-"):
            E.append(("ERR", "MAP-NODE", n, "node is not a class (external nodes start with ext-)"))
    for e in (P.map or {}).get("edges") or []:
        a, b, basis = e.get("from"), e.get("to"), e.get("basis")
        tag = f"{a}->{b}"
        if a not in nodes or b not in nodes:
            E.append(("ERR", "MAP-EDGE", tag, "both ends must be nodes")); continue
        if not basis:
            E.append(("ERR", "MAP-EDGE", tag, "an edge names its basis (a pathway id in the records)")); continue
        genes = pathways.get(basis)
        if genes is None:
            E.append(("ERR", "MAP-EDGE", tag, f"pathway {basis} is in no pathways record")); continue
        for end in (a, b):
            if end in members and not (members[end] & genes):
                E.append(("ERR", "MAP-EDGE", tag, f"no member of {end} is in {basis}"))


def check_coverage(P, E):
    """Each unit (section paragraph, figure panel, table, supplement item) of a paper source is either
    taken into records or excluded with a reason; every record from that source lies in some unit."""
    for sid, s in P.sources.items():
        cov = s.get("coverage")
        if not cov:
            if s.get("type") in ("paper", "preprint") and P.depth(sid) in ("records", "method"):
                E.append(("WARN", "COVERAGE", sid, "a paper taken into records has no coverage ledger"))
            continue
        ledger = load_yaml(P.root / cov, {})
        used = set()
        for unit, entry in (ledger or {}).items():
            if isinstance(entry, dict) and entry.get("todo") and not (entry.get("records") or entry.get("none")):
                E.append(("WARN", "COVERAGE-TODO", sid, f"unit {unit} not read yet")); continue
            if not isinstance(entry, dict) or not (entry.get("records") or entry.get("none")):
                E.append(("ERR", "COVERAGE", sid, f"unit {unit}: records or a reason (none)")); continue
            if not entry.get("fp"):
                E.append(("WARN", "COVERAGE-FP", sid, f"unit {unit}: no fingerprint of the source text"))
            for rid in entry.get("records") or []:
                if rid not in P.records:
                    E.append(("ERR", "COVERAGE", sid, f"unit {unit}: record {rid} not found"))
                used.add(rid)
        for rid, r in P.records.items():
            if r.get("src") == sid and rid not in used:
                E.append(("ERR", "COVERAGE", sid, f"record {rid} is in no unit of the ledger"))


def check_searches(P, E):
    for sid, s in P.searches.items():
        for f in ("database", "date", "count", "ids_file"):
            if s.get(f) in (None, ""):
                E.append(("ERR", "SEARCH", sid, f"missing {f}"))
        if s.get("seed"):
            seed = str(s["seed"])
            if ":" not in seed and seed not in P.sources:
                E.append(("ERR", "SEARCH-SEED", sid, f"seed {seed} is not a source card"))
            if s.get("direction") not in ("backward", "forward"):
                E.append(("ERR", "SEARCH-SEED", sid, "a citation search goes backward (references) or forward (citing works)"))
        elif s.get("query") in (None, ""):
            E.append(("ERR", "SEARCH", sid, "missing query (or seed for a citation search)"))
        for it in s.get("items") or []:
            if P.items and P.item(it) is None:
                E.append(("ERR", "SEARCH", sid, f"item {it} not in items.yaml"))
        if not s.get("terms"):
            E.append(("WARN", "SEARCH-TERMS", sid, "name the source card of the search service and its terms (terms)"))
        elif s["terms"] not in P.sources:
            E.append(("ERR", "SEARCH-TERMS", sid, f"terms {s['terms']} is not a source card"))
        ids = read_ids(P, s)
        if ids is None:
            E.append(("ERR", "SEARCH", sid, f"ids file {s.get('ids_file')} not found")); continue
        if s.get("ids_fp") and s["ids_fp"] != sha8("\n".join(ids)):
            E.append(("WARN", "SEARCH-CHANGED", sid, "the ids file changed after the search was recorded"))
        if s.get("count") is not None and int(s["count"]) != len(ids):
            E.append(("WARN", "SEARCH", sid, f"count {s['count']} but {len(ids)} ids in the file"))
        dec = s.get("decisions") or {}
        unscreened = [i for i in ids if dec.get(i) is None]
        if unscreened:
            E.append(("WARN", "SCREEN", sid, f"{len(unscreened)} of {len(ids)} not screened: "
                      + ", ".join(unscreened[:5]) + (" …" if len(unscreened) > 5 else "")))
        for i in ids:
            d = dec.get(i)
            if d is None:
                continue
            elif d.get("decision") == "exclude" and not d.get("reason"):
                E.append(("ERR", "SCREEN", sid, f"{i} excluded without a reason"))
            elif d.get("src") and d["src"] not in P.sources:
                E.append(("ERR", "SCREEN", sid, f"{i}: src {d['src']} is not a source card"))


def read_ids(P, s):
    f = P.root / str(s.get("ids_file", ""))
    if not f.is_file():
        return None
    return [x.strip() for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def check_items(P, E):
    seen = set()
    for it in P.items or []:
        iid = it.get("id") if isinstance(it, dict) else None
        if not iid or not ID_RE.match(str(iid)):
            E.append(("ERR", "ITEM", str(iid), "an item has an id of letters, digits, '.', '_' and '-'")); continue
        if iid in seen:
            E.append(("ERR", "ITEM", iid, "duplicate item id"))
        seen.add(iid)
        if not it.get("name"):
            E.append(("ERR", "ITEM", iid, "an item has a name"))
        if it.get("src") and it["src"] not in P.sources:
            E.append(("ERR", "ITEM", iid, f"src {it['src']} is not a source card"))
        if not it.get("ids") and not it.get("unresolved"):
            E.append(("WARN", "ITEM-RESOLVE", iid, "no database ids and no reason (unresolved) why not"))
        if it.get("same_as") and P.item(it["same_as"]) is None:
            E.append(("ERR", "ITEM", iid, f"same_as {it['same_as']} not an item"))


def check_marks(P, E):
    labels = (P.cfg.get("marks") or {}).get("labels") or {}
    for iid, m in (P.marks or {}).items():
        if P.item(iid) is None:
            E.append(("ERR", "MARK", iid, "a mark is on an item of items.yaml")); continue
        if not isinstance(m, dict) or not m.get("label"):
            E.append(("ERR", "MARK", iid, "a mark has a label")); continue
        if labels and m["label"] not in labels:
            E.append(("ERR", "MARK", iid, f"label {m['label']!r} is not in [marks].labels"))
        by = m.get("by", "user")
        if by not in MARK_BY:
            E.append(("ERR", "MARK", iid, f"by {by!r} (user or records)"))
        claims = m.get("claims") or []
        for cid in claims:
            if cid not in P.claims:
                E.append(("ERR", "MARK", iid, f"claim {cid} not found"))
        if by == "records":
            if not claims:
                E.append(("ERR", "MARK-BASIS", iid, "a mark supported by records cites the summary statements"))
            else:
                anchored(P, iid, claims, E)


def resolvable(P, ref):
    ref = str(ref)
    if ":" in ref:
        return P.fingerprint(ref) is not None
    return ref in P.sources or ref in P.records or ref in P.claims or P.item(ref) is not None


def check_relations(P, E):
    seen = set()
    for rel in P.relations or []:
        rid = rel.get("id") if isinstance(rel, dict) else None
        if not rid:
            E.append(("ERR", "REL", "?", "a relation has an id")); continue
        if rid in seen:
            E.append(("ERR", "REL", rid, "duplicate relation id"))
        seen.add(rid)
        for end in ("from", "to"):
            if not rel.get(end) or not resolvable(P, rel[end]):
                E.append(("ERR", "REL", rid, f"{end} {rel.get(end)!r} is not a source, record, claim, item or ns:id"))
        if rel.get("type") not in WORK_RELATIONS:
            E.append(("ERR", "REL", rid, f"type {rel.get('type')!r} (one of {sorted(WORK_RELATIONS)})"))
        if rel.get("type") == "other" and not rel.get("note"):
            E.append(("ERR", "REL", rid, "a relation of type other says what it is (note)"))
        if not rel.get("src") or not rel.get("loc"):
            E.append(("ERR", "REL-BASIS", rid, "a relation names where it is stated (src and loc)"))
        elif rel["src"] not in P.sources:
            E.append(("ERR", "REL-BASIS", rid, f"src {rel['src']} is not a source card"))
        ext = [x for x in (rel.get("from"), rel.get("to")) if x and ":" in str(x)] + list(rel.get("ext") or [])
        check_ext(P, rid, ext, E)


def keys_of(d):
    """The keys a node, group, item or record value holds: `keys`, or the alias `genes` / `gene`
    (biology projects); a key is whatever the key role names (a gene, a lemma, a module)."""
    if not isinstance(d, dict):
        return []
    v = d.get("keys") or d.get("genes") or ([d["key"]] if d.get("key") else []) or ([d["gene"]] if d.get("gene") else [])
    return list(v)


node_genes = keys_of   # older name


def set_membership(P):
    """Named sets (pathways, modules, chapters) and the keys they hold, from records of kind
    [diagram].set_kind (default pathways): value is a list of {id, name}; about[key_role] is the key."""
    kind = (P.cfg.get("diagram") or {}).get("set_kind", "pathways")
    role = P.schema.get("key_role", "target")
    sets, names = {}, {}
    for r in P.records.values():
        if r.get("kind") == kind:
            for s in r.get("value") or []:
                if isinstance(s, dict) and s.get("id"):
                    sets.setdefault(s["id"], set()).add((r.get("about") or {}).get(role))
                    names[s["id"]] = s.get("name")
    return sets, names


def edge_set(el):
    return el.get("within") or el.get("pathway")


def auto_interventions(P, dg):
    """Intervention marks derived from mechanism records: an item whose mechanism names a gene of a node
    is drawn on that node, with the mechanism record as its (database) basis."""
    if not dg.get("auto_interventions"):
        return []
    by_gene = {}
    for nid, n in (dg.get("nodes") or {}).items():
        for g in node_genes(n):
            by_gene.setdefault(g, nid)
    only = set(dg.get("auto_items") or [])
    out, seen = [], set()
    for rid, r in P.live_records().items():
        if r.get("kind") not in ("mechanism", "target-activity", "classification", "description"):
            continue
        a = r.get("about") or {}
        item = a.get(P.schema["subject"])
        genes = keys_of(r.get("value") or {}) if r.get("kind") in ("classification", "description") \
            else [a.get(P.schema.get("key_role", "target"))]
        source = {"classification": "class", "description": "description", "mechanism": "measured",
                  "target-activity": "measured"}[r.get("kind")]
        main = r.get("kind") != "target-activity" or (r.get("target") or {}).get("main", True)
        gene = next((g for g in genes if g in by_gene), None)
        it = P.item(item) or {}
        if gene is None or (only and item not in only) or it.get("same_as"):
            continue
        key = (item, by_gene[gene])
        if key in seen:
            for el in out:
                if (el["item"], el["at"]) == key:
                    el["basis"].append(rid)
                    if source not in el["sources"]:
                        el["sources"].append(source)
                    el["main"] = el["main"] or main
            continue
        seen.add(key)
        out.append({"id": f"x-{item}-{by_gene[gene]}", "item": item, "at": by_gene[gene], "basis": [rid], "auto": True,
                    "sources": [source], "main": main})
    claimed = {(el.get("item"), el.get("at")) for el in dg.get("interventions") or []}
    return [el for el in out if (el["item"], el["at"]) not in claimed]


def diagram_elements(dg, P=None):
    """(id, kind, element) for every drawn element of a diagram that needs a basis."""
    if P is not None:
        for el in auto_interventions(P, dg):
            yield el["id"], "interventions", el
    for kind in ("edges", "interventions", "markers"):
        for el in dg.get(kind) or []:
            if isinstance(el, dict):
                yield el.get("id"), kind, el
    for nid, n in (dg.get("nodes") or {}).items():
        if isinstance(n, dict) and (n.get("claim") or n.get("basis")):
            yield nid, "nodes", n


def element_state(P, el):
    """supported, conflict (the claim's records disagree), inferred (records of a database or an
    inference only, drawn dashed) or missing."""
    if el.get("claim") in P.claims:
        return "conflict" if classify(P, P.claims[el["claim"]].fm) == "conflict" else "supported"
    if el.get("basis") or el.get("marker") or edge_set(el):
        return "inferred"
    if el.get("status") == "unverified":
        return "unverified"
    return "missing"


HEDGES = ("とされる", "未確認", "データベース", "Reactome", "ChEMBL", "推論", "報告がある", "考えられる")


def check_story(P, did, dg, E):
    """The reading text of a diagram: every paragraph cites drawn elements; every element is read somewhere;
    a paragraph that cites only database or unverified elements says so."""
    story = dg.get("story") or []
    if not story:
        return
    ids = set(dg.get("nodes") or {}) | {eid for eid, _, _ in diagram_elements(dg, P)}
    seen = set()
    for i, para in enumerate(story, 1):
        pid = para.get("id") or f"p{i}"
        refs = para.get("refs") or []
        if not para.get("text"):
            E.append(("ERR", "STORY", f"{did}/{pid}", "a paragraph has text"))
        if not refs:
            E.append(("ERR", "STORY", f"{did}/{pid}", "a paragraph cites the elements it reads (refs)"))
        for r in refs:
            if r not in ids:
                E.append(("ERR", "STORY", f"{did}/{pid}", f"ref {r} is not an element of the diagram"))
            seen.add(r)
        _, hs = P.highlight_set()
        gids = {g.get("id") for g in hs.get("groups") or [] if isinstance(g, dict)}
        for gname in para.get("groups") or []:
            if gname not in gids:
                E.append(("ERR", "STORY", f"{did}/{pid}", f"group {gname} is not in the highlight set"))
        els = {eid: el for eid, _, el in diagram_elements(dg, P)}
        states = {element_state(P, els[r]) for r in refs if r in els}
        if states and states <= {"inferred", "unverified"} and not any(h in str(para.get("text")) for h in HEDGES):
            E.append(("WARN", "STORY-HEDGE", f"{did}/{pid}", "cites only database or unverified elements; say so (とされる, 未確認, Reactome …)"))
    for eid, kind, el in diagram_elements(dg, P):
        if kind in ("edges", "markers") and eid not in seen:
            E.append(("WARN", "STORY-UNCOVERED", f"{did}/{eid}", "no paragraph of the reading text reads this element"))


def check_diagrams(P, E):
    for did, dg in P.diagrams.items():
        nodes = dg.get("nodes") or {}
        if not dg.get("title"):
            E.append(("ERR", "DIAGRAM", did, "a diagram has a title"))
        for nid, n in nodes.items():
            if not isinstance(n, dict) or not isinstance(n.get("xy"), list) or len(n["xy"]) != 2:
                E.append(("ERR", "DIAGRAM", did, f"node {nid}: xy: [x, y]"))
        seen = set(nodes)
        pathways, _ = set_membership(P)
        for eid, kind, el in diagram_elements(dg, P):
            if kind != "nodes":
                if not eid:
                    E.append(("ERR", "DIAGRAM", did, f"an element of {kind} has an id")); continue
                if eid in seen:
                    E.append(("ERR", "DIAGRAM", did, f"duplicate element id {eid}"))
                seen.add(eid)
            tag = f"{did}/{eid}"
            if kind == "edges":
                for end in ("from", "to"):
                    if el.get(end) not in nodes:
                        E.append(("ERR", "DIAGRAM", tag, f"{end} {el.get(end)!r} is not a node"))
                if el.get("type", "activates") not in EDGE_TYPES:
                    E.append(("ERR", "DIAGRAM", tag, f"type {el.get('type')!r} (one of {sorted(EDGE_TYPES)})"))
                if edge_set(el):
                    sid_ = edge_set(el)
                    members = pathways.get(sid_)
                    if members is None:
                        E.append(("ERR", "DIAGRAM-BASIS", tag, f"set {sid_} is in no set record"))
                    else:
                        for end in ("from", "to"):
                            ng = keys_of(nodes.get(el.get(end)))
                            if ng and not (set(ng) & members):
                                E.append(("ERR", "DIAGRAM-BASIS", tag, f"no key of {el.get(end)} is in {sid_}"))
            elif kind != "nodes" and el.get("at") not in nodes:
                E.append(("ERR", "DIAGRAM", tag, f"at {el.get('at')!r} is not a node"))
            if kind == "interventions" and P.item(el.get("item")) is None:
                E.append(("ERR", "DIAGRAM", tag, f"item {el.get('item')!r} not in items.yaml"))
            if el.get("claim") and el["claim"] not in P.claims:
                E.append(("ERR", "DIAGRAM-BASIS", tag, f"claim {el['claim']} not found"))
            for rid in el.get("basis") or []:
                if rid not in P.records:
                    E.append(("ERR", "DIAGRAM-BASIS", tag, f"basis record {rid} not found"))
            if el.get("marker") and P.marker(el["marker"]) is None:
                E.append(("ERR", "DIAGRAM-BASIS", tag, f"marker {el['marker']} not found"))
            if element_state(P, el) == "missing":
                E.append(("ERR", "DIAGRAM-BASIS", tag, "every drawn element cites a claim, records or a shared set as basis "
                          "(dashed), or is marked status: unverified (grey)"))
            for sid in el.get("searches") or []:
                if sid not in P.searches:
                    E.append(("ERR", "DIAGRAM", tag, f"search {sid} not found"))
        check_story(P, did, dg, E)


def check_highlights(P, E):
    default = (P.cfg.get("highlight") or {}).get("default")
    if default and default not in P.highlights:
        E.append(("ERR", "HIGHLIGHT", default, "[highlight].default names no pool/highlights/<set>.yaml"))
    for sid, hs in P.highlights.items():
        if not hs.get("title"):
            E.append(("ERR", "HIGHLIGHT", sid, "a highlight set has a title"))
        seen = set()
        for g in hs.get("groups") or []:
            gid = g.get("id") if isinstance(g, dict) else None
            if not gid:
                E.append(("ERR", "HIGHLIGHT", sid, "a group has an id")); continue
            if gid in seen:
                E.append(("ERR", "HIGHLIGHT", sid, f"duplicate group {gid}"))
            seen.add(gid)
            if not re.match(r"^#[0-9a-fA-F]{6}$", str(g.get("color") or "")):
                E.append(("ERR", "HIGHLIGHT", sid, f"group {gid}: color #rrggbb"))
            if not keys_of(g) and not g.get("items") and g.get("scope") != "undefined":
                E.append(("WARN", "HIGHLIGHT", sid, f"group {gid} has no keys or items (scope: undefined if on purpose)"))
            for i in g.get("items") or []:
                if P.item(i) is None:
                    E.append(("ERR", "HIGHLIGHT", sid, f"group {gid}: item {i} not in items.yaml"))


VALUE_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])(\d[\d.,]*)\s*(µM|μM|uM|nM|mM|M|µg|mg|ng|%|倍|日|時間|h|min)"
                           r"(?![A-Za-z])")   # not the 38 of p38 MAPK


def glue_of(sec):
    return "\n".join(str(sec.get(k) or "") for k in ("lead", "after"))


def facts_behind(P, ids):
    """The words a section may lean on: the statements it places, their notes, and the values of the
    records they cite. Glue states no new fact, so a number that appears in none of these is suspect."""
    out = []
    for i in ids:
        c = P.claims.get(i)
        if c is None:
            continue
        out += list(c.secs.values())
        for rid in P.deps(i) or []:
            r = P.records.get(rid)
            if r:
                out += [str(r.get(k)) for k in ("value", "unit", "value_text") if r.get(k) is not None]
                out += [str(v) for v in (r.get("conditions") or {}).values()]
    return "\n".join(out)


def check_routes(P, E):
    known = set(P.claims) | {m.get("id") for m in P.markers or [] if isinstance(m, dict)} | \
        {c.get("id") for c in P.classes or [] if isinstance(c, dict)} | \
        {i.get("id") for i in P.items or [] if isinstance(i, dict)} | \
        {r.get("id") for r in P.relations or [] if isinstance(r, dict)} | set(P.searches)
    for name, rt in P.routes.items():
        placed = {}
        for sec in rt.get("sections") or []:
            sid = sec.get("id")
            if not sid:
                E.append(("ERR", "ROUTE", name, "a section has an id")); continue
            ids = list(sec.get("items") or [])
            for it in ids:
                if it not in known:
                    E.append(("ERR", "ROUTE", name, f"{sid}: item {it} not found"))
                elif it in placed:
                    E.append(("WARN", "ROUTE-TWICE", name, f"{it} is placed in {placed[it]} and {sid}"))
                else:
                    placed[it] = sid
            if sec.get("diagram") and sec["diagram"] not in P.diagrams:
                E.append(("ERR", "ROUTE", name, f"{sid}: diagram {sec['diagram']} not found"))
            glue = glue_of(sec)
            if glue.strip():
                if not ids:
                    E.append(("WARN", "GLUE-ALONE", f"{name}/{sid}", "つなぎの文だけで、引くまとめの文がない"))
                behind = facts_behind(P, ids)
                new = sorted({m.group(0) for m in VALUE_IN_TEXT.finditer(glue)
                              if m.group(1) not in behind})
                if new:
                    E.append(("WARN", "GLUE-NEW-FACT", f"{name}/{sid}",
                              "つなぎの文に、引いたまとめの文にない数値がある: " + "、".join(new[:5])))
                anchored(P, f"{name}/{sid}", [i for i in ids if i in P.claims], E)
        if rt.get("cover") == "claims":
            left = [c for c, v in P.claims.items() if v.kind == "claim" and c not in placed]
            if left:
                E.append(("WARN", "ROUTE-UNPLACED", name,
                          f"{len(left)} 件のまとめの文がどの節にも置かれていない: " + ", ".join(sorted(left)[:5])))


def against_of(P, cid):
    """What cuts against a statement: the records it lists as against or null, and the statements of the
    project that contradict it on the same key."""
    c = P.claims.get(cid)
    if c is None:
        return [], []
    sub = P.schema["subject"]

    def items_of(cl):
        v = (cl.get("scope") or {}).get(sub)
        return set(v if isinstance(v, list) else ([v] if v else []))

    def dirs_of(i):
        return {P.records[r].get("direction") for r in (P.deps(i) or []) if r in P.records}
    recs = [r for r in list(c.get("against", [])) + list(c.get("null", [])) if r in P.records]
    mine, want = items_of(c), {"up", "down"} - dirs_of(cid)
    others = [o for o, v in P.claims.items()
              if o != cid and v.kind == "claim" and mine & items_of(v) and want & dirs_of(o)]
    return recs, others


ROW_JA = {"match": "一致", "proxy": "代理", "choice": "選択", "outside": "外"}


def reader_cfg(P, key, default):
    return (P.cfg.get("reader") or {}).get(key, default)


def says_text(P, cid):
    c = P.claims.get(cid)
    return "" if c is None else "\n".join(str(v) for k, v in c.secs.items() if k in ("文", "Statement", "要点", "Point"))


def correspondence(P, cid):
    """Row by row, what a statement says against what the record actually did. A row is 一致 (the same
    thing), 代理 (a stand-in was measured), 選択 (the experimenters fixed something the sentence leaves
    open) or 外 (the sentence does not cover it). Derived from the roles, the conditions and the
    provenance the records already carry; a claim may add rows by hand in a `## 対応` table."""
    c = P.claims.get(cid)
    if c is None:
        return []
    said = says_text(P, cid)
    sub, ctx = P.schema["subject"], P.schema.get("context")
    rows = []
    for rid in list(c.get("supports", [])) + list(c.get("against", [])) + list(c.get("null", [])):
        r = P.records.get(rid)
        if r is None:
            continue
        ab = r.get("about") or {}

        def row(says, did, kind, note=""):
            rows.append({"record": rid, "src": r.get("src"), "says": says, "did": did,
                         "kind": kind, "note": note})
        for role in ("readout", P.schema["key"][-1] if P.schema.get("key") else "readout"):
            v = ab.get(role)
            if v:
                head = re.split(r"[ \u3000（(・]", str(v))[0]
                same = str(v) in said or (len(head) >= 3 and head in said)
                row(role, str(v), "match" if same else "proxy",
                    "" if same else "文はこの言葉で言っていない")
                break
        if ctx and ab.get(ctx):
            allowed = (c.get("scope") or {}).get(ctx)
            allowed = allowed if isinstance(allowed, list) else ([allowed] if allowed else [])
            row(ctx, str(ab[ctx]), "choice" if len(allowed) != 1 else "match",
                "系はこの一つに決めてある" if len(allowed) != 1 else "")
        for k, v in (r.get("conditions") or {}).items():
            row(k, str(v), "choice")
        if not r.get("n"):
            row("繰り返し", "記載なし", "outside")
        if r.get("provenance") not in (None, "primary"):
            row("出どころ", str(r.get("provenance")), "outside", "測り直しではない")
        if r.get("same_data_as"):
            row("同じデータ", str(r["same_data_as"]), "outside", "別の論文が同じ実験を載せている")
    for line in (c.secs.get("対応") or "").splitlines():
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0] not in ("言っていること", "---", ""):
            kind = next((k for k, j in ROW_JA.items() if j == cells[2]), cells[2])
            rows.append({"record": None, "src": None, "says": cells[0], "did": cells[1],
                         "kind": kind, "note": cells[3] if len(cells) > 3 else ""})
    return rows


def outside_rows(P, cids):
    """Everything a reading does not say outright: every row that is not 一致."""
    out = []
    for cid in cids:
        for r in correspondence(P, cid):
            if r["kind"] != "match":
                out.append({**r, "claim": cid})
    return out


def point_sections(P, pt):
    """A point reads in sections: at most a few key statements each (main), the rest only in the
    appendix (also). A flat `says` is one section of key statements."""
    secs = pt.get("sections")
    if secs:
        return [{"id": s.get("id") or f"s{i}", "title": s.get("title") or "",
                 "main": list(s.get("main") or []), "also": list(s.get("also") or []),
                 "read": read_of(s)}
                for i, s in enumerate(secs, 1) if isinstance(s, dict)]
    return [{"id": "s1", "title": "", "main": list(pt.get("says") or []), "also": [], "read": []}]


def read_of(sec):
    """How a section is read: our own text, the statements and the figures, in the order they are met.
    `lead` and `after` are the text that comes before and after everything else."""
    out = []
    if (sec.get("lead") or "").strip() if isinstance(sec.get("lead"), str) else False:
        out.append({"text": sec["lead"]})
    for it in sec.get("read") or []:
        if isinstance(it, str):
            out.append({"text": it})
        elif isinstance(it, dict):
            out.append(dict(it))
    if (sec.get("after") or "").strip() if isinstance(sec.get("after"), str) else False:
        out.append({"text": sec["after"]})
    return out


def read_texts(secs):
    return "\n\n".join(str(it.get("text") or "") for s in secs for it in s["read"] if it.get("text"))


def point_claims(P, pid):
    """Every statement a point uses, key ones first, in reading order."""
    out = []
    for s in point_sections(P, P.points[pid]):
        out += [c for c in s["main"] + s["also"] if c not in out]
    return out


READ_KEYS = {"text", "claim", "diagram", "term", "refs", "title"}
LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")


def term_words(P):
    """Every word a term card explains: its title, its aliases and the keys it covers."""
    out = {}
    for tid, t in P.terms.items():
        for w in [t.get("title"), t.get("word")] + list(t.get("aliases") or []) + list(t.get("covers") or []):
            if w:
                out.setdefault(str(w), tid)
    return out


def explain_words(P):
    """Words of the project's own vocabulary that a reader may not have: the names and aliases of the
    families of the roles `[reader].explain_roles` names (the key role by default)."""
    roles = reader_cfg(P, "explain_roles", None) or list((P.vocab or {}).keys())
    out = []
    for role in roles:
        for name, v in ((P.vocab or {}).get(role) or {}).items():
            out.append(str(name))
            out += [str(a) for a in ((v or {}).get("aliases") or [])]
    return sorted(set(out), key=len, reverse=True)


def mentions(word, text):
    w = re.escape(str(word))
    if re.fullmatch(r"[\x00-\x7f]+", str(word)):
        w = r"(?<![A-Za-z0-9])" + w + r"(?![A-Za-z0-9])"
    return re.search(w, text) is not None


def check_terms(P, E):
    """用語: a word is explained in our own words, in one place, with where we read it."""
    for tid, t in P.terms.items():
        if not (t.secs.get("説明") or t.secs.get("Explanation")):
            E.append(("ERR", "TERM-TEXT", tid, "用語の札には ## 説明 がいる"))
        for s in ("説明", "もっと言うと", "Explanation", "More"):
            for m in LINK_RE.finditer(t.secs.get(s) or ""):
                E.append(("WARN", "TERM-LINK", tid,
                          f"説明の中の [[{m.group(1)}]] は開かない（説明は語そのものを言い切る）"))
        srcs = [s for s in list(t.get("sources") or []) + ([t.get("src")] if t.get("src") else [])]
        if not srcs:
            E.append(("WARN", "TERM-SOURCE", tid, "この説明をどこで読んだのか（sources）がない"))
        for s in srcs:
            if s not in P.sources and s not in P.records:
                E.append(("ERR", "TERM-SOURCE", tid, f"{s} は資料でも記録でもない"))
    owners = {}
    for tid, t in P.terms.items():
        for w in [t.get("title"), t.get("word")] + list(t.get("aliases") or []) + list(t.get("covers") or []):
            if w and tid not in owners.setdefault(str(w), []):
                owners[str(w)].append(tid)
    for w, ids in owners.items():
        if len(ids) > 1:
            E.append(("WARN", "TERM-TWICE", ids[0], f"「{w}」を {', '.join(ids[1:])} も名乗っている"))


def shown_text(text):
    """The text as the reader sees it: `[[id|書き方]]` leaves the 書き方, `[[id]]` leaves nothing, so a
    word inside an id is not mistaken for a word in the prose."""
    return LINK_RE.sub(lambda m: (m.group(0).split("|")[1][:-2] if "|" in m.group(0) else " "), str(text or ""))


def check_point_prose(P, pid, pt, secs, E):
    """The running text of a point: it reads the figures it shows, explains the words it uses, and
    carries no number the statements it places do not carry."""
    for s in secs:
        prose = ""
        for it in s["read"]:
            bad = set(it) - READ_KEYS
            if bad:
                E.append(("ERR", "POINT-READ", pid, f"{s['id']}: 読みの要素に {sorted(bad)} は使えない"))
            if it.get("claim") and it["claim"] not in s["main"] + s["also"]:
                E.append(("ERR", "POINT-READ", pid,
                          f"{s['id']}: {it['claim']} はこの節の main / also にない"))
            if it.get("diagram") and it["diagram"] not in P.diagrams:
                E.append(("ERR", "POINT-READ", pid, f"{s['id']}: 図 {it['diagram']} がない"))
            if it.get("term") and it["term"] not in P.terms:
                E.append(("ERR", "POINT-READ", pid, f"{s['id']}: 用語 {it['term']} がない"))
            if (it.get("diagram") or it.get("claim")) and not prose.strip():
                E.append(("WARN", "DIAGRAM-UNREAD", pid,
                          f"{s['id']}: {it.get('diagram') or it.get('claim')} の前に、それを読む文がない"))
            prose += "\n\n" + shown_text(it.get("text"))
        if s["read"]:
            placed = {it["claim"] for it in s["read"] if it.get("claim")}
            missing = [c for c in s["main"] if c not in placed]
            if missing:
                E.append(("WARN", "POINT-READ", pid,
                          f"{s['id']}: 本文に出す文 {'、'.join(missing)} が読みの並びに置かれていない"))
        behind = facts_behind(P, s["main"] + s["also"])
        new = sorted({m.group(0) for m in VALUE_IN_TEXT.finditer(prose) if m.group(1) not in behind})
        if new:
            E.append(("WARN", "POINT-NEW-FACT", pid,
                      f"{s['id']}: 読ませる文に、引いた文にない数値がある: " + "、".join(new[:5])))
    raw = read_texts(secs) + "\n" + "\n".join(str(v) for v in pt.secs.values())
    linked = {m.group(1).strip() for m in LINK_RE.finditer(raw)}
    text = shown_text(raw)
    for i in linked:
        if i not in P.terms and i not in P.claims and i not in P.records and i not in P.diagrams:
            E.append(("ERR", "POINT-READ", pid, f"[[{i}]] は用語でも文でも記録でも図でもない"))
    if not reader_cfg(P, "require_terms", True):
        return
    words = term_words(P)
    rest = text                      # a word inside a term already opened here is explained already
    for w in sorted((w for w, tid in words.items() if tid in linked), key=len, reverse=True):
        rest = rest.replace(w, "□")
    for w, tid in sorted(words.items()):
        if mentions(w, rest) and tid not in linked:
            E.append(("WARN", "TERM-UNLINKED", pid,
                      f"「{w}」を使っているのに {tid} を開いていない（[[{tid}]] で説明が出る）"))
    for w in explain_words(P):
        if w in words or not mentions(w, rest):
            continue
        if any(mentions(w, k) for k in words):
            continue
        E.append(("WARN", "TERM-UNDEFINED", pid, f"「{w}」を説明せずに使っている（pool/terms/ に札を作る）"))


def check_points(P, E):
    """言いたいこと: a point cites the statements that make it, keeps the main text thin, states no fact
    they do not carry, and does not hide what cuts against it."""
    cap = int(reader_cfg(P, "max_main_per_section", 2))
    for pid, pt in P.points.items():
        secs = point_sections(P, pt)
        seen = {}
        for s in secs:
            if len(s["main"]) > cap:
                E.append(("WARN", "POINT-MAIN-MAX", pid,
                          f"{s['id']}: 本文に出す文が {len(s['main'])} 件（{cap} 件まで。残りは also へ）"))
            if not s["main"] and s["also"]:
                E.append(("WARN", "POINT-MAIN-MAX", pid, f"{s['id']}: 本文に出す文がない"))
            for c in s["main"] + s["also"]:
                if c in seen:
                    E.append(("WARN", "POINT-TWICE", pid, f"{c} が {seen[c]} と {s['id']} に重ねて置かれている"))
                seen[c] = s["id"]
            for c in s["main"]:
                if c in P.claims and not (P.claims[c].secs.get("要点") or P.claims[c].secs.get("Point")):
                    E.append(("WARN", "CLAIM-POINT", c, f"本文に出す文には要点がいる（{pid}/{s['id']}）"))
        says = point_claims(P, pid)
        if not says:
            E.append(("ERR", "POINT-CITES", pid, "言いたいことは、それを支えるまとめの文を引く（says）"))
        for cid in says + list(pt.get("against", [])):
            if cid not in P.claims:
                E.append(("ERR", "POINT-CITES", pid, f"{cid} はまとめの文ではない"))
        if "言いたいこと" not in pt.secs and "Point" not in pt.secs:
            E.append(("ERR", "POINT-TEXT", pid, "no ## 言いたいこと section"))
        text = "\n".join(str(v) for v in pt.secs.values())
        behind = facts_behind(P, [c for c in says if c in P.claims])
        new = sorted({m.group(0) for m in VALUE_IN_TEXT.finditer(text) if m.group(1) not in behind})
        if new:
            E.append(("WARN", "POINT-NEW-FACT", pid,
                      "言いたいことに、引いた文にない数値がある: " + "、".join(new[:5])))
        hidden = []
        for cid in says:
            if cid not in P.claims:
                continue
            recs, _ = against_of(P, cid)
            if (recs or classify(P, P.claims[cid].fm) == "conflict") and cid not in (pt.get("against") or []) \
                    and "注" not in pt.secs and "Note" not in pt.secs:
                hidden.append(cid)
        if hidden:
            E.append(("WARN", "POINT-AGAINST", pid,
                      "逆の記録がある文を引いているのに、逆の側に触れていない: " + "、".join(hidden[:5])))
        check_point_prose(P, pid, pt, secs, E)
        anchored(P, pid, [c for c in says + list(pt.get("against", [])) if c in P.claims], E)


def check(P):
    E = list(P.errors)
    check_sources(P, E)
    check_records(P, E)
    check_claims(P, E)
    check_markers(P, E)
    check_map(P, E)
    check_coverage(P, E)
    check_searches(P, E)
    check_items(P, E)
    check_marks(P, E)
    check_relations(P, E)
    check_diagrams(P, E)
    check_terms(P, E)
    check_highlights(P, E)
    check_routes(P, E)
    check_points(P, E)
    for c in conflicts(P):
        if c["kind"] == "direction":
            E.append(("WARN", "CONFLICT", "/".join(str(x) for x in c["key"]),
                      f"opposite directions: {', '.join(c['records'])}"))
    return E


# ---------------------------------------------------------------- commands
INIT_TOML = """[project]
title = ""
language = "ja"

[paths]
cache = "cache"     # fetched data, PDFs, images: local only, outside every pushed Git
out = "out"

# What a record is about. Rename the roles for the project (for prior work, for example
# roles = ["problem", "hypotheses", "result", "measure"], key = ["problem", "result"], context = "hypotheses").
[schema]
roles = ["intervention", "target", "system", "readout"]
key = ["intervention", "target", "system", "readout"]
subject = "intervention"
context = "system"
required = []
directions = ["down", "up", "none", "mixed"]
matrix = ["intervention", "readout"]

[schema.direction_labels]
down = "下がる"
up = "上がる"
none = "変わらない"
mixed = "系による"

# Labels a mark on an item may take (key = label, value = how the page shows it).
[marks.labels]

# Other harnesses cited as ns:id; the command prints {id: fingerprint}.
# [evidence.method]
# command = ["{python}", "<skills>/method-harness/scripts/method.py", "--root", "<dir>", "fingerprints"]
"""


def cmd_init(root):
    root = Path(root)
    for d in ("src", "pool/records", "pool/claims", "route", "search"):
        (root / d).mkdir(parents=True, exist_ok=True)
    cfg = root / "harness.toml"
    if not cfg.exists():
        cfg.write_text(INIT_TOML, encoding="utf-8")
    for name, body in (("classes.yaml", "[]\n"), ("markers.yaml", "[]\n"), ("vocab.yaml", "{}\n"),
                       ("anchors.yaml", "{}\n"), ("map.yaml", "{nodes: {}, edges: []}\n"), ("items.yaml", "[]\n"),
                       ("marks.yaml", "{}\n"), ("relations.yaml", "[]\n")):
        p = root / "pool" / name
        if not p.exists():
            p.write_text(body, encoding="utf-8")
    print(f"initialized {root}")


def cmd_check(P, a):
    E = check(P)
    errs = [e for e in E if e[0] == "ERR"]
    for e in E:
        print(f"{e[0]:4} {e[1]:22} {e[2]}: {e[3]}")
    print(f"-- {len(errs)} errors, {len(E) - len(errs)} warnings")
    return 1 if errs else 0


def cmd_status(P, a):
    kinds = {}
    for r in P.records.values():
        kinds[r.get("kind", "?")] = kinds.get(r.get("kind", "?"), 0) + 1
    print(f"sources {len(P.sources)}  records {len(P.records)}  claims {len(P.claims)}  "
          f"markers {len(P.markers or [])}  classes {len(P.classes or [])}  searches {len(P.searches)}  "
          f"items {len(P.items or [])}  marks {len(P.marks or {})}  relations {len(P.relations or [])}")
    depths = {}
    for sid in P.sources:
        depths[P.depth(sid)] = depths.get(P.depth(sid), 0) + 1
    print("  depth: " + ", ".join(f"{DEPTH_JA.get(d, d)} {n}" for d, n in sorted(depths.items(), key=lambda kv: str(kv[0]))))
    for k, n in sorted(kinds.items()):
        print(f"  {k}: {n}")
    for cid, c in P.claims.items():
        print(f"  {cid}: {CLASS_JA[classify(P, c.fm)]}")
    return 0


def cmd_show(P, a):
    for i in a.ids:
        if i in P.records:
            print(yaml.safe_dump(P.records[i], allow_unicode=True, sort_keys=False).rstrip())
        elif i in P.claims:
            print(P.claims[i].path.read_text(encoding="utf-8").rstrip())
        elif P.marker(i):
            print(yaml.safe_dump(P.marker(i), allow_unicode=True, sort_keys=False).rstrip())
        elif i in P.searches:
            print(yaml.safe_dump(P.searches[i], allow_unicode=True, sort_keys=False).rstrip())
        elif any(isinstance(r, dict) and r.get("id") == i for r in P.relations or []):
            print(yaml.safe_dump(next(r for r in P.relations if r.get("id") == i), allow_unicode=True, sort_keys=False).rstrip())
        else:
            print(f"{i}: not found"); continue
        print(f"   fingerprint {P.fingerprint(i)}")
    return 0


def cmd_fingerprints(P, a):
    print(json.dumps(P.all_fingerprints(), ensure_ascii=False, indent=0))
    return 0


def cmd_anchor(P, a):
    an = dict(P.anchors or {})
    for item in a.ids:
        deps = P.deps(item)
        if deps is None:
            print(f"{item}: not a claim, gap, marker, record, relation or mark"); return 1
        missing = [d for d in deps if P.fingerprint(d) is None]
        if missing:
            print(f"{item}: cannot anchor {', '.join(map(str, missing))} (not found)"); return 1
        an[item] = {d: P.fingerprint(d) for d in deps}
        print(f"{item}: anchored {len(an[item])}")
    (P.root / "pool/anchors.yaml").write_text(yaml.safe_dump(an, allow_unicode=True, sort_keys=True), encoding="utf-8")
    return 0


def search_diff(old_ids, new_ids):
    old, new = set(old_ids), set(new_ids)
    return {"added": sorted(new - old), "removed": sorted(old - new), "kept": len(old & new)}


def cmd_search_diff(P, a):
    s = P.searches.get(a.search)
    if s is None:
        print(f"{a.search}: no such search"); return 1
    old = read_ids(P, s) or []
    new = [x.strip() for x in Path(a.new_ids).read_text(encoding="utf-8").splitlines() if x.strip()]
    print(json.dumps(search_diff(old, new), ensure_ascii=False, indent=1))
    return 0


def queue(P, marked_only=False):
    """What to read next: every included search result, with its state, marked items first."""
    marks = P.marks or {}
    rows, seen = [], set()
    for sid, s in P.searches.items():
        items = list(s.get("items") or [])
        for hit, d in (s.get("decisions") or {}).items():
            if not isinstance(d, dict) or d.get("decision") != "include" or (sid, hit) in seen:
                continue
            seen.add((sid, hit))
            src = d.get("src")
            depth = P.depth(src) if src else None
            state = ("取り込む" if not src else "読む" if depth in ("bib", "abstract", "skim") else "済み")
            mk = [marks[i]["label"] for i in items if isinstance(marks.get(i), dict) and marks[i].get("label")]
            rows.append({"search": sid, "id": hit, "items": items, "src": src, "depth": depth, "state": state,
                         "marks": mk,
                         "title": d.get("title") or ((s.get("hits") or {}).get(hit) or {}).get("title") or ""})
    if marked_only:
        rows = [r for r in rows if r["marks"]]
    order = {"読む": 0, "取り込む": 1, "済み": 2}
    rows.sort(key=lambda r: (not r["marks"], order[r["state"]], r["search"], r["id"]))
    return rows


WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'’\-]*")
CJK_RE = re.compile(r"[぀-ヿ㐀-鿿]")


def our_texts(P):
    """Text this project would put in front of a reader, by id: the statements and their notes, the
    route's glue, what a record carries as text, and notes on items."""
    out = {}
    for cid, c in P.claims.items():
        out[cid] = "\n".join(str(v) for v in c.secs.values())
    for name, rt in P.routes.items():
        for sec in rt.get("sections") or []:
            t = glue_of(sec)
            if t.strip():
                out[f"{name}/{sec.get('id')}"] = t
    for tid, t in P.terms.items():
        out[tid] = "\n".join(str(v) for v in t.secs.values())
    for pid, pt in P.points.items():
        secs = point_sections(P, pt)
        out[pid] = "\n".join(str(v) for v in pt.secs.values())
        for sec in secs:
            t = "\n\n".join(str(i.get("text") or "") for i in sec["read"] if i.get("text"))
            if t.strip():
                out[f"{pid}/{sec['id']}"] = t
    for rid, r in P.records.items():
        v = r.get("value")
        bits = [str(r.get("value_text") or ""), str(v.get("text") or "") if isinstance(v, dict) else "",
                str(r.get("note") or "")]
        t = "\n".join(b for b in bits if b.strip())
        if t.strip():
            out[rid] = t
    for it in P.items or []:
        if isinstance(it, dict) and it.get("note"):
            out[str(it.get("id"))] = str(it["note"])
    return out


def _runs(ours, grams, n, min_len, join):
    """Maximal stretches of `ours` whose every window of n units is also in the source."""
    hits = [i for i in range(len(ours) - n + 1) if tuple(ours[i:i + n]) in grams]
    runs, start, prev = [], None, None
    for i in hits + [None]:
        if start is None:
            start, prev = i, i; continue
        if i is not None and i == prev + 1:
            prev = i; continue
        length = prev - start + n
        if length >= min_len:
            runs.append({"len": length, "text": join(ours[start:prev + n])})
        start, prev = i, i
    return runs


def leak_runs(P, source_dirs, min_run=12, min_chars=30, ngram=8, cgram=12):
    """Ids whose text shares a long run with a source text. One directory is read in name order as one
    stream, so a run across a page break is found. Only our own words are reported, never the source."""
    words, chars = set(), set()
    for d in source_dirs:
        files = sorted(p for p in Path(d).rglob("*") if p.suffix.lower() in (".txt", ".md", ".xml", ".html", ".htm"))
        stream = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files)
        w = [x.lower() for x in WORD_RE.findall(stream)]
        words |= {tuple(w[i:i + ngram]) for i in range(len(w) - ngram + 1)}
        c = re.sub(r"\s+", "", "".join(CJK_RE.findall(stream)))
        chars |= {tuple(c[i:i + cgram]) for i in range(len(c) - cgram + 1)}
    found = []
    for tid, text in sorted(our_texts(P).items()):
        for run in _runs([x.lower() for x in WORD_RE.findall(text)], words, ngram, min_run, " ".join):
            found.append({"id": tid, "kind": "英語", **run})
        for run in _runs(re.sub(r"\s+", "", "".join(CJK_RE.findall(text))), chars, cgram, min_chars, "".join):
            found.append({"id": tid, "kind": "日本語", **run})
    return sorted(found, key=lambda r: -r["len"])


def cmd_leak_check(P, a):
    dirs = a.source or [str(d) for d in [(P.cfg.get("vendor") or {}).get("dir")] if d]
    if not dirs:
        print("--source DIR (原文のある場所) を指定する"); return 1
    dirs = [P.root / d if not Path(d).is_absolute() else Path(d) for d in dirs]
    missing = [str(d) for d in dirs if not d.exists()]
    if missing:
        print(f"not found: {', '.join(missing)}"); return 1
    rows = leak_runs(P, dirs, a.min_run, a.min_chars)
    for r in rows:
        r["where"] = ("まとめの文" if r["id"] in P.claims else
                      "用語の説明" if r["id"] in P.terms else
                      "読ませる文" if r["id"].split("/")[0] in P.points else
                      "つなぎの文" if P.route_section(r["id"]) is not None else
                      "記録" if r["id"] in P.records else "品目の注")
    shown = [r for r in rows if not a.reading_only or r["where"] != "記録"]
    for r in shown[:a.limit]:
        print(f"{r['len']:4} {r['kind']} {r['where']:6} {r['id']:28} {r['text'][:100]}")
    kinds = {}
    for r in rows:
        kinds[r["where"]] = kinds.get(r["where"], 0) + 1
    danger = sum(n for k, n in kinds.items() if k != "記録")
    print(f"-- {len(rows)} 件の連続一致（英語 {a.min_run} 語以上・日本語 {a.min_chars} 字以上）"
          f"／調べた文 {len(our_texts(P))} 件： " + "、".join(f"{k} {n}" for k, n in sorted(kinds.items())))
    print("   読ませる文（まとめの文・読ませる文・用語の説明・つなぎの文・品目の注）に原文の連続は "
          + (f"{danger} 件ある。直すか、引用と分かる形にする" if danger else "ない"))
    return 0


def citers(P, target):
    """What was written against `target` and would have to be reread if it changed."""
    out = []
    for cid in P.claims:
        if target in (P.deps(cid) or []):
            out.append(("まとめの文", cid))
    for iid, m in (P.marks or {}).items():
        if target in ((m or {}).get("claims") or []):
            out.append(("印", iid))
    for m in P.markers or []:
        if isinstance(m, dict) and target in (m.get("chain") or []):
            out.append(("目印", m.get("id")))
    for did, dg in P.diagrams.items():
        for eid, _kind, el in diagram_elements(dg, P):
            if el.get("claim") == target or target in (el.get("basis") or []) or el.get("marker") == target:
                out.append(("図の要素", f"{did}/{eid}"))
    for name, rt in P.routes.items():
        for sec in rt.get("sections") or []:
            if target in (sec.get("items") or []):
                out.append(("読み物の節", f"{name}/{sec.get('id')}"))
    for r in P.records.values():
        if r.get("supersedes") == target:
            out.append(("置き換えた記録", r["id"]))
    return out


def impact(P, ids):
    """For each id: what cites it, and whether that citer was anchored to the id as it is now."""
    rows = []
    for target in ids:
        live = P.fingerprint(target)
        for kind, who in citers(P, target):
            an = (P.anchors or {}).get(who) or {}
            state = ("読み直し" if an.get(target) and live and an[target] != live
                     else "指紋なし" if target not in an else "最新")
            rows.append({"id": target, "kind": kind, "who": who, "state": state})
    return rows


def cmd_impact(P, a):
    rows = impact(P, a.ids)
    for r in rows:
        print(f"{r['id']:24} -> {r['kind']:10} {r['who']:28} {r['state']}")
    print(f"-- {len(rows)} 件がこれを引いている")
    return 0


def closure(P, cid):
    """What a statement rests on: its records with their sources and terms, and the searches it cites."""
    c = P.claims.get(cid)
    if c is None:
        return None
    out = {"id": cid, "kind": c.kind, "records": [], "searches": [], "sources": {}}
    for rid in list(c.get("supports", [])) + list(c.get("against", [])) + list(c.get("null", [])):
        r = P.records.get(rid)
        if r is None:
            continue
        out["records"].append({"id": rid, "src": r.get("src"), "loc": r.get("loc"),
                               "direction": r.get("direction"), "about": r.get("about")})
        s = P.sources.get(r.get("src"))
        if s is not None:
            out["sources"][r["src"]] = {"title": s.get("title"), "license": s.get("license"),
                                        "access": s.get("access"), "depth": P.depth(r.get("src")),
                                        "terms_url": s.get("terms_url")}
    for sid in c.get("searches", []) or []:
        s = P.searches.get(sid) or {}
        ids = read_ids(P, s) or []
        dec = s.get("decisions") or {}
        out["searches"].append({"id": sid, "date": s.get("date"), "hits": len(ids),
                                "screened": sum(1 for i in ids if i in dec)})
    return out


def cmd_closure(P, a):
    for cid in a.ids:
        d = closure(P, cid)
        if d is None:
            print(f"{cid}: まとめの文ではない"); continue
        print(f"\n## {cid} ({d['kind']})")
        for r in d["records"]:
            print(f"  記録 {r['id']:20} {r['direction'] or '-':6} {r['src']} / {r['loc']}")
        for sid, s in d["sources"].items():
            print(f"  資料 {sid:24} {s['license'] or '-'} / {DEPTH_JA.get(s['depth'], s['depth'])} / {s['terms_url'] or '-'}")
        for s in d["searches"]:
            print(f"  検索 {s['id']:24} {s['date']} ヒット {s['hits']} 件、選別 {s['screened']} 件")
    return 0


def cmd_queue(P, a):
    for r in queue(P, a.marked):
        print(f"{r['state']:5} {r['id']:24} {r['search']:18} items={','.join(r['items'])} "
              f"marks={','.join(r['marks'])} src={r['src'] or '-'}")
    return 0


def nearest(P, rid, n=10):
    """Records closest to `rid` by the key roles (most shared values first), with the roles and conditions
    that differ: the nearest prior results to one's own, and where they part."""
    base = P.records[rid]
    ba = base.get("about") or {}
    out = []
    for oid, r in P.records.items():
        if oid == rid or r.get("src") == base.get("src"):
            continue
        a = r.get("about") or {}
        shared = [k for k in P.schema["key"] if a.get(k) is not None and a.get(k) == ba.get(k)]
        if not shared:
            continue
        differ = {k: [ba.get(k), a.get(k)] for k in P.schema["roles"] if a.get(k) != ba.get(k)}
        out.append({"id": oid, "src": r.get("src"), "shared": shared, "differ": differ,
                    "conditions": condition_diff(P, [rid, oid]), "direction": [base.get("direction"), r.get("direction")]})
    out.sort(key=lambda x: (-len(x["shared"]), x["id"]))
    return out[:n]


def cmd_compare(P, a):
    if a.id not in P.records:
        print(f"{a.id}: not a record"); return 1
    print(json.dumps(nearest(P, a.id, a.n), ensure_ascii=False, indent=1))
    return 0


def bibtex(P):
    """A .bib from the source cards: one entry per paper, preprint, review or book, with its version."""
    out, skipped = [], []
    for sid, s in sorted(P.sources.items()):
        typ = s.get("type")
        if typ not in ("paper", "preprint", "review", "book"):
            continue
        if s.get("state") == "retracted":
            skipped.append(sid); continue
        key = s.get("bibkey") or (sid[4:] if sid.startswith("src-") else sid)
        authors = s.get("authors") or []
        fields = {"title": s.get("title"), "author": " and ".join(authors) if isinstance(authors, list) else authors,
                  "year": s.get("year"), "journal": s.get("journal") if typ != "book" else None,
                  "publisher": s.get("publisher") if typ == "book" else None, "doi": s.get("doi"), "url": s.get("url"),
                  "eprint": s.get("eprint")}
        notes = []
        if s.get("release") or s.get("edition"):
            notes.append(f"version {s.get('release') or s.get('edition')}")
        if s.get("state") in ("corrected", "superseded"):
            notes.append(s.get("state"))
        if notes:
            fields["note"] = "; ".join(notes)
        kind = {"paper": "article", "review": "article", "preprint": "misc", "book": "book"}[typ]
        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields.items() if v)
        out.append(f"@{kind}{{{key},\n{body}\n}}")
    return "\n\n".join(out) + ("\n" if out else ""), skipped


def cmd_bib(P, a):
    text, skipped = bibtex(P)
    for sid in skipped:
        print(f"skipped retracted {sid}", file=sys.stderr)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(a.out)
    else:
        sys.stdout.write(text)
    return 0


def parse_list(text):
    """Names from a plain list (one per line) or from R's printed character vector ([1] "a" "b")."""
    names = []
    for line in text.splitlines():
        quoted = re.findall(r'"((?:[^"\\]|\\.)*)"', line)
        if quoted:
            names += [q.strip() for q in quoted]
        else:
            line = re.sub(r"^\s*\[\d+\]\s*", "", line).strip()
            if line and not line.startswith("#"):
                names.append(line)
    return [n for n in names if n]


def slug(name):
    s = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    return ("it-" + s) if s else "it-" + sha8(name)


def cmd_items_import(P, a):
    names = parse_list(Path(a.file).read_text(encoding="utf-8"))
    items = [it for it in P.items or [] if isinstance(it, dict)]
    have = {it.get("name") for it in items}
    ids = {it.get("id") for it in items}
    added = 0
    for n in names:
        if n in have:
            continue
        iid = slug(n)
        while iid in ids:
            iid += "-x"
        it = {"id": iid, "name": n}
        if a.type:
            it["type"] = a.type
        if a.src:
            it["src"] = a.src
        items.append(it); ids.add(iid); have.add(n); added += 1
    (P.root / "pool/items.yaml").write_text(yaml.safe_dump(items, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"{added} items added, {len(names) - added} already present, {len(items)} in all")
    return 0


def cmd_serve(P, a):
    import serve
    out = P.path("out", "out")
    if not a.no_build:
        cmd_html(P, type("A", (), {"out": None, "route": None})())
    return serve.serve(P.root, out, a.host, a.port)


def descriptions_import(P, path, src, name_col, target_col=None, text_col=None, id_col=None, id_db=None):
    """Description records from a table of the user's own (a vendor's catalogue, a datasheet export): one
    record per item naming what the table says the item acts on. The target column and the description text
    are read against the project's vocabulary; repair rules are applied first and the original kept in
    `as_written`. With id_col, the table's own number is written into the item's ids (for [links.<name>]).
    Returns (records, items not found, rows repaired)."""
    from adapters import vendor_pages as VP
    names = VP.vocabulary(P)
    by_name = VP.item_names(P)
    rules = repairs(P)
    recs, unknown, fixed = [], [], []
    for n_row, row in enumerate(read_table(path), 1):
        raw = (row.get(name_col) or "").strip()
        if not raw:
            continue
        name, name_changed = repair(P, raw, rules)
        iid = next((by_name.get(VP.key(n)) or by_name.get(VP.key(VP.SALT.sub("", n)))
                    for n in (name, raw) if by_name.get(VP.key(n)) or by_name.get(VP.key(VP.SALT.sub("", n)))), None)
        if iid is None:
            unknown.append(name); continue
        tgt, _ = repair(P, (row.get(target_col) or "").strip(), rules) if target_col else ("", False)
        text, text_changed = repair(P, (row.get(text_col) or "").strip(), rules) if text_col else ("", False)
        # the keys come from the description text alone: the table's own target column is the catalogue's
        # class, the very thing the description is compared against, so mixing them in would always agree
        value = {"keys": VP.find_targets(text, names), "target": tgt, "target_keys": VP.find_targets(tgt, names),
                 "text": text, "values": VP.values_in(text),
                 "as_written": {"target": (row.get(target_col) or "").strip(), "text": (row.get(text_col) or "").strip()}}
        if name_changed or text_changed:
            value["repaired"] = True
            fixed.append(name)
        rec = {"id": f"desc-{iid}", "kind": "description", "src": src, "loc": f"{Path(path).name} row {n_row}",
               "extraction": "table", "provenance": "primary", "about": {P.schema["subject"]: iid}, "value": value}
        recs.append(rec)
        if id_col and id_db and (row.get(id_col) or "").strip():
            it = P.item(iid)
            if it is not None:
                it.setdefault("ids", {})[id_db] = (row.get(id_col) or "").strip()
    return recs, unknown, fixed


def items_repair(P):
    """Apply the project's repair rules to the items' names, keeping the original as an alias and in
    `as_written`. Returns the names changed."""
    rules, changed = repairs(P), []
    for it in P.items or []:
        if not isinstance(it, dict) or not it.get("name"):
            continue
        fixed, did = repair(P, it["name"], rules)
        if did:
            it.setdefault("aliases", [])
            if it["name"] not in it["aliases"]:
                it["aliases"].append(it["name"])
            it["as_written"] = it["name"]
            it["name"] = fixed
            changed.append((it["as_written"], fixed))
    return changed


def cmd_items_repair(P, a):
    import yaml as Y
    changed = items_repair(P)
    if changed and not a.dry_run:
        (P.root / "pool/items.yaml").write_text(Y.safe_dump(P.items, allow_unicode=True, sort_keys=False, width=110),
                                                encoding="utf-8")
    for old_name, new_name in changed:
        print(f"  {old_name} -> {new_name}")
    print(f"{len(changed)} names repaired{' (dry run)' if a.dry_run else ''}")
    return 0


def cmd_descriptions_import(P, a):
    import yaml as Y
    recs, unknown, fixed = [], [], []
    for path in a.tables:
        r, u, f = descriptions_import(P, path, a.src, a.name_col, a.target_col, a.text_col, a.id_col, a.id_db)
        recs += r; unknown += u; fixed += f
    seen, out = set(), []
    for r in recs:                      # a compound listed in two catalogues keeps its first row
        if r["id"] not in seen:
            seen.add(r["id"]); out.append(r)
    (P.root / "pool/records").mkdir(parents=True, exist_ok=True)
    (P.root / "pool/records/descriptions.yaml").write_text(
        Y.safe_dump(out, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    if a.id_col and a.id_db:
        (P.root / "pool/items.yaml").write_text(Y.safe_dump(P.items, allow_unicode=True, sort_keys=False, width=110),
                                                encoding="utf-8")
    print(f"{len(out)} descriptions; repaired {len(set(fixed))}; not an item: {len(set(unknown))}")
    if unknown:
        print("  " + ", ".join(sorted(set(unknown))[:12]))
    return 0


def read_table(path):
    """Rows of a TSV or CSV table with a header line."""
    import csv
    text = Path(path).read_text(encoding="utf-8")
    dialect = "excel-tab" if "\t" in text.splitlines()[0] else "excel"
    return list(csv.DictReader(text.splitlines(), dialect=dialect))


def repairs(P):
    """[[import.repair]] rules: {pattern, to, note}. A table from the user may carry a systematic
    corruption (a bad find-and-replace upstream); the rule is written down, the original kept."""
    rules = []
    for r in ((P.cfg.get("import") or {}).get("repair") or []):
        if isinstance(r, dict) and r.get("pattern"):
            rules.append((re.compile(r["pattern"]), r.get("to", ""), r.get("note")))
    return rules


def repair(P, text, rules=None):
    """The text with the project's repair rules applied; returns (text, True when anything changed)."""
    rules = repairs(P) if rules is None else rules
    out = str(text)
    for pat, to, _ in rules:
        out = pat.sub(to, out)
    return out, out != str(text)


def group_index(hs):
    """Group id by id, label and aliases (case and spacing ignored)."""
    k = lambda s: re.sub(r"[\s\-_/()]+", "", str(s)).lower()  # noqa: E731
    idx = {}
    for g in hs.get("groups") or []:
        if isinstance(g, dict) and g.get("id"):
            for name in [g["id"], g.get("label")] + list(g.get("aliases") or []):
                if name:
                    idx[k(name)] = g["id"]
    return idx, k


def groups_import(P, path, set_id, item_col, group_col, src=None):
    """Put the items named in a table into the groups of a highlight set (by group id, label or alias).
    Returns (assigned, unknown items, unknown groups). The table is the user's material (cite it as src)."""
    hf = P.root / "pool/highlights" / f"{set_id}.yaml"
    hs = load_yaml(hf, {})
    idx, k = group_index(hs)
    by_name = {}
    for it in P.items or []:
        if isinstance(it, dict):
            by_name[k(it.get("name"))] = it["id"]
    groups = {g["id"]: g for g in hs.get("groups") or [] if isinstance(g, dict) and g.get("id")}
    assigned, no_item, no_group = 0, [], []
    recs = []
    for n_row, row in enumerate(read_table(path), 1):
        name, grp = (row.get(item_col) or "").strip(), (row.get(group_col) or "").strip()
        if not name:
            continue
        gid, iid = idx.get(k(grp)), by_name.get(k(name))
        if gid is None:
            no_group.append(grp); continue
        if iid is None:
            no_item.append(name); continue
        items = groups[gid].setdefault("items", [])
        if iid not in items:
            items.append(iid)
            assigned += 1
        if src:
            recs.append({"id": f"cls-{set_id}-{iid}", "kind": "classification", "src": src,
                         "loc": f"{Path(path).name} row {n_row}", "extraction": "table", "provenance": "primary",
                         "about": {P.schema["subject"]: iid},
                         "value": {"set": set_id, "row": n_row, "group": gid, "label": groups[gid].get("label"), "as_written": grp,
                                   "keys": keys_of(groups[gid])}})
    if src:
        hs["items_src"] = src
        (P.root / "pool/records").mkdir(parents=True, exist_ok=True)
        (P.root / f"pool/records/classification-{set_id}.yaml").write_text(
            yaml.safe_dump(recs, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    hf.write_text(yaml.safe_dump(hs, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    return assigned, no_item, sorted(set(no_group))


def cmd_groups_import(P, a):
    n, no_item, no_group = groups_import(P, a.file, a.set, a.item_col, a.group_col, a.src)
    print(f"{n} items assigned; items not found: {no_item or '-'}; groups not found: {no_group or '-'}")
    return 1 if no_group else 0


def group_review(P, set_id=None):
    """For each group of a set: its items, and for each item whether the database targets (mechanisms and
    measured activities) fall in the group's genes: agree, differ (with the genes) or no data."""
    sid, hs = P.highlight_set(set_id)
    out = []
    for g in hs.get("groups") or []:
        if not isinstance(g, dict):
            continue
        rows = []
        for iid in g.get("items") or []:
            it = P.item(iid) or {}
            genes = P.item_genes(it) or (P.item_genes(it["same_as"]) if it.get("same_as") else [])
            if not genes:
                state = "nodata"
            elif set(genes) & set(keys_of(g)):
                state = "agree"
            else:
                state = "differ"
            rows.append({"item": iid, "name": it.get("name"), "keys": genes, "state": state,
                         "unresolved": bool(it.get("unresolved"))})
        out.append({"group": g, "rows": rows})
    return sid, out


def assignment_review(P, iid):
    """Where an item acts, by source (分類, 説明, 測定, 論文), and a verdict comparing them with the
    classification: agree (the main targets lie in the class), broad (in the class and also elsewhere),
    differ (the main targets lie outside the class) or insufficient (only one source). Decides nothing
    about which source is right."""
    it = P.item(iid) or {}
    ids = {iid} | ({it["same_as"]} if it.get("same_as") else set())
    role = P.schema.get("key_role", "target")
    src = {"分類": set(), "説明": set(), "測定（主）": set(), "測定（他）": set(), "論文": set()}
    for r in P.live_records().values():
        a = r.get("about") or {}
        if a.get(P.schema["subject"]) not in ids:
            continue
        k = r.get("kind")
        if k == "classification":
            src["分類"] |= set(keys_of(r.get("value") or {}))
        elif k == "description":
            src["説明"] |= set(keys_of(r.get("value") or {}))
        elif k == "mechanism":
            src["測定（主）"].add(a.get(role))
        elif k == "target-activity":
            main = (r.get("target") or {}).get("main", True)
            src["測定（主）" if main else "測定（他）"].add(a.get(role))
        elif k == "effect" and r.get("direction") is not None and a.get(role):
            src["論文"] |= set(P.key_members(a.get(role)))
    src = {k: sorted(v - {None}) for k, v in src.items()}
    cls = set(src["分類"])

    def against_class(keys):
        if not cls or not keys:
            return "insufficient"
        if not (keys & cls):
            return "differ"
        return "broad" if keys - cls else "agree"

    by_source = {k: against_class(set(src[k])) for k in ("説明", "測定（主）", "論文")}
    # the overall verdict is the sharpest disagreement any source raises; a source with no keys is silent
    order = ["differ", "broad", "agree", "insufficient"]
    verdict = next((v for v in order if v in by_source.values()), "insufficient")
    return {"sources": src, "verdict": verdict, "verdict_ja": VERDICT_JA[verdict],
            "by_source": by_source, "by_source_ja": {k: VERDICT_JA[v] for k, v in by_source.items()}}


def highlights_from_records(P, set_id, kind, field, depth, title=None, palette=None, names_field=None):
    """A highlight set built from the records: one group per class path (cut at `depth`) found in
    record[field] (a list of 'a / b / c' paths), holding the keys the records name."""
    palette = palette or ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f",
                          "#bcbd22", "#17becf", "#393b79", "#637939", "#8c6d31", "#843c39", "#7b4173", "#3182bd"]
    role = P.schema.get("key_role", "target")
    groups, names = {}, {}
    nf = names_field or (field[:-2] + "_names" if field.endswith("es") else field + "_names")
    for r in P.records.values():
        if r.get("kind") != kind:
            continue
        v = r
        for part in field.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        nv = r   # readable names in a parallel list, e.g. target.class_names beside target.classes
        for part in nf.split("."):
            nv = nv.get(part) if isinstance(nv, dict) else None
        for j, path in enumerate(v or []):
            parts = [x.strip() for x in str(path).split("/") if x.strip()]
            if len(parts) < depth:
                continue
            label = " / ".join(parts[:depth])
            if isinstance(nv, list) and j < len(nv):
                nparts = [x.strip() for x in str(nv[j]).split(" / ")]
                if len(nparts) >= depth:
                    names.setdefault(label, " / ".join(nparts[:depth]))
            g = groups.setdefault(label, set())
            key = (r.get("about") or {}).get(role)
            if key:
                g.add(key)
    out = {"title": title or f"{field} の第 {depth} 段", "note": f"記録（{kind}）の {field} から自動で作った組",
           "groups": []}
    for i, (label, keys) in enumerate(sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))):
        gid = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or f"g{i}"
        readable = names.get(label)
        short = readable.split(" / ")[-1] if readable else label.split(" / ")[-1]
        same = [n for n in groups if n != label and (names.get(n) or n).split(" / ")[-1] == short]
        if same:   # the same last name under two parents: say which parent
            short = f"{short}（{(readable or label).split(' / ')[-2]}）"
        g = {"id": gid, "label": short, "path": readable or label}
        if readable:
            g["code"] = label
        out["groups"].append({**g,
                              "color": palette[i % len(palette)], "keys": sorted(keys)})
    hf = P.root / "pool/highlights" / f"{set_id}.yaml"
    hf.parent.mkdir(parents=True, exist_ok=True)
    hf.write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    return out


def cmd_highlights_from_records(P, a):
    out = highlights_from_records(P, a.set, a.kind, a.field, a.depth, a.title, names_field=a.names_field)
    print(f"{a.set}: {len(out['groups'])} groups")
    return 0


def cmd_read(P, a):
    import read_html
    out = Path(a.out).resolve() if a.out else P.path("out", "out")
    out.mkdir(parents=True, exist_ok=True)
    pages = read_html.build(P, out, route=a.route)
    if not pages:
        print("route/<slug>/route.yaml がない（sections に文の id を並べる）"); return 1
    for p in pages:
        print(p)
    return 0


def cmd_terms(P, a):
    """The words this project explains, and where they are read."""
    words = term_words(P)
    use = {}
    for pid, pt in P.points.items():
        secs = point_sections(P, pt)
        text = read_texts(secs) + "\n" + "\n".join(str(v) for v in pt.secs.values())
        for i in {m.group(1).strip() for m in LINK_RE.finditer(text)}:
            use.setdefault(i, []).append(pid)
    for tid, t in sorted(P.terms.items()):
        ws = sorted({w for w, i in words.items() if i == tid})
        srcs = list(t.get("sources") or []) + ([t.get("src")] if t.get("src") else [])
        print(f"{tid:28} {'・'.join(ws)[:40]:42} 読ませる所 {len(use.get(tid) or [])}"
              f"  出どころ {'、'.join(srcs) or '—'}")
        print(f"   {(t.secs.get('説明') or '').splitlines()[0][:96] if t.secs.get('説明') else '（説明がない）'}")
    missing = sorted({w for pid in P.points for w in explain_words(P)
                      if w not in words and mentions(w, read_texts(point_sections(P, P.points[pid]))
                                                      + "\n".join(str(v) for v in P.points[pid].secs.values()))})
    print(f"-- 用語 {len(P.terms)} 件。札のない語 {len(missing)} 件" + ("： " + "、".join(missing[:12]) if missing else ""))
    return 0


def cmd_read_point(P, a):
    import reader_html
    out = Path(a.out).resolve() if a.out else P.path("out", "out")
    ids = [a.id] if a.id else list(P.points)
    if not ids:
        print("pool/points/<id>.md がない（kind: point、## 言いたいこと、sections）"); return 1
    out.mkdir(parents=True, exist_ok=True)
    for pid in ids:
        if pid not in P.points:
            print(f"{pid}: 言いたいことではない"); return 1
    import atlas_html
    title = (P.cfg.get("project") or {}).get("title") or "literature-harness"
    for pid in ids:
        f = out / f"point-{pid}.html"
        f.write_text(atlas_html.page((P.points[pid].secs.get("言いたいこと") or pid)[:40],
                                     reader_html.body(P, pid), title), encoding="utf-8")
        print(f)
    return 0


def cmd_html(P, a):
    import atlas_html
    out = Path(a.out).resolve() if a.out else P.path("out", "out")
    pages = atlas_html.build(P, out, route=a.route)
    for p in pages:
        print(p)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lit.py")
    ap.add_argument("--root", default=".")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("check")
    sub.add_parser("status")
    sub.add_parser("fingerprints")
    s = sub.add_parser("show"); s.add_argument("ids", nargs="+")
    s = sub.add_parser("anchor"); s.add_argument("ids", nargs="+")
    s = sub.add_parser("search-diff"); s.add_argument("search"); s.add_argument("new_ids")
    s = sub.add_parser("html"); s.add_argument("--route"); s.add_argument("--out")
    s = sub.add_parser("queue"); s.add_argument("--marked", action="store_true")
    s = sub.add_parser("compare"); s.add_argument("id"); s.add_argument("-n", type=int, default=10)
    s = sub.add_parser("bib"); s.add_argument("--out")
    s = sub.add_parser("items-import"); s.add_argument("file"); s.add_argument("--type"); s.add_argument("--src")
    s = sub.add_parser("groups-import"); s.add_argument("file"); s.add_argument("--set", required=True)
    s.add_argument("--item-col", default="Compound"); s.add_argument("--group-col", default="Target"); s.add_argument("--src")
    s = sub.add_parser("highlights-from-records"); s.add_argument("--set", required=True); s.add_argument("--kind", required=True)
    s.add_argument("--field", required=True); s.add_argument("--depth", type=int, default=3); s.add_argument("--title")
    s.add_argument("--names-field", help="readable names beside --field (default: <field>_names, classes → class_names)")
    s = sub.add_parser("items-repair"); s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("descriptions-import"); s.add_argument("tables", nargs="+"); s.add_argument("--src", required=True)
    s.add_argument("--name-col", required=True); s.add_argument("--target-col"); s.add_argument("--text-col")
    s.add_argument("--id-col"); s.add_argument("--id-db", help="where the table's own number goes in item ids")
    s = sub.add_parser("serve"); s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8766)
    s.add_argument("--no-build", action="store_true")
    s = sub.add_parser("read"); s.add_argument("--route"); s.add_argument("--out")
    s = sub.add_parser("read-point"); s.add_argument("--id"); s.add_argument("--out")
    s = sub.add_parser("terms")
    s = sub.add_parser("leak-check"); s.add_argument("--source", nargs="*")
    s.add_argument("--min-run", type=int, default=12); s.add_argument("--min-chars", type=int, default=30)
    s.add_argument("--limit", type=int, default=40); s.add_argument("--reading-only", action="store_true")
    s = sub.add_parser("impact"); s.add_argument("ids", nargs="+")
    s = sub.add_parser("closure"); s.add_argument("ids", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "init":
        cmd_init(a.root); return 0
    P = Project(a.root)
    return {"check": cmd_check, "status": cmd_status, "show": cmd_show, "fingerprints": cmd_fingerprints,
            "anchor": cmd_anchor, "search-diff": cmd_search_diff, "html": cmd_html, "queue": cmd_queue,
            "compare": cmd_compare, "bib": cmd_bib, "items-import": cmd_items_import, "serve": cmd_serve,
            "groups-import": cmd_groups_import, "highlights-from-records": cmd_highlights_from_records,
            "descriptions-import": cmd_descriptions_import, "items-repair": cmd_items_repair,
            "read": cmd_read, "read-point": cmd_read_point, "terms": cmd_terms, "leak-check": cmd_leak_check, "impact": cmd_impact,
            "closure": cmd_closure}[a.cmd](P, a)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    sys.exit(main())
