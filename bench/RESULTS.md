# Benchmark results: freebloodhand vs Python FreeHand

These numbers were measured on the **CI/VM Linux machine** that ran this cloud agent, not on the owner's Mac. Rerun on Apple Silicon with the command at the bottom.

No real OpenAI or ChatGPT account was used. Both tools talked to the same local mock Responses server with identical scripted replies and fixed delays.

## Machine

- `Linux cursor 6.12.120+ #1 SMP PREEMPT_DYNAMIC Tue Dec 29 02:34:56 UTC 2026 x86_64 x86_64 x86_64 GNU/Linux`
- CPU: Intel(R) Xeon(R) Processor (4 cores)
- Memory: 16387336 kB
- Python: 3.12.3
- Blood toolchain: blood 0.0.22 (#22a8a91f, store vintage #97d9c993)
- freebloodhand binary: `/agent/repos/freebloodhand/freebloodhand`
- Python FreeHand: freehand 0.2.2 from `/agent/repos/freebloodhand/bench/.cache/FreeHand` commit `8b7d30c6de336daa043fc203f3238b60e95a489d` (clone left unmodified)
- Mock: first-token delay 50 ms, per-chunk delay 10 ms, loopback HTTP
- Fast measurements: 12 runs after 1 warmup. Agent task: 6 runs after 1 warmup.

Each cell is **median (min–max)**.

## Results

| Measurement | freebloodhand (Blood) | Python FreeHand |
|---|---|---|
| Startup `--help` wall time (s) | 0.001 (0.001–0.001) | 0.083 (0.082–0.083) |
| Startup `--version` wall time (s) | n/a (no `--version` flag) | 0.081 (0.081–0.082) |
| Startup `--help` peak RSS (MiB) | 2.39 (2.37–2.39) | 24.79 (24.76–24.89) |
| Time to ready, one-shot (first mock request) (s) | 0.005 (0.005–0.007) | 0.254 (0.252–0.260) |
| Time to first printed token, one-shot (s) | 0.187 (0.186–0.187) | 0.425 (0.424–0.432) |
| One-shot total wall time (s) | 0.188 (0.188–0.188) | 0.482 (0.480–0.497) |
| One-shot peak RSS (MiB) | 11.01 (10.88–11.14) | 47.06 (46.92–47.12) |
| Agent task wall time (s) | 0.607 (0.605–0.612) | 0.969 (0.965–0.975) |
| Agent task CPU user+sys (s) | 0.020 (0.020–0.020) | 0.380 (0.380–0.390) |
| Agent task peak RSS (MiB) | 11.16 (11.09–11.32) | 48.05 (47.95–48.13) |
| Install / binary size | 0.94 MiB binary | 110.53 MiB venv |

### What the size numbers count

- Blood: the built `freebloodhand` executable only (982416 bytes). The Blood compiler is not included.
- Python FreeHand: the virtualenv used to run `freehand` (115903906 bytes), including the interpreter layout of that venv and installed dependencies (`prompt_toolkit`, `rich`, `anthropic`, `pillow`, and the package).
- Python FreeHand site-packages only: 87.59 MiB (91845358 bytes).
- The system CPython used to create the venv is extra if the venv stores a symlink rather than a copy.

### Hyperfine wall-clock cross-check

Hyperfine was available, so wall times were also measured with it (warmup 1). The table above uses the harness timers so TTFT, ready, RSS, and CPU come from the same method.

| Hyperfine command | median (min–max) seconds |
|---|---|
| blood --help | 0.000 (0.000–0.001) |
| freehand --help | 0.083 (0.082–0.085) |
| freehand --version | 0.082 (0.080–0.083) |
| blood one-shot | 0.186 (0.186–0.187) |
| freehand one-shot | 0.489 (0.486–0.513) |
| blood agent | 0.608 (0.606–0.610) |
| freehand agent | 0.979 (0.974–0.990) |

## Method

1. `bench/run.sh` builds the Blood binary, clones `https://github.com/kennyone80/FreeHand` into `bench/.cache/FreeHand` without modifying it, installs that clone into a fresh venv, and starts `bench/mock_server.py` on `127.0.0.1`.
2. Fake credentials live in temporary homes: Blood gets a non-expiring `auth.json` under `FREEBLOODHAND_HOME`; FreeHand gets `BENCH_MODEL_KEY` and `--api-base` / `--api-key-env`. ChatGPT sign-in tokens are never sent to a custom base URL by FreeHand, so the API-key path is the existing config that can reach a local mock.
3. The mock speaks the Responses SSE stream both clients already parse. The one-shot script returns one assistant message. The agent script returns four bash calls (`ls`, `cat notes.txt`, `grep needle notes.txt`, `wc -l notes.txt`) and then a final message. Both tools execute those commands for real.
4. Wall times, time-to-ready, and time-to-first-printed-token come from the harness clock. Peak RSS and CPU user+sys come from `/usr/bin/time -v` on Linux and `/usr/bin/time -l` on macOS.
5. Time-to-ready is process start until the mock logs the first `/responses` POST. Time-to-first-token is process start until `BENCH_TOKEN_START` appears on stdout or stderr.

## Limits

- The mock adds a fixed 50 ms before the first SSE event and 10 ms between later events. That delay is identical for both tools; it is not a measurement of a real model.
- Traffic stays on loopback HTTP. Real runs would add TLS, DNS, and internet latency, and Blood would pay for spawning `curl`.
- This VM is noisy: shared CPU, a hypervisor, and whatever else the host is doing. Treat small gaps as noise.
- freebloodhand is a prototype of the CLI core. Python FreeHand does more work on each run: richer session setup, a larger prompt, cost accounting, snapshots hooks, and a rendered headless UI. A faster prototype is not a faster full product.
- Python startup includes importing FreeHand and its dependencies. Blood starts a native binary.
- Blood waits for the full streamed reply, then prints the final answer. Its one-shot time-to-first-printed-token therefore includes the whole mock stream. FreeHand `-p` also prints the finished reply (activity on stderr, summary on stdout), and it spends extra time on session setup before the first request.
- `/usr/bin/time` peak RSS is the measured process. Blood also spawns `curl` for each model call; that child's RSS is not added in.
- Install size compares a single native binary with a Python venv. They are different packaging shapes.
- FreeHand is pointed at the mock with an API key because a ChatGPT sign-in is refused for a non-official `api_base`. Blood is pointed at the mock with a fake ChatGPT-style `auth.json`, which is the only credential path the prototype has. Both still send `Authorization: Bearer …` to the same mock.

## Feature coverage

| Feature | Python FreeHand | freebloodhand (Blood prototype) |
|---|---|---|
| ChatGPT subscription sign-in | yes | yes (`login`, refresh, `status`, `logout`) |
| OpenAI API key | yes | no |
| Anthropic / Claude API key | yes | no |
| OpenAI-compatible Chat Completions / gateways | yes | no |
| GitHub Copilot | experimental | no |
| Amazon Bedrock, Azure, Vertex | yes | no |
| Responses API streaming | yes, live UI updates | yes at the HTTP layer; the CLI prints the answer after the full reply |
| Agent loop with one bash tool | yes | yes |
| Model-editable transcript | yes | yes |
| One-shot `-p` | yes | yes |
| Interactive terminal UI | rich TUI (prompt_toolkit, Markdown, history, slash commands) | plain `>` line reader |
| Web UI (`freehand web`) | yes | no |
| Desktop app | yes (Electron, beta) | no |
| MCP client | yes (`freehand mcp`) | no |
| ACP for editors | yes | no |
| Sessions: list, resume, continue, fork, export | yes | writes a session transcript; no resume/list/export commands |
| Snapshots / per-turn undo | yes | no |
| Images / paste | yes | no |
| Skills and project AGENTS.md | yes | no |
| Cost and context meter | yes | no |
| Auto-update | yes | no |
| Windows support | preview | not a target of this prototype |
| HTTPS stack | Python TLS | system `curl` (Blood TLS package unused) |

## Rerun on a Mac (Apple Silicon)

Prerequisites: Apple command-line tools (`xcode-select --install`), `python3`, `git`, `curl`, `bash`. Optional: `hyperfine` (`brew install hyperfine`). `/usr/bin/time` is already on macOS.

```sh
git clone https://github.com/kennyone80/freebloodhand.git
cd freebloodhand
git checkout cursor/bench-blood-vs-freehand-3478
./bench/run.sh
```

From an existing checkout of this branch:

```sh
./bench/run.sh
```

The script installs Blood 0.0.22 if needed, builds `./freebloodhand`, clones the owner's FreeHand fork as a reference, runs the measurements, and rewrites `bench/RESULTS.md`.

