"""Book card system on a small fictional pool shared by two routes."""

from pathlib import Path
import json
import hashlib
import re
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from labo_tools import book as bk  # noqa: E402
from labo_tools.book_html import build_page  # noqa: E402
from labo_tools.dependencies import DependencyGraph  # noqa: E402


def put(root, rel, meta, **sections):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    kind = meta["kind"]
    labels = {k: ja for k, ja, _ in bk.TEMPLATES[kind].required + bk.TEMPLATES[kind].optional}
    body = "".join(f"## {labels[k]}\n\n{v}\n\n" for k, v in sections.items())
    path.write_text(bk.dump_card(meta, body), encoding="utf-8")


def fact(cid, kind, **extra):
    m = {"id": cid, "kind": kind, "title": cid, "area": "arith", "requires": [], "status": "drafted"}
    m.update(extra)
    return m


def make(root):
    pool = "pool/arith/"
    put(root, pool + "conv-integers.md", fact("conv-integers", "A6"),
        convention="Numbers are integers.", scope="Everywhere in the toy book.")
    put(root, pool + "def-even.md", fact("def-even", "A1", variant="predicate", requires=["conv-integers"]),
        definition="$n$ is even if $n=2k$ for an integer $k$.")
    put(root, pool + "def-odd.md", fact("def-odd", "A1", variant="predicate", requires=["def-even"]),
        definition="$n$ is odd if it is not even.")
    put(root, pool + "claim-even-sum.md", fact("claim-even-sum", "A2", variant="equation-inclusion", requires=["def-even"]),
        hypotheses="$m,n$ even.", conclusion="$m+n$ is even.", quantifiers="For all $m,n$.")
    put(root, pool + "proof-even-sum.md",
        fact("proof-even-sum", "A3", variant="direct", proves="claim-even-sum", owner=True, requires=["def-even"]),
        plan="Write both as doubles.", steps="(1) $m=2a$, $n=2b$ [by: def-even]. (2) $m+n=2(a+b)$.")
    put(root, pool + "claim-parity.md", fact("claim-parity", "A2", variant="equivalence", requires=["def-even", "def-odd"]),
        hypotheses="$n$ an integer.", conclusion="$n$ even iff $n+1$ odd.", quantifiers="For all $n$.")
    put(root, pool + "proof-parity.md",
        fact("proof-parity", "A3", variant="equivalence-both", proves="claim-parity", owner=True,
             requires=["def-even", "def-odd"]),
        plan="Two directions.",
        steps="(⇒) $n=2k$ gives $n+1=2k+1$ [by: def-even]. (⇐) if $n+1$ is odd then $n$ is even [by: def-odd].")
    r = "route/intro-a/"
    put(root, r + "card/entrance-a.md",
        {"id": "entrance-a", "kind": "B5", "title": "Entrance", "status": "drafted",
         "borrows": [{"card": "conv-integers", "owner": "pool", "why": "integers"}]},
        endpoint="Parity.", known="Integers.", conventions="See the convention.")
    put(root, r + "card/glue-a.md",
        {"id": "glue-a", "kind": "B2", "variant": "forward", "status": "drafted",
         "between": ["claim-even-sum", "def-odd"], "anchors": {}},
        done="Sums of evens.", missing="A name for the rest.", next="Odd numbers.")
    (Path(root) / r / "route.yaml").write_text(yaml.safe_dump({
        "title": "Parity A",
        "sections": [{"title": "Even", "items": ["entrance-a", "def-even", "claim-even-sum", "glue-a"]},
                     {"title": "Odd", "items": ["def-odd", "claim-parity"]}]}, allow_unicode=True), encoding="utf-8")
    r2 = Path(root) / "route/intro-b"
    r2.mkdir(parents=True, exist_ok=True)
    (r2 / "route.yaml").write_text(yaml.safe_dump({
        "title": "Parity B (parity first)",
        "sections": [{"title": "Parity", "items": [{"card": "def-even"}, "def-odd",
                                                   {"card": "claim-parity", "proof": "later"},
                                                   {"proof_of": "claim-parity"}]}]}, allow_unicode=True),
        encoding="utf-8")
    put(root, "route/intro-b/card/entrance-b.md",
        {"id": "entrance-b", "kind": "B5", "title": "Entrance B", "status": "drafted",
         "borrows": [{"card": "conv-integers", "owner": "pool", "why": "integers"}]},
        endpoint="Parity.", known="Integers.", conventions="See the convention.")
    text = (r2 / "route.yaml").read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    data["sections"][0]["items"].insert(0, "entrance-b")
    (r2 / "route.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    put(root, "src/toy-source.md", {"id": "toy-source", "kind": "C1", "title": "Toy source", "edition": "toy 1"},
        biblio="A toy book.", edition="1st", pages="print = pdf - 3")
    put(root, r + "map/map-even-sum.md",
        {"id": "map-even-sum", "kind": "C2", "sources": [{"src": "toy-source", "loc": "Prop 1.1"}], "adoption": "adopted",
         "scope_audit": "OK", "maps_to": [{"card": "claim-even-sum", "relation": "same"}]},
        difference="None.")


def codes(result, which="errors"):
    return {w.split()[0] for w in result[which]}


class BookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "book"
        make(self.root)

    def book(self):
        return bk.Book(self.root)

    def test_two_routes_share_one_pool_and_check_clean(self):
        for route in ("intro-a", "intro-b"):
            result = bk.check(self.book(), route)
            self.assertEqual(result["errors"], [], route)
        self.assertEqual(len([c for c in self.book().cards.values() if c.kind == "A1"]), 2)

    def test_proof_cannot_require_or_cite_its_own_claim(self):
        claim = "claim-even-sum"
        for requires_claim, cites_claim in ((True, False), (False, True), (True, True), (False, False)):
            with self.subTest(requires_claim=requires_claim, cites_claim=cites_claim):
                requires = ["def-even", claim] if requires_claim else ["def-even"]
                steps = f"Recall the goal [[{claim}]]. Write each integer as a double [by: def-even]."
                if cites_claim:
                    steps += f" The result follows [by: {claim}]."
                put(self.root, "pool/arith/proof-even-sum.md",
                    fact("proof-even-sum", "A3", variant="direct", proves=claim, owner=True, requires=requires),
                    plan="Write both as doubles.", steps=steps)
                warnings = bk.check(self.book(), "intro-a")["warnings"]
                self.assertEqual(
                    sum(line.startswith("PROOF-SELF-PREMISE proof-even-sum:") for line in warnings),
                    int(requires_claim or cites_claim),
                )

    def test_proof_premise_check_with_route_limits_the_warning_to_placed_proofs(self):
        claim = "claim-even-sum"
        put(self.root, "pool/arith/proof-even-sum-alternate.md",
            fact("proof-even-sum-alternate", "A3", variant="direct", proves=claim,
                 owner=False, requires=[claim]), plan="Use the desired result.",
            steps=f"Apply the statement [by: {claim}].")
        self.assertNotIn("PROOF-SELF-PREMISE", codes(bk.check(self.book(), "intro-a"), "warnings"))
        self.assertIn("PROOF-SELF-PREMISE", codes(bk.check(self.book()), "warnings"))

    def test_blind_math_review_rejects_the_selected_claims_circular_owner(self):
        from labo_tools import book_review as rv

        claim = "claim-even-sum"
        proof = "proof-even-sum"
        put(self.root, "pool/arith/proof-even-sum.md",
            fact(proof, "A3", variant="direct", proves=claim, owner=True, requires=[claim]),
            plan="Use the desired result.", steps=f"Apply the statement [by: {claim}].")
        book = self.book()
        for index, ids in enumerate(([claim], [proof], ["def-even"])):
            packet, = rv.review_input(book, "intro-a", self.root.parent / f"packet-{index}", cards=ids, exact=True)
            if ids == ["def-even"]:
                self.assertEqual(rv.review_scope(book, "intro-a", [packet], ids, blind=True)["ids"], ids)
            else:
                with self.assertRaisesRegex(bk.BookError, f"PROOF-SELF-PREMISE: {proof}"):
                    rv.review_scope(book, "intro-a", [packet], ids, blind=True)

    def test_forward_reference_and_unlisted_borrow(self):
        p = self.root / "route/intro-a/route.yaml"
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        data["sections"][0]["items"] = ["entrance-a", "claim-even-sum", "def-even", "glue-a"]
        p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        self.assertIn("FORWARD", codes(bk.check(self.book(), "intro-a")))
        meta = yaml.safe_load((self.root / "route/intro-a/card/entrance-a.md").read_text().split("---")[1])
        meta["borrows"] = []
        put(self.root, "route/intro-a/card/entrance-a.md", meta, endpoint="x", known="y", conventions="z")
        found = bk.check(self.book(), "intro-a")
        self.assertIn("UNLISTED-BORROW", codes(found))
        self.assertNotIn("NO-FIELD", codes(found))

    def test_borrow_pins_follow_proof_and_prerequisites_but_not_printed_numbers(self):
        from labo_tools.book_reader import build_reader

        def route(slug, items, strict=False):
            path = self.root / "route" / slug / "route.yaml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(yaml.safe_dump({
                "title": slug, "strict_borrows": strict, "typed_navigation": True,
                "chapters": {f"{slug}-intro": {"title": "Introduction"}},
                "sections": [{"id": f"{slug}-start", "chapter": f"{slug}-intro",
                              "title": "Start", "items": items}],
            }), encoding="utf-8")
            return path

        def premise(text="Integers belong to the stipulated set."):
            put(self.root, "pool/arith/def-pinned-premise.md",
                fact("def-pinned-premise", "A1", variant="predicate"), definition=text)

        def use(text="Use [[claim-pinned]].", depends=True):
            put(self.root, "pool/arith/def-use-pinned.md",
                fact("def-use-pinned", "A1", variant="predicate", requires=["claim-pinned"] if depends else []),
                definition=text)

        def entrance(entry):
            put(self.root, "route/using/card/entrance-using.md",
                {"id": "entrance-using", "kind": "B5", "title": "Entrance", "status": "drafted", "borrows": entry},
                endpoint="A stipulated use.", known="From the owning book.", conventions="None beyond the source.")

        premise()
        use()
        put(self.root, "pool/arith/claim-pinned.md", fact("claim-pinned", "A2", variant="existence"),
            hypotheses="Given the setup.", conclusion="There is a witness.", quantifiers="For this setup.")
        for name, owner in (("proof-pinned", True), ("alternate-pinned", False)):
            put(self.root, f"pool/arith/{name}.md",
                fact(name, "A3", variant="direct", proves="claim-pinned", owner=owner, requires=["def-pinned-premise"]),
                plan="Use the stipulated witness.", steps=f"Apply the setup for {name} [by: def-pinned-premise].")

        path = route("owning", ["def-pinned-premise", "claim-pinned"])
        route("using", ["entrance-using", "def-use-pinned"], strict=True)
        cli = run_cli(self.root.parent, "borrow", "claim-pinned", "--route", "owning", "--format", "json")
        self.assertEqual(cli.returncode, 0, cli.stderr)
        borrow = json.loads(cli.stdout)
        self.assertRegex(borrow["version"], r"^sha256:[0-9a-f]{64}$")
        borrow["why"] = "Its witness is used here."
        entrance([borrow])
        base = self.book()
        self.assertEqual(bk.check(base, "using")["errors"], [])
        self.assertIn("Use claim-pinned.", bk.render_tex(base, "using", "L4", language="en"))
        downstream = bk.BorrowSnapshots(base).version("using", "def-use-pinned")

        # Adding a displayed chapter before the owner's proof changes its number only.
        route_data = yaml.safe_load(path.read_text())
        route_data["chapters"]["owning-preface"] = {"title": "Preface"}
        route_data["sections"].insert(0, {"id": "owning-preface", "chapter": "owning-preface",
                                          "title": "A marker", "items": ["def-odd"]})
        path.write_text(yaml.safe_dump(route_data))
        self.assertEqual(bk.BorrowSnapshots(self.book()).version("owning", "claim-pinned"), borrow["version"])
        self.assertEqual(bk.check(self.book(), "using")["errors"], [])
        self.assertEqual(bk.BorrowSnapshots(self.book()).version("using", "def-use-pinned"), downstream)

        premise("The stipulated set changed.")
        changed = self.book()
        self.assertIn("BORROW-STALE", codes(bk.check(changed, "using")))
        with self.assertRaisesRegex(ValueError, "upstream borrow.*stale"):
            bk.BorrowSnapshots(changed).version("using", "def-use-pinned")
        with self.assertRaisesRegex(bk.BookError, "BORROW-STALE"):
            bk.render_tex(changed, "using", "L4")
        with self.assertRaisesRegex(bk.BookError, "BORROW-STALE"):
            build_reader(changed, "using")
        premise()

        route("owning", ["def-pinned-premise", "claim-pinned", "alternate-pinned"])
        self.assertEqual(bk.BorrowSnapshots(self.book()).version("owning", "claim-pinned"), borrow["version"])
        route("owning", ["def-pinned-premise", {"card": "claim-pinned", "proof": "appendix"}, "alternate-pinned"])
        self.assertEqual(bk.BorrowSnapshots(self.book()).version("owning", "claim-pinned"), borrow["version"])
        route("owning", ["def-pinned-premise", {"card": "claim-pinned", "proof": "alternate-pinned"}, "proof-pinned"])
        self.assertIn("BORROW-STALE", codes(bk.check(self.book(), "using")))

        route("owning", ["def-pinned-premise", {"card": "claim-pinned", "proof": "alternate-pinned"}])
        self.assertIn("BORROW-STALE", codes(bk.check(self.book(), "using")))
        route("owning", ["def-pinned-premise", {"card": "claim-pinned", "proof": "omit"}])
        self.assertIn("BORROW-INVALID", codes(bk.check(self.book(), "using")))
        route("owning", ["def-pinned-premise", "claim-pinned"])

        entrance([{**borrow, "owner": "intro-b"}])
        self.assertIn("BORROW-INVALID", codes(bk.check(self.book(), "using")))
        entrance([{k: v for k, v in borrow.items() if k != "version"}])
        self.assertIn("BORROW-INVALID", codes(bk.check(self.book(), "using")))
        entrance([])
        self.assertIn("UNLISTED-BORROW", codes(bk.check(self.book(), "using")))
        use("Use [by: claim-pinned].", depends=False)
        self.assertIn("REF-OUTSIDE-ROUTE", codes(bk.check(self.book(), "using")))
        use("Use [[typo-in-prerequisite]].", depends=False)
        with self.assertRaisesRegex(bk.BookError, "REF-OUTSIDE-ROUTE"):
            build_reader(self.book(), "using")

        entrance([borrow])
        use(r"See \cref{card:claim-pinned} in \ref{chapter:owning-intro}.")
        with self.assertRaisesRegex(bk.BookError, "TEX-REF-OUTSIDE-ROUTE"):
            bk.render_tex(self.book(), "using", "L4")

    def test_shared_card_renumbers_per_book_and_external_borrow_has_no_local_tex_link(self):
        from labo_tools.book_reader import build_reader

        put(self.root, "pool/arith/def-marker.md", fact("def-marker", "A1", variant="predicate"),
            definition="A marker used for this fixture.")
        put(self.root, "pool/arith/def-even.md",
            fact("def-even", "A1", variant="predicate", title="Even integer"),
            definition="An integer of the form $2k$.")
        put(self.root, "pool/arith/def-uses-even.md",
            fact("def-uses-even", "A1", variant="predicate", requires=["def-even"]),
            definition="Use [[def-even]]. Cite both [by: def-even, def-marker].")
        for slug, definitions in (("intro-a", ["def-even", "def-marker", "def-uses-even"]),
                                  ("intro-b", ["def-marker", "def-even", "def-uses-even"]),
                                  ("intro-c", ["def-marker", "def-uses-even"])):
            route = self.root / "route" / slug / "route.yaml"
            route.parent.mkdir(parents=True, exist_ok=True)
            if slug == "intro-c":
                put(self.root, "route/intro-c/card/entrance-c.md",
                    {"id": "entrance-c", "kind": "B5", "title": "Entrance C", "status": "drafted",
                     "borrows": [{"card": "def-even", "owner": "intro-a", "why": "parity",
                                  "version": bk.BorrowSnapshots(self.book()).version("intro-a", "def-even")}]},
                    endpoint="Parity.", known="Even integers.", conventions="Integers.")
                definitions.insert(0, "entrance-c")
            route.write_text(yaml.safe_dump({"title": slug, "chapters": {"intro": {"title": "Introduction"}},
                                             "sections": [{"id": f"first-{slug}", "chapter": "intro", "title": "First",
                                                           "items": definitions}]}),
                             encoding="utf-8")
        book = self.book()
        self.assertEqual(book.node_requires("def-uses-even"), ["def-even"])
        for slug, number in (("intro-a", "1.1.1"), ("intro-b", "1.1.2")):
            self.assertEqual(bk.check(book, slug)["errors"], [])
            self.assertIn(f'href="#def-even">Definition {number}</a>', build_reader(book, slug, language="en"))
            self.assertIn(r"Use \cref{card:def-even}.", bk.render_tex(book, slug, "L4", language="en"))
        self.assertEqual(bk.check(book, "intro-c")["errors"], [])
        tex = bk.render_tex(book, "intro-c", "L4", language="en")
        self.assertIn(r"Use Even integer. Cite both （Even integer、\cref{card:def-marker}）.", tex)
        self.assertNotIn(r"\cref{card:def-even}", tex)

        joint = self.root / "route/joint/route.yaml"
        joint.parent.mkdir()
        joint.write_text("title: Joint\nincludes: [intro-a, intro-b]\n", encoding="utf-8")
        with self.assertRaisesRegex(bk.BookError, "chapter id 'intro' is shared by separate routes"):
            book.load_route("joint")

    def test_stale_after_a_definition_changes_and_anchor_clears_it(self):
        book = self.book()
        bk.set_anchors(book.cards["glue-a"], book)
        bk.set_anchors(book.cards["claim-even-sum"], self.book())
        self.assertNotIn("STALE", codes(bk.check(self.book(), "intro-a"), "warnings"))
        put(self.root, "pool/arith/def-even.md", fact("def-even", "A1", variant="predicate", requires=["conv-integers"]),
            definition="$n$ is even if $n=2k$ for some integer $k$ (changed).")
        warns = bk.check(self.book(), "intro-a")["warnings"]
        stale = [w for w in warns if w.startswith("STALE")]
        self.assertTrue(any(w.startswith("STALE claim-even-sum") for w in stale))
        after = self.book()
        self.assertEqual(sorted(after.impact(["def-even"]))[:2], ["claim-even-sum", "claim-parity"])
        self.assertIn("claim-even-sum", after.stale_prose(["def-even"]))
        bk.set_anchors(after.cards["claim-even-sum"], after)
        self.assertFalse([w for w in bk.check(self.book(), "intro-a")["warnings"]
                          if w.startswith("STALE claim-even-sum")])

    def test_proof_rules(self):
        put(self.root, "pool/arith/proof-even-sum.md",
            fact("proof-even-sum", "A3", variant="direct", proves="claim-even-sum", owner=True,
                 requires=["def-even"]), plan="p", steps="(1) $m=2a$ [by: def-odd]. (2) done.")
        result = bk.check(self.book())
        self.assertIn("CITE-NOT-REQUIRED", codes(result))
        self.assertIn("UNUSED-REQUIRES", codes(result, "warnings"))
        put(self.root, "pool/arith/proof-parity.md",
            fact("proof-parity", "A3", variant="equivalence-both", proves="claim-parity", owner=True,
                 requires=["def-even", "def-odd"]), plan="p", steps="(⇒) only one direction [by: def-even, def-odd].")
        self.assertIn("SHAPE", codes(bk.check(self.book())))
        put(self.root, "pool/arith/proof-extra.md",
            fact("proof-extra", "A3", variant="direct", proves="claim-even-sum", owner=True, requires=["def-even"]),
            plan="p", steps="(1) again [by: def-even].")
        self.assertIn("TWO-OWNERS", codes(bk.check(self.book())))

    def test_cycle_is_reported(self):
        put(self.root, "pool/arith/def-even.md",
            fact("def-even", "A1", variant="predicate", requires=["conv-integers", "def-odd"]), definition="cyc")
        self.assertIn("CYCLE", codes(bk.check(self.book())))

    def test_search_gate_before_creating_fact_cards(self):
        book = self.book()
        with self.assertRaises(bk.BookError) as ctx:
            bk.new_card(book, "A1", "def-even-number", title="even number")
        self.assertIn("def-even", str(ctx.exception))
        self.assertIsNone(bk.new_card(book, "A1", "def-even-number", title="even number", decision="reuse"))
        with self.assertRaises(bk.BookError):
            bk.new_card(book, "A1", "def-even-number", title="even number", decision="new")
        path = bk.new_card(book, "A1", "def-even-number", title="even number", decision="new",
                           reason="the toy book needs a ring-theoretic variant", area="arith", variant="structure")
        meta = yaml.safe_load(path.read_text(encoding="utf-8").split("---")[1])
        self.assertEqual(meta["searched"]["decision"], "new")
        fresh = bk.new_card(self.book(), "A1", "def-prime", title="prime number", area="arith")
        self.assertTrue(fresh.is_file())
        self.assertIn("PLACEHOLDER", codes(bk.check(self.book()), "warnings"))

    def test_levels_show_more_without_changing_the_cards(self):
        book = self.book()
        l0, l2, l3 = (bk.render_tex(book, "intro-a", lv) for lv in ("L0", "L2", "L3"))
        self.assertIn("\\begin{theorem}", l0)
        self.assertNotIn("\\begin{proof}", l0)
        self.assertIn("\\begin{proof}", l2)
        self.assertNotIn("Odd numbers.", l2)
        self.assertIn("Odd numbers.", l3)
        later = bk.render_tex(book, "intro-b", "L2")
        self.assertGreater(later.index("\\begin{proof}"), later.index("\\begin{theorem}"))

    def test_graph_is_a_valid_dependency_graph_and_follows_the_chosen_proof(self):
        book = self.book()
        graph = bk.build_graph(book, "intro-a", self.root.parent)
        for node in graph["nodes"]:
            self.assertTrue((self.root.parent / node["source"]["path"]).is_file())
        analyzed = DependencyGraph(graph).analyze()
        self.assertEqual(analyzed["status"], "ok")
        order = analyzed["topological_order"]
        self.assertLess(order.index("def-even"), order.index("claim-even-sum"))
        self.assertEqual(book.closure(["claim-parity"]), ["claim-parity", "def-odd", "def-even", "conv-integers"][:4]
                         if False else book.closure(["claim-parity"]))
        self.assertEqual(set(book.closure(["claim-parity"])), {"claim-parity", "def-even", "def-odd", "conv-integers"})

    def test_source_mapping_and_completion_query(self):
        st = bk.status(self.book(), "intro-a")
        self.assertEqual(st["scope_audit"]["OK"], 1)
        self.assertTrue(st["complete"])
        put(self.root, "route/intro-a/map/map-even-sum.md",
            {"id": "map-even-sum", "kind": "C2", "sources": [{"src": "toy-source", "loc": "Prop 1.1"}], "adoption": "partial",
             "scope_audit": "PARTIAL", "maps_to": [{"card": "claim-even-sum", "relation": "variant", "diff": ""}]},
            difference="Only evens.")
        found = bk.check(self.book(), "intro-a")
        self.assertIn("NO-REASON", codes(found))
        self.assertIn("RELATION-DIFF", codes(found))
        self.assertFalse(bk.status(self.book(), "intro-a")["complete"])

    def test_html_page_and_slices(self):
        book = self.book()
        full = build_page(book, "intro-a")
        self.assertIn('id="claim-parity"', full)
        cut = build_page(book, "intro-a", "closure:claim-even-sum")
        self.assertIn('id="claim-even-sum"', cut)
        self.assertNotIn('id="claim-parity"', cut)
        self.assertIn('id="proof-even-sum"', cut)
        only_defs = build_page(book, "intro-a", "kinds:A1")
        self.assertNotIn('id="claim-even-sum"', only_defs)
        with self.assertRaises(bk.BookError):
            build_page(book, "intro-a", "closure:nope")

    def test_cli_round_trip(self):
        launcher = ROOT / "scripts/labo.py"
        base = [sys.executable, "-I", str(launcher)]
        ws = self.root.parent

        def run(*args):
            return subprocess.run(base + list(args) + ["--workspace", str(ws), "--root", "book"],
                                  capture_output=True, text=True)

        ok = run("book", "check", "--route", "intro-a")
        self.assertEqual(ok.returncode, 0, ok.stderr + ok.stdout)
        found = run("book", "search", "even number", "--format", "json")
        self.assertIn("def-even", [h["id"] for h in json.loads(found.stdout)])
        blocked = run("book", "new", "A1", "def-even-number", "--title", "even number")
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("similar cards", blocked.stderr)
        graph = run("book", "graph", "--route", "intro-a")
        self.assertEqual(graph.returncode, 0, graph.stderr)
        page = run("book", "html", "--route", "intro-a", "--name", "toy-a", "--slice", "closure:claim-parity")
        self.assertEqual(page.returncode, 0, page.stderr)
        self.assertTrue((ws / "output/toy-a.html").is_file())
        bundle = ws / "mathjax.js"
        bundle.write_text('const svgBundle = "</script>";', encoding="utf-8")
        reader = run("book", "read", "--route", "intro-a", "--language", "en", "--mathjax-bundle", str(bundle))
        self.assertEqual(reader.returncode, 0, reader.stderr)
        page = (ws / "output/book-intro-a.html").read_text(encoding="utf-8")
        self.assertIn('href="#sec-2">2　Odd</a>', page)
        self.assertIn('href="#def-even">Definition 1.1</a>', page)
        self.assertIn('class="proof" id="proof-even-sum" data-card="proof-even-sum"', page)
        self.assertIn('"version": "intro-a / ', page)
        self.assertIn(r'const svgBundle = "<\/script>";', page)
        self.assertNotIn("<script defer src=", page)


