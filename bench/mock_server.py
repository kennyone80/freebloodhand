#!/usr/bin/env python3
"""Local scripted Responses API used by both tools in the benchmark.

Identical replies and delays for Blood and Python FreeHand. No real model, no
real tokens. Python standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


ONESHOT_TEXT = "BENCH_TOKEN_START hello from the mock model. BENCH_TOKEN_END"
AGENT_FINAL = "BENCH_TOKEN_START agent task complete. BENCH_TOKEN_END"

AGENT_COMMANDS = [
    "ls",
    "cat notes.txt",
    "grep needle notes.txt",
    "wc -l notes.txt",
]


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return int(raw)


class Script:
    def __init__(self, scenario: str) -> None:
        self.scenario = scenario
        self.lock = threading.Lock()
        self.index = 0
        self.requests: list[dict[str, Any]] = []

    def reset(self, scenario: str | None = None) -> None:
        with self.lock:
            if scenario:
                self.scenario = scenario
            self.index = 0
            self.requests = []

    def next_output(self, body: dict[str, Any]) -> tuple[int, list[dict[str, Any]]]:
        with self.lock:
            k = self.index
            self.index += 1
            self.requests.append({"n": k, "path_body_keys": sorted(body.keys()), "model": body.get("model")})
            scenario = self.scenario
        if scenario == "oneshot":
            return k, [say(ONESHOT_TEXT, k)]
        if scenario == "agent":
            if k < len(AGENT_COMMANDS):
                return k, [call(AGENT_COMMANDS[k], k)]
            return k, [say(AGENT_FINAL, k)]
        return k, [say("unknown scenario", k)]


def say(text: str, k: int) -> dict[str, Any]:
    return {
        "type": "message",
        "id": f"msg{k}",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }


def call(command: str, k: int) -> dict[str, Any]:
    return {
        "type": "function_call",
        "id": f"fc{k}",
        "call_id": f"call_{k}",
        "name": "bash",
        "arguments": json.dumps({"command": command, "timeout_s": 20}),
        "status": "completed",
    }


def sse_events(resp: dict[str, Any], chunk_chars: int) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = [
        {"type": "response.created", "response": {"id": resp["id"], "status": "in_progress", "output": []}},
    ]
    for i, item in enumerate(resp["output"]):
        events.append({"type": "response.output_item.added", "output_index": i, "item": {**item, "status": "in_progress"}})
        if item.get("type") == "message":
            for part in item.get("content", []):
                text = str(part.get("text") or "")
                if not text:
                    continue
                for start in range(0, len(text), chunk_chars):
                    events.append({
                        "type": "response.output_text.delta",
                        "output_index": i,
                        "delta": text[start:start + chunk_chars],
                    })
        events.append({"type": "response.output_item.done", "output_index": i, "item": item})
    events.append({"type": "response.completed", "response": {**resp, "output": []}})
    return events


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    script: Script
    first_token_s: float
    chunk_s: float
    chunk_chars: int
    log_path: Path | None

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _log(self, rec: dict[str, Any]) -> None:
        if self.log_path is None:
            return
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/health", "/v1/health"):
            self._send(200, b'{"ok":true}', "application/json")
            return
        if path in ("/models", "/v1/models"):
            payload = json.dumps({"data": [{"id": "gpt-6.1-sol", "object": "model"}]}).encode()
            self._send(200, payload, "application/json")
            return
        if path in ("/script", "/v1/script"):
            with self.script.lock:
                payload = json.dumps({
                    "scenario": self.script.scenario,
                    "index": self.script.index,
                    "requests": self.script.requests,
                }).encode()
            self._send(200, payload, "application/json")
            return
        self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        raw = self._read_body()
        arrived = time.time()
        if path in ("/reset", "/v1/reset"):
            scenario = None
            if raw:
                try:
                    scenario = json.loads(raw.decode("utf-8")).get("scenario")
                except json.JSONDecodeError:
                    scenario = None
            self.script.reset(scenario if isinstance(scenario, str) else None)
            self._send(200, b'{"ok":true}', "application/json")
            return
        if path not in ("/responses", "/v1/responses"):
            self._log({"t": arrived, "method": "POST", "path": path, "status": 404})
            self._send(404, b"not found", "text/plain")
            return
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(400, b'{"error":"invalid json"}', "application/json")
            return
        k, output = self.script.next_output(body if isinstance(body, dict) else {})
        # Same reasoning item shape FreeHand's own tests use, so both clients keep a stable transcript.
        output = [{"type": "reasoning", "id": f"rs{k}", "summary": [], "encrypted_content": f"enc{k}"}] + list(output)
        resp = {
            "id": f"resp{k}",
            "status": "completed",
            "model": (body.get("model") if isinstance(body, dict) else None) or "fake",
            "output": output,
            "usage": {
                "input_tokens": 100,
                "input_tokens_details": {"cached_tokens": 0},
                "output_tokens": 20,
                "output_tokens_details": {"reasoning_tokens": 5},
            },
        }
        stream = bool(isinstance(body, dict) and body.get("stream"))
        self._log({
            "t": arrived,
            "method": "POST",
            "path": path,
            "n": k,
            "stream": stream,
            "authorization_present": bool(self.headers.get("Authorization")),
        })
        if not stream:
            payload = json.dumps(resp).encode()
            time.sleep(self.first_token_s)
            self._send(200, payload, "application/json")
            return
        events = sse_events(resp, self.chunk_chars)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        time.sleep(self.first_token_s)
        for i, ev in enumerate(events):
            chunk = f"event: {ev['type']}\ndata: {json.dumps(ev)}\n\n".encode()
            self.wfile.write(chunk)
            self.wfile.flush()
            if i + 1 < len(events):
                time.sleep(self.chunk_s)
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description="Scripted local Responses API for the freebloodhand benchmark")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("MOCK_PORT") or 8765))
    parser.add_argument("--scenario", default=os.environ.get("MOCK_SCENARIO") or "oneshot", choices=["oneshot", "agent"])
    parser.add_argument("--first-token-ms", type=int, default=env_int("MOCK_FIRST_TOKEN_MS", 50))
    parser.add_argument("--chunk-ms", type=int, default=env_int("MOCK_CHUNK_MS", 10))
    parser.add_argument("--chunk-chars", type=int, default=env_int("MOCK_CHUNK_CHARS", 8))
    parser.add_argument("--log", default=os.environ.get("MOCK_LOG") or "")
    parser.add_argument("--ready-file", default=os.environ.get("MOCK_READY_FILE") or "")
    args = parser.parse_args()

    Handler.script = Script(args.scenario)
    Handler.first_token_s = args.first_token_ms / 1000.0
    Handler.chunk_s = args.chunk_ms / 1000.0
    Handler.chunk_chars = max(1, args.chunk_chars)
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    if args.ready_file:
        Path(args.ready_file).write_text(str(server.server_address[1]), encoding="utf-8")
    print(f"mock listening on http://{args.host}:{server.server_address[1]} scenario={args.scenario}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
