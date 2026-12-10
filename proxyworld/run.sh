#!/usr/bin/env bash
# proxyworld launcher, works from any directory:
#   proxyworld/run.sh app                                # the app: starts empty, type a prompt, the LLM writes scene + logic
#   proxyworld/run.sh app --world proxyworld/worlds/<dir>   # start with a saved world (no LLM call)
#   proxyworld/run.sh eden [app args]                    # the app + EdenLive 5B realistic video on GPU $EDEN_GPU (default 1)
#   proxyworld/run.sh hold                               # keep GPU $EDEN_GPU reserved (memory only) while it is unused
#   proxyworld/run.sh worldgen "a garage with a car" -o proxyworld/worlds/garage   # same pipeline without the UI
#   proxyworld/run.sh worldbench --models gpt-6-luna gpt-5.4-mini                  # harness bench: pass rate, time, cost
#   proxyworld/run.sh server --watch                     # round-1 viewer: fixed walking, scene file only
#   proxyworld/run.sh gen "a modern kitchen" -o proxyworld/scenes/kitchen.dsl
#   proxyworld/run.sh export proxyworld/runs/<scene>/<time> --wan
#   proxyworld/run.sh bench --models gpt-5.4-mini gpt-6-luna
#   proxyworld/run.sh walk proxyworld/scenes/living_room.dsl "W2 L90 W1" --export
# Python: the project miniforge3 'behavior' env (torch+cuda, torchvision nvjpeg, websockets, openai);
# the EdenLive worker runs in the 'edenlive' env (weights in /scratch/$USER/models/EdenLive).
# Override with PROXYWORLD_PY=/path/to/python.
set -euo pipefail
PY=${PROXYWORLD_PY:-/sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python}
EDEN_PY=/sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/edenlive/bin/python
export EDEN_GPU=${EDEN_GPU:-1}
HOLD_PID=/scratch/$USER/gpu${EDEN_GPU}_hold.pid
cd "$(dirname "$0")/.."
cmd=${1:?usage: run.sh app|eden|hold|worldgen|worldbench|export|server|gen|bench|walk [args]}
shift
hold() {   # reserve the GPU again once nothing of ours uses it (after the worker has freed it)
  sleep 3
  CUDA_VISIBLE_DEVICES=$EDEN_GPU nohup "$EDEN_PY" proxyworld/gpu_hold.py "$HOLD_PID" 2 > "/scratch/$USER/gpu${EDEN_GPU}_hold.log" 2>&1 &
  echo "holding GPU $EDEN_GPU (pid file $HOLD_PID)"
}
case "$cmd" in
  hold) hold ;;
  eden)
    if [ -s "$HOLD_PID" ]; then kill "$(cat "$HOLD_PID")" 2>/dev/null || true; rm -f "$HOLD_PID"; sleep 2; fi
    trap hold EXIT
    "$PY" -m proxyworld.app --refiner eden "$@" ;;
  *) exec "$PY" -m "proxyworld.$cmd" "$@" ;;
esac