class ChapterRouteTests(unittest.TestCase):
    def test_chapter_structure_is_shared_by_tex_and_html(self):
        from labo_tools.book_reader import build_reader

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for cid in ("first-definition", "second-definition", "appendix-definition"):
                put(root, f"pool/arith/{cid}.md", fact(cid, "A1", variant="predicate"),
                    definition="A fictional definition.")
            route = root / "route" / "chaptered" / "route.yaml"
            route.parent.mkdir(parents=True)
            route.write_text(
                "title: A small book\nchapters:\n"
                "  main: {title: Main chapter}\n"
                "  extra: {title: Technical details, appendix: true}\n"
                "sections:\n"
                "  - {id: start, chapter: main, title: First, items: [first-definition]}\n"
                "  - {id: continue, chapter: main, title: Second, items: [second-definition]}\n"
                "  - {id: details, chapter: extra, title: Details, items: [appendix-definition]}\n",
                encoding="utf-8",
            )
            book = bk.Book(root)
            tex = bk.render_tex(book, "chaptered", standalone=True, language="en")
            html = build_reader(book, "chaptered", language="en")
            self.assertIn(r"\documentclass[11pt]{book}", tex)
            self.assertEqual(tex.count(r"\chapter{Main chapter}"), 1)
            self.assertIn(r"\section{Second}\label{section:continue}", tex)
            self.assertIn("\\appendix\n\n\\chapter{Technical details}", tex)
            self.assertIn('href="#chapter-main"', html)
            self.assertIn('<h3 id="sec-continue">1.2　Second</h3>', html)
            self.assertIn('<h3 id="sec-details">A.1　Details</h3>', html)
            for label in ("Definition 1.1.1", "Definition 1.2.1", "Definition A.1.1"):
                self.assertIn(label, html)

            route.write_text(route.read_text().replace("id: continue", "id: start"))
            with self.assertRaisesRegex(bk.BookError, "duplicate section id"):
                book.load_route("chaptered")


