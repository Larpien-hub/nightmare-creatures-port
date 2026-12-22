#!/usr/bin/env python3
"""
serve.py - local web server for the viewer pages (reachable from this PC only).

  http://127.0.0.1:8765/              -> tools/viewers/       (our viewer pages, in git)
  http://127.0.0.1:8765/data/...      -> work/viewers/        (previews exported from the game:
                                                               copyrighted, never published)
  http://127.0.0.1:8765/captures/...  -> reference/captures/  (our recordings of the game running,
                                                               for captures.html: never published)

It binds to 127.0.0.1, so nothing is exposed to the network, and it refuses
paths that try to climb out of those three folders.

It also answers "Range" requests (part of a file, HTTP status 206): browsers need them to
jump around inside audio and video files (without them a video can only play from the start).

Usage:  python -I tools/viewers/serve.py [port]
"""
import http.server
import os
import posixpath
import re
import sys
import urllib.parse

VIEWERS = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(VIEWERS))
DATA = os.path.join(PROJECT, "work", "viewers")
CAPTURES = os.path.join(PROJECT, "reference", "captures")
FOLDERS = (("/data/", DATA), ("/captures/", CAPTURES))     # URL prefix -> folder


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
        base, rel = VIEWERS, path
        for prefix, folder in FOLDERS:
            if path.startswith(prefix):
                base, rel = folder, path[len(prefix):]
                break
        parts = [p for p in posixpath.normpath("/" + rel).split("/") if p not in ("", ".", "..")]
        return os.path.join(base, *parts)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")     # always show the latest export
        self.send_header("Accept-Ranges", "bytes")        # tell browsers they may ask for parts
        super().end_headers()

    def send_head(self):
        """The standard answer, or for "Range: bytes=a-b" (one range) only those bytes (206)."""
        self._range_left = None
        path = self.translate_path(self.path)
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
        if not m or not (m.group(1) or m.group(2)) or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        if m.group(1):
            start, end = int(m.group(1)), int(m.group(2)) if m.group(2) else size - 1
        else:                                              # "bytes=-N": the last N bytes
            start, end = max(0, size - int(m.group(2))), size - 1
        end = min(end, size - 1)
        if start > end:
            self.send_error(416, "Requested range not satisfiable")
            return None
        f = open(path, "rb")
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        self._range_left = end - start + 1
        return f

    def copyfile(self, source, outputfile):
        left, self._range_left = getattr(self, "_range_left", None), None
        try:
            if left is None:
                return super().copyfile(source, outputfile)
            while left > 0:
                chunk = source.read(min(1 << 16, left))
                if not chunk:
                    break
                outputfile.write(chunk)
                left -= len(chunk)
        except (ConnectionError, BrokenPipeError):         # the browser stopped reading (normal
            pass                                           # when it seeks): nothing to report

    def log_message(self, fmt, *args):                     # keep the console quiet
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    os.makedirs(DATA, exist_ok=True)
    print(f"serving viewers on http://127.0.0.1:{port}/  (data from {DATA})", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
