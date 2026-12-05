"""Loopback-only demonstration desk with an allowlist of static assets."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def serve(port, process, limit):
    root = Path(__file__).resolve().parent
    files = {"/": ("text/html", root/"static/index.html"),
             "/style.css": ("text/css", root/"static/style.css"),
             "/desk.js": ("text/javascript", root/"static/desk.js"),
             "/examples": ("text/plain", root.parent/"examples/book.jsonl")}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", kind+"; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path not in files:
                return self.send_error(404)
            kind, path = files[self.path]
            self.reply(200, kind, path.read_bytes())

        def do_POST(self):
            if self.path != "/price":
                return self.send_error(404)
            if self.headers.get_content_type() != "application/json":
                return self.send_error(415)
            try:
                n = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                return self.send_error(400)
            if not 0 < n <= limit:
                return self.send_error(413)
            ok, result = process(self.rfile.read(n))
            self.reply(200 if ok else 422, "application/json", result.encode())

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Parline desk at http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
