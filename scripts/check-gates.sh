#!/usr/bin/env bash
# Reproducible local gate for pyprove.
# Base mode is hermetic: no real proof backend is downloaded or exercised.
# --real-backends additionally checks the pinned development tools and runs
# the real smoke test and backend corpus (never used by production installs).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

export PYTHONDONTWRITEBYTECODE=1
export PYTHONHASHSEED=0
export TZ=UTC
export LC_ALL=C.UTF-8
export PYTHONWARNINGS=error

usage() {
  cat <<'EOF'
Usage: scripts/check-gates.sh [--real-backends]

Runs the local gate:
  uv sync --locked and exact pinned ruff/ty version checks
  ruff format --check, ruff check --no-fix, ty check --error-on-warning
  pytest suite and benchmark contract test
  verification artifact script
  wheel/sdist build
  production-install isolation check

With --real-backends, also checks pinned development tool versions and runs
scripts/run_real_backends.py and scripts/run_backend_corpus.py --real.
EOF
}

real_backends=0
case "${1:-}" in
  "")
    ;;
  --real-backends)
    real_backends=1
    ;;
  -h|--help)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
if [ "$#" -gt 1 ]; then
  usage >&2
  exit 2
fi

step() {
  printf '\n== %s ==\n' "$1"
}

if ! command -v uv >/dev/null 2>&1; then
  echo "check-gates: uv is missing" >&2
  exit 2
fi
if [ ! -f uv.lock ]; then
  echo "check-gates: uv.lock is missing" >&2
  exit 2
fi

step "uv sync --locked"
if ! uv sync --locked; then
  echo "check-gates: uv sync --locked failed" >&2
  exit 2
fi

step "pinned tool versions"
if ! ruff_version="$(uv run --frozen ruff --version 2>/dev/null)"; then
  echo "check-gates: pinned ruff is unavailable" >&2
  exit 2
fi
if [ "$ruff_version" != "ruff 0.17.8" ]; then
  echo "check-gates: expected ruff 0.17.8, got $ruff_version" >&2
  exit 2
fi
if ! ty_version="$(uv run --frozen ty --version 2>/dev/null)"; then
  echo "check-gates: pinned ty is unavailable" >&2
  exit 2
fi
case "$ty_version" in
  "ty 1.5.0"|"ty 1.5.0 "*) ;;
  *)
    echo "check-gates: expected ty 1.5.0, got $ty_version" >&2
    exit 2
    ;;
esac
printf 'ruff: %s\nty: %s\n' "$ruff_version" "$ty_version"

step "ruff format --check"
uv run --frozen ruff format --check .

step "ruff check"
uv run --frozen ruff check --no-fix .

step "ty check"
uv run --frozen ty check --error-on-warning .

step "pytest"
uv run --frozen pytest -q

step "benchmark contract test"
uv run --frozen pytest benchmarks/test_benchmark_contract.py -q

step "verification artifacts"
uv run --frozen python scripts/run_verification.py

step "build"
rm -rf dist
uv build

step "production install isolation"
uv run --frozen python scripts/check_production_install.py --dist dist

if [ "$real_backends" = "1" ]; then
  step "pinned dev backend check"
  scripts/install-dev-backends.sh --check

  step "real backend smoke test"
  PYTHONWARNINGS=default uv run --frozen python scripts/run_real_backends.py

  step "real backend corpus"
  PYTHONWARNINGS=default uv run --frozen python scripts/run_backend_corpus.py --real --max-wall-seconds 1800
fi

printf '\nall gates passed\n'
