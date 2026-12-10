"""Recorded session -> inputs for the video model (headless, on the GPU node).

  python -m proxyworld.export runs/<scene>/<time> [--fps 16] [--res 832x480] [--wan]

writes runs/<scene>/<time>/export/:
  proxy_rgb.mp4     flat-shaded proxy frames
  proxy_depth.mp4   depth visualization (turbo, near = red)
  proxy_seg.mp4     group ids, colored
  depth.npy         float16 [N,H,W] z-depth in meters (0 = nothing hit)
  seg.npy           uint16  [N,H,W] group ids (names in scene.json "groups")
  cams.json         fps, W, H, K, and per frame: t, pose [x,eye,z,yaw,pitch], c2w (4x4, OpenCV camera,
                    world x east / y down / z north)
  actions.jsonl     per frame: keys held + camera motion since the previous frame
  scene.json        the parsed scene
The trajectory is resampled by time from the live tick rate to --fps, and moving objects are
rendered at the same world time the user saw them.  --wan trims to 4n+1 frames (Wan2.x VAE).
Recordings of the app (meta mode "world": objects changed by the LLM-written logic) are replayed from the
per-tick object updates in traj.jsonl; there cams.json frames also carry fov and K (the logic may zoom).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from .camera import Pose, c2w_opencv, intrinsics
from .render import Renderer
from .scene import Scene


def load_traj(path: Path):
    recs = []
    for line in open(path):
        r = json.loads(line)
        if "event" not in r:
            recs.append(r)
    return recs


def resample(recs, fps):
    """Linear interpolation of pose by time (yaw unwrapped); keys from the latest tick."""
    t = np.array([r["t"] for r in recs], dtype=np.float64)
    P = np.array([r["pose"] for r in recs], dtype=np.float64)          # x, eye, z, yaw, pitch
    P[:, 3] = np.degrees(np.unwrap(np.radians(P[:, 3])))
    T = np.arange(t[0], t[-1] + 1e-9, 1.0 / fps)
    out = np.stack([np.interp(T, t, P[:, k]) for k in range(5)], 1)
    j = np.clip(np.searchsorted(t, T, side="right") - 1, 0, len(recs) - 1)
    keys = [recs[i]["keys"] for i in j]
    return T, out, keys, j


def export(run_dir, fps=16.0, res="832x480", hfov=None, device=None, wan=False, max_frames=None):
    import imageio_ffmpeg

    run = Path(run_dir)
    meta = json.loads((run / "meta.json").read_text())
    scene = Scene.load(run / "scene.dsl")
    W, H = map(int, res.lower().split("x"))
    hfov = hfov or meta.get("hfov", 75.0)
    recs = load_traj(run / "traj.jsonl")
    T, P, keys, J = resample(recs, fps)
    n = len(T) if max_frames is None else min(len(T), max_frames)
    if wan:
        n = ((n - 1) // 4) * 4 + 1
    T, P, keys, J = T[:n], P[:n], keys[:n], J[:n]
    world = meta.get("mode") == "world"
    if world:                      # replay the objects the logic changed, tick by tick
        from .runtime import Mirror
        mirror = Mirror()
        for ln in (run / "scene.dsl").read_text().splitlines():
            mirror.scene_line(ln)
        mirror.set_all(recs[0].get("objs", []))
        applied = 0
    out_dir = run / "export"
    out_dir.mkdir(exist_ok=True)

    R = Renderer(mirror if world else scene, device)
    writers = {}
    for name in ("rgb", "depth", "seg"):
        w = imageio_ffmpeg.write_frames(str(out_dir / f"proxy_{name}.mp4"), (W, H), fps=fps, codec="libx264",
                                        quality=None, output_params=["-crf", "18"], macro_block_size=8)
        w.send(None)
        writers[name] = w
    depth = np.lib.format.open_memmap(out_dir / "depth.npy", mode="w+", dtype=np.float16, shape=(n, H, W))
    seg = np.lib.format.open_memmap(out_dir / "seg.npy", mode="w+", dtype=np.uint16, shape=(n, H, W))
    K = intrinsics(W, H, hfov)
    frames, actions = [], []
    for i in range(n):
        x, eye, z, yaw, pitch = P[i]
        pose = Pose(x, z, (yaw + 180) % 360 - 180, pitch, eye)
        fov, ev = hfov, {}
        if world:
            pressed, click = set(recs[0].get("pressed", [])) if i == 0 else set(), bool(i == 0 and recs[0].get("click"))
            while applied < J[i]:
                applied += 1
                rr = recs[applied]
                mirror.apply(rr.get("upd", []), rr.get("del", []))
                pressed |= set(rr.get("pressed", []))
                click = click or bool(rr.get("click"))
            fov = recs[J[i]].get("fov", hfov)
            ev = {"pressed": sorted(pressed), "click": click}     # key-downs / clicks since the previous frame
        o = R.render(pose, float(T[i]), W, H, fov)
        writers["rgb"].send(o["rgb"].cpu().numpy().tobytes())
        writers["depth"].send(R.colorize(o, "depth").cpu().numpy().tobytes())
        writers["seg"].send(R.colorize(o, "seg").cpu().numpy().tobytes())
        depth[i] = o["depth"].half().cpu().numpy()
        seg[i] = o["seg"].cpu().numpy().astype(np.uint16)
        frames.append({"i": i, "t": round(float(T[i]), 4), "pose": pose.as_list(), "c2w": c2w_opencv(pose)})
        if world:
            frames[-1].update(fov=fov, K=intrinsics(W, H, fov))
        prev = P[i - 1] if i else P[i]
        dyaw = (P[i][3] - prev[3])
        actions.append({"i": i, "keys": keys[i], **ev, "dx": round(x - prev[0], 5), "dz": round(z - prev[2], 5),
                        "dyaw": round(dyaw, 4), "dpitch": round(pitch - prev[4], 4)})
    for w in writers.values():
        w.close()
    depth.flush()
    seg.flush()
    (out_dir / "cams.json").write_text(json.dumps({"fps": fps, "W": W, "H": H, "hfov": hfov, "K": K,
                                                   "convention": "c2w: OpenCV camera (x right, y down, z fwd); "
                                                                 "world x east, y down, z north (meters)",
                                                   "frames": frames}))
    with open(out_dir / "actions.jsonl", "w") as f:
        for a in actions:
            f.write(json.dumps(a) + "\n")
    sj = scene.to_json()
    if world:
        sj["groups"] = mirror.header.gids          # includes objects the logic added
        sj["note"] = "objects move per frame (LLM logic); prims here are the scene as written"
    (out_dir / "scene.json").write_text(json.dumps(sj))
    print(f"[export] {n} frames @ {fps} fps, {W}x{H} -> {out_dir}")
    return out_dir


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--fps", type=float, default=16.0)
    ap.add_argument("--res", default="832x480")
    ap.add_argument("--hfov", type=float, default=None, help="default: the live session's")
    ap.add_argument("--device", default=None)
    ap.add_argument("--wan", action="store_true", help="trim to 4n+1 frames")
    ap.add_argument("--max-frames", type=int, default=None)
    a = ap.parse_args()
    export(a.run_dir, a.fps, a.res, a.hfov, a.device, a.wan, a.max_frames)


if __name__ == "__main__":
    main()
