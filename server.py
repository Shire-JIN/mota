from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
CHUNK_SIZE = 1024 * 1024
PCK_PARTS = sorted(ROOT.glob("pck.[0-9][0-9][0-9]"))
WASM_PARTS = sorted(ROOT.glob("wasm.[0-9][0-9]"))
PCK_SIZE = sum(path.stat().st_size for path in PCK_PARTS)
WASM_SIZE = sum(path.stat().st_size for path in WASM_PARTS)


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".wasm": "application/wasm",
        ".png": "image/png",
        ".ogg": "audio/ogg",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def _send_stream_headers(self, size, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
        self.end_headers()

    def _stream(self, parts):
        for part in parts:
            with part.open("rb") as source:
                while True:
                    chunk = source.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/index.pck":
            self._send_stream_headers(PCK_SIZE, "application/octet-stream")
            self._stream(PCK_PARTS)
            return
        if path == "/index.wasm":
            self._send_stream_headers(WASM_SIZE, "application/wasm")
            self._stream(WASM_PARTS)
            return
        super().do_GET()

    def do_HEAD(self):
        path = urlsplit(self.path).path
        if path == "/index.pck":
            self._send_stream_headers(PCK_SIZE, "application/octet-stream")
            return
        if path == "/index.wasm":
            self._send_stream_headers(WASM_SIZE, "application/wasm")
            return
        super().do_HEAD()


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 7860), Handler)
    server.daemon_threads = True
    print(
        f"Serving {ROOT} on 0.0.0.0:7860; pck={PCK_SIZE} bytes ({len(PCK_PARTS)} parts), "
        f"wasm={WASM_SIZE} bytes ({len(WASM_PARTS)} parts)",
        flush=True,
    )
    server.serve_forever()