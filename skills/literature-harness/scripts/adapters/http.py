# -*- coding: utf-8 -*-
"""HTTP GET with a file cache, shared by the adapters. Raw responses are kept under the project's
[paths].cache (local only) with their URL, date, SHA-256 and the release the server reports. Requests
identify the client only by a generic name; never put the user's name or address in a request."""
import datetime
import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "labo-literature-harness/0.1"


class Fetcher:
    """HTTP GET with a file cache. `opener(url) -> (bytes, headers)` can be replaced in tests."""

    def __init__(self, cache, offline=False, delay=0.3, opener=None, today=None):
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.index_path = self.cache / "index.json"
        self.index = json.loads(self.index_path.read_text()) if self.index_path.exists() else {}
        self.offline, self.delay = offline, delay
        self.opener = opener or self._urlopen
        self.today = today or datetime.date.today().isoformat()

    @staticmethod
    def _urlopen(url):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read(), dict(r.headers)
            except Exception:   # noqa: BLE001
                if attempt == 2:
                    raise
                time.sleep(2 + 3 * attempt)

    def get(self, url, binary=False):
        key = hashlib.sha256(url.encode()).hexdigest()[:16]
        entry = self.index.get(url)
        if entry and (self.cache / entry["file"]).exists():
            data = (self.cache / entry["file"]).read_bytes()
        else:
            if self.offline:
                raise LookupError(f"offline and not cached: {url}")
            data, headers = self.opener(url)
            ext = "bin" if binary else "txt"
            name = f"{key}.{ext}"
            (self.cache / name).write_bytes(data)
            self.index[url] = {"file": name, "date": self.today, "sha256": hashlib.sha256(data).hexdigest(),
                               "release": headers.get("X-UniProt-Release") if headers else None}
            self.index_path.write_text(json.dumps(self.index, indent=0, sort_keys=True))
            if self.delay:
                time.sleep(self.delay)
        return data if binary else data.decode("utf-8")

    def json(self, url):
        return json.loads(self.get(url))

    def file_of(self, url):
        e = self.index.get(url)
        return (self.cache / e["file"]) if e else None


def q(params):
    return urllib.parse.urlencode(params, safe=",:")


def q(params):
    return urllib.parse.urlencode(params, safe=",:")
