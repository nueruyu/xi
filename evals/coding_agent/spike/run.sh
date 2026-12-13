#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
uv run --no-project --python 3.12 \
  --with harbor==0.28.0 --with ./packages/xi-sandbox \
  python -m evals.coding_agent.spike.run "$@"
