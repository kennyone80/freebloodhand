#!/usr/bin/env python3
"""Run the Blood vs Python FreeHand benchmark and write bench/RESULTS.md."""
from __future__ import annotations

import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(__file__).resolve().parent
CACHE = BENCH / ".cache"
WORK = BENCH / ".work"
MARKER = "BENCH_TOKEN_START"
FAST_RUNS = int(os.environ.get("BENCH_FAST_RUNS", "12"))
AGENT_RUNS = int(os.environ.get("BENCH_AGENT_RUNS", "6"))
FIRST_TOKEN_MS = int(os.environ.get("MOCK_FIRST_TOKEN_MS", "50"))
CHUNK_MS = int(os.environ.get("MOCK_CHUNK_MS", "10"))
PORT = int(os.environ.get("MOCK_PORT", "8765"))
MODEL = "gpt-6.1-sol"
ONESHOT_TASK = "Reply with the mock greeting and do not run any commands."
AGENT_TASK = "Inspect notes.txt with bash (list, read, grep, count lines), then summarize."


def which_time() -> tuple[str, str]:
    time_bin = "/usr/bin/time"
    if not Path(time_bin).exists():
        raise SystemExit("need /usr/bin/time (Linux: install the `time` package; macOS ships it)")
    if sys.platform == "darwin":
        return time_bin, "-l"
    return time_bin, "-v"


def parse_time_file(path: Path) -> dict[str, float]:
    text = path.read_text(encoding="utf-8", errors="replace")
    user = sys_t = rss_bytes = None
    if sys.platform == "darwin":
        # macOS `time -l`: times on one line, RSS in bytes on a later line.
        for line in text.splitlines():
            parts = line.split()
            if "real" in parts and "user" in parts and "sys" in parts:
                try:
                    user = float(parts[parts.index("user") - 1])
                    sys_t = float(parts[parts.index("sys") - 1])
                except (ValueError, IndexError):
                    pass
            if "maximum resident set size" in line and parts:
                rss_bytes = float(parts[0])
    else:
        for line in text.splitlines():
            if "User time (seconds)" in line:
                user = float(line.split(":")[-1].strip())
            elif "System time (seconds)" in line:
                sys_t = float(line.split(":")[-1].strip())
            elif "Maximum resident set size (kbytes)" in line:
                rss_bytes = float(line.split(":")[-1].strip()) * 1024.0
    if user is None or sys_t is None or rss_bytes is None:
        raise RuntimeError(f"could not parse {path}:\n{text}")
    return {"user_s": user, "sys_s": sys_t, "cpu_s": user + sys_t, "rss_bytes": rss_bytes}


def summarize(values: list[float]) -> dict[str, float]:
    return {
        "n": len(values),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }


def fmt_s(stats: dict[str, float]) -> str:
    return f"{stats['median']:.3f} ({stats['min']:.3f}–{stats['max']:.3f})"


def fmt_mib(stats: dict[str, float]) -> str:
    def mib(n: float) -> str:
        return f"{n / (1024 * 1024):.2f}"
    return f"{mib(stats['median'])} ({mib(stats['min'])}–{mib(stats['max'])})"


def dir_size(path: Path) -> int:
    total = 0
    if path.is_file():
        return path.stat().st_size
    for root, _dirs, files in os.walk(path):
        for name in files:
            fp = Path(root) / name
            try:
                total += fp.stat().st_size
            except OSError:
                pass
    return total


def http_json(url: str, payload: dict[str, Any] | None = None) -> Any:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="GET" if payload is None else "POST")
    if payload is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode())


def reset_mock(scenario: str) -> None:
    http_json(f"http://127.0.0.1:{PORT}/reset", {"scenario": scenario})
    log = WORK / "mock-log.jsonl"
    if log.exists():
        log.write_text("", encoding="utf-8")


