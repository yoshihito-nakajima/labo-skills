# -*- coding: utf-8 -*-
"""Local server for the pages of a literature-harness project: serves the output directory, saves the
reader's comments into reviews/comments/<date>.md (the place writing-harness uses) and takes in vendor pages
the user copies or sends with the bookmarklet (vendor.html). Listens on this machine only by default; a token
in the first URL guards saving. The token is kept in the cache folder so a bookmarklet survives restarts."""
import json
import secrets
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import atlas_html
import lit
import vendor_html
from adapters import vendor_pages as VP


def save_comment(root, text):
    d = Path(root) / "reviews" / "comments"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{datetime.now():%Y-%m-%d}.md"
    with p.open("a", encoding="utf-8") as f:
        f.write(f"\n## {datetime.now():%H:%M:%S}\n\n{text.strip()}\n")
    return p


def handler(root, out, token):
    state = {"dirty": False}

    def rebuild():
        if state["dirty"]:
            state["dirty"] = False
            atlas_html.build(lit.Project(root), out)

    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(out), **k)

        def log_message(self, *a):
            pass

        def authed(self):
            q = parse_qs(urlparse(self.path).query).get("t", [""])[0]
            cookie = self.headers.get("Cookie") or ""
            return q == token or f"lit_token={token}" in cookie

        def do_GET(self):
            path = urlparse(self.path).path
            f = out / (path.lstrip("/") or "index.html")
            if f.is_dir():
                f = f / "index.html"
            if f.suffix == ".html":
                rebuild()
            if f.suffix == ".html" and f.is_file():
                html = f.read_text(encoding="utf-8")
                if self.authed():
                    html = html.replace("</head>", vendor_html.token_script(token) + "</head>", 1)
                if atlas_html._comment_script:
                    cfg = atlas_html._comment_script("ja")
                    live = atlas_html._comment_script("ja", extra={"saveUrl": "/api/comments", "saveLabel": "コメントを保存",
                                                                    "savedLabel": "保存しました："})
                    html = html.replace(cfg, live) if cfg in html else html
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                if self.authed():
                    self.send_header("Set-Cookie", f"lit_token={token}; Path=/; SameSite=Strict")
                self.end_headers()
                self.wfile.write(body)
                return
            return super().do_GET()

        def do_POST(self):
            path = urlparse(self.path).path
            if path not in ("/api/comments", "/api/vendor-page"):
                return self.reply(404, {"ok": False})
            if not self.authed():
                return self.reply(403, {"ok": False, "error": "no token: open the URL printed by serve"})
            if path == "/api/vendor-page":
                return self.vendor_page()
            n = int(self.headers.get("Content-Length") or 0)
            try:
                d = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self.reply(400, {"ok": False})
            p = save_comment(root, d.get("text", ""))
            return self.reply(200, {"ok": True, "path": str(p.relative_to(root))})

        def vendor_page(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n)
            form = "json" not in (self.headers.get("Content-Type") or "")
            if form:   # the bookmarklet (or the choice page after it) posts a form
                d = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True).items()}
            else:
                try:
                    d = json.loads(raw or b"{}")
                except ValueError:
                    return self.reply(400, {"ok": False})
            P = lit.Project(root)
            try:
                res = VP.save_page(P, d.get("item"), d.get("text", ""), d.get("title", ""), d.get("url", ""))
            except ValueError as err:
                return self.reply(400, {"ok": False, "error": str(err)})
            state["dirty"] = bool(res.get("item")) or state["dirty"]
            if not form:
                return self.reply(200 if res.get("item") else 400, {"ok": bool(res.get("item")), **res})
            res.update(token=token, text=d.get("text", ""), title=d.get("title", ""), url=d.get("url", ""))
            body = atlas_html.page("保存", vendor_html.bookmarklet_reply(lit.Project(root), res),
                                   P.cfg.get("project", {}).get("title", "")).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def reply(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    return H


def serve(root, out, host="127.0.0.1", port=8766):
    tf = lit.Project(root).path("cache", "cache") / ".serve-token"
    if tf.is_file():
        token = tf.read_text().strip()
    else:
        token = secrets.token_urlsafe(12)
        tf.parent.mkdir(parents=True, exist_ok=True)
        tf.write_text(token)
    srv = ThreadingHTTPServer((host, port), handler(Path(root), Path(out), token))
    shown = "localhost" if host in ("127.0.0.1", "::1", "localhost") else host
    print(f"open http://{shown}:{srv.server_address[1]}/?t={token}   (comments go to reviews/comments/)", flush=True)
    if VP.config(lit.Project(root))["dir"]:
        print(f"vendor pages: http://{shown}:{srv.server_address[1]}/vendor.html?t={token}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
