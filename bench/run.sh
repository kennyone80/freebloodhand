#!/usr/bin/env bash
# One-command benchmark: Blood freebloodhand vs the owner's Python FreeHand fork.
# Works on Linux and macOS Apple Silicon. Never uses a real OpenAI/ChatGPT account.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BENCH="$ROOT/bench"
CACHE="$BENCH/.cache"
FREEHAND_URL="${FREEHAND_URL:-https://github.com/kennyone80/FreeHand.git}"
FREEHAND_SRC="${FREEHAND_SRC:-$CACHE/FreeHand}"
FREEHAND_VENV="${FREEHAND_VENV:-$CACHE/freehand-venv}"
BLOOD_VERSION="${BLOOD_VERSION:-0.0.22}"

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "missing prerequisite: $1" >&2
    exit 1
  fi
}

echo "== prerequisites =="
need python3
need curl
need bash
need git
need clang

if [[ ! -x /usr/bin/time ]]; then
  echo "need /usr/bin/time (Linux: sudo apt-get install time; macOS already ships it)" >&2
  exit 1
fi

OS="$(uname -s)"
ARCH="$(uname -m)"
echo "OS=$OS ARCH=$ARCH"

if [[ "$OS" == "Linux" ]]; then
  time_probe="$(mktemp)"
  if ! /usr/bin/time -v -o "$time_probe" true >/dev/null 2>&1; then
    rm -f "$time_probe"
    echo "Linux /usr/bin/time does not support -v; install GNU time" >&2
    exit 1
  fi
  rm -f "$time_probe"
fi

export PATH="${HOME}/.blood/bin:${PATH}"
if ! command -v blood >/dev/null 2>&1; then
  echo "== installing Blood ${BLOOD_VERSION} =="
  tmp="$(mktemp -d)"
  curl -fsSL "https://github.com/anomalyco/blood/raw/v${BLOOD_VERSION}/tools/install/install.sh" -o "$tmp/install.sh"
  sh "$tmp/install.sh" --version "$BLOOD_VERSION"
  rm -rf "$tmp"
  export PATH="${HOME}/.blood/bin:${PATH}"
fi
echo "blood: $(blood --version)"

echo "== building freebloodhand =="
cd "$ROOT"
blood build
BLOOD_BIN="$ROOT/freebloodhand"
if [[ ! -x "$BLOOD_BIN" ]]; then
  echo "blood build did not produce $BLOOD_BIN" >&2
  exit 1
fi

mkdir -p "$CACHE"
if [[ ! -d "$FREEHAND_SRC/.git" ]]; then
  echo "== cloning FreeHand reference (unmodified) =="
  git clone --depth 1 "$FREEHAND_URL" "$FREEHAND_SRC"
else
  echo "== using existing FreeHand clone at $FREEHAND_SRC (not modified) =="
fi
echo "FreeHand commit: $(git -C "$FREEHAND_SRC" rev-parse HEAD)"

if [[ ! -x "$FREEHAND_VENV/bin/freehand" ]]; then
  echo "== installing FreeHand into a venv =="
  python3 -m venv "$FREEHAND_VENV"
  "$FREEHAND_VENV/bin/pip" install -q --upgrade pip
  "$FREEHAND_VENV/bin/pip" install -q "$FREEHAND_SRC"
fi
echo "freehand: $("$FREEHAND_VENV/bin/freehand" --version)"

if command -v hyperfine >/dev/null 2>&1; then
  echo "hyperfine: $(hyperfine --version)"
else
  echo "hyperfine: not installed (wall times will use the Python harness only)"
fi

echo "== running measurements =="
export BLOOD_BIN FREEHAND_SRC FREEHAND_VENV
export FREEHAND_BIN="$FREEHAND_VENV/bin/freehand"
python3 "$BENCH/run_bench.py"

echo
echo "Wrote $BENCH/RESULTS.md"