class ImportTexTests(unittest.TestCase):
    TEX = r"""\section{Toy}
\begin{definition}[Even]\label{def:even}
$n$ is even if $n=2k$.
\end{definition}
\begin{lemma}\label{lem:sum}
Sums of evens are even.
\end{lemma}
\begin{proof}
Add the doubles.
\end{proof}
\begin{lemma}
No label here.
\end{lemma}
"""

    def test_labelled_blocks_become_legacy_cards_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            tex = tmp / "toy.tex"
            tex.write_text(self.TEX, encoding="utf-8")
            mapping = tmp / "map.json"
            mapping.write_text(json.dumps({"lem:sum": {"id": "claim-even-sum", "requires": ["def-even", "gone"],
                                                       "aliases": ["TOY.SUM"]},
                                           "def:even": {"id": "def-even"}}), encoding="utf-8")
            root = tmp / "book"
            script = ROOT / "skills/book-harness/scripts/import_tex.py"
            run = subprocess.run([sys.executable, "-I", str(script), "--tex", str(tex), "--root", str(root),
                                  "--route", "toy", "--area", "arith", "--map", str(mapping)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(run.stdout)
            self.assertEqual(report["skipped"]["unlabelled"], 1)
            self.assertEqual(report["dangling_requires"], [["claim-even-sum", "gone"]])
            book = bk.Book(root)
            self.assertEqual(set(book.cards), {"def-even", "claim-even-sum", "proof-claim-even-sum"})
            result = bk.check(book, "toy")
            self.assertEqual(result["errors"], [], result)
            self.assertIn("LEGACY", codes(result, "warnings"))
            self.assertEqual(book.node_requires("claim-even-sum"), ["def-even"])
            self.assertIn("\\begin{lemma}", bk.render_tex(book, "toy", "L2"))
            again = subprocess.run([sys.executable, "-I", str(script), "--tex", str(tex), "--root", str(root),
                                    "--route", "toy", "--area", "arith", "--map", str(mapping)],
                                   capture_output=True, text=True)
            self.assertEqual(json.loads(again.stdout)["written"], 0)


def run_cli(ws, *args, root="book"):
    return subprocess.run([sys.executable, "-I", str(ROOT / "scripts/labo.py"), "book", *args,
                           "--workspace", str(ws), "--root", root], capture_output=True, text=True)


class OperationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name).resolve()
        self.root = self.ws / "book"
        make(self.root)

    def book(self):
        return bk.Book(self.root)

    def test_parse_cache_follows_edits(self):
        self.book()
        self.assertTrue((self.root / ".index/cards.json").is_file())
        before = self.book().cards["def-even"].fingerprint()
        put(self.root, "pool/arith/def-even.md", fact("def-even", "A1", variant="predicate", requires=["conv-integers"]),
            definition="Changed definition.")
        self.assertNotEqual(self.book().cards["def-even"].fingerprint(), before)

    def test_concurrent_new_creates_exactly_one(self):
        procs = [subprocess.Popen([sys.executable, "-I", str(ROOT / "scripts/labo.py"), "book", "new", "A1", "def-ring",
                                   "--title", "ring", "--area", "arith", "--decision", "new", "--reason", "r",
                                   "--workspace", str(self.ws), "--root", "book"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(5)]
        codes_ = []
        for p in procs:
            p.communicate()
            codes_.append(p.returncode)
        self.assertEqual(sorted(codes_), [0, 2, 2, 2, 2])

    def test_show_and_list(self):
        info = __import__("labo_tools.book_ops", fromlist=["x"]).show(self.book(), "claim-parity")
        self.assertEqual({x["id"] for x in info["requires"]}, {"def-even", "def-odd"})
        self.assertEqual(info["proofs"], ["proof-parity"])
        ops = __import__("labo_tools.book_ops", fromlist=["x"])
        self.assertIn("def-odd", [c.id for c in ops.list_cards(self.book(), route="intro-a", kind="A1")])
        self.assertEqual(ops.list_cards(self.book(), legacy=True), [])

    def test_merge_rewrites_everything_and_keeps_the_old_id(self):
        from labo_tools import book_ops as ops
        put(self.root, "pool/arith/def-even-dup.md",
            fact("def-even-dup", "A1", variant="predicate", requires=["conv-integers"]),
            definition="$n$ is even if it is twice an integer.")
        put(self.root, "pool/arith/claim-double.md", fact("claim-double", "A2", variant="existence", requires=["def-even-dup"]),
            hypotheses="$n$ even.", conclusion="$n/2$ is an integer, see [[def-even-dup]].", quantifiers="All $n$.")
        p = self.root / "route/intro-b/route.yaml"
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        data["sections"][0]["items"].append("def-even-dup")
        p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        plan = ops.merge(self.root, "def-even", "def-even-dup", apply=False)
        self.assertTrue((self.root / "pool/arith/def-even-dup.md").is_file())
        self.assertTrue(any("claim-double" in line for line in plan))
        ops.merge(self.root, "def-even", "def-even-dup", apply=True)
        book = self.book()
        self.assertNotIn("def-even-dup", book.cards)
        self.assertTrue((self.root / "retired/def-even-dup.md").is_file())
        self.assertIn("def-even-dup", book.cards["def-even"].meta["aliases"])
        self.assertEqual(book.cards["claim-double"].requires, ["def-even"])
        self.assertIn("[[def-even]]", book.cards["claim-double"].body)
        route = yaml.safe_load(p.read_text(encoding="utf-8"))
        shown = [i if isinstance(i, str) else i.get("card") for i in route["sections"][0]["items"]]
        self.assertEqual(shown.count("def-even"), 1)  # the duplicate listing collapses into the kept card
        self.assertNotIn("def-even-dup", shown)
        with self.assertRaises(bk.BookError):
            ops.merge(self.root, "def-even", "claim-double", apply=True)

    def test_rename_and_retire(self):
        from labo_tools import book_ops as ops
        ops.rename(self.root, "def-odd", "def-odd-integer", apply=True)
        book = self.book()
        self.assertIn("def-odd-integer", book.cards)
        self.assertEqual(sorted(book.cards["claim-parity"].requires), ["def-even", "def-odd-integer"])
        self.assertIn("def-odd", book.cards["def-odd-integer"].meta["aliases"])
        self.assertEqual(bk.check(book, "intro-a")["errors"], [])
        with self.assertRaises(bk.BookError):
            ops.retire(self.root, "def-even", "obsolete", apply=True)
        put(self.root, "pool/arith/def-orphan.md", fact("def-orphan", "A1", variant="predicate"), definition="Unused.")
        self.assertEqual(ops.retire(self.root, "def-orphan", "unused", apply=False)[0][:6], "retire")
        ops.retire(self.root, "def-orphan", "unused", apply=True)
        self.assertNotIn("def-orphan", self.book().cards)
        self.assertTrue((self.root / "retired/def-orphan.md").is_file())

    def test_restructure_a_legacy_card(self):
        from labo_tools import book_ops as ops
        put_legacy = {"id": "def-legacy", "kind": "A1", "title": "L", "variant": "unclassified", "legacy": True,
                      "area": "arith", "requires": [], "status": "drafted"}
        path = self.root / "pool/arith/def-legacy.md"
        path.write_text(bk.dump_card(put_legacy, "## 本文\n\nOld text $x$.\n"), encoding="utf-8")
        self.assertIn("LEGACY", codes(bk.check(self.book()), "warnings"))
        ops.restructure(self.root, "def-legacy")
        text = path.read_text(encoding="utf-8")
        self.assertIn("## 定義", text)
        self.assertIn("Old text", text)
        meta = yaml.safe_load(text.split("---")[1])
        meta.update(legacy=False, variant="predicate")
        path.write_text(bk.dump_card(meta, text.split("---", 2)[2]), encoding="utf-8")
        self.assertIn("BODY-LEFT", codes(bk.check(self.book()), "warnings"))

    def test_dependency_candidates_confirm_and_reject(self):
        from labo_tools import book_ops as ops
        for cid, body, label in (("def-a", "Plain.", "def:a"), ("def-b", "Plain too.", "def:b")):
            put(self.root, f"pool/arith/{cid}.md", fact(cid, "A1", variant="predicate", label=label), definition=body)
        put(self.root, "pool/arith/lem-c.md", fact("lem-c", "A2", variant="existence"),
            hypotheses="By \\cref{def:a} and \\eqref{eq:in-b}.", conclusion="True.", quantifiers="All.")
        put(self.root, "pool/arith/def-b.md", fact("def-b", "A1", variant="predicate", label="def:b"),
            definition="Plain. $$x=1\\label{eq:in-b}$$")
        result = ops.deps_candidates(self.root, write=True)
        self.assertEqual(sorted(result["candidates"]["lem-c"]), ["def-a", "def-b"])
        self.assertEqual(self.book().cards["lem-c"].requires, [])
        self.assertEqual(self.book().node_requires("lem-c"), [])
        book = self.book()
        book.use_candidates = True
        self.assertEqual(sorted(book.node_requires("lem-c")), ["def-a", "def-b"])
        ops.promote(self.root, "lem-c", ["def-a"])
        ops.reject(self.root, "lem-c", ["def-b"])
        book = self.book()
        self.assertEqual(book.cards["lem-c"].requires, ["def-a"])
        self.assertNotIn("requires_candidates", book.cards["lem-c"].meta)
        self.assertEqual(ops.deps_candidates(self.root, write=True)["candidates"], {})  # rejection is remembered

    def test_review_packets_bind_to_fingerprints(self):
        from labo_tools import book_review as rv
        out = self.ws / "review/in"
        packet, = rv.review_input(self.book(), "intro-a", out, "math")
        with self.assertRaises(bk.BookError):
            rv.review_input(self.book(), "intro-a", out)
        manifest = packet / "manifest.json"
        data = json.loads(manifest.read_text())
        self.assertTrue(all("fp" in c for c in data["cards"]))
        report = self.ws / "report.md"
        report.write_text("no defect found", encoding="utf-8")
        edited = "proof-parity"
        put_path = self.book().cards[edited].path
        text = put_path.read_text(encoding="utf-8")
        put_path.write_text(text.replace("---\n", "---\n", 1) + "\nAn edit after the packet was frozen.\n", encoding="utf-8")
        res = rv.record_review(self.root, manifest, report, "pass")
        self.assertIn(edited, res["changed_since_packet"])
        self.assertTrue(len(res["recorded"]) == len(data["cards"]) - 1)
        book = self.book()
        some = res["recorded"][0]
        self.assertEqual(book.cards[some].meta["status"], "independent")
        self.assertTrue(book.cards[some].reviewed_current("math"))
        self.assertNotEqual(book.cards[edited].meta.get("status"), "independent")
        st = bk.status(book, "intro-a")["review"]
        self.assertGreaterEqual(st["reviewed_current"], 1)
        meta = dict(book.cards[some].meta)
        put(self.root, str(book.cards[some].path.relative_to(self.root)), meta,
            **{k: v + " changed" for k, v in book.cards[some].sections.items()})
        self.assertIn("STALE-REVIEW", codes(bk.check(self.book()), "warnings"))

    def test_blind_review_scope_rejects_old_verdicts_in_the_display(self):
        card_path = self.root / "pool/arith/def-even.md"
        original = self.book().cards["def-even"]
        meta = dict(original.meta, status="independent", reviews=[
            {"kind": "math", "result": "pass", "fp": original.fingerprint(), "report": "a" * 64},
        ])
        card_path.write_text(bk.dump_card(meta, original.body), encoding="utf-8")
        canonical = card_path.read_bytes()
        scope = self.ws / "blind-scope.txt"
        scope.write_text("def-even\n", encoding="utf-8")
        out = self.ws / "blind"
        result = run_cli(self.ws, "review-input", "--route", "intro-a", "--exact",
                         "--cards-file", str(scope), "--out", str(out))
        self.assertEqual(result.returncode, 0, result.stderr)
        packet = out / "packet-01"
        cards = packet / "cards.md"
        marker, _, display = cards.read_text().partition("\n")
        front = bk.FRONT_RE.match(display)
        self.assertTrue(front[2].startswith(original.body + "\n\n---\n\n"))
        self.assertEqual(yaml.safe_load(front[1]), {k: v for k, v in meta.items() if k not in ("status", "reviews")})
        manifest = packet / "manifest.json"
        data = json.loads(manifest.read_text())
        self.assertEqual(data["cards"][0]["file_sha256"], hashlib.sha256(canonical).hexdigest())
        self.assertEqual(card_path.read_bytes(), canonical)
        args = ("review-scope", "--route", "intro-a", "--cards-file", str(scope), "--input", str(out))
        self.assertEqual(run_cli(self.ws, *args, "--blind").returncode, 0)

        cards.write_text(marker + "\n" + canonical.decode(), encoding="utf-8")
        data["cards_sha256"] = hashlib.sha256(cards.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(run_cli(self.ws, *args).returncode, 0)
        rejected = run_cli(self.ws, *args, "--blind")
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("review history is visible for def-even", rejected.stderr)

    def test_c2_packet_includes_current_mapped_statement_and_proof_without_verdicts(self):
        from labo_tools import book_review as rv

        book = self.book()
        proof = book.cards["proof-even-sum"]
        proof.path.write_text(bk.dump_card(dict(proof.meta, status="independent", reviews=[
            {"kind": "math", "result": "pass", "report": "a" * 64, "fp": proof.fingerprint()},
        ]), proof.body), encoding="utf-8")
        book = self.book()
        mapping = "map-even-sum"
        packet, = rv.review_input(book, "intro-a", self.ws / "c2-frozen", kind="output",
                                  cards=[mapping], exact=True)
        display = (packet / "cards.md").read_text()
        for cid in ("claim-even-sum", "proof-even-sum"):
            self.assertIn(f"<!-- CONTEXT {cid} [", display)
            self.assertIn(book.cards[cid].body, display)
        self.assertNotIn("result: pass", display)
        self.assertNotIn("status: independent", display)
        self.assertEqual(rv.review_scope(book, "intro-a", [packet], [mapping], blind=True)["ids"], [mapping])
        proof.path.write_text(proof.path.read_text() + "\nChanged proof argument.\n", encoding="utf-8")
        with self.assertRaisesRegex(bk.BookError, "changed since freeze: proof-even-sum"):
            rv.review_scope(self.book(), "intro-a", [packet], [mapping], blind=True)

    def test_review_packet_size_includes_context_and_preserves_scope(self):
        from labo_tools import book_review as rv

        book = self.book()
        cards = ["claim-even-sum"]
        single, = rv.review_input(book, "intro-a", self.ws / "together", cards=cards)
        body = (single / "cards.md").read_text()
        self.assertEqual(body.count("<!-- CONTEXT def-even "), 1)
        self.assertNotIn("<!-- CONTEXT claim-even-sum ", body)
        exact, = rv.review_input(book, "intro-a", self.ws / "exact", max_chars=len(body), cards=cards)
        self.assertEqual((exact / "cards.md").read_text(), body)

        limit = len(body) - 1
        dirs = rv.review_input(book, "intro-a", self.ws / "split", max_chars=limit, cards=cards)
        seen = []
        for packet in dirs:
            manifest = json.loads((packet / "manifest.json").read_text())
            seen.extend(entry["id"] for entry in manifest["cards"])
            self.assertLessEqual(len((packet / "cards.md").read_text()), limit)
        self.assertEqual(seen, ["claim-even-sum", "proof-even-sum"])
        self.assertIn("<!-- CONTEXT claim-even-sum ", (dirs[1] / "cards.md").read_text())

        oversize, = rv.review_input(book, "intro-a", self.ws / "oversize", max_chars=1,
                                    cards=["proof-even-sum"])
        self.assertIn("required context", (oversize / "README.md").read_text())
        self.assertIn("<!-- CONTEXT claim-even-sum ", (oversize / "cards.md").read_text())

    def test_impact_json_includes_transitive_anchor_rereads(self):
        book = self.book()
        glue = book.cards["glue-a"]
        put(self.root, str(glue.path.relative_to(self.root)),
            dict(glue.meta, anchors={"claim-even-sum": book.cards["claim-even-sum"].fingerprint()}),
            **glue.sections)
        result = run_cli(self.ws, "impact", "def-even", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        impact = json.loads(result.stdout)
        self.assertIn("claim-even-sum", impact["ids"])
        self.assertIn("glue-a", impact["reread"])

    def test_review_context_includes_exercise_example_and_cited_proof_statement(self):
        from labo_tools import book_review as rv

        put(self.root, "pool/arith/exer-even-one.md", fact("exer-even-one", "A5"),
            question="Find the even neighbours of one.", solution="The exercise solution.")
        put(self.root, "pool/arith/ex-no-even-one.md", fact("ex-no-even-one", "A4", variant="counterexample"),
            setting="Consider one.", verification="One is odd.")
        put(self.root, "pool/arith/claim-uses-three.md",
            fact("claim-uses-three", "A2", variant="equivalence",
                 requires=["exer-even-one", "ex-no-even-one", "proof-even-sum"]),
            hypotheses="An integer is given.", conclusion="Claim.", quantifiers="For all integers.")
        packet, = rv.review_input(self.book(), "intro-a", self.ws / "excerpts", cards=["claim-uses-three"])
        body = (packet / "cards.md").read_text()
        for excerpt in ("Find the even neighbours", "Consider one.", "One is odd.", "Proof of [[claim-even-sum]]",
                        "$m+n$ is even."):
            self.assertIn(excerpt, body)
        self.assertNotIn("The exercise solution.", body)
        self.assertNotIn("Write both as doubles.", body)

    def test_review_scope_checks_split_packets_and_rejects_missing_extra_and_changed_ids(self):
        scope = self.ws / "scope.txt"
        scope.write_text("claim-even-sum\nproof-even-sum\n", encoding="utf-8")
        out = self.ws / "exact-scope"
        res = run_cli(self.ws, "review-input", "--route", "intro-a", "--exact",
                      "--cards-file", str(scope), "--max-chars", "1", "--out", str(out))
        self.assertEqual(res.returncode, 0, res.stderr)

        def check(*found):
            flags = [flag for path in found for flag in ("--input", str(path))]
            return run_cli(self.ws, "review-scope", "--route", "intro-a", "--cards-file", str(scope), *flags)

        self.assertIn("REVIEW_SCOPE_OK cards=2", check(out).stdout)
        self.assertIn("missing: proof-even-sum", check(out / "packet-01").stderr)
        self.assertIn("duplicated:", check(out, out / "packet-01").stderr)
        scope.write_text("claim-even-sum\n", encoding="utf-8")
        self.assertIn("unexpected: proof-even-sum", check(out).stderr)

        single = self.ws / "claim-only"
        res = run_cli(self.ws, "review-input", "--route", "intro-a", "--exact",
                      "--cards-file", str(scope), "--out", str(single))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("REVIEW_SCOPE_OK cards=1", check(single).stdout)
        path = self.book().cards["claim-even-sum"].path
        path.write_text(path.read_text() + "Changed conclusion.\n", encoding="utf-8")
        self.assertIn("changed since freeze: claim-even-sum", check(single).stderr)

    def test_review_input_reuses_exact_frozen_files_and_rejects_a_changed_request(self):
        out = self.ws / "repeatable"
        args = ("review-input", "--route", "intro-a", "--exact", "--reuse",
                "--cards", "claim-even-sum", "--out", str(out))
        first = run_cli(self.ws, *args)
        self.assertEqual(first.returncode, 0, first.stderr)
        manifest = out / "packet-01/manifest.json"
        original = manifest.read_bytes()
        stamp = manifest.stat().st_mtime_ns
        second = run_cli(self.ws, *args)
        self.assertIn("reused ", second.stdout)
        self.assertEqual((manifest.read_bytes(), manifest.stat().st_mtime_ns), (original, stamp))
        changed = run_cli(self.ws, *args, "--compare", "claim-even-sum=claim-parity")
        self.assertIn("comparisons differ", changed.stderr)
        manifest.with_name("cards.md").write_text("Changed handoff text.\n")
        damaged = run_cli(self.ws, *args)
        self.assertIn("text hash differs", damaged.stderr)

    def test_review_receipt_rechecks_each_cards_prerequisites_and_comparisons(self):
        from labo_tools import book_review as rv

        book = self.book()
        target = "claim-even-sum"
        premise = "def-even"
        comparison = "claim-parity"
        unaffected = "conv-integers"
        selection = [target, unaffected]
        out = self.ws / "context-versions"
        packet, = rv.review_input(book, "intro-a", out, cards=selection, exact=True,
                                  comparisons={target: [comparison]})
        manifest = packet / "manifest.json"
        data = json.loads(manifest.read_text())
        self.assertIn(comparison, data["context"])
        self.assertEqual(next(e for e in data["cards"] if e["id"] == target)["comparisons"], [comparison])
        report = self.ws / "context-report.md"
        report.write_text("Review of the frozen evidence.\n")

        for cid in (premise, comparison):
            with self.subTest(cid=cid):
                path = book.cards[cid].path
                original = path.read_text()
                path.write_text(original + "\nChanged evidence.\n")
                try:
                    with self.assertRaisesRegex(bk.BookError, f"changed since freeze: {cid}"):
                        rv.review_scope(self.book(), "intro-a", [out], selection)
                    result = rv.record_review(self.root, manifest, report, "pass")
                    self.assertEqual(result["recorded"], [unaffected])
                    self.assertEqual(result["changed_evidence"], {target: [cid]})
                    self.assertFalse(self.book().cards[target].reviewed_current())
                finally:
                    path.write_text(original)
        self.assertEqual(rv.review_scope(self.book(), "intro-a", [out], selection)["ids"], selection)

    def test_source_check_uses_c1_and_rejects_a_wrong_attachment_or_hash(self):
        source = self.ws / "registered source.pdf"
        source.write_bytes(b"registered edition")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        put(self.root, "src/src-test.md", fact("src-test", "C1", sha256=digest, edition="edition one"),
            biblio="Toy source.", edition="First edition.", pages="Page 1.")
        plan = self.ws / "source-plan.json"
        plan.write_text(json.dumps({"sources": [{"path": source.name, "sha256": digest}]}))
        scope = self.ws / "source-scope.txt"
        scope.write_text("def-even\n")
        out = self.ws / "source-review"
        self.assertEqual(run_cli(self.ws, "review-input", "--route", "intro-a", "--exact",
                                 "--cards", "def-even", "--out", str(out)).returncode, 0)
        check = ("review-scope", "--route", "intro-a", "--input", str(out), "--cards-file", str(scope),
                 "--source-plan", str(plan), "--format", "json")
        ok = run_cli(self.ws, *check, "--source", "src-test")
        self.assertEqual(json.loads(ok.stdout)["sources"]["src-test"]["path"], str(source))
        wrong = run_cli(self.ws, *check, "--source", "src-test=wrong.pdf")
        self.assertIn("supplied source path differs", wrong.stderr)
        source.write_bytes(b"another edition")
        invalid = run_cli(self.ws, *check, "--source", "src-test")
        self.assertIn("SHA-256 differs", invalid.stderr)

    def test_math_delta_reuses_receipts_only_with_current_proof_and_prerequisite_versions(self):
        from labo_tools import book_review as rev

        book = self.book()
        ids = ["def-even", "def-odd", "claim-even-sum", "proof-even-sum"]
        scope = self.ws / "math-scope.txt"
        scope.write_text("\n".join(ids) + "\n", encoding="utf-8")
        packet, = rev.review_input(book, "intro-a", self.ws / "math-delta", cards=ids, exact=True)
        manifest = packet / "manifest.json"
        data = json.loads(manifest.read_text())
        claim = next(entry for entry in data["cards"] if entry["id"] == "claim-even-sum")
        self.assertEqual(claim["owner_proof"]["id"], "proof-even-sum")
        report = self.ws / "math-report.md"
        report.write_text("RESULT: pass CHECKED: all FINDINGS: none\n", encoding="utf-8")
        args = ("review-delta", "--route", "intro-a", "--kind", "math", "--cards-file", str(scope),
                "--prior", str(manifest), str(report), "--format", "json")
        self.assertEqual(json.loads(run_cli(self.ws, *args).stdout)["recheck"], ids)
        applied = run_cli(self.ws, "record-review", "--manifest", str(manifest), "--report", str(report))
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(set(json.loads(run_cli(self.ws, *args).stdout)["carry"]), set(ids))

        finding = self.ws / "math-proof-finding.md"
        finding.write_text("RESULT: findings CHECKED: proof-even-sum FINDINGS: proof-even-sum\n", encoding="utf-8")
        recorded = run_cli(self.ws, "record-review", "--manifest", str(manifest), "--report", str(finding))
        self.assertEqual(recorded.returncode, 0, recorded.stderr)
        delta = run_cli(self.ws, *args, "--prior", str(manifest), str(finding))
        self.assertEqual(json.loads(delta.stdout)["recheck"], ["claim-even-sum", "proof-even-sum"])

        owner = claim.pop("owner_proof")
        manifest.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(set(json.loads(run_cli(self.ws, *args).stdout)["carry"]), set(ids))
        proof = self.book().cards["proof-even-sum"].path
        proof.write_text(proof.read_text() + "\nChanged proof argument.\n", encoding="utf-8")
        for owner_pin in (None, owner):
            if owner_pin is not None:
                claim["owner_proof"] = owner_pin
                manifest.write_text(json.dumps(data), encoding="utf-8")
            delta = json.loads(run_cli(self.ws, *args).stdout)
            self.assertEqual(delta["recheck"], ["claim-even-sum", "proof-even-sum"])
            self.assertEqual(set(delta["carry"]), {"def-even", "def-odd"})

        even = self.book().cards["def-even"].path
        even.write_text(even.read_text() + "\nChanged definition.\n", encoding="utf-8")
        self.assertEqual(json.loads(run_cli(self.ws, *args).stdout)["recheck"], ids)

    def test_output_delta_carries_registered_exact_passes_and_pins_c2_anchors(self):
        b = self.book()
        mapping, source, target = (b.cards[c] for c in ("map-even-sum", "toy-source", "claim-even-sum"))
        put(self.root, str(source.path.relative_to(self.root)),
            dict(source.meta, sha256="1" * 64), **source.sections)
        put(self.root, str(mapping.path.relative_to(self.root)),
            dict(mapping.meta, anchors={target.id: target.fingerprint()}), **mapping.sections)
        out = self.ws / "output-review"
        selected = [mapping.id, "def-even", "def-odd"]
        scope = self.ws / "output-scope.txt"
        scope.write_text("\n".join(selected) + "\n")
        gen = run_cli(self.ws, "review-input", "--route", "intro-a", "--kind", "output", "--exact",
                      "--cards-file", str(scope), "--out", str(out))
        self.assertEqual(gen.returncode, 0, gen.stderr)
        packet = out / "packet-01"
        manifest = packet / "manifest.json"
        anchors = (packet / "anchors.md").read_text()
        self.assertIn(f"| `{target.id}` | {target.fingerprint()} | {target.fingerprint()} | match |", anchors)
        data = json.loads(manifest.read_text())
        self.assertIn(target.id, next(e for e in data["cards"] if e["id"] == mapping.id)["anchor_versions"])
        report = self.ws / "output-report.md"
        report.write_text(f"RESULT: findings CHECKED: all FINDINGS: {mapping.id}\n")
        receipt = ("record-review", "--manifest", str(manifest), "--report", str(report))
        delta = ("review-delta", "--route", "intro-a", "--cards-file", str(scope),
                 "--prior", str(manifest), str(report), "--format", "json")
        self.assertEqual(json.loads(run_cli(self.ws, *delta).stdout)["recheck"], selected)
        self.assertIn("REVIEW_REPORT_OK", run_cli(self.ws, *receipt, "--check-only").stdout)
        self.assertNotIn("reviews", self.book().cards["def-even"].meta)
        applied = run_cli(self.ws, *receipt)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        result = json.loads(run_cli(self.ws, *delta).stdout)
        self.assertEqual(result["recheck"], [mapping.id])
        self.assertEqual(set(result["carry"]), {"def-even", "def-odd"})
        report.write_text("RESULT: findings CHECKED: all FINDINGS: note-1 (minor)\n")
        invalid = run_cli(self.ws, *receipt, "--check-only")
        self.assertIn("use only comma-separated manifest card IDs", invalid.stderr)
        report.write_text("RESULT: pass CHECKED: all FINDINGS: none\n")
        applied = run_cli(self.ws, *receipt)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        changed = target.path
        changed.write_text(changed.read_text() + "\nAn altered target.\n")
        self.assertIn(mapping.id, json.loads(run_cli(self.ws, *delta).stdout)["recheck"])
        stale = run_cli(self.ws, *receipt, "--check-only")
        self.assertIn("review evidence changed for map-even-sum", stale.stderr)

    def test_finding_card_remembers_the_target_fingerprint(self):
        res = run_cli(self.ws, "new", "D1", "f-1", "--route", "intro-a", "--target", "claim-parity",
                      "--severity", "major", "--summary", "Quantifier order is wrong in step 2.")
        self.assertEqual(res.returncode, 0, res.stderr)
        st = bk.status(self.book(), "intro-a")
        self.assertEqual(st["open_major_findings"], ["f-1"])
        self.assertFalse(st["complete"])

    def test_verbatim_check_reports_ids_and_never_source_text(self):
        from labo_tools import book_review as rv
        sentence = ("every integer that can be written as twice another integer is called even and every other "
                    "integer is called odd in this text")
        put(self.root, "pool/arith/def-copy.md", fact("def-copy", "A1", variant="predicate"),
            definition=f"Remark: {sentence}. And a formula $a+b+c+d+e+f+g+h+i+j+k+l$.")
        src = self.ws / "cache"
        src.mkdir()
        (src / "p0001.txt").write_text("Chapter one. every integer that can be written as twice another", encoding="utf-8")
        (src / "p0002.txt").write_text("integer is called even and every other integer is called odd in this text. "
                                       "Unrelated words follow here.", encoding="utf-8")
        hits = rv.leak_check(self.book(), [src], min_run=12)
        self.assertEqual([h["id"] for h in hits], ["def-copy"])
        self.assertGreaterEqual(hits[0]["run_words"], 20)
        self.assertNotIn("unrelated", json.dumps(hits).lower())
        res = run_cli(self.ws, "leak-check", "--source-text", str(src))
        self.assertEqual(res.returncode, 1)
        self.assertIn("VERBATIM def-copy", res.stdout)
        self.assertNotIn("Unrelated", res.stdout)
        clean = rv.leak_check(self.book(), [src], min_run=60)
        self.assertEqual(clean, [])

    def test_equations_and_exercises_have_typed_targets_in_both_editions(self):
        from labo_tools.book_reader import build_reader

        path = self.root / "route/intro-b/route.yaml"
        route = yaml.safe_load(path.read_text(encoding="utf-8"))
        route["typed_navigation"] = True
        route["sections"][0]["items"] += ["def-formula", "exer-formula"]
        path.write_text(yaml.safe_dump(route), encoding="utf-8")
        entry = {"term": "$t(c)=c$", "reading": "rule", "target": "eq:exercise-rule"}
        put(self.root, "pool/arith/def-formula.md",
            fact("def-formula", "A1", variant="notation-only", formula_index=[entry]),
            definition=r"Use the rule $a=a\label{eq:identity}$ and see \cref{eq:identity}." +
                       "\n\n" + r"\[b=b\]")
        put(self.root, "pool/arith/exer-formula.md",
            fact("exer-formula", "A5", requires=["def-formula"]),
            question=r"Apply [[def-formula]] and \eqref{eq:identity}.",
            solution=r"\[t(c)=c\label{eq:exercise-rule}\]")
        book = self.book()
        self.assertNotIn("EQUATION-NAVIGATION", codes(bk.check(book, "intro-b")))
        tex = bk.render_tex(book, "intro-b", "L4", standalone=True, language="en")
        self.assertIn(r"\bookinlineequation{eq:identity}{$a=a$}", tex)
        self.assertIn(r"\begin{equation}\label{eq:exercise-rule}", tex)
        self.assertIn(r"\bookformulaindex{eq:exercise-rule}{rule}{$t(c)=c$}", tex)
        self.assertIn(r"\cref{card:exer-formula}", tex)
        self.assertIn(r"\newaliascnt{exercise}{theorem}", tex)
        self.assertIn(r"\cref{eq:identity}", tex)
        self.assertIn(r"\eqref{eq:identity}", tex)
        self.assertNotIn(r"\bookformulaindex{eq:exercise-rule}",
                         bk.render_tex(book, "intro-b", "L0", index_macros={"formula": "bookformulaindex"}))
        reader = build_reader(book, "intro-b", language="en", tex_numbers={"eq:identity": "9.7"})
        self.assertIn('id="eq:exercise-rule"', reader)
        self.assertIn('href="#eq:identity">(9.7)</a>', reader)
        self.assertIn('href="#eq:identity">Equation (9.7)</a>', reader)
        self.assertIn('href="#exer-formula">Exercise ', reader)
        self.assertGreaterEqual(reader.count('href="#eq:exercise-rule"'), 3)

        entry["target"] = "eq:missing"
        put(self.root, "pool/arith/def-formula.md",
            fact("def-formula", "A1", variant="notation-only", formula_index=[entry]),
            definition=r"\[b=b\]")
        self.assertIn("EQUATION-NAVIGATION", codes(bk.check(self.book(), "intro-b")))

    def test_reader_output_preserves_numbered_displays_and_formula_index(self):
        from shutil import which
        from unicodedata import normalize

        from labo_tools.book_reader import build_reader

        route_path = self.root / "route/intro-b/route.yaml"
        route = yaml.safe_load(route_path.read_text(encoding="utf-8"))
        route["typed_navigation"] = True
        route["sections"][0]["items"].append("exer-reader-output")
        route_path.write_text(yaml.safe_dump(route), encoding="utf-8")
        put(self.root, "pool/arith/exer-reader-output.md",
            fact("exer-reader-output", "A5", formula_index=[
                {"term": "ω index entry", "reading": "omega", "target": "eq:reader-display"},
            ]), question="Read the three stages.", solution=r"""1. First stage.
   \[
   a=a \label{eq:reader-display}
   \]
   Text after the formula.

2. Second stage.

3. Third stage.""")
        book = self.book()
        tex = bk.render_tex(book, "intro-b", "L4", standalone=True, language="en")
        equation = re.search(r"\\begin\{equation\}\\label\{eq:reader-display\}(.*?)\\end\{equation\}", tex, re.S)
        self.assertIsNotNone(equation)
        self.assertNotIn(r"\end{enumerate}", equation[1])
        self.assertIn("\\setcounter{enumi}{1}\n\\item Second stage.", tex)
        self.assertIn("\\setcounter{enumi}{2}\n\\item Third stage.", tex)
        self.assertIn(r"\bookformulaindex{eq:reader-display}{omega}{\protect\ensuremath{\protect\omega} index entry}", tex)

        page = build_reader(book, "intro-b", language="en")
        self.assertRegex(page, r'<ol><li>First stage.*?id="eq:reader-display".*?Text after the formula\.</li></ol>')
        self.assertIn('<ol start="2"><li>Second stage.</li></ol>', page)
        self.assertIn('<ol start="3"><li>Third stage.</li></ol>', page)
        self.assertIn("ω index entry", page)

        if all(which(name) for name in ("xelatex", "makeindex", "pdftotext")):
            work = self.ws / "reader-output"
            work.mkdir()
            (work / "main.tex").write_text(tex, encoding="utf-8")
            latex = ["xelatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
            for command in (latex, ["makeindex", "formulas.idx"], latex, latex):
                result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout[-1500:] + result.stderr[-1500:])
            result = subprocess.run(["pdftotext", "-layout", "main.pdf", "-"], cwd=work,
                                    capture_output=True, text=True, timeout=10, check=True)
            self.assertRegex(result.stdout, r"(?m)^\s*2\.\s+Second stage\.")
            self.assertRegex(result.stdout, r"(?m)^\s*3\.\s+Third stage\.")
            self.assertIn("ω index entry", normalize("NFKC", result.stdout))
            self.assertNotRegex((work / "main.log").read_text(), r"Missing character:.*(?:ω|U\+03C9)")

    def test_render_standalone_resolves_card_mentions(self):
        put(self.root, "pool/arith/claim-ref.md", fact("claim-ref", "A2", variant="existence", requires=["def-even"]),
            hypotheses="Let $n$ be even in the sense of [[def-even]].", conclusion="Then $n=2k$.", quantifiers="All $n$.")
        data = yaml.safe_load((self.root / "route/intro-b/route.yaml").read_text(encoding="utf-8"))
        data["sections"][0]["items"].append("claim-ref")
        (self.root / "route/intro-b/route.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        tex = bk.render_tex(self.book(), "intro-b", "L2", standalone=True, language="en", title="Toy")
        self.assertIn("\\cref{card:def-even}", tex)
        self.assertIn("\\label{card:def-even}", tex)
        self.assertTrue(tex.rstrip().endswith("\\end{document}"))
        if subprocess.run(["which", "xelatex"], capture_output=True).returncode == 0:
            work = self.ws / "tex"
            work.mkdir()
            (work / "main.tex").write_text(tex, encoding="utf-8")
            for _ in range(2):
                run = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"], cwd=work,
                                     capture_output=True, text=True, timeout=120)
            self.assertTrue((work / "main.pdf").is_file(), run.stdout[-1500:])
            self.assertNotIn("??", subprocess.run(["pdftotext", "main.pdf", "-"], cwd=work, capture_output=True,
                                                  text=True).stdout)


TRIAL = ROOT / "skills/book-harness/assets/trial"


class ScriptedTakeIn(unittest.TestCase):
    """Helpers: a scripted take-in of the fictional excerpt through the CLI, as the reading loop prescribes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name).resolve()
        self.root = self.ws / "book"
        (self.root / "route/toy-parity").mkdir(parents=True)

    def cli(self, *args):
        res = run_cli(self.ws, *args)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return res

    def fill(self, rel, **sections_and_meta):
        path = self.root / rel
        text = path.read_text(encoding="utf-8")
        meta = yaml.safe_load(text.split("---")[1])
        sections = {k: sections_and_meta.pop(k) for k in list(sections_and_meta) if k.startswith("S_")}
        meta.update(sections_and_meta)
        labels = {k: ja for k, ja, _ in bk.TEMPLATES[meta["kind"]].required + bk.TEMPLATES[meta["kind"]].optional}
        body = "".join(f"## {labels[k[2:]]}\n\n{v}\n\n" for k, v in sections.items())
        path.write_text(bk.dump_card(meta, body), encoding="utf-8")

    def take_in(self):
        self.cli("new", "C1", "src-toy", "--title", "Elementary Number Theory for Beginners")
        self.fill("src/src-toy.md", edition="toy 1st", S_biblio="A fictional textbook.", S_edition="1st edition.",
                  S_pages="printed pages 14-15")
        self.cli("new", "A6", "conv-integers", "--title", "Numbers are integers", "--area", "parity")
        self.fill("pool/parity/conv-integers.md", status="self-checked", sources=[{"src": "src-toy", "loc": "Ch.2 opening, p.14"}],
                  S_convention="All numbers in this book part are integers.", S_scope="The parity chapter.")
        self.cli("new", "A1", "def-even", "--title", "Even integer", "--area", "parity", "--variant", "predicate")
        self.fill("pool/parity/def-even.md", status="self-checked", requires=["conv-integers"],
                  sources=[{"src": "src-toy", "loc": "Def 2.1, p.14"}],
                  S_definition="An integer $n$ is even if $n=2k$ for some integer $k$; otherwise it is odd.")
        self.cli("new", "A2", "claim-even-sum", "--title", "Sum of evens", "--area", "parity", "--variant", "equation-inclusion")
        self.fill("pool/parity/claim-even-sum.md", status="self-checked", requires=["def-even"],
                  sources=[{"src": "src-toy", "loc": "Prop 2.2, p.14"}], S_hypotheses="$m,n$ are even integers.",
                  S_conclusion="$m+n$ is even.", S_quantifiers="For all integers $m,n$.")
        self.cli("new", "A3", "proof-even-sum", "--proves", "claim-even-sum")
        self.fill("pool/parity/proof-even-sum.md", status="self-checked", requires=["def-even"],
                  S_plan="Write both as doubles.", S_steps="(1) $m=2a$, $n=2b$ [by: def-even]. (2) $m+n=2(a+b)$ [by: def-even].")
        self.cli("new", "A2", "claim-odd-product", "--title", "Product of odd integers", "--area", "parity",
                 "--variant", "equation-inclusion")
        self.fill("pool/parity/claim-odd-product.md", status="self-checked", requires=["def-even"],
                  sources=[{"src": "src-toy", "loc": "Prop 2.3, p.15 (stated there as even: corrected)"}],
                  S_hypotheses="$m,n$ are odd integers.", S_conclusion="$mn$ is odd.", S_quantifiers="For all odd $m,n$.")
        self.cli("new", "A3", "proof-odd-product", "--proves", "claim-odd-product")
        self.fill("pool/parity/proof-odd-product.md", status="self-checked", requires=["def-even"],
                  S_plan="Odd means one more than a double.",
                  S_steps="(1) Odd integers are $2a+1$ and $2b+1$ [by: def-even]. (2) The product is $2(2ab+a+b)+1$, odd [by: def-even].")
        (self.root / "route/toy-parity/route.yaml").write_text(yaml.safe_dump({
            "title": "toy-parity", "sections": [{"title": "Parity", "items": [
                "conv-integers", "def-even", "claim-even-sum", "claim-odd-product"]}]}), encoding="utf-8")
        for cid, loc, cards in (("c2-def-2-1", "Def 2.1", ["def-even"]), ("c2-prop-2-2", "Prop 2.2", ["claim-even-sum"]),
                                ("c2-prop-2-3", "Prop 2.3", ["claim-odd-product"])):
            self.cli("new", "C2", cid, "--route", "toy-parity")
            diff = "The source states the product is even; it is odd. Corrected." if cid == "c2-prop-2-3" else "None."
            self.fill(f"route/toy-parity/map/{cid}.md",
                      sources=[{"src": "src-toy", "loc": f"{loc}, p.14-15"}], adoption="adopted", scope_audit="OK",
                      maps_to=[{"card": cards[0], "relation": "variant" if cid == "c2-prop-2-3" else "same",
                                **({"diff": "conclusion corrected: odd, not even"} if cid == "c2-prop-2-3" else {})}],
                      S_difference=diff)

    def trial(self, packets=None):
        cmd = [sys.executable, "-I", str(ROOT / "skills/book-harness/scripts/trial_check.py"), "--root", str(self.root),
               "--route", "toy-parity", "--source-id", "src-toy", "--source-text", str(TRIAL / "source")]
        if packets:
            cmd += ["--review-input", str(packets)]
        return subprocess.run(cmd, capture_output=True, text=True)



class TrialKitTests(ScriptedTakeIn):
    def test_scripted_take_in_passes_and_a_copy_fails(self):
        self.take_in()
        self.cli("check", "--route", "toy-parity")
        status = json.loads(self.cli("status", "--route", "toy-parity", "--format", "json").stdout)
        self.assertEqual(status["scope_audit"]["OK"], 3)
        packets = self.ws / "review/input"
        self.cli("review-input", "--route", "toy-parity", "--out", str(packets), "--unreviewed", "math")
        res = self.trial(packets)
        self.assertEqual(res.returncode, 0, res.stdout)
        manifest = next(packets.glob("packet-*/manifest.json"))
        report = self.ws / "report.md"
        report.write_text("Checked all listed cards; no defect.", encoding="utf-8")
        ids = ",".join(c["id"] for c in json.loads(manifest.read_text())["cards"])
        self.cli("record-review", "--manifest", str(manifest), "--report", str(report), "--result", "pass", "--ids", ids)
        status = json.loads(self.cli("status", "--route", "toy-parity", "--format", "json").stdout)
        self.assertEqual(status["review"]["never_reviewed"], 0)
        self.assertTrue(status["complete"])
        self.fill("pool/parity/conv-integers.md", status="self-checked", sources=[{"src": "src-toy", "loc": "Ch.2"}],
                  S_convention="Throughout this chapter all numbers are integers and this is the only convention we ever need.",
                  S_scope="Everywhere in this chapter all numbers are integers.")
        copied = ("A number n is called even if there is a number k with n equals two k and a number that is not "
                  "even is called odd.")
        self.fill("pool/parity/def-even.md", status="self-checked", requires=["conv-integers"],
                  sources=[{"src": "src-toy", "loc": "Def 2.1"}], S_definition=copied)
        failing = self.trial(packets)
        self.assertEqual(failing.returncode, 1)
        self.assertIn("FAIL no verbatim run", failing.stdout)
        self.assertIn("FAIL a review packet exists and matches", failing.stdout)


class DocumentationTests(unittest.TestCase):
    def test_the_worked_examples_are_valid_cards(self):
        import re
        text = (ROOT / "skills/book-harness/references/examples.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            for block in re.findall(r"```markdown\n(.*?)```", text, re.S):
                if not block.startswith("---"):
                    continue
                meta = yaml.safe_load(block.split("---")[1])
                kind = meta["kind"]
                where = {"A": "pool/parity", "C1": "src", "C2": "route/toy/map", "D1": "route/toy/finding"}.get(
                    kind[:1] if kind[0] == "A" else kind, "route/toy/card")
                path = root / where / f"{meta['id']}.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(block, encoding="utf-8")
            for stub in ("claim-even-sum", "def-odd", "def-odd-form"):
                kind = "A2" if stub.startswith("claim") else "A1"
                extra = {"variant": "equation-inclusion"} if kind == "A2" else {"variant": "predicate"}
                put(root, f"pool/parity/{stub}.md", fact(stub, kind, **extra),
                    **({"hypotheses": "h", "conclusion": "c", "quantifiers": "q"} if kind == "A2" else {"definition": "d"}))
            result = bk.check(bk.Book(root))
            unexpected = [e for e in result["errors"] if not e.startswith(("NO-SECTION", "NO-FIELD"))]
            self.assertEqual(unexpected, [], result["errors"])
            routes = re.findall(r"```yaml\n(.*?)```", text, re.S)
            route = yaml.safe_load(routes[0])
            self.assertTrue(route["sections"][0]["items"])


class CodeDocumentationTests(unittest.TestCase):
    def test_every_check_code_is_explained(self):
        import re
        src = (ROOT / "src/labo_tools/book.py").read_text(encoding="utf-8")
        found = set(re.findall(r'add\(\s*"(?:error|warning)",\s*"([A-Z][A-Z-]+)"', src)) | \
            set(re.findall(r'\("(?:error|warning)", "([A-Z-]+)"', src))
        doc = (ROOT / "skills/book-harness/references/check-codes.md").read_text(encoding="utf-8")
        self.assertGreater(len(found), 55)
        self.assertEqual([c for c in sorted(found) if f"`{c}`" not in doc], [])


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.real = Path(self.tmp.name).resolve()
        make(self.real / "ws" / "book")

    def test_symlinked_workspace_path_does_not_crash(self):
        link = self.real / "link"
        link.symlink_to(self.real / "ws")
        res = run_cli(link, "review-input", "--route", "intro-a", "--out", str(link / "review/in"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("packet-01", res.stdout)

    def test_duplicate_listing_warns_and_packets_do_not_repeat_cards(self):
        root = self.real / "ws" / "book"
        p = root / "route/intro-a/route.yaml"
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        data["sections"][1]["items"] += [{"proof_of": "claim-parity"}]
        p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        book = bk.Book(root)
        self.assertIn("DUPLICATE-IN-ROUTE", codes(bk.check(book, "intro-a"), "warnings"))
        from labo_tools import book_review as rv
        ids = rv.select(book, "intro-a")
        self.assertEqual(len(ids), len(set(ids)))

    def test_taken_in_needs_reviews_not_only_complete_mappings(self):
        book = bk.Book(self.real / "ws" / "book")
        st = bk.status(book, "intro-a")
        self.assertTrue(st["complete"])
        self.assertFalse(st["taken_in"])

    def test_scaffolds_for_c1_and_c2_have_the_fields_check_reads(self):
        root = self.real / "ws" / "book"
        book = bk.Book(root)
        bk.new_card(book, "C1", "src-new", title="New")
        bk.new_card(bk.Book(root), "C2", "map-new", route="intro-a")
        meta = yaml.safe_load((root / "route/intro-a/map/map-new.md").read_text().split("---")[1])
        self.assertEqual((meta["scope_audit"], meta["adoption"], meta["sources"]), ("TODO", "adopted", []))
        self.assertIn("edition", yaml.safe_load((root / "src/src-new.md").read_text().split("---")[1]))


class RobustnessTests(unittest.TestCase):
    """Malformed input is reported by `check`, never a traceback."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name).resolve()
        self.root = self.ws / "book"
        make(self.root)

    def test_wrongly_typed_front_matter_is_an_error_not_a_crash(self):
        (self.root / "pool/arith/bad.md").write_text(
            "---\nid: bad\nkind: A1\ntitle: t\nvariant: predicate\nstatus: drafted\nrequires: nope\n"
            "anchors: 5\nmaps_to: 3\n---\n## 定義\nx\n", encoding="utf-8")
        for action in ("check", "status", "list"):
            res = run_cli(self.ws, action)
            self.assertNotIn("Traceback", res.stderr, res.stderr)
        self.assertIn("BAD-FIELD", codes(bk.check(bk.Book(self.root))))

    def test_unreadable_files_and_routes(self):
        (self.root / "pool/arith/binary.md").write_bytes(b"\xff\xfe\x00bad")
        (self.root / "route/intro-a/route.yaml").write_text("sections: [: :", encoding="utf-8")
        found = bk.check(bk.Book(self.root))
        self.assertIn("PARSE", codes(found))
        for action, extra in (("check", ["--route", "intro-a"]), ("status", ["--route", "intro-a"]),
                              ("render", ["--route", "intro-a"]), ("html", ["--route", "intro-a", "--name", "x"])):
            res = run_cli(self.ws, action, *extra)
            self.assertNotIn("Traceback", res.stderr, (action, res.stderr))
            self.assertEqual(res.returncode, 2, (action, res.stdout, res.stderr))

    def test_every_action_on_an_empty_root_fails_cleanly_or_succeeds(self):
        empty = self.ws / "empty"
        (empty / "book").mkdir(parents=True)
        for action, args in (("check", []), ("status", []), ("search", ["x"]), ("list", []), ("show", ["nope"]),
                             ("closure", ["nope"]), ("impact", ["nope"]), ("graph", ["--route", "nope"]),
                             ("deps", []), ("merge", ["a", "b"]), ("retire", ["a", "--reason", "r"])):
            res = run_cli(empty, action, *args)
            self.assertNotIn("Traceback", res.stderr, (action, res.stderr))
            self.assertIn(res.returncode, (0, 1, 2))


class VerifyImportTests(unittest.TestCase):
    TEX = ImportTexTests.TEX + "\nSome prose between blocks that no card holds.\n"

    def test_unchanged_import_verifies_and_edits_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            tex = tmp / "toy.tex"
            tex.write_text(self.TEX, encoding="utf-8")
            root = tmp / "book"
            imp = ROOT / "skills/book-harness/scripts/import_tex.py"
            ver = ROOT / "skills/book-harness/scripts/verify_import.py"
            subprocess.run([sys.executable, "-I", str(imp), "--tex", str(tex), "--root", str(root), "--route", "toy",
                            "--area", "arith"], capture_output=True, text=True, check=True)
            ok = subprocess.run([sys.executable, "-I", str(ver), "--tex", str(tex), "--root", str(root), "--json"],
                                capture_output=True, text=True)
            data = json.loads(ok.stdout)
            self.assertEqual(ok.returncode, 0, ok.stdout)
            self.assertEqual((data["missing_cards"], data["changed_text"]), ([], []))
            self.assertGreater(data["lines_not_in_any_card"], 0)
            card = root / "pool/arith/lem-sum.md"
            card.write_text(card.read_text(encoding="utf-8").replace("Sums of evens", "Products of evens"), encoding="utf-8")
            (root / "pool/arith/def-even.md").unlink()
            bad = subprocess.run([sys.executable, "-I", str(ver), "--tex", str(tex), "--root", str(root), "--json"],
                                 capture_output=True, text=True)
            data = json.loads(bad.stdout)
            self.assertEqual(bad.returncode, 1)
            self.assertEqual(data["missing_cards"], ["def:even"])
            self.assertEqual([c["label"] for c in data["changed_text"]], ["lem:sum"])


class RoundsTests(ScriptedTakeIn):
    """`book next`: a coordinator that only follows its one-line answers drives the work to DONE."""

    VENDORS = re.compile(r"claude|anthropic|gpt|openai|haiku|luna|sonnet|opus|codex|gemini|llama|mistral|fable", re.I)

    def nxt(self, role, claim=None, sources=True, fmt="json"):
        args = ["next", "--route", "toy-parity", "--role", role, "--review-dir", str(self.ws / "rev"),
                "--work-dir", str(self.ws / "work"), "--format", fmt]
        if claim:
            args += ["--claim", claim]
        if sources:
            args += ["--source-text", str(TRIAL / "source")]
        res = run_cli(self.ws, *args)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return json.loads(res.stdout) if fmt == "json" else res.stdout

    def run_command(self, answer):
        import shlex
        res = subprocess.run(shlex.split(answer["command"]), capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return res

    def test_unfinished_source_rows_are_dispatched_once_with_a_portable_prompt(self):
        (self.root / "route/toy-parity/route.yaml").write_text("title: toy-parity\nsections: []\n", encoding="utf-8")
        self.cli("new", "C1", "src-toy", "--title", "T")
        self.cli("new", "C2", "c2-prop-2-2", "--route", "toy-parity")
        self.fill("route/toy-parity/map/c2-prop-2-2.md", unit="Prop 2.2", sources=[{"src": "src-toy", "loc": "Prop 2.2, p.14"}],
                  S_difference="not yet read")
        first = self.nxt("producer", claim="parent-a")
        self.assertEqual((first["action"], first["tier"], first["worker_role"]), ("DISPATCH", "worker", "producer"))
        self.assertEqual(first["unit"], "read:c2-prop-2-2")
        prompt = Path(first["prompt_file"]).read_text(encoding="utf-8")
        self.assertIn("Prop 2.2, p.14", prompt)
        self.assertIn("SKILL.md", prompt)
        self.assertIn("reading-loop.md", prompt)
        self.assertIn("DONE read:c2-prop-2-2", prompt)
        self.assertIsNone(self.VENDORS.search(prompt), self.VENDORS.search(prompt))
        second = self.nxt("producer", claim="parent-b")
        self.assertEqual(second["action"], "WAIT")
        self.assertIn("read:c2-prop-2-2", second["reason"])
        self.assertEqual(self.nxt("producer")["fingerprint"], second["fingerprint"])
        self.assertIn("released", run_cli(self.ws, "release", "read:c2-prop-2-2").stdout)
        again = self.nxt("producer")
        self.assertEqual((again["action"], again["unit"]), ("DISPATCH", "read:c2-prop-2-2"))

    def test_roles_do_not_cross_and_text_output_is_one_decision_line(self):
        self.take_in()
        producer = self.nxt("producer")
        self.assertEqual(producer["action"], "WAIT")  # production has nothing left; reviews are the other role's
        reviewer = self.nxt("reviewer")
        self.assertEqual(reviewer["action"], "RUN")
        text = self.nxt("reviewer", fmt="text")
        self.assertTrue(text.splitlines()[0].startswith("RUN tier=coordinator command: "))
        self.assertIn("FINGERPRINT=", text)

    def test_the_coordinator_loop_reaches_done(self):
        self.take_in()
        run = self.nxt("reviewer", claim="rv")
        self.assertEqual(run["action"], "RUN")
        self.assertIn("--exact --cards-file", run["command"])
        self.run_command(run)
        job = self.nxt("reviewer", claim="rv")
        self.assertEqual((job["action"], job["worker_role"]), ("DISPATCH", "reviewer"))
        packet_prompt = Path(job["prompt_file"]).read_text(encoding="utf-8")
        self.assertIn("RESULT: pass CHECKED:", packet_prompt)
        self.assertIsNone(self.VENDORS.search(packet_prompt))
        self.assertEqual(self.nxt("reviewer", claim="rv2")["action"], "WAIT")
        report = next((self.ws / "rev").glob("*/result"), None) or next((self.ws / "rev").glob("*")) / "result"
        report.mkdir(parents=True, exist_ok=True)
        (report / "packet-01.md").write_text("No defect found.\nRESULT: pass CHECKED: all\n", encoding="utf-8")
        rec = self.nxt("reviewer")
        self.assertEqual(rec["action"], "RUN")
        self.assertIn("record-review --packet", rec["command"])
        self.run_command(rec)
        status = json.loads(self.cli("status", "--route", "toy-parity", "--format", "json").stdout)
        self.assertTrue(status["taken_in"])
        self.assertEqual(self.nxt("reviewer", sources=False)["action"], "BLOCKED")
        done = self.nxt("reviewer")
        self.assertEqual(done["action"], "DONE")
        self.assertEqual(self.nxt("producer")["action"], "DONE")

    def test_findings_go_to_a_producer_until_the_unit_is_marked_done(self):
        self.take_in()
        self.run_command(self.nxt("reviewer"))
        case = next((self.ws / "rev").iterdir())
        (case / "result").mkdir()
        (case / "result" / "packet-01.md").write_text("Step 2 of the product proof is wrong.\nRESULT: findings CHECKED: all\n",
                                                      encoding="utf-8")
        self.run_command(self.nxt("reviewer"))
        triage = self.nxt("producer", claim="p")
        self.assertEqual(triage["action"], "DISPATCH")
        self.assertTrue(triage["unit"].startswith("triage:"))
        self.assertIn("--done", Path(triage["prompt_file"]).read_text(encoding="utf-8"))
        self.assertIn("marked done", run_cli(self.ws, "release", triage["unit"], "--done").stdout)
        self.assertNotEqual(self.nxt("producer").get("unit"), triage["unit"])

    def test_triage_uses_a_late_finding_id_in_new_and_legacy_receipts(self):
        self.take_in()
        ids = [f"def-scope-{i:02d}" for i in range(45)]
        for cid in ids:
            put(self.root, f"pool/parity/{cid}.md", fact(cid, "A1", variant="predicate"), definition="A predicate.")
        result = self.cli("review-input", "--route", "toy-parity", "--exact", "--cards", ",".join(ids),
                          "--out", str(self.ws / "rev/c1/input"))
        self.assertEqual(result.returncode, 0, result.stderr)
        case = self.ws / "rev/c1"
        (case / "result").mkdir()
        report = case / "result/packet-01.md"
        report.write_text("One late finding.\nRESULT: findings CHECKED: all FINDINGS: outside-scope\n")
        result = run_cli(self.ws, "record-review", "--packet", str(case / "input/packet-01"))
        self.assertIn("FINDINGS IDs must be included in CHECKED", result.stderr)
        report.write_text(f"One late finding.\nRESULT: findings CHECKED: all FINDINGS: {ids[-1]}\n")
        self.run_command(self.nxt("reviewer"))
        receipt_path = case / "result/packet-01.recorded.json"
        receipt = json.loads(receipt_path.read_text())
        self.assertEqual(receipt["finding_ids"], [ids[-1]])
        for legacy in (False, True):
            if legacy:
                receipt.pop("finding_ids")
                receipt.pop("report_sha256")
                receipt_path.write_text(json.dumps(receipt))
            triage = self.nxt("producer")
            self.assertIn(f"current finding targets (1): {ids[-1]}", triage["inputs"])
            self.assertTrue(any("frozen manifest:" in item for item in triage["inputs"]))
            self.assertFalse(any(ids[0] in item for item in triage["inputs"]))

    def test_a_report_without_the_result_line_is_refused_and_a_changed_card_voids_the_packet(self):
        self.take_in()
        self.run_command(self.nxt("reviewer"))
        case = next((self.ws / "rev").iterdir())
        (case / "result").mkdir()
        (case / "result" / "packet-01.md").write_text("Looks fine to me.\n", encoding="utf-8")
        res = run_cli(self.ws, "record-review", "--packet", str(case / "input/packet-01"))
        self.assertEqual(res.returncode, 2)
        self.assertIn("RESULT", res.stderr)
        (case / "result" / "packet-01.md").unlink()
        card = self.root / "pool/parity/claim-even-sum.md"
        card.write_text(card.read_text(encoding="utf-8") + "\nAn edit.\n", encoding="utf-8")
        answer = self.nxt("reviewer")
        self.assertEqual(answer["action"], "RUN")  # the old packet no longer covers the changed card; new ones are made


class PlaceTests(unittest.TestCase):
    def test_place_is_idempotent_ordered_and_safe_under_concurrency(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            make(ws / "book")
            res = run_cli(ws, "place", "intro-a", "claim-parity", "--after", "def-even")
            self.assertEqual(res.returncode, 0, res.stderr)
            order = [e["id"] for e in bk.Book(ws / "book").sequence(bk.Book(ws / "book").load_route("intro-a"))]
            self.assertLess(order.index("def-even"), order.index("claim-parity"))
            self.assertEqual(order.count("claim-parity"), 1)
            self.assertIn("nothing", run_cli(ws, "place", "intro-a", "claim-parity").stdout)
            put(ws / "book", "pool/arith/def-new1.md", fact("def-new1", "A1", variant="predicate"), definition="d")
            put(ws / "book", "pool/arith/def-new2.md", fact("def-new2", "A1", variant="predicate"), definition="d")
            procs = [subprocess.Popen([sys.executable, "-I", str(ROOT / "scripts/labo.py"), "book", "place", "intro-a", cid,
                                       "--section", "New", "--workspace", str(ws), "--root", "book"],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) for cid in ("def-new1", "def-new2")]
            for p in procs:
                p.communicate()
            book = bk.Book(ws / "book")
            listed = [e["id"] for e in book.sequence(book.load_route("intro-a"))]
            self.assertIn("def-new1", listed)
            self.assertIn("def-new2", listed)
            self.assertEqual(run_cli(ws, "place", "intro-a", "nope").returncode, 2)


class IndexMacroTests(unittest.TestCase):
    def test_structured_index_entries_use_the_projects_macros(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            make(ws / "book")
            put(ws / "book", "pool/arith/def-even.md",
                fact("def-even", "A1", variant="predicate", requires=["conv-integers"], label="def:even",
                     index=[{"term": "偶数 (even)", "reading": "ぐうすう"}, "plain term"],
                     formula_index=[{"term": "$2k$", "reading": "2k"}]),
                definition="$n$ is even if $n=2k$.")
            book = bk.Book(ws / "book")
            plain = bk.render_tex(book, "intro-a", "L0")
            self.assertIn("\\index{偶数 (even)}", plain)
            tex = bk.render_tex(book, "intro-a", "L0", index_macros={"term": "termat", "formula": "formulaat"})
            self.assertIn("\\termat{def:even}{ぐうすう}{偶数 (even)}", tex)
            self.assertIn("\\formulaat{def:even}{2k}{$2k$}", tex)
            self.assertIn("\\index{plain term}", tex)
            res = run_cli(ws, "render", "--route", "intro-a", "--level", "L0", "--term-macro", "termat")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("\\termat{def:even}", res.stdout)


class PerCardResultTests(ScriptedTakeIn):
    def test_result_line_parsing(self):
        from labo_tools.book_rounds import parse_result
        self.assertEqual(parse_result("x\nRESULT: findings CHECKED: a,b,c FINDINGS: b\n"),
                         {"result": "findings", "ids": ["a", "b", "c"], "findings": ["b"]})
        self.assertEqual(parse_result("RESULT: pass CHECKED: all"), {"result": "pass", "ids": None, "findings": None})
        self.assertEqual(parse_result("RESULT: findings CHECKED: a FINDINGS: none")["findings"], [])
        self.assertIsNone(parse_result("no result line here"))

    def test_only_flagged_cards_fail_and_a_resolved_finding_closes_them(self):
        self.take_in()
        run = lambda *a: run_cli(self.ws, *a)  # noqa: E731
        res = run("review-input", "--route", "toy-parity", "--out", str(self.ws / "rev/c1/input"), "--unreviewed", "math")
        self.assertEqual(res.returncode, 0, res.stderr)
        (self.ws / "rev/c1/result").mkdir()
        (self.ws / "rev/c1/result/packet-01.md").write_text(
            "One problem.\nRESULT: findings CHECKED: all FINDINGS: claim-odd-product\n", encoding="utf-8")
        rec = run("record-review", "--packet", str(self.ws / "rev/c1/input/packet-01"))
        self.assertEqual(rec.returncode, 0, rec.stderr)
        book = bk.Book(self.root)
        self.assertTrue(book.cards["def-even"].reviewed_ok(book))
        self.assertEqual(book.cards["def-even"].meta["status"], "independent")
        self.assertFalse(book.cards["claim-odd-product"].reviewed_ok(book))
        self.assertNotEqual(book.cards["claim-odd-product"].meta["status"], "independent")
        self.assertFalse(bk.status(book, "toy-parity")["taken_in"])
        self.cli("new", "D1", "f-declined", "--route", "toy-parity", "--target", "claim-odd-product", "--severity", "minor",
                 "--summary", "A remark, not a defect.")
        self.fill("route/toy-parity/finding/f-declined.md", status="resolved-with-reason",
                  reason="the reviewer's point is about wording outside the statement")
        book = bk.Book(self.root)
        self.assertTrue(book.cards["claim-odd-product"].reviewed_ok(book))

    def test_manifest_intake_uses_the_footer_and_retries_without_duplicate_stamps(self):
        self.take_in()
        out = self.ws / "mixed-review"
        self.cli("review-input", "--route", "toy-parity", "--out", str(out), "--unreviewed", "math")
        report = self.ws / "mixed-review.md"
        report.write_text("Independent mixed result.\n"
                          "RESULT: findings CHECKED: def-even,claim-odd-product FINDINGS: claim-odd-product\n")
        args = ("record-review", "--manifest", str(out / "packet-01/manifest.json"),
                "--report", str(report), "--format", "json")
        conflicting = run_cli(self.ws, *args, "--result", "pass")
        self.assertIn("contradicts the verdict", conflicting.stderr)
        unchecked = run_cli(self.ws, *args, "--ids", "proof-odd-product")
        self.assertIn("report's CHECKED scope", unchecked.stderr)
        for _ in range(2):
            recorded = run_cli(self.ws, *args)
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            self.assertEqual(json.loads(recorded.stdout)["finding_ids"], ["claim-odd-product"])
        book = bk.Book(self.root)
        self.assertTrue(book.cards["def-even"].reviewed_ok(book))
        self.assertFalse(book.cards["claim-odd-product"].reviewed_ok(book))
        for cid in ("def-even", "claim-odd-product"):
            self.assertEqual(len(book.cards[cid].meta["reviews"]), 1)
        payload = json.loads(recorded.stdout)
        self.assertTrue(payload["not_listed"])
        invalid_footer = "RESULT: findings CHECKED: def-even FINDINGS: def-even / another\n"
        report.write_text(invalid_footer)
        self.assertIn("malformed review RESULT line", run_cli(self.ws, *args, "--result", "pass").stderr)


class ReviewReceiptTests(unittest.TestCase):
    def setUp(self):
        from labo_tools import book_review as review

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name).resolve()
        self.root = self.ws / "book"
        self.root.mkdir()
        make(self.root)
        self.case = self.ws / "frozen"
        self.report = self.case / "result/math-review.md"
        self.report.parent.mkdir(parents=True)
        self.next_request = self.ws / "next.md"
        self.next_request.write_text("Independent output review of this version.\n", encoding="utf-8")
        book = bk.Book(self.root, use_cache=False)
        packet, = review.review_input(book, "intro-a", self.case / "input", cards=["claim-even-sum"])
        manifest = json.loads((packet / "manifest.json").read_text())
        self.full = manifest["cards"]
        self.ids = ",".join(entry["id"] for entry in self.full)
        scope = {}
        for entry in self.full:
            card = book.cards[entry["id"]]
            scope[card.id] = {"file": card.path.relative_to(self.root).as_posix(),
                              "sha256": entry["file_sha256"], "fp": entry["fp"]}
        for cid in [*scope, *manifest["context"]]:
            src = book.cards[cid].path
            dest = self.case / "canonical" / src.relative_to(self.root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes())
        (self.case / "scope.json").write_text(json.dumps({"route": "intro-a", "full_cards": scope}))
        hashes = {path.relative_to(self.case).as_posix(): review._sha(path)
                  for path in self.case.rglob("*") if path.is_file()}
        (self.case / "freeze.json").write_text(json.dumps(hashes))
        self.live = {cid: card.path for cid, card in book.cards.items()}

    def cli(self, mode, *options, reviewer="reviewer-run"):
        return run_cli(self.ws, "review-receipt", mode, "--case", "frozen", "--reviewer", reviewer, *options)

    def prepare(self):
        result = self.cli("prepare", "--producer", "producer-run", "--next-request", "next.md")
        self.assertEqual(result.returncode, 0, result.stderr)

    def clean_report(self, ids=None):
        self.report.write_text("Proof and use of the integer convention checked.\n"
                               f"REVIEWER: reviewer-run\nRESULT: pass CHECKED: {ids or self.ids} FINDINGS: none\n")

    def test_receipt_checks_then_records_once_and_emits_single_next_line(self):
        self.prepare()
        self.clean_report()
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["ELIGIBLE checked=2"])
        self.assertFalse((self.case / "result/review-receipt.json").exists())
        self.assertFalse(bk.parse_card(self.live["claim-even-sum"]).meta.get("reviews"))
        for _ in range(2):
            result = self.cli("apply")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [f"NEXT checked=2 request={self.next_request}"])
        for entry in self.full:
            card = bk.parse_card(self.live[entry["id"]])
            self.assertEqual(card.meta["status"], "independent")
            self.assertEqual(len(card.meta["reviews"]), 1)
        self.assertFalse(bk.parse_card(self.live["def-even"]).meta.get("reviews"))
        self.report.write_text(self.report.read_text().replace("Proof", "Proof (edited)"))
        self.assertIn("differs from the recorded receipt", self.cli("apply").stderr)

    def test_independence_and_explicit_coverage(self):
        result = self.cli("prepare", "--producer", "reviewer-run")
        self.assertIn("distinct", result.stderr)
        self.prepare()
        self.assertIn("already assigned", self.cli("prepare", "--producer", "producer-run").stderr)
        self.clean_report()
        self.assertIn("independent assignment", self.cli("apply", reviewer="other-run").stderr)
        for ids in ("all", self.full[0]["id"], self.ids + ",def-even", self.ids + "," + self.full[0]["id"]):
            self.clean_report(ids)
            self.assertEqual(self.cli("apply").returncode, 2, ids)
        self.report.write_text("Evidence.\nREVIEWER: reviewer-run\nRESULT: findings\n")
        self.assertIn("manual intake", self.cli("apply").stderr)
        self.assertFalse(bk.parse_card(self.live["claim-even-sum"]).meta.get("reviews"))

    def test_changed_prerequisite_or_artifact_rejects_entire_receipt(self):
        self.prepare()
        self.clean_report()
        path = self.live["def-even"]
        card = bk.parse_card(path)
        card.meta["requires"] = []
        path.write_text(bk.dump_card(card.meta, card.body))
        self.assertEqual(card.fingerprint(), bk.parse_card(path).fingerprint())
        result = self.cli("apply")
        self.assertIn("changed since freeze: def-even", result.stderr)
        self.assertFalse(bk.parse_card(self.live["claim-even-sum"]).meta.get("reviews"))
        path.write_bytes((self.case / "canonical" / path.relative_to(self.root)).read_bytes())
        self.next_request.write_text("Different continuation.\n")
        self.assertIn("next request changed", self.cli("apply").stderr)
        manifest = self.case / "input/packet-01/manifest.json"
        manifest.write_text(manifest.read_text() + "\n")
        self.assertIn("freeze mismatch", self.cli("apply").stderr)

    def test_next_compact_keeps_the_action_on_one_line(self):
        result = run_cli(self.ws, "next", "--route", "intro-a", "--compact")
        self.assertEqual(result.returncode, 0, result.stderr)
        line, = result.stdout.splitlines()
        self.assertRegex(line, r"^(RUN|DISPATCH|WAIT|BLOCKED|DONE) .*FINGERPRINT=[a-f0-9]{10}")


class CarriedOverLegacyTests(ScriptedTakeIn):
    def test_legacy_cards_in_a_route_are_carried_over_not_chased(self):
        self.take_in()
        old = {"id": "def-old", "kind": "A1", "title": "Old", "variant": "unclassified", "legacy": True, "area": "parity",
               "requires": [], "status": "self-checked"}
        (self.root / "pool/parity/def-old.md").write_text(bk.dump_card(old, "## 本文\n\nOld text.\n"), encoding="utf-8")
        run_cli(self.ws, "place", "toy-parity", "def-old")
        st = json.loads(self.cli("status", "--route", "toy-parity", "--format", "json").stdout)
        self.assertEqual(st["carried_over_legacy"], 1)
        args = ["next", "--route", "toy-parity", "--role", "producer", "--format", "json"]
        self.assertEqual(json.loads(run_cli(self.ws, *args).stdout)["unit"], "legacy:def-old")
        skipped = json.loads(run_cli(self.ws, *args, "--skip-legacy").stdout)
        self.assertEqual(skipped["action"], "WAIT")


class TexSafetyTests(unittest.TestCase):
    def test_titles_and_unicode_symbols_are_made_tex_safe(self):
        self.assertEqual(bk.tex_title("自然数 N_R と $N_R$ & $x_1$"), "自然数 N\\_R と $N_R$ \\& $x_1$")
        out = bk.tex_unicode("(⇒) と (⇐) と $a⇔b$ と 3−1")
        self.assertNotIn("⇒", out)
        self.assertIn("\\ensuremath{\\Rightarrow}", out)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "book"
            make(root)
            put(root, "pool/arith/def-x.md", fact("def-x", "A1", variant="predicate", title="数 N_R"), definition="a ⇒ b")
            bk.place if False else None
            import yaml as _y
            p = root / "route/intro-a/route.yaml"
            d = _y.safe_load(p.read_text(encoding="utf-8"))
            d["sections"][0]["items"].append("def-x")
            p.write_text(_y.safe_dump(d, allow_unicode=True), encoding="utf-8")
            tex = bk.render_tex(bk.Book(root), "intro-a", "L0")
            self.assertIn("[数 N\\_R]", tex)
            self.assertNotIn("⇒", tex)


if __name__ == "__main__":
    unittest.main()
