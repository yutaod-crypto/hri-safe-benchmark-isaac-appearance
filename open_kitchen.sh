#!/usr/bin/env bash
set -euo pipefail
SCENE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "${ISAAC_SIM_PYTHON:-python3}" "$SCENE_ROOT/launch.py" "$@"
