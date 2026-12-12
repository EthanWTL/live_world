#!/usr/bin/env bash
# All file arguments are relative to the repository root.
set -euo pipefail
cd "$(dirname "$0")/.."

cmd=${1:-app}
if (( $# )); then shift; fi
case "$cmd" in
  -h|--help|help)
    cat <<'HELP'
Usage: ./proxyworld/run.sh [command] [options]

  demo       Explore the bundled bakery, no API call to open it
  app        Start the browser app and enter a prompt (default)
  eden       Start the app with EdenLive video
  worldgen   Generate a saved world from the command line

Other modules: export, server, gen, walk, bench, worldbench.
Use <command> --help to see its options. Set PROXYWORLD_PY for the app,
EDEN_PY for the worker and EDEN_MODEL_ROOT for the EdenLive weights.
HELP
    exit 0 ;;
  demo) set -- --world examples/bakery --res 640x352 "$@"; cmd=app ;;
  eden) set -- --refiner eden "$@"; cmd=app ;;
  -*) set -- "$cmd" "$@"; cmd=app ;;
esac

# Prefer an explicit override or the repo venv. Preserve the existing cluster
# setup when launched from Miniforge base, without assuming a user's home path.
py=${PROXYWORLD_PY:-}
if [[ -z "$py" ]]; then
  if [[ -x .venv/bin/python ]]; then
    py="$PWD/.venv/bin/python"
  elif [[ ${CONDA_DEFAULT_ENV:-} == base && -x "${CONDA_PREFIX:-}/envs/behavior/bin/python" ]]; then
    py="$CONDA_PREFIX/envs/behavior/bin/python"
  else
    py=$(command -v python || command -v python3 || true)
  fi
fi
if [[ -z "$py" ]] || ! command -v "$py" >/dev/null; then
  echo "Set PROXYWORLD_PY to a Python 3.10 interpreter with requirements.txt installed." >&2
  exit 1
fi
if [[ -z ${EDEN_PY:-} ]]; then
  if [[ -x .venv-eden/bin/python ]]; then
    export EDEN_PY="$PWD/.venv-eden/bin/python"
  elif [[ -n ${CONDA_EXE:-} && -x "${CONDA_EXE%/bin/conda}/envs/edenlive/bin/python" ]]; then
    export EDEN_PY="${CONDA_EXE%/bin/conda}/envs/edenlive/bin/python"
  fi
fi

exec "$py" -m "proxyworld.$cmd" "$@"
