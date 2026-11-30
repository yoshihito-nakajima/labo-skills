# -*- coding: utf-8 -*-
"""Adapter: read a vendor's product pages with a browser engine, for a site that a plain HTTP client cannot
reach (some sites close the connection on anything that is not a browser, without stating a refusal).

Nothing here disguises the client: it is a real browser engine (Playwright's WebKit), asking for pages the
user can open themselves, one at a time with a pause between them. Before using it, read the site's
robots.txt and its terms, and record in the source card what they say; if either forbids automated reading,
do not use this. The page text stays in the user's folder ([vendor].dir), local only; the records keep the
targets, the values and a fingerprint.

    python3 <skill>/scripts/vendor_browser.py --root <project> [--items ID...] [--limit N] [--delay 2.0]
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lit  # noqa: E402
from adapters import vendor_pages as VP  # noqa: E402


def page_text(pg, url, timeout=60000, settle=2000):
    r = pg.goto(url, timeout=timeout, wait_until="domcontentloaded")
    pg.wait_for_timeout(settle)
    text = re.sub(r"\n{3,}", "\n\n", pg.inner_text("body"))
    return (r.status if r else None), pg.title(), text


def targets(P, only=None):
    """(item, url) for every item that has a vendor link, the user's own list first."""
    cf = VP.config(P)
    out = []
    for it in P.items or []:
        if not isinstance(it, dict) or it.get("same_as"):
            continue
        if only and it["id"] not in only:
            continue
        link = next((x for x in P.links_of_item(it) if x["name"] == cf["link"]), None)
        if link and (it.get("ids") or {}).get(cf["link"]):
            out.append((it, link["url"]))
    return out


def fetch(P, items=None, limit=None, delay=2.0, refresh=False, log=print):
    """Save each item's page under [vendor].dir. A page already saved with a description heading is left
    alone unless refresh. Returns (saved, skipped, failures)."""
    from playwright.sync_api import sync_playwright
    cf = VP.config(P)
    if cf["dir"] is None:
        raise ValueError("[vendor].dir is not set in harness.toml")
    cf["dir"].mkdir(parents=True, exist_ok=True)
    headings = VP.headings_of(P)
    stops = VP.stops_of(P)
    todo, saved, skipped, failed = targets(P, items), 0, 0, []
    with sync_playwright() as p:
        state = {"b": None, "pg": None}

        def fresh():
            """A new browser; a long run loses the old one now and then, and every later page would fail."""
            for key in ("pg", "b"):
                try:
                    if state[key]:
                        state[key].close()
                except Exception:                            # noqa: BLE001, S110
                    pass
            state["b"] = p.webkit.launch()
            state["pg"] = state["b"].new_page()

        fresh()
        try:
            for n, (it, url) in enumerate(todo, 1):
                if limit is not None and saved >= limit:
                    break
                f = cf["dir"] / f"{VP.file_name(it.get('name') or it['id'])}.txt"
                if f.exists() and not refresh and VP.section(f.read_text(encoding="utf-8"), headings, stops):
                    skipped += 1
                    continue
                got, why = None, ""
                for attempt in (1, 2):
                    try:
                        got = page_text(state["pg"], url)
                        break
                    except Exception as e:                   # noqa: BLE001
                        why = f"{type(e).__name__}: {str(e).splitlines()[0][:80]}"
                        fresh()                              # the page may be gone; start a clean one
                        time.sleep(delay * attempt)
                if got is None:
                    failed.append((it["id"], why)); log(f"  FAIL {it.get('name')}: {why}"); continue
                status, title, text = got
                if status != 200 or not VP.section(text, headings, stops):
                    failed.append((it["id"], f"status {status}, no description heading"))
                    log(f"  thin {it.get('name')}: status {status}, no {headings[0]}")
                    continue
                f.write_text(f"Title: {title}\nURL: {url}\n\n{text}", encoding="utf-8")
                saved += 1
                log(f"  {saved} saved ({n}/{len(todo)}) {it.get('name')}")
                time.sleep(delay)
        finally:
            for key in ("pg", "b"):
                try:
                    if state[key]:
                        state[key].close()
                except Exception:                            # noqa: BLE001, S110
                    pass
    return saved, skipped, failed


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="vendor_browser.py")
    ap.add_argument("--root", default=".")
    ap.add_argument("--items", nargs="*")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--delay", type=float, default=2.0)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--no-records", action="store_true")
    a = ap.parse_args(argv)
    P = lit.Project(a.root)
    saved, skipped, failed = fetch(P, set(a.items or []) or None, a.limit, a.delay, a.refresh)
    print(f"{saved} saved, {skipped} already there, {len(failed)} not taken")
    for iid, why in failed[:20]:
        print(f"  {iid}: {why}")
    if not a.no_records and saved:
        recs = VP.write_records(lit.Project(a.root))
        print(f"{len(recs)} description records from the saved pages")
    return 0
