"""Scripted walk -> a session folder in the same format as a live recording (no browser needed).

  python -m proxyworld.walk proxyworld/scenes/living_room.dsl "P0.5 W1.5 L50 R100 L50 W1 P2" --export

Script tokens: W/S/A/D = forward/back/strafe for N seconds, L/R = turn N degrees, U/J = look up/down
N degrees, P = pause N seconds, X = run modifier, '+' combines (W+L2 = walk while turning for 2 s).
Writes <runs>/<scene>/<time>-walk/{scene.dsl, meta.json, traj.jsonl}; --export also runs export.py on it.
For batch data on the GPU nodes: loop this over (scene, script) pairs.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .camera import intrinsics
from .player import Player, parse_script
from .scene import Scene

HERE = Path(__file__).resolve().parent


def walk(scene_path, script, fps=30.0, runs=HERE / "runs", t0=0.0, hfov=75.0, res="832x480", eye=1.6):
    scene = Scene.load(scene_path)
    player = Player(scene, eye=eye)
    W, H = map(int, res.lower().split("x"))
    out = Path(runs) / scene.name / (time.strftime("%Y%m%d-%H%M%S") + "-walk")
    out.mkdir(parents=True, exist_ok=True)
    (out / "scene.dsl").write_text("\n".join(scene.lines) + "\n")
    (out / "meta.json").write_text(json.dumps({"scene_file": str(scene_path), "script": script, "fps": fps, "W": W, "H": H,
                                               "hfov": hfov, "eye": eye, "radius": player.radius,
                                               "K": intrinsics(W, H, hfov), "started": time.strftime("%F %T")}, indent=1))
    with open(out / "traj.jsonl", "w") as f:
        for i, acts in enumerate(parse_script(script, fps)):
            t = t0 + i / fps
            act = player.step(acts, 0.0, 0.0, 1.0 / fps, t)
            f.write(json.dumps({"i": i, "t": round(t, 4), "pose": player.pose.as_list(), "keys": sorted(acts), **act}) + "\n")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene")
    ap.add_argument("script")
    ap.add_argument("--fps", type=float, default=30.0, help="simulation tick rate (export resamples)")
    ap.add_argument("--t0", type=float, default=0.0, help="world time at the first tick (moving things)")
    ap.add_argument("--runs", default=str(HERE / "runs"))
    ap.add_argument("--export", action="store_true", help="also render the video-model inputs (export.py defaults)")
    a = ap.parse_args()
    out = walk(a.scene, a.script, a.fps, a.runs, a.t0)
    print(f"[walk] {out}")
    if a.export:
        from .export import export
        export(out, wan=True)


if __name__ == "__main__":
    main()
