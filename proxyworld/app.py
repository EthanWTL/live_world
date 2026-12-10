"""proxyworld app: type a prompt, an LLM writes the world (scene + logic), the server runs it and streams it.

  python -m proxyworld.app [--port 8770] [--model gpt-6-luna] [--world proxyworld/worlds/<dir>]

The server starts empty and waits for a prompt from the page.  Then:

  prompt ──► worldgen (OpenAI, streamed) ──scene lines──► Mirror ──► GPU render ──► JPEG ──► browser (builds up live)
                        └──logic code──► dry_run (headless test) ──error──► model fixes it ──► ...
  keys / mouse ──► LogicProcess.tick: the model's update(w, inp, dt) in a sandboxed subprocess
               ──► object + camera changes ──► Mirror ──► render ──► browser   (+ refiner slot, recorder)

Everything world-specific (layout, how the player moves, what interactions do, what moves by itself) is written by
the model; this file only runs it.  One world at a time, shared by every open page.  Run from live_world/ and open
the printed URL (VSCode forwards the port; or ssh -L PORT:localhost:PORT).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import secrets
import struct
import subprocess
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import torch
from torchvision.io import encode_jpeg
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from . import refiner as refiners
from .camera import Pose, c2w_opencv, intrinsics, overview
from .render import Renderer
from .runtime import LogicProcess, Mirror
from .server import MAX_INFLIGHT, VIEWS, http
from .worldgen import DEFAULT_FALLBACK, DEFAULT_MODEL, WORLDS, Callbacks, WorldGen, make_world, new_world_dir, test_and_repair

HERE = Path(__file__).resolve().parent
BUSY = ("writing", "testing", "fixing")


class Client:
    """One open page. Messages go out through a queue so they stay in order."""

    def __init__(self, ws):
        self.ws = ws
        self.q: asyncio.Queue = asyncio.Queue()
        self.view = "rgb"
        self.inflight = {"proxy": 0, "refined": 0, "cover": 0}
        self.held: set = set()
        self.pressed: set = set()
        self.mdx = self.mdy = 0.0
        self.clicks = 0
        self.ts = 0.0

    def post(self, obj):
        self.q.put_nowait(json.dumps(obj))

    def post_frame(self, stream: str, hdr: dict, jpg: bytes):
        self.inflight[stream] += 1
        h = json.dumps(hdr).encode()
        self.q.put_nowait(struct.pack("<I", len(h)) + h + jpg)

    async def writer(self):
        try:
            while True:
                await self.ws.send(await self.q.get())
        except ConnectionClosed:
            pass


class Recorder:
    """runs/<world>/<time>/: prompt.txt scene.dsl logic.py meta.json traj.jsonl
    traj.jsonl: one line per tick {i, t, pose [x, y, z, yaw, pitch], fov, keys, pressed, click, upd?, del?};
    the first line also has objs (every object, wire format of runtime.py), so export.py can replay the world."""

    def __init__(self, app: "App"):
        name = app.dir.name if app.dir else "world"
        self.dir = Path(app.a.runs) / name / time.strftime("%Y%m%d-%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "prompt.txt").write_text(app.prompt + "\n")
        (self.dir / "scene.dsl").write_text(app.scene_text)
        (self.dir / "logic.py").write_text(app.code)
        meta = {"mode": "world", "prompt": app.prompt, "world_dir": str(app.dir), "fps": app.a.fps, "W": app.W,
                "H": app.H, "hfov": app.a.hfov, "K": intrinsics(app.W, app.H, app.a.hfov),
                "started": time.strftime("%F %T"), "camera_convention": "see proxyworld/camera.py"}
        (self.dir / "meta.json").write_text(json.dumps(meta, indent=1))
        self.f = open(self.dir / "traj.jsonl", "w")
        self.n = 0
        self.t = 0.0

    def write(self, rec: dict):
        self.f.write(json.dumps(rec) + "\n")
        self.n += 1

    def close(self):
        self.f.close()


class BuildCB(Callbacks):
    """worldgen callbacks for one build; ignored once a newer build or world has started."""

    def __init__(self, app: "App", wid: int):
        self.app, self.wid = app, wid

    def _live(self):
        return self.app.wid == self.wid

    def phase(self, name, detail=""):
        if self._live():
            self.app.set_phase(name, detail)

    def scene_line(self, line):
        if self._live():
            app = self.app
            ok = app.mirror.scene_line(line)
            app.scene_text += line + "\n"
            app.layout_dirty = True
            app.broadcast({"t": "scene", "line": line, "ok": ok})

    def logic_line(self, line):
        if self._live():
            self.app.code += line + "\n"
            self.app.broadcast({"t": "logic", "line": line})

    def logic_reset(self):
        if self._live():
            self.app.code = ""
            self.app.broadcast({"t": "logic_reset"})

    def restart(self):
        if self._live():
            app = self.app
            app.mirror.reset()
            app.scene_text = app.code = ""
            app.broadcast({"t": "world", "prompt": app.prompt, "dir": app.dir.name if app.dir else ""})


class App:
    def __init__(self, a):
        self.a = a
        if a.refiner.startswith("eden") and (a.res != "1280x704" or a.fps != 24):
            print(f"[app] --refiner eden: rendering at 1280x704, 24 fps (the model's frame size and rate; "
                  f"was {a.res} @ {a.fps})", flush=True)
            a.res, a.fps = "1280x704", 24.0
        self.W, self.H = map(int, a.res.lower().split("x"))
        self.token = a.token or secrets.token_urlsafe(9)
        self.mirror = Mirror()
        self.renderer = Renderer(self.mirror, a.device)
        self.renderer.render(Pose(1, 1, 0, 0, 1.6), 0.0, self.W, self.H, a.hfov)    # warm-up (CUDA init)
        self.clients: set[Client] = set()
        self.refiner = refiners.make(a.refiner, self)
        self.api = None                                 # one OpenAI client; a WorldGen per build/fix
        self.busy_gen: WorldGen | None = None
        self.task: asyncio.Task | None = None          # the running build / fix / load
        self.logic: LogicProcess | None = None
        self.rec: Recorder | None = None
        self.idx = 0
        self.wid = 0
        self.session_cost = 0.0
        self.timing = {"render": 0.0, "encode": 0.0, "logic": 0.0, "n": 0, "ln": 0}
        self.layout_dirty = False
        self.phase, self.detail = "empty", ""
        self.reset_world("", None)

    # ------------------------------------------------------------------ state
    def reset_world(self, prompt, d: Path | None):
        self.refiner.stop()
        self.wid += 1
        self.prompt, self.dir = prompt, d
        self.scene_text = self.code = self.help = self.hud = ""
        self.cam = None                    # [x, y, z, yaw, pitch, fov] once the logic runs
        self.setcam = None
        self.t_live = 0.0
        self.fixes = 0
        self.cost = 0.0
        self.mirror.reset()
        self.layout_dirty = True

    def set_phase(self, name, detail=""):
        self.phase, self.detail = name, str(detail)[:3000]
        short = self.detail.splitlines()[-1][:120] if self.detail else ""
        print(f"[app] {name}" + (f": {short}" if short else ""), flush=True)
        self.broadcast({"t": "phase", "phase": name, "detail": self.detail, "cost": self.world_cost()})

    def logpath(self):
        """stderr of the logic process (its tracebacks) goes next to a generated world, not into other folders."""
        return self.dir / "logic.log" if self.dir and WORLDS in self.dir.parents else None

    def world_cost(self):
        return round(self.cost + (self.busy_gen.cost if self.busy_gen else 0.0), 5)

    def add_cost(self, usd):
        self.cost += usd
        self.session_cost += usd

    def openai(self):
        """The one OpenAI client (also used by the refiner's look writer)."""
        if self.api is None:
            self.api = WorldGen(self.a.model, self.a.effort, self.a.fallback).client
        return self.api

    def frame_rgb(self):
        """The player's view right now as uint8 [H, W, 3] (numpy)."""
        pose, hfov, hide = self.view_pose(self.idx / self.a.fps)
        out = self.renderer.render(pose, self.idx / self.a.fps, self.W, self.H, hfov, hide=hide)
        return self.renderer.colorize(out, "rgb").cpu().numpy()

    def jpeg(self, rgb, quality=90) -> bytes:
        img = torch.from_numpy(rgb).permute(2, 0, 1).contiguous()
        return encode_jpeg(img, quality=quality).numpy().tobytes()

    def broadcast(self, obj):
        for c in self.clients:
            c.post(obj)

    def say(self, text):
        self.broadcast({"t": "say", "text": text})

    def worlds(self, n=30):
        out = []
        if WORLDS.exists():
            for d in sorted((p for p in WORLDS.iterdir() if (p / "logic.py").exists()), reverse=True)[:n]:
                ok, cost = None, None
                try:
                    g = json.loads((d / "gen.json").read_text())
                    ok, cost = g.get("ok"), g.get("cost_usd")
                except (OSError, ValueError):
                    pass
                prompt = (d / "prompt.txt").read_text().strip() if (d / "prompt.txt").exists() else d.name
                out.append({"dir": d.name, "prompt": prompt[:120], "ok": ok, "cost": cost})
        return out

    def hello(self):
        return {"t": "hello", "cfg": {"W": self.W, "H": self.H, "fps": self.a.fps, "hfov": self.a.hfov,
                                      "device": str(self.renderer.device), "refiner": self.refiner.name,
                                      "model": self.a.model},
                "refiner": self.refiner.status(),
                "phase": self.phase, "detail": self.detail, "prompt": self.prompt,
                "dir": self.dir.name if self.dir else "", "scene": self.scene_text, "logic": self.code,
                "help": self.help, "hud": self.hud, "cost": self.world_cost(), "session_cost": self.session_cost,
                "layout": self.mirror.layout(), "worlds": self.worlds()}

    # ------------------------------------------------------------------ build / fix / load
    def run_task(self, coro):
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = asyncio.create_task(self._guard(coro))

    async def _guard(self, coro):
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except Exception as e:
            traceback.print_exc()
            self.set_phase("failed", f"{type(e).__name__}: {e}")

    def new_gen(self):
        gen = WorldGen(self.a.model, self.a.effort, self.a.fallback, client=self.api)
        self.api = gen.client
        self.busy_gen = gen
        return gen

    def end_gen(self, gen, wid):
        self.session_cost += gen.cost
        if wid == self.wid:
            self.cost += gen.cost
        if self.busy_gen is gen:
            self.busy_gen = None

    async def build(self, prompt):
        self.stop_rec()
        d = new_world_dir(prompt)
        self.reset_world(prompt, d)
        wid = self.wid
        self.set_phase("writing", "scene")                 # the tick loop stops calling the old logic
        await self.stop_logic()
        self.broadcast({"t": "world", "prompt": prompt, "dir": d.name})
        gen = self.new_gen()
        try:
            r = await make_world(prompt, d, gen, BuildCB(self, wid), repairs=self.a.repairs)
        finally:
            self.end_gen(gen, wid)
        if wid != self.wid:
            return
        self.scene_text, self.code = r["scene"], r["code"]
        self.broadcast({"t": "worlds", "list": self.worlds()})
        if not r["ok"]:
            self.set_phase("failed", r["error"])
            return
        await self.go_live()

    async def fix(self, error, keep_cam=None):
        wid = self.wid
        self.set_phase("fixing", error)
        await self.stop_logic()
        gen = self.new_gen()
        try:
            ok, code, tests = await test_and_repair(gen, self.prompt, self.scene_text, self.code, self.dir,
                                                    BuildCB(self, wid), self.a.repairs, error=error,
                                                    log_path=self.logpath())
        finally:
            self.end_gen(gen, wid)
        if wid != self.wid:
            return
        self.code = code
        self._note_gen({"live_fix": {"error": error, "ok": ok, "tests": tests}})
        if ok:
            await self.go_live(keep_cam)
        else:
            self.set_phase("failed", tests[-1]["error"])

    def _note_gen(self, entry):
        try:
            p = self.dir / "gen.json"
            g = json.loads(p.read_text()) if p.exists() else {}
            g.setdefault("later", []).append(entry)
            g["cost_usd_total"] = self.cost
            p.write_text(json.dumps(g, indent=1))
        except (OSError, ValueError):
            pass

    async def load(self, d: Path):
        self.stop_rec()
        if WORLDS not in d.parents:                     # work on a copy: fixes rewrite logic.py
            nd = WORLDS / f"{time.strftime('%Y%m%d-%H%M%S')}-{d.name}"
            nd.mkdir(parents=True)
            for f in ("prompt.txt", "scene.dsl", "logic.py"):
                if (d / f).exists():
                    (nd / f).write_text((d / f).read_text())
            d = nd
        prompt = (d / "prompt.txt").read_text().strip() if (d / "prompt.txt").exists() else d.name
        self.reset_world(prompt, d)
        self.set_phase("starting", "loading a saved world")
        await self.stop_logic()
        self.scene_text, self.code = (d / "scene.dsl").read_text(), (d / "logic.py").read_text()
        for ln in self.scene_text.splitlines():
            self.mirror.scene_line(ln)
        self.broadcast({"t": "world", "prompt": prompt, "dir": d.name, "scene": self.scene_text, "logic": self.code})
        await self.go_live()

    async def go_live(self, keep_cam=None):
        if self.phase != "starting":
            self.set_phase("starting", "starting the logic")
        await self.stop_logic()
        self.logic = await LogicProcess.start(self.logpath())
        try:
            r = await self.logic.load(self.scene_text, self.code, seed=0)
        except (TimeoutError, RuntimeError) as e:
            r = {"ok": False, "error": str(e)}
        if not r["ok"]:
            await self.stop_logic()
            self.set_phase("failed", f"while loading:\n{r['error']}")
            return
        self.mirror.reset()
        for ln in self.scene_text.splitlines():
            self.mirror.scene_line(ln)
        self.mirror.set_all(r["objs"])
        self.cam, self.help, self.hud = r["cam"], r["help"], r.get("hud", "")
        self.setcam = keep_cam[:5] if keep_cam else None
        self.t_live = 0.0
        self.layout_dirty = True
        self.broadcast({"t": "live", "help": self.help, "hud": self.hud, "cost": self.cost,
                        "session_cost": round(self.session_cost, 5), "dir": self.dir.name if self.dir else ""})
        self.set_phase("live")
        self.refiner.world_live()
        for s in r["say"]:
            self.say(s)

    async def stop_logic(self):
        self.refiner.stop()
        if self.logic:
            lg, self.logic = self.logic, None
            await lg.close()

    def on_runtime_error(self, err):
        t, cam = self.t_live, self.cam
        self.stop_rec()
        if self.fixes >= self.a.live_repairs:
            self.set_phase("failed", f"while playing ({t:.0f} s in):\n{err}")
            asyncio.create_task(self.stop_logic())
            return
        self.fixes += 1
        self.run_task(self.fix(f"while playing ({t:.0f} s in):\n{err}", cam))

    # ------------------------------------------------------------------ recording
    def start_rec(self):
        if self.rec or self.phase != "live":
            return
        self.rec = Recorder(self)
        self.rec_first = True
        self.broadcast({"t": "rec", "on": True, "dir": str(self.rec.dir)})

    def stop_rec(self):
        if not self.rec:
            return
        rec, self.rec = self.rec, None
        rec.close()
        msg = {"t": "rec", "on": False, "dir": str(rec.dir), "ticks": rec.n}
        if self.a.export_on_stop and rec.n > 1:
            log = open(rec.dir / "export.log", "w")
            subprocess.Popen([sys.executable, "-m", "proxyworld.export", str(rec.dir)], cwd=str(HERE.parent),
                             stdout=log, stderr=subprocess.STDOUT)
            msg["export"] = str(rec.dir / "export")
        self.broadcast(msg)

    # ------------------------------------------------------------------ the tick
    def collect_input(self):
        held, pressed, mdx, mdy, click = set(), set(), 0.0, 0.0, False
        for c in self.clients:
            held |= c.held
            pressed |= c.pressed
            mdx, mdy, click = mdx + c.mdx, mdy + c.mdy, click or c.clicks > 0
            c.pressed, c.mdx, c.mdy, c.clicks = set(), 0.0, 0.0, 0
        return {"held": sorted(held), "pressed": sorted(pressed), "mdx": mdx, "mdy": mdy, "click": click}

    async def tick_logic(self, inp, dt):
        lg, t0 = self.logic, time.perf_counter()
        try:
            r = await lg.tick(inp, dt, timeout=self.a.tick_timeout, setcam=self.setcam)
        except (TimeoutError, RuntimeError) as e:
            r = {"ok": False, "error": str(e)}
        if lg is not self.logic or self.phase != "live":     # replaced or stopped meanwhile
            return
        self.timing["logic"] += (time.perf_counter() - t0) * 1000
        self.timing["ln"] += 1
        self.setcam = None
        if not r["ok"]:
            self.on_runtime_error(r["error"])
            return
        self.t_live += dt
        self.mirror.apply(r["upd"], r["del"])
        if r["upd"] or r["del"]:
            self.layout_dirty = True
        self.cam = r["cam"]
        for s in r["say"]:
            self.say(s)
        if "hud" in r:
            self.hud = r["hud"]
            self.broadcast({"t": "hud", "text": self.hud})
        if self.rec:
            rec = {"i": self.rec.n, "t": round(self.rec.t, 4), "pose": self.cam[:5], "fov": self.cam[5],
                   "keys": inp["held"], "pressed": inp["pressed"], "click": inp["click"]}
            if self.rec_first:
                rec["objs"] = list(self.mirror.wires.values())
                self.rec_first = False
            else:
                if r["upd"]:
                    rec["upd"] = r["upd"]
                if r["del"]:
                    rec["del"] = r["del"]
            self.rec.write(rec)
            self.rec.t += dt

    def view_pose(self, t):
        """Player camera once the logic has run; before that an overview of the scene as it is built."""
        if self.cam is not None:
            x, y, z, yaw, pitch, fov = self.cam
            return Pose(x, z, yaw, pitch, y), fov, ()
        h = self.mirror.header
        pose, hide = overview(h.kind, h.W, h.D, h.H, t)
        return pose, self.a.hfov, hide

    async def step(self, dt):
        live = self.phase == "live" and self.logic is not None
        # the refiner can stop the world: "wait" (video model a chunk behind: input keeps queueing) or
        # "pause" (it is preparing a rollout: input is dropped)
        hold = self.refiner.hold() if live else False
        if hold != "wait":
            inp = self.collect_input()
            if live and not hold:
                await self.tick_logic(inp, dt)
        if self.phase == "empty" or not self.clients:
            return
        t = self.idx * dt
        pose, hfov, hide = self.view_pose(t)
        t0 = time.perf_counter()
        out = self.renderer.render(pose, t, self.W, self.H, hfov, hide=hide)
        if out["rgb"].is_cuda:
            torch.cuda.synchronize()
        self.timing["render"] += (time.perf_counter() - t0) * 1000
        self.timing["n"] += 1
        if self.phase == "live" and not hold:
            self.refiner.push(self.idx, out, {"t": t, "pose": pose.as_list(), "c2w": c2w_opencv(pose),
                                              "K": intrinsics(self.W, self.H, hfov)})
        cam = [round(pose.x, 3), round(pose.eye, 3), round(pose.z, 3), round(pose.yaw, 2), round(pose.pitch, 2), hfov]
        t0 = time.perf_counter()
        jpgs = {}
        for c in self.clients:
            if c.inflight["proxy"] >= MAX_INFLIGHT:
                continue
            if c.view not in jpgs:
                img = self.renderer.colorize(out, c.view)
                jpgs[c.view] = encode_jpeg(img.permute(2, 0, 1).contiguous(), quality=self.a.jpeg).cpu().numpy().tobytes()
            c.post_frame("proxy", {"s": "proxy", "f": self.idx, "ts": c.ts, "cam": cam, "rec": bool(self.rec),
                                   "overview": self.cam is None}, jpgs[c.view])
        for fi, img in self.refiner.pop(self.idx):
            jpg = img if isinstance(img, (bytes, bytearray)) else \
                encode_jpeg(img.permute(2, 0, 1).contiguous(), quality=self.a.jpeg).cpu().numpy().tobytes()
            lag = self.refiner.lag if isinstance(img, (bytes, bytearray)) else self.idx - fi
            for c in self.clients:
                if c.inflight["refined"] < MAX_INFLIGHT:
                    c.post_frame("refined", {"s": "refined", "f": fi, "lag": lag}, jpg)
                else:
                    self.refiner.dropped += 1
        self.timing["encode"] += (time.perf_counter() - t0) * 1000

    async def run(self):
        dt = 1.0 / self.a.fps
        loop = asyncio.get_running_loop()
        nxt = loop.time()
        last_stats = last_layout = time.time()
        while True:
            try:
                if self.phase == "live":      # the refiner may delay this tick (sub-tick) to keep the model's pace
                    nxt += await self.refiner.gate(dt / 2)
                await self.step(dt)
            except Exception:
                traceback.print_exc()
            now = time.time()
            if self.layout_dirty and now - last_layout > 0.25:
                self.layout_dirty, last_layout = False, now
                self.broadcast({"t": "layout", **self.mirror.layout()})
            if now - last_stats > 1.0:
                tm, n = self.timing, max(1, self.timing["n"])
                self.broadcast({"t": "stats", "render_ms": round(tm["render"] / n, 2), "encode_ms": round(tm["encode"] / n, 2),
                                "logic_ms": round(tm["logic"] / max(1, tm["ln"]), 2),
                                "tick_hz": round(max(tm["n"], tm["ln"]) / (now - last_stats), 1),
                                "world_hz": round(tm["ln"] / (now - last_stats), 1),
                                "clients": len(self.clients), "refiner": self.refiner.name,
                                "ref_dropped": self.refiner.dropped, "ref": self.refiner.status(),
                                "cost": self.world_cost(),
                                "session_cost": round(self.session_cost, 5), "rec_ticks": self.rec.n if self.rec else 0})
                self.timing = {"render": 0.0, "encode": 0.0, "logic": 0.0, "n": 0, "ln": 0}
                last_stats = now
            self.idx += 1
            nxt += dt
            delay = nxt - loop.time()
            if delay < -0.25:
                nxt = loop.time()
            await asyncio.sleep(max(0.0, delay))

    # ------------------------------------------------------------------ network
    def process_request(self, conn, req):
        u = urlparse(req.path)
        if parse_qs(u.query).get("token", [""])[0] != self.token:
            return http(403, b"missing or wrong token: use the URL the server printed\n", "text/plain")
        if u.path.endswith("/ws"):
            return None
        if u.path.endswith("/") or u.path.endswith("/index.html"):
            return http(200, (HERE / "app.html").read_bytes(), "text/html; charset=utf-8")
        return http(404, b"not found\n", "text/plain")

    async def handler(self, ws):
        c = Client(ws)
        self.clients.add(c)
        writer = asyncio.create_task(c.writer())
        c.post(self.hello())
        print(f"[app] page connected ({len(self.clients)} open)", flush=True)
        try:
            async for msg in ws:
                if isinstance(msg, str):
                    try:
                        await self.on_message(c, json.loads(msg))
                    except (ValueError, TypeError, KeyError) as e:
                        print(f"[app] bad message: {e!r}", flush=True)
        except ConnectionClosed:
            pass
        finally:
            writer.cancel()
            self.clients.discard(c)
            print(f"[app] page closed ({len(self.clients)} open)", flush=True)

    async def on_message(self, c: Client, m: dict):
        t = m.get("t")
        if t == "in":
            c.held = {str(k)[:12] for k in m.get("held", [])[:24]}
            c.pressed |= {str(k)[:12] for k in m.get("pressed", [])[:24]}
            c.mdx += float(m.get("dx", 0))
            c.mdy += float(m.get("dy", 0))
            c.clicks += int(m.get("click", 0))
            c.ts = m.get("ts", 0)
        elif t == "ack":
            s = m.get("s", "proxy")
            c.inflight[s] = max(0, c.inflight.get(s, 0) - 1)
        elif t == "view" and m.get("v") in VIEWS:
            c.view = m["v"]
        elif t == "prompt":
            text = str(m.get("text", "")).strip()[:1500]
            if text:
                self.run_task(self.build(text))
        elif t == "stop":
            if self.task and not self.task.done() and self.phase in BUSY:
                self.task.cancel()
                self.wid += 1                       # late callbacks of the stopped build are ignored
                self.set_phase("stopped", "stopped")
        elif t == "fix":
            if self.phase in ("failed", "stopped") and self.code and self.dir:
                self.run_task(self.fix(self.detail if self.phase == "failed" else "the logic was not finished"))
        elif t == "restart":
            if self.code and self.dir and self.phase in ("live", "failed", "stopped"):
                self.stop_rec()
                self.fixes = 0
                self.run_task(self.go_live())
        elif t == "rec":
            self.start_rec() if m.get("on") else self.stop_rec()
        elif t == "load":
            name = str(m.get("dir", ""))
            if re.fullmatch(r"[\w.-]+", name) and (WORLDS / name / "logic.py").exists():
                self.run_task(self.load(WORLDS / name))
        elif t == "worlds":
            c.post({"t": "worlds", "list": self.worlds()})


async def amain(a):
    app = App(a)
    async with serve(app.handler, a.host, a.port, process_request=app.process_request, compression=None,
                     max_size=2 ** 20, write_limit=2 ** 22):
        host = "127.0.0.1" if a.host in ("127.0.0.1", "localhost", "0.0.0.0") else a.host
        print(f"[proxyworld app] device={app.renderer.device} res={app.W}x{app.H} fps={a.fps} model={a.model} "
              f"refiner={a.refiner}", flush=True)
        print(f"[proxyworld app] open http://{host}:{a.port}/?token={app.token}", flush=True)
        await app.refiner.astart()
        if a.world:
            app.run_task(app.load(Path(a.world).resolve()))
        try:
            await app.run()
        finally:
            await app.stop_logic()
            app.stop_rec()
            app.refiner.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--token", default=None, help="access token (default: random, printed)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--fallback", default=DEFAULT_FALLBACK, help="model used when --model refuses a prompt")
    ap.add_argument("--effort", default="none", help="reasoning effort")
    ap.add_argument("--repairs", type=int, default=2, help="fix attempts after a failed headless test")
    ap.add_argument("--live-repairs", type=int, default=2, help="automatic fixes of errors that happen while playing")
    ap.add_argument("--tick-timeout", type=float, default=0.5, help="seconds the logic may take for one tick")
    ap.add_argument("--world", default=None, help="start with a saved world (a proxyworld/worlds/<dir>)")
    ap.add_argument("--res", default="832x480")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--hfov", type=float, default=75.0, help="field of view of the overview camera")
    ap.add_argument("--jpeg", type=int, default=85)
    ap.add_argument("--device", default=None)
    ap.add_argument("--refiner", default="none",
                    help="none | eden (EdenLive 5B worker on GPU $EDEN_GPU, default 1) | eden@SOCKET (running "
                         "worker) | echo[:chunk[:delay]] | module:fn[:chunk[:stride]]")
    ap.add_argument("--look-model", default=None, help="LLM that writes the refiner's look (default: --model)")
    ap.add_argument("--runs", default=str(HERE / "runs"))
    ap.add_argument("--export-on-stop", action="store_true")
    a = ap.parse_args()
    try:
        asyncio.run(amain(a))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
