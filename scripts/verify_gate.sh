#!/usr/bin/env bash
# Deterministic verification gate for TODO / loop ticks.
# Exit non-zero on failure. No LLM logic.
#
# Usage (from repo root):
#   bash scripts/verify_gate.sh
#   VERIFY_INTEGRATION=1 bash scripts/verify_gate.sh
#   FORCE_ISOLATION=1 bash scripts/verify_gate.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

run_unit() {
  echo "==> pytest -q (unit; integration excluded by pyproject addopts)"
  pytest -q
}

run_integration() {
  echo "==> pytest -m integration -q"
  pytest -m integration -q
}

# Paths under market/analytics that appear in git status / diff (or forced).
isolation_paths_touched() {
  if [[ "${FORCE_ISOLATION:-}" == "1" ]]; then
    return 0
  fi
  local paths
  paths="$(
    {
      git status --porcelain -u 2>/dev/null || true
      git diff --name-only HEAD 2>/dev/null || true
      git diff --cached --name-only 2>/dev/null || true
    } | awk '{print $NF}' | grep -E 'src/pis/agents/(market|analytics)/' || true
  )"
  [[ -n "${paths}" ]]
}

# Fail if forbidden LLM/SDK imports appear under market or analytics trees.
run_isolation() {
  echo "==> agent isolation (market/analytics must not import LLM SDKs)"
  local forbidden
  forbidden="$(
    rg -n --glob '*.py' \
      -e '^\s*(import|from)\s+(langchain|langchain_[a-z0-9_]+|openai|anthropic|litellm)\b' \
      src/pis/agents/market src/pis/agents/analytics \
      2>/dev/null || true
  )"
  if [[ -n "${forbidden}" ]]; then
    echo "Isolation check FAILED — forbidden imports:" >&2
    echo "${forbidden}" >&2
    return 1
  fi
  echo "Isolation check OK"
}

run_unit

if [[ "${VERIFY_INTEGRATION:-}" == "1" ]]; then
  run_integration
fi

if isolation_paths_touched; then
  run_isolation
fi

echo "==> verify_gate OK"
