"""Open the 3D map in your browser.

    python view_map.py            # then close the window or press Ctrl+C to stop

Sends files compressed. That is quicker, and some antivirus programs stall on the large
uncompressed 3D library when it comes from a plain local server.
"""
import argparse
import gzip
import mimetypes
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"
TEXT = {".html", ".css", ".js", ".json", ".svg", ".txt"}
packed: dict = {}


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"      # keep connections open; resets are what antivirus proxies trip over

    def __init__(self, *args):
        super().__init__(*args, directory=str(WEB))

    def do_GET(self):
        path = Path(self.translate_path(self.path))
        if path.is_dir():
            path = path / "index.html"
        if not path.is_file() or path.suffix not in TEXT or "gzip" not in self.headers.get("Accept-Encoding", ""):
            return super().do_GET()
        key = (path, path.stat().st_mtime_ns)
        if key not in packed:
            packed[key] = gzip.compress(path.read_bytes(), 6)
        kind = "text/javascript" if path.suffix == ".js" else mimetypes.guess_type(path.name)[0] or "text/plain"
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(packed[key])))
        self.end_headers()
        self.wfile.write(packed[key])

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8321)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://localhost:{a.port}/"
    print(f"The map is at {url}\nPress Ctrl+C to stop.")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
