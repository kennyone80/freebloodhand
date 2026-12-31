# Benchmark: freebloodhand vs Python FreeHand

This folder compares the Blood prototype in this repository with the owner's Python FreeHand fork
([kennyone80/FreeHand](https://github.com/kennyone80/FreeHand)). The FreeHand clone is a reference only.
The benchmark never edits it, and it never uses a real OpenAI or ChatGPT account.

## Prerequisites

- Linux, or macOS on Apple Silicon
- `python3` 3.10 or newer, with the `venv` module
- `git`, `curl`, `bash`, and Clang (Blood 0.0.22 needs Clang 16+ on Linux)
- `/usr/bin/time` (`sudo apt-get install time` on Debian/Ubuntu; already present on macOS)
- Network access to clone FreeHand and, if needed, to install Blood 0.0.22
- Optional: `hyperfine` for a wall-clock cross-check (`brew install hyperfine` on a Mac)

On a Mac, install Apple's command-line tools first: `xcode-select --install`.

## One command

```sh
./bench/run.sh
```

The script installs Blood 0.0.22 if it is missing, builds `./freebloodhand`, clones FreeHand into
`bench/.cache/FreeHand`, installs that clone into `bench/.cache/freehand-venv`, starts the local mock,
runs the measurements, and writes `bench/RESULTS.md`.

## What is measured

Both tools talk to `bench/mock_server.py` on loopback. The mock waits 50 ms before the first SSE event
and 10 ms between later events. Those delays are configurable with `MOCK_FIRST_TOKEN_MS` and `MOCK_CHUNK_MS`.

- startup: `--help` (and FreeHand `--version`)
- time to ready for a one-shot run (first request reaches the mock)
- time to first printed token on a one-shot prompt
- peak RSS and CPU user+sys (`/usr/bin/time -v` on Linux, `/usr/bin/time -l` on macOS)
- binary / venv size
- wall time of a scripted agent task with four bash calls, then a final answer

See `RESULTS.md` for the method, the limits, and the numbers from the last run.