def wait_health(timeout: float = 5.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            http_json(f"http://127.0.0.1:{PORT}/health")
            return
        except Exception:
            time.sleep(0.05)
    raise SystemExit("mock server did not become ready")


def mock_request_count() -> int:
    log = WORK / "mock-log.jsonl"
    if not log.exists():
        return 0
    return sum(1 for line in log.read_text(encoding="utf-8").splitlines() if line.strip())


class ProcRun:
    def __init__(self, argv: list[str], env: dict[str, str], cwd: Path) -> None:
        self.argv = argv
        self.env = env
        self.cwd = cwd
        self.stdout = ""
        self.stderr = ""
        self.returncode = 0
        self.t0 = 0.0
        self.t_ready: float | None = None
        self.t_token: float | None = None
        self.t_end = 0.0

    def run(self, watch_ready: bool = False, watch_token: bool = False, timeout: float = 60.0) -> None:
        start_count = mock_request_count()
        self.t0 = time.perf_counter()
        proc = subprocess.Popen(
            self.argv,
            cwd=self.cwd,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        out_chunks: list[str] = []
        err_chunks: list[str] = []

        def reader(stream, bucket: list[str]) -> None:
            assert stream is not None
            while True:
                piece = stream.read(64)
                if not piece:
                    break
                bucket.append(piece)
                if watch_token and self.t_token is None and MARKER in "".join(bucket):
                    self.t_token = time.perf_counter()

        t_out = threading.Thread(target=reader, args=(proc.stdout, out_chunks), daemon=True)
        t_err = threading.Thread(target=reader, args=(proc.stderr, err_chunks), daemon=True)
        t_out.start()
        t_err.start()
        deadline = time.time() + timeout
        while proc.poll() is None:
            if watch_ready and self.t_ready is None and mock_request_count() > start_count:
                self.t_ready = time.perf_counter()
            if time.time() > deadline:
                proc.kill()
                break
            time.sleep(0.002)
        t_out.join(timeout=2)
        t_err.join(timeout=2)
        self.t_end = time.perf_counter()
        self.stdout = "".join(out_chunks)
        self.stderr = "".join(err_chunks)
        self.returncode = proc.returncode if proc.returncode is not None else 1
        if watch_ready and self.t_ready is None and mock_request_count() > start_count:
            self.t_ready = self.t_end
        if watch_token and self.t_token is None and MARKER in (self.stdout + self.stderr):
            self.t_token = self.t_end


def timed_run(argv: list[str], env: dict[str, str], cwd: Path, tag: str) -> dict[str, float]:
    time_bin, flag = which_time()
    out_path = WORK / f"time-{tag}.txt"
    cmd = [time_bin, flag, "-o", str(out_path), *argv]
    proc = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"{argv} failed ({proc.returncode}): {proc.stderr[-2000:]}\n{proc.stdout[-1000:]}")
    parsed = parse_time_file(out_path)
    parsed["wall_s"] = None  # filled by caller if needed
    parsed["stdout"] = proc.stdout
    parsed["stderr"] = proc.stderr
    return parsed


def machine_details() -> dict[str, str]:
    info = {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor() or "",
        "python": sys.version.split()[0],
        "hostname": platform.node(),
    }
    if sys.platform == "linux":
        try:
            cpu = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
            for line in cpu.splitlines():
                if line.startswith("model name"):
                    info["cpu"] = line.split(":", 1)[1].strip()
                    break
            info["cpus"] = str(os.cpu_count() or "")
            mem = Path("/proc/meminfo").read_text(encoding="utf-8")
            for line in mem.splitlines():
                if line.startswith("MemTotal:"):
                    info["mem"] = line.split(":", 1)[1].strip()
                    break
        except OSError:
            pass
        info["uname"] = subprocess.check_output(["uname", "-a"], text=True).strip()
    else:
        try:
            info["cpu"] = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        except Exception:
            info["cpu"] = platform.machine()
        try:
            info["mem"] = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip() + " bytes"
        except Exception:
            pass
        info["cpus"] = str(os.cpu_count() or "")
        info["uname"] = subprocess.check_output(["uname", "-a"], text=True).strip()
    return info


def write_blood_auth(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    os.chmod(home, 0o700)
    path = home / "auth.json"
    path.write_text(json.dumps({
        "active": "bench-user",
        "accounts": {
            "bench-user": {
                "subject": "bench-user",
                "email": "bench@example.invalid",
                "client_id": "bench-client",
                "refresh_token": "bench-refresh-not-real",
                "access_token": "bench-access-not-real",
                "expires_at": time.time() + 86400 * 365,
                "plan_usage": True,
            }
        },
    }), encoding="utf-8")
    os.chmod(path, 0o600)


def base_env(home: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["FREEHAND_NO_UPDATE_CHECK"] = "1"
    for key in list(env):
        if key.endswith("_API_KEY") or key in {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_BASE_URL"}:
            env.pop(key, None)
    return env


def blood_env(blood_home: Path, fake_home: Path) -> dict[str, str]:
    env = base_env(fake_home)
    env["FREEBLOODHAND_HOME"] = str(blood_home)
    env["FREEBLOODHAND_API_BASE"] = f"http://127.0.0.1:{PORT}"
    env["FREEBLOODHAND_MODEL"] = MODEL
    return env


def freehand_env(fh_home: Path, fake_home: Path) -> dict[str, str]:
    env = base_env(fake_home)
    env["FREEHAND_HOME"] = str(fh_home)
    env["BENCH_MODEL_KEY"] = "bench-fake-key-not-real"
    return env


def freehand_argv(freehand_bin: Path, task: str | None, extra: list[str]) -> list[str]:
    argv = [str(freehand_bin), *extra]
    if task is not None:
        argv += [
            "-p", task,
            "--api-base", f"http://127.0.0.1:{PORT}/v1",
            "--api-key-env", "BENCH_MODEL_KEY",
            "--model", MODEL,
            "--effort", "medium",
        ]
    return argv


def ensure_ok(run: ProcRun, label: str) -> None:
    if run.returncode != 0 or MARKER not in (run.stdout + run.stderr):
        raise RuntimeError(
            f"{label} failed rc={run.returncode}\nstdout:\n{run.stdout[-2000:]}\nstderr:\n{run.stderr[-2000:]}"
        )


def hyperfine_wall(commands: dict[str, str], runs: int, prepare: str | None, export: Path) -> dict[str, dict[str, float]] | None:
    hyperfine = shutil.which("hyperfine")
    if not hyperfine:
        return None
    argv = [hyperfine, "--warmup", "1", "--runs", str(runs), "--export-json", str(export), "--style", "none"]
    if prepare:
        argv += ["--prepare", prepare]
    for name, cmd in commands.items():
        argv += ["-n", name, cmd]
    proc = subprocess.run(argv, cwd=WORK, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        return None
    data = json.loads(export.read_text(encoding="utf-8"))
    out: dict[str, dict[str, float]] = {}
    for item in data.get("results", []):
        times = [float(x) for x in item.get("times") or []]
        if times:
            out[item["command"]] = summarize(times)
            out[item["command"]]["mean"] = float(item.get("mean") or statistics.mean(times))
    return out


def collect_help(argv: list[str], env: dict[str, str], cwd: Path, runs: int, tag: str) -> dict[str, Any]:
    walls: list[float] = []
    rss: list[float] = []
    cpu: list[float] = []
    # warmup
    subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    for i in range(runs):
        t0 = time.perf_counter()
        proc = subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        walls.append(time.perf_counter() - t0)
        if proc.returncode != 0:
            raise RuntimeError(f"{argv} failed ({proc.returncode}): {proc.stderr[-1000:]}")
        parsed = timed_run(argv, env, cwd, f"{tag}-{i}")
        rss.append(parsed["rss_bytes"])
        cpu.append(parsed["cpu_s"])
    return {"wall_s": summarize(walls), "rss_bytes": summarize(rss), "cpu_s": summarize(cpu)}


def collect_oneshot(argv: list[str], env: dict[str, str], cwd: Path, scenario_reset: str, runs: int, tag: str) -> dict[str, Any]:
    ready: list[float] = []
    ttft: list[float] = []
    walls: list[float] = []
    rss: list[float] = []
    cpu: list[float] = []
    reset_mock(scenario_reset)
    warm = ProcRun(argv, env, cwd)
    warm.run(watch_ready=True, watch_token=True)
    ensure_ok(warm, f"{tag} warmup")
    for i in range(runs):
        reset_mock(scenario_reset)
        run = ProcRun(argv, env, cwd)
        run.run(watch_ready=True, watch_token=True)
        ensure_ok(run, f"{tag} run {i}")
        if run.t_ready is None or run.t_token is None:
            raise RuntimeError(f"{tag} run {i} missed ready/token timestamps")
        ready.append(run.t_ready - run.t0)
        ttft.append(run.t_token - run.t0)
        walls.append(run.t_end - run.t0)
        reset_mock(scenario_reset)
        parsed = timed_run(argv, env, cwd, f"{tag}-rss-{i}")
        if MARKER not in (parsed["stdout"] + parsed["stderr"]):
            raise RuntimeError(f"{tag} timed run {i} missing marker")
        rss.append(parsed["rss_bytes"])
        cpu.append(parsed["cpu_s"])
    return {
        "ready_s": summarize(ready),
        "ttft_s": summarize(ttft),
        "wall_s": summarize(walls),
        "rss_bytes": summarize(rss),
        "cpu_s": summarize(cpu),
    }


def collect_agent(argv: list[str], env: dict[str, str], cwd: Path, runs: int, tag: str) -> dict[str, Any]:
    walls: list[float] = []
    rss: list[float] = []
    cpu: list[float] = []
    reset_mock("agent")
    warm = ProcRun(argv, env, cwd)
    warm.run()
    ensure_ok(warm, f"{tag} warmup")
    for i in range(runs):
        reset_mock("agent")
        run = ProcRun(argv, env, cwd)
        run.run()
        ensure_ok(run, f"{tag} wall {i}")
        walls.append(run.t_end - run.t0)
        reset_mock("agent")
        parsed = timed_run(argv, env, cwd, f"{tag}-{i}")
        if MARKER not in (parsed["stdout"] + parsed["stderr"]):
            raise RuntimeError(f"{tag} run {i} missing marker\n{parsed['stdout']}\n{parsed['stderr']}")
        rss.append(parsed["rss_bytes"])
        cpu.append(parsed["cpu_s"])
    return {"wall_s": summarize(walls), "rss_bytes": summarize(rss), "cpu_s": summarize(cpu)}


def features_table() -> str:
    rows = [
        ("ChatGPT subscription sign-in", "yes", "yes (`login`, refresh, `status`, `logout`)"),
        ("OpenAI API key", "yes", "no"),
        ("Anthropic / Claude API key", "yes", "no"),
        ("OpenAI-compatible Chat Completions / gateways", "yes", "no"),
        ("GitHub Copilot", "experimental", "no"),
        ("Amazon Bedrock, Azure, Vertex", "yes", "no"),
        ("Responses API streaming", "yes, live UI updates", "yes at the HTTP layer; the CLI prints the answer after the full reply"),
        ("Agent loop with one bash tool", "yes", "yes"),
        ("Model-editable transcript", "yes", "yes"),
        ("One-shot `-p`", "yes", "yes"),
        ("Interactive terminal UI", "rich TUI (prompt_toolkit, Markdown, history, slash commands)", "plain `>` line reader"),
        ("Web UI (`freehand web`)", "yes", "no"),
        ("Desktop app", "yes (Electron, beta)", "no"),
        ("MCP client", "yes (`freehand mcp`)", "no"),
        ("ACP for editors", "yes", "no"),
        ("Sessions: list, resume, continue, fork, export", "yes", "writes a session transcript; no resume/list/export commands"),
        ("Snapshots / per-turn undo", "yes", "no"),
        ("Images / paste", "yes", "no"),
        ("Skills and project AGENTS.md", "yes", "no"),
        ("Cost and context meter", "yes", "no"),
        ("Auto-update", "yes", "no"),
        ("Windows support", "preview", "not a target of this prototype"),
        ("HTTPS stack", "Python TLS", "system `curl` (Blood TLS package unused)"),
    ]
    lines = ["| Feature | Python FreeHand | freebloodhand (Blood prototype) |", "|---|---|---|"]
    for feat, py, blood in rows:
        lines.append(f"| {feat} | {py} | {blood} |")
    return "\n".join(lines)


def write_results(payload: dict[str, Any]) -> None:
    m = payload["machine"]
    sizes = payload["sizes"]
    blood = payload["blood"]
    fh = payload["freehand"]
    hyper = payload.get("hyperfine") or {}
    lines = []
    lines.append("# Benchmark results: freebloodhand vs Python FreeHand")
    lines.append("")
    lines.append("These numbers were measured on the **CI/VM Linux machine** that ran this cloud agent, not on the owner's Mac. Rerun on Apple Silicon with the command at the bottom.")
    lines.append("")
    lines.append("No real OpenAI or ChatGPT account was used. Both tools talked to the same local mock Responses server with identical scripted replies and fixed delays.")
    lines.append("")
    lines.append("## Machine")
    lines.append("")
    lines.append(f"- `{m.get('uname', '')}`")
    lines.append(f"- CPU: {m.get('cpu', m.get('processor', 'unknown'))} ({m.get('cpus', '?')} cores)")
    lines.append(f"- Memory: {m.get('mem', 'unknown')}")
    lines.append(f"- Python: {m.get('python')}")
    lines.append(f"- Blood toolchain: {payload.get('blood_version', '')}")
    lines.append(f"- freebloodhand binary: `{payload.get('blood_bin')}`")
    lines.append(f"- Python FreeHand: {payload.get('freehand_version')} from `{payload.get('freehand_src')}` commit `{payload.get('freehand_sha')}` (clone left unmodified)")
    lines.append(f"- Mock: first-token delay {FIRST_TOKEN_MS} ms, per-chunk delay {CHUNK_MS} ms, loopback HTTP")
    lines.append(f"- Fast measurements: {FAST_RUNS} runs after 1 warmup. Agent task: {AGENT_RUNS} runs after 1 warmup.")
    lines.append("")
    lines.append("Each cell is **median (min–max)**.")
    lines.append("")
    lines.append("## Results")
    lines.append("")
    lines.append("| Measurement | freebloodhand (Blood) | Python FreeHand |")
    lines.append("|---|---|---|")
    lines.append(f"| Startup `--help` wall time (s) | {fmt_s(blood['help']['wall_s'])} | {fmt_s(fh['help']['wall_s'])} |")
    if "version" in fh:
        lines.append(f"| Startup `--version` wall time (s) | n/a (no `--version` flag) | {fmt_s(fh['version']['wall_s'])} |")
    lines.append(f"| Startup `--help` peak RSS (MiB) | {fmt_mib(blood['help']['rss_bytes'])} | {fmt_mib(fh['help']['rss_bytes'])} |")
    lines.append(f"| Time to ready, one-shot (first mock request) (s) | {fmt_s(blood['oneshot']['ready_s'])} | {fmt_s(fh['oneshot']['ready_s'])} |")
    lines.append(f"| Time to first printed token, one-shot (s) | {fmt_s(blood['oneshot']['ttft_s'])} | {fmt_s(fh['oneshot']['ttft_s'])} |")
    lines.append(f"| One-shot total wall time (s) | {fmt_s(blood['oneshot']['wall_s'])} | {fmt_s(fh['oneshot']['wall_s'])} |")
    lines.append(f"| One-shot peak RSS (MiB) | {fmt_mib(blood['oneshot']['rss_bytes'])} | {fmt_mib(fh['oneshot']['rss_bytes'])} |")
    lines.append(f"| Agent task wall time (s) | {fmt_s(blood['agent']['wall_s'])} | {fmt_s(fh['agent']['wall_s'])} |")
    lines.append(f"| Agent task CPU user+sys (s) | {fmt_s(blood['agent']['cpu_s'])} | {fmt_s(fh['agent']['cpu_s'])} |")
    lines.append(f"| Agent task peak RSS (MiB) | {fmt_mib(blood['agent']['rss_bytes'])} | {fmt_mib(fh['agent']['rss_bytes'])} |")
    lines.append(f"| Install / binary size | {sizes['blood_bin_mib']:.2f} MiB binary | {sizes['freehand_venv_mib']:.2f} MiB venv |")
    lines.append("")
    lines.append("### What the size numbers count")
    lines.append("")
    lines.append(f"- Blood: the built `freebloodhand` executable only ({sizes['blood_bin_bytes']} bytes). The Blood compiler is not included.")
    lines.append(f"- Python FreeHand: the virtualenv used to run `freehand` ({sizes['freehand_venv_bytes']} bytes), including the interpreter layout of that venv and installed dependencies (`prompt_toolkit`, `rich`, `anthropic`, `pillow`, and the package).")
    lines.append(f"- Python FreeHand site-packages only: {sizes['freehand_site_mib']:.2f} MiB ({sizes['freehand_site_bytes']} bytes).")
    lines.append(f"- The system CPython used to create the venv is extra if the venv stores a symlink rather than a copy.")
    lines.append("")
    if hyper:
        lines.append("### Hyperfine wall-clock cross-check")
        lines.append("")
        lines.append("Hyperfine was available, so wall times were also measured with it (warmup 1). The table above uses the harness timers so TTFT, ready, RSS, and CPU come from the same method.")
        lines.append("")
        lines.append("| Hyperfine command | median (min–max) seconds |")
        lines.append("|---|---|")
        for name, stats in hyper.items():
            lines.append(f"| {name} | {fmt_s(stats)} |")
        lines.append("")
    lines.append("## Method")
    lines.append("")
    lines.append("1. `bench/run.sh` builds the Blood binary, clones `https://github.com/kennyone80/FreeHand` into `bench/.cache/FreeHand` without modifying it, installs that clone into a fresh venv, and starts `bench/mock_server.py` on `127.0.0.1`.")
    lines.append("2. Fake credentials live in temporary homes: Blood gets a non-expiring `auth.json` under `FREEBLOODHAND_HOME`; FreeHand gets `BENCH_MODEL_KEY` and `--api-base` / `--api-key-env`. ChatGPT sign-in tokens are never sent to a custom base URL by FreeHand, so the API-key path is the existing config that can reach a local mock.")
    lines.append("3. The mock speaks the Responses SSE stream both clients already parse. The one-shot script returns one assistant message. The agent script returns four bash calls (`ls`, `cat notes.txt`, `grep needle notes.txt`, `wc -l notes.txt`) and then a final message. Both tools execute those commands for real.")
    lines.append("4. Wall times, time-to-ready, and time-to-first-printed-token come from the harness clock. Peak RSS and CPU user+sys come from `/usr/bin/time -v` on Linux and `/usr/bin/time -l` on macOS.")
    lines.append("5. Time-to-ready is process start until the mock logs the first `/responses` POST. Time-to-first-token is process start until `BENCH_TOKEN_START` appears on stdout or stderr.")
    lines.append("")
    lines.append("## Limits")
    lines.append("")
    lines.append("- The mock adds a fixed 50 ms before the first SSE event and 10 ms between later events. That delay is identical for both tools; it is not a measurement of a real model.")
    lines.append("- Traffic stays on loopback HTTP. Real runs would add TLS, DNS, and internet latency, and Blood would pay for spawning `curl`.")
    lines.append("- This VM is noisy: shared CPU, a hypervisor, and whatever else the host is doing. Treat small gaps as noise.")
    lines.append("- freebloodhand is a prototype of the CLI core. Python FreeHand does more work on each run: richer session setup, a larger prompt, cost accounting, snapshots hooks, and a rendered headless UI. A faster prototype is not a faster full product.")
    lines.append("- Python startup includes importing FreeHand and its dependencies. Blood starts a native binary.")
    lines.append("- Blood waits for the full streamed reply, then prints the final answer. Its one-shot time-to-first-printed-token therefore includes the whole mock stream. FreeHand `-p` also prints the finished reply (activity on stderr, summary on stdout), and it spends extra time on session setup before the first request.")
    lines.append("- `/usr/bin/time` peak RSS is the measured process. Blood also spawns `curl` for each model call; that child's RSS is not added in.")
    lines.append("- Install size compares a single native binary with a Python venv. They are different packaging shapes.")
    lines.append("- FreeHand is pointed at the mock with an API key because a ChatGPT sign-in is refused for a non-official `api_base`. Blood is pointed at the mock with a fake ChatGPT-style `auth.json`, which is the only credential path the prototype has. Both still send `Authorization: Bearer …` to the same mock.")
    lines.append("")
    lines.append("## Feature coverage")
    lines.append("")
    lines.append(features_table())
    lines.append("")
    lines.append("## Rerun on a Mac (Apple Silicon)")
    lines.append("")
    lines.append("Prerequisites: Apple command-line tools (`xcode-select --install`), `python3`, `git`, `curl`, `bash`. Optional: `hyperfine` (`brew install hyperfine`). `/usr/bin/time` is already on macOS.")
    lines.append("")
    lines.append("```sh")
    lines.append("git clone https://github.com/kennyone80/freebloodhand.git")
    lines.append("cd freebloodhand")
    lines.append("git checkout cursor/bench-blood-vs-freehand-3478")
    lines.append("./bench/run.sh")
    lines.append("```")
    lines.append("")
    lines.append("From an existing checkout of this branch:")
    lines.append("")
    lines.append("```sh")
    lines.append("./bench/run.sh")
    lines.append("```")
    lines.append("")
    lines.append("The script installs Blood 0.0.22 if needed, builds `./freebloodhand`, clones the owner's FreeHand fork as a reference, runs the measurements, and rewrites `bench/RESULTS.md`.")
    lines.append("")
    (BENCH / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (WORK / "results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main() -> int:
    blood_bin = Path(os.environ.get("BLOOD_BIN") or (ROOT / "freebloodhand"))
    freehand_bin = Path(os.environ["FREEHAND_BIN"])
    freehand_src = Path(os.environ.get("FREEHAND_SRC") or (CACHE / "FreeHand"))
    venv_dir = Path(os.environ.get("FREEHAND_VENV") or freehand_bin.parent.parent)

    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    workdir = WORK / "project"
    workdir.mkdir()
    (workdir / "notes.txt").write_text("alpha\nneedle here\nomega\n", encoding="utf-8")

    fake_home = WORK / "home"
    fake_home.mkdir()
    blood_home = WORK / "blood-home"
    fh_home = WORK / "freehand-home"
    fh_home.mkdir()
    write_blood_auth(blood_home)

    mock_log = WORK / "mock-log.jsonl"
    mock = subprocess.Popen(
        [sys.executable, str(BENCH / "mock_server.py"),
         "--port", str(PORT), "--scenario", "oneshot",
         "--first-token-ms", str(FIRST_TOKEN_MS), "--chunk-ms", str(CHUNK_MS),
         "--log", str(mock_log)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        wait_health()
        b_env = blood_env(blood_home, fake_home)
        f_env = freehand_env(fh_home, fake_home)
        blood_help = [str(blood_bin), "--help"]
        fh_help = [str(freehand_bin), "--help"]
        fh_ver = [str(freehand_bin), "--version"]
        blood_one = [str(blood_bin), "-p", ONESHOT_TASK]
        fh_one = freehand_argv(freehand_bin, ONESHOT_TASK, [])
        blood_agent = [str(blood_bin), "-p", AGENT_TASK]
        fh_agent = freehand_argv(freehand_bin, AGENT_TASK, [])

        print("measuring startup...", flush=True)
        blood_help_stats = collect_help(blood_help, b_env, workdir, FAST_RUNS, "blood-help")
        fh_help_stats = collect_help(fh_help, f_env, workdir, FAST_RUNS, "fh-help")
        fh_ver_stats = collect_help(fh_ver, f_env, workdir, FAST_RUNS, "fh-ver")

        print("measuring one-shot...", flush=True)
        blood_one_stats = collect_oneshot(blood_one, b_env, workdir, "oneshot", FAST_RUNS, "blood-one")
        fh_one_stats = collect_oneshot(fh_one, f_env, workdir, "oneshot", FAST_RUNS, "fh-one")

        print("measuring agent task...", flush=True)
        blood_agent_stats = collect_agent(blood_agent, b_env, workdir, AGENT_RUNS, "blood-agent")
        fh_agent_stats = collect_agent(fh_agent, f_env, workdir, AGENT_RUNS, "fh-agent")

        hyper: dict[str, dict[str, float]] = {}
        prepare_one = f"python3 -c \"import urllib.request; urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:{PORT}/reset', data=b'{{\\\"scenario\\\":\\\"oneshot\\\"}}', method='POST'))\""
        # Use a tiny reset helper so quoting stays sane.
        reset_py = WORK / "reset_mock.py"
        reset_py.write_text(
            "import json,sys,urllib.request\n"
            f"req=urllib.request.Request('http://127.0.0.1:{PORT}/reset', data=json.dumps({{'scenario': sys.argv[1]}}).encode(), method='POST')\n"
            "req.add_header('Content-Type','application/json')\n"
            "urllib.request.urlopen(req).read()\n",
            encoding="utf-8",
        )
        print("hyperfine cross-check (if installed)...", flush=True)
        h1 = hyperfine_wall(
            {
                "blood --help": " ".join(blood_help),
                "freehand --help": " ".join(fh_help),
                "freehand --version": " ".join(fh_ver),
            },
            FAST_RUNS,
            None,
            WORK / "hyperfine-help.json",
        )
        env_prefix_blood = (
            f"HOME={fake_home} FREEBLOODHAND_HOME={blood_home} "
            f"FREEBLOODHAND_API_BASE=http://127.0.0.1:{PORT} FREEBLOODHAND_MODEL={MODEL}"
        )
        env_prefix_fh = (
            f"HOME={fake_home} FREEHAND_HOME={fh_home} FREEHAND_NO_UPDATE_CHECK=1 "
            f"BENCH_MODEL_KEY=bench-fake-key-not-real"
        )
        h2 = hyperfine_wall(
            {
                "blood one-shot": f"{env_prefix_blood} {blood_bin} -p {json.dumps(ONESHOT_TASK)}",
                "freehand one-shot": (
                    f"{env_prefix_fh} {freehand_bin} -p {json.dumps(ONESHOT_TASK)} "
                    f"--api-base http://127.0.0.1:{PORT}/v1 --api-key-env BENCH_MODEL_KEY "
                    f"--model {MODEL} --effort medium"
                ),
            },
            FAST_RUNS,
            f"{sys.executable} {reset_py} oneshot",
            WORK / "hyperfine-oneshot.json",
        )
        h3 = hyperfine_wall(
            {
                "blood agent": f"{env_prefix_blood} {blood_bin} -p {json.dumps(AGENT_TASK)}",
                "freehand agent": (
                    f"{env_prefix_fh} {freehand_bin} -p {json.dumps(AGENT_TASK)} "
                    f"--api-base http://127.0.0.1:{PORT}/v1 --api-key-env BENCH_MODEL_KEY "
                    f"--model {MODEL} --effort medium"
                ),
            },
            AGENT_RUNS,
            f"{sys.executable} {reset_py} agent",
            WORK / "hyperfine-agent.json",
        )
        for block in (h1, h2, h3):
            if block:
                hyper.update(block)

        site = None
        for candidate in venv_dir.glob("lib/python*/site-packages"):
            site = candidate
            break
        sizes = {
            "blood_bin_bytes": blood_bin.stat().st_size,
            "blood_bin_mib": blood_bin.stat().st_size / (1024 * 1024),
            "freehand_venv_bytes": dir_size(venv_dir),
            "freehand_venv_mib": dir_size(venv_dir) / (1024 * 1024),
            "freehand_site_bytes": dir_size(site) if site else 0,
            "freehand_site_mib": (dir_size(site) / (1024 * 1024)) if site else 0.0,
        }
        sha = ""
        if (freehand_src / ".git").exists():
            sha = subprocess.check_output(["git", "-C", str(freehand_src), "rev-parse", "HEAD"], text=True).strip()
        blood_version = ""
        blood_tool = shutil.which("blood") or str(Path.home() / ".blood/bin/blood")
        try:
            blood_version = subprocess.check_output([blood_tool, "--version"], text=True).strip()
        except Exception:
            blood_version = "unknown"
        fh_version = subprocess.check_output([str(freehand_bin), "--version"], env=f_env, text=True).strip()

        payload = {
            "machine": machine_details(),
            "blood_bin": str(blood_bin),
            "blood_version": blood_version,
            "freehand_version": fh_version,
            "freehand_src": str(freehand_src),
            "freehand_sha": sha,
            "sizes": sizes,
            "blood": {"help": blood_help_stats, "oneshot": blood_one_stats, "agent": blood_agent_stats},
            "freehand": {"help": fh_help_stats, "version": fh_ver_stats, "oneshot": fh_one_stats, "agent": fh_agent_stats},
            "hyperfine": hyper,
        }
        write_results(payload)
        print(f"wrote {BENCH / 'RESULTS.md'}", flush=True)
        return 0
    finally:
        mock.terminate()
        try:
            mock.wait(timeout=3)
        except subprocess.TimeoutExpired:
            mock.kill()


if __name__ == "__main__":
    sys.exit(main())
