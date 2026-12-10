"""proxyworld server: real-time first-person I/O for a proxy scene, run on the GPU node.

  browser ──keys/mouse (WebSocket)──► walker + collision ──► GPU proxy render (rgb/depth/seg/normal)
     ▲                                                           ├─► JPEG on GPU ──► browser   (live)
     │                                                           ├─► refiner slot (video model) ──► 2nd stream
     └──────────── frames + pose ◄───────────────────────────────┘─► recorder ──► export.py (video-model inputs)

The scene file is watched (--watch): whoever writes it (a person, or the LLM later,
line by line) changes the world live.  Run from live_world/:

  python -m proxyworld.server --scene proxyworld/scenes/living_room.dsl --watch

and open the printed URL (VSCode forwards the port; or ssh -L PORT:localhost:PORT).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import struct
import subprocess
import sys
import time
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import torch
from torchvision.io import encode_jpeg
from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Response

from . import refiner as refiners
from .camera import c2w_opencv, intrinsics
from .player import KEYMAP, Player
from .render import Renderer
from .scene import Scene

HERE = Path(__file__).resolve().parent
VIEWS = ("rgb", "depth", "seg", "normal")
MAX_INFLIGHT = 2          # frames sent but not yet drawn by the client; beyond this, frames are skipped


def http(status: int, body: bytes, ctype: str) -> Response:
    return Response(status, HTTPStatus(status).phrase,
                    Headers([("Content-Type", ctype), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")]),
                    body)


class Recorder:
    """runs/<scene>/<time>/ : scene.dsl (exact lines rendered), meta.json, traj.jsonl (one line per tick)."""

    def __init__(self, app, sess):
        self.dir = app.runs / app.scene.name / time.strftime("%Y%m%d-%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "scene.dsl").write_text("\n".join(app.scene.lines) + "\n")
        meta = {"scene_file": str(app.scene_path), "fps": app.a.fps, "W": app.W, "H": app.H, "hfov": app.a.hfov,
                "eye": sess.player.eye, "radius": sess.player.radius, "started": time.strftime("%F %T"),
                "K": intrinsics(app.W, app.H, app.a.hfov), "camera_convention": "see proxyworld/camera.py"}
        (self.dir / "meta.json").write_text(json.dumps(meta, indent=1))
        self.f = open(self.dir / "traj.jsonl", "w")
        self.n = 0

    def write(self, rec: dict):
        self.f.write(json.dumps(rec) + "\n")
        self.n += 1

    def note(self, **kw):
        self.f.write(json.dumps({"event": kw}) + "\n")

    def close(self):
        self.f.close()


class Session:
    def __init__(self, app: "App", ws):
        self.app, self.ws = app, ws
        self.player = Player(app.scene, eye=app.a.eye)
        self.actions: set = set()
        self.mdx = self.mdy = 0.0
        self.view = "rgb"
        self.inflight = {"proxy": 0, "refined": 0}
        self.last_ts = 0.0
        self.idx = 0
        self.rec: Recorder | None = None
        self.refiner = refiners.make(app.a.refiner)
        self.timing = [0.0, 0.0, 0]          # render ms, encode ms, count (since last stats)

    async def send_json(self, obj):
        await self.ws.send(json.dumps(obj))

    async def send_frame(self, stream: str, img: torch.Tensor, hdr: dict):
        t0 = time.perf_counter()
        jpg = encode_jpeg(img.permute(2, 0, 1).contiguous(), quality=self.app.a.jpeg).cpu().numpy().tobytes()
        self.timing[1] += (time.perf_counter() - t0) * 1000
        h = json.dumps(hdr).encode()
        self.inflight[stream] += 1
        await self.ws.send(struct.pack("<I", len(h)) + h + jpg)

    def on_scene(self, scene):
        had_start = self.player.scene.start is not None
        self.player.scene = scene
        if not had_start and scene.start is not None:      # scene being written live: jump to its spawn once it exists
            self.player.reset()
        p = self.player.pose
        p.x, p.z = self.player.resolve(p.x, p.z, self.app.world_t())
        if self.rec:
            self.rec.note(scene_changed=True, lines=len(scene.lines))
        asyncio.create_task(self.send_json({"t": "scene", "scene": scene.to_json()}))

    async def set_rec(self, on: bool):
        if on and not self.rec:
            self.rec = Recorder(self.app, self)
            await self.send_json({"t": "rec", "on": True, "dir": str(self.rec.dir)})
        elif not on and self.rec:
            rec, self.rec = self.rec, None
            rec.close()
            msg = {"t": "rec", "on": False, "dir": str(rec.dir), "ticks": rec.n}
            if self.app.a.export_on_stop and rec.n > 1:
                log = open(rec.dir / "export.log", "w")
                subprocess.Popen([sys.executable, "-m", "proxyworld.export", str(rec.dir)],
                                 cwd=str(HERE.parent), stdout=log, stderr=subprocess.STDOUT)
                msg["export"] = str(rec.dir / "export")
            await self.send_json(msg)

    async def recv_loop(self):
        async for msg in self.ws:
            if isinstance(msg, bytes):
                continue
            try:
                m = json.loads(msg)
            except ValueError:
                continue
            t = m.get("t")
            if t == "in":
                self.actions = {KEYMAP[k] for k in m.get("k", []) if k in KEYMAP}
                self.mdx += float(m.get("dx", 0))
                self.mdy += float(m.get("dy", 0))
                self.last_ts = m.get("ts", 0)
            elif t == "ack":
                s = m.get("s", "proxy")
                self.inflight[s] = max(0, self.inflight.get(s, 0) - 1)
            elif t == "view" and m.get("v") in VIEWS:
                self.view = m["v"]
            elif t == "rec":
                await self.set_rec(bool(m.get("on")))
            elif t == "reset":
                self.player.reset()

    async def tick_loop(self):
        a, app = self.app.a, self.app
        dt = 1.0 / a.fps
        loop = asyncio.get_running_loop()
        nxt = loop.time()
        last_stats = time.time()
        while True:
            t = app.world_t()
            act = self.player.step(self.actions, self.mdx, self.mdy, dt, t)
            self.mdx = self.mdy = 0.0
            pose = self.player.pose
            t0 = time.perf_counter()
            out = app.renderer.render(pose, t, app.W, app.H, a.hfov)
            torch.cuda.synchronize() if out["rgb"].is_cuda else None
            self.timing[0] += (time.perf_counter() - t0) * 1000
            self.timing[2] += 1
            if self.rec:
                self.rec.write({"i": self.idx, "t": round(t, 4), "pose": pose.as_list(),
                                "keys": sorted(self.actions), **act})
            self.refiner.push(self.idx, out, {"t": t, "pose": pose.as_list(), "c2w": c2w_opencv(pose),
                                              "K": intrinsics(app.W, app.H, a.hfov)})
            if self.inflight["proxy"] < MAX_INFLIGHT:
                await self.send_frame("proxy", app.renderer.colorize(out, self.view),
                                      {"s": "proxy", "f": self.idx, "ts": self.last_ts, "t": round(t, 3),
                                       "pose": pose.as_list(), "rec": bool(self.rec)})
            for fi, img in self.refiner.pop(self.idx):
                if self.inflight["refined"] < MAX_INFLIGHT:
                    await self.send_frame("refined", img, {"s": "refined", "f": fi, "lag": self.idx - fi})
            if time.time() - last_stats > 1.0:
                n = max(1, self.timing[2])
                await self.send_json({"t": "stats", "render_ms": round(self.timing[0] / n, 2),
                                      "encode_ms": round(self.timing[1] / n, 2), "tick_hz": round(n / (time.time() - last_stats), 1),
                                      "refiner": self.refiner.name, "ref_dropped": self.refiner.dropped,
                                      "warnings": len(app.scene.warnings)})
                self.timing = [0.0, 0.0, 0]
                last_stats = time.time()
            self.idx += 1
            nxt += dt
            delay = nxt - loop.time()
            if delay < -0.25:            # fell far behind (GPU busy?): drop the backlog instead of racing
                nxt = loop.time()
            await asyncio.sleep(max(0.0, delay))

    def close(self):
        if self.rec:
            self.rec.close()
        self.refiner.close()


class App:
    def __init__(self, a):
        self.a = a
        self.scene_path = Path(a.scene)
        self.scene = Scene.load(self.scene_path)
        self.mtime = self.scene_path.stat().st_mtime
        self.renderer = Renderer(self.scene, a.device)
        self.W, self.H = map(int, a.res.lower().split("x"))
        self.runs = Path(a.runs)
        self.token = a.token or secrets.token_urlsafe(9)
        self.sessions: set[Session] = set()
        self.t0 = time.monotonic()
        self.renderer.render(Player(self.scene).pose, 0.0, self.W, self.H, a.hfov)   # warm-up (CUDA init)

    def world_t(self):
        """One clock for the whole world: things keep moving whether anyone looks or not."""
        return time.monotonic() - self.t0

    def process_request(self, conn, req):
        u = urlparse(req.path)
        if parse_qs(u.query).get("token", [""])[0] != self.token:
            return http(403, b"missing or wrong token: use the URL the server printed\n", "text/plain")
        if u.path.endswith("/ws"):
            return None                                   # continue with the WebSocket handshake
        if u.path.endswith("/") or u.path.endswith("/index.html"):
            return http(200, (HERE / "client.html").read_bytes(), "text/html; charset=utf-8")
        return http(404, b"not found\n", "text/plain")

    async def handler(self, ws):
        sess = Session(self, ws)
        self.sessions.add(sess)
        print(f"[session] connected {ws.remote_address}", flush=True)
        try:
            await sess.send_json({"t": "hello", "scene": self.scene.to_json(),
                                  "cfg": {"W": self.W, "H": self.H, "fps": self.a.fps, "hfov": self.a.hfov,
                                          "device": str(self.renderer.device), "refiner": sess.refiner.name}})
            tasks = {asyncio.create_task(sess.recv_loop()), asyncio.create_task(sess.tick_loop())}
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for p in pending:
                p.cancel()
            for d in done:
                if d.exception() and not isinstance(d.exception(), ConnectionClosed):
                    print(f"[session] error: {d.exception()!r}", flush=True)
        finally:
            sess.close()
            self.sessions.discard(sess)
            print("[session] closed", flush=True)

    async def watch(self):
        while True:
            await asyncio.sleep(0.3)
            try:
                m = self.scene_path.stat().st_mtime
            except FileNotFoundError:
                continue
            if m == self.mtime:
                continue
            self.mtime = m
            try:
                sc = Scene.load(self.scene_path)
            except Exception as e:
                print(f"[scene] reload failed: {e!r}", flush=True)
                continue
            self.scene = sc
            self.renderer.set_scene(sc)
            print(f"[scene] reloaded: {len(sc.prims)} prims, {len(sc.warnings)} warnings", flush=True)
            for s in list(self.sessions):
                s.on_scene(sc)


async def amain(a):
    app = App(a)
    async with serve(app.handler, a.host, a.port, process_request=app.process_request, compression=None,
                     max_size=2 ** 20, write_limit=2 ** 22):
        url = f"http://{'127.0.0.1' if a.host in ('127.0.0.1', 'localhost', '0.0.0.0') else a.host}:{a.port}/?token={app.token}"
        print(f"[proxyworld] scene={app.scene_path} ({len(app.scene.prims)} prims) device={app.renderer.device} "
              f"res={app.W}x{app.H} fps={a.fps} refiner={a.refiner}", flush=True)
        print(f"[proxyworld] open {url}", flush=True)
        if a.watch:
            asyncio.create_task(app.watch())
        await asyncio.Future()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", default=str(HERE / "scenes" / "living_room.dsl"))
    ap.add_argument("--watch", action="store_true", help="reload the scene file when it changes")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--token", default=None, help="access token (default: random, printed)")
    ap.add_argument("--res", default="832x480", help="live render size (Wan2.x native: 832x480)")
    ap.add_argument("--fps", type=float, default=30.0, help="input/render tick rate")
    ap.add_argument("--hfov", type=float, default=75.0, help="horizontal field of view (deg)")
    ap.add_argument("--eye", type=float, default=1.6, help="camera height (m)")
    ap.add_argument("--jpeg", type=int, default=85, help="stream JPEG quality")
    ap.add_argument("--device", default=None, help="cuda / cuda:1 / cpu (default: cuda if available)")
    ap.add_argument("--refiner", default="none", help="none | echo[:chunk[:delay]] | module:fn[:chunk[:stride]]")
    ap.add_argument("--runs", default=str(HERE / "runs"), help="where recordings go")
    ap.add_argument("--export-on-stop", action="store_true", help="run export.py when a recording stops")
    a = ap.parse_args()
    try:
        asyncio.run(amain(a))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
