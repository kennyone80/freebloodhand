#!/usr/bin/env python3
"""Tiny local HTTP mock for freebloodhand tests. Not part of the product."""
from __future__ import annotations

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: mock_server.py PORT_FILE SCRIPT_JSON LOG_JSONL", file=sys.stderr)
        return 2
    port_file, script_path, log_path = sys.argv[1], sys.argv[2], sys.argv[3]
    script = json.loads(Path(script_path).read_text(encoding="utf-8"))
    replies = list(script.get("replies") or [])
    log = Path(log_path)
    marks = Path(script["marks"]) if script.get("marks") else None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _handle(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode("utf-8", "replace") if length else ""
            rec = {
                "method": self.command,
                "path": self.path.split("?", 1)[0],
                "query": self.path.split("?", 1)[1] if "?" in self.path else "",
                "body": body,
                "authorization": self.headers.get("Authorization") or "",
            }
            with log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            reply = replies.pop(0) if replies else {"status": 404, "content_type": "text/plain", "body": "missing"}
            chunks = reply.get("chunks")
            self.send_response(int(reply.get("status") or 200))
            self.send_header("Content-Type", str(reply.get("content_type") or "application/json"))
            self.send_header("Connection", "close")
            if chunks:
                self.end_headers()
                for i, chunk in enumerate(chunks):
                    delay = float(chunk.get("delay_ms") or 0) / 1000.0
                    if delay > 0:
                        time.sleep(delay)
                    raw = str(chunk.get("text") or "").encode("utf-8")
                    self.wfile.write(raw)
                    self.wfile.flush()
                    if marks is not None and i == 0:
                        (marks / "first_chunk").write_text(str(time.time()), encoding="utf-8")
                if marks is not None:
                    (marks / "stream_end").write_text(str(time.time()), encoding="utf-8")
                return
            raw = str(reply.get("body") or "").encode("utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            self._handle()

        def do_POST(self) -> None:
            self._handle()

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Path(port_file).write_text(str(server.server_address[1]), encoding="utf-8")
    wanted = int(script.get("requests") or max(1, len(script.get("replies") or [1])))
    for _ in range(wanted):
        server.handle_request()
    server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
