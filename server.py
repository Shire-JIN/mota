import re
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
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

    def _stream(self, parts):
        for part in parts:
            with part.open("rb") as source:
                while True:
                    chunk = source.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

    def _stream_range(self, parts, start, end):
        skip = start
        remaining = end - start + 1
        for part in parts:
            size = part.stat().st_size
            if skip >= size:
                skip -= size
                continue
            with part.open("rb") as source:
                source.seek(skip)
                skip = 0
                available = size - source.tell()
                while remaining > 0 and available > 0:
                    chunk = source.read(min(CHUNK_SIZE, remaining, available))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
                    available -= len(chunk)
            if remaining <= 0:
                break

    def _asset(self, path):
        if path == "/index.pck":
            return PCK_PARTS, PCK_SIZE, "application/octet-stream"
        if path == "/index.wasm":
            return WASM_PARTS, WASM_SIZE, "application/wasm"
        return None

    def _serve_asset(self, path, head_only=False):
        parts, total, ctype = self._asset(path)
        range_hdr = self.headers.get("Range")
        if range_hdr and not head_only:
            match = re.match(r"bytes=(\d+)-(\d*)$", range_hdr.strip())
            if match:
                start = int(match.group(1))
                end = int(match.group(2)) if match.group(2) else total - 1
                end = min(end, total - 1)
                if start <= end < total:
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(end - start + 1))
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()
                    self._stream_range(parts, start, end)
                    return
        self._send_stream_headers(total, ctype)
        if not head_only:
            self._stream(parts)

    def do_GET(self):
        path = urlsplit(self.path).path
        if self._asset(path):
            self._serve_asset(path)
            return
        super().do_GET()

    def do_HEAD(self):
        path = urlsplit(self.path).path
        if self._asset(path):
            self._serve_asset(path, head_only=True)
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