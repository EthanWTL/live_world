"""proxyworld app: type a prompt, an LLM writes the world (scene + logic), the server runs it and streams it.

  python -m proxyworld.app [--port 8770] [--model gpt-6.2-sol --effort low] [--world proxyworld/worlds/<dir>]

The server starts empty and waits for a prompt from the page.  Then:

  prompt ──► concept picture (gpt-6.3-astra draws the view from the start; shown on the page; EdenLive's first frame)
         ──► worldgen (OpenAI, streamed, sees the picture) ──scene lines──► Mirror ──► GPU render ──► JPEG ──► browser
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
import base64
import json
import math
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

from . import concept as concepts
from . import refiner as refiners
from .camera import Pose, c2w_opencv, intrinsics, overview
from .refdebug import RefDebug, _jpegs
from .render import Renderer
from .runtime import LogicProcess, Mirror, footprint_dist, pick, view_ray
from .server import MAX_INFLIGHT, VIEWS, http
from .worldgen import (DEFAULT_EFFORT, DEFAULT_FALLBACK, DEFAULT_MODEL, WORLDS, Callbacks, WorldGen, make_world,
                       merge_scene, new_world_dir, test_and_repair)

HERE = Path(__file__).resolve().parent
BUSY = ("imagining", "writing", "testing", "fixing")
MAX_QUEUED_EDITS = 5


class Client:
    """One open page. Messages go out through a queue so they stay in order."""

    def __init__(self, ws):
        self.ws = ws
        self.q: asyncio.Queue = asyncio.Queue()
        self.view = "rgb"
        self.inflight = {"proxy": 0, "refined": 0, "cover": 0, "dbg": 0, "dbgfull": 0}
        self.dbg_on = False                 # reference debug panel open on this page
        self.dbg_thumbs: set = set()        # reference thumbnails this page already has
        self.dbg_sent = 0.0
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
            if app.concept:                     # the page clears the picture on "world": the picture still holds
                app.broadcast({"t": "concept", **app.concept})

    def concept(self, jpeg, info):
        if self._live():
            self.app.set_concept(jpeg, info)


class EditCB(Callbacks):
    """worldgen callbacks for one edit of the running world: its scene lines show up in the view as they stream
    (Mirror preview), its progress goes to the page's edit bar; the world itself keeps running."""

    def __init__(self, app: "App", wid: int, base_scene: str):
        self.app, self.wid, self.base = app, wid, base_scene

    def _live(self):
        return self.app.wid == self.wid

    def phase(self, name, detail=""):
        if self._live():
            self.app.edit_state(name, detail)

    def scene_line(self, line):
        if self._live():
            ok = self.app.mirror.preview_line(line)
            self.app.layout_dirty = True
            self.app.broadcast({"t": "edit_line", "sec": "scene", "line": line, "ok": ok})

    def logic_line(self, line):
        if self._live():
            self.app.broadcast({"t": "edit_line", "sec": "logic", "line": line})

    def logic_reset(self):
        if self._live():
            self.app.broadcast({"t": "edit_line", "sec": "logic_reset"})

    def restart(self):
        if self._live():
            self.app.mirror.begin_preview(self.base)
            self.app.broadcast({"t": "edit_line", "sec": "restart"})


def _edits(d: Path) -> list[str]:
    """The changes applied to a saved world, in order (its edits.jsonl)."""
    out = []
    try:
        for ln in (d / "edits.jsonl").read_text().splitlines():
            e = json.loads(ln)
            if e.get("applied"):
                out.append(e["request"])
    except (OSError, ValueError, KeyError):
        pass
    return out


def jpeg_bytes(img, quality) -> bytes:
    """The JPEG of a uint8 [H, W, 3] picture made on this thread's stream (the main loop's frames).  Through
    refdebug._jpegs, so it never races the reference workers' encodes for the CUDA encoder's shared buffer; the main
    loop goes first there (it waits at most for the worker picture in progress)."""
    return _jpegs([img.permute(2, 0, 1)], quality, img.device, main=True)[0]


def _bearing(dx, dz, yaw):
    """Where (dx, dz) is for a player facing yaw: ahead / to the right / behind / to the left."""
    a = math.radians(yaw)
    ang = math.degrees(math.atan2(dx * math.cos(a) - dz * math.sin(a), dx * math.sin(a) + dz * math.cos(a)))
    return "ahead" if abs(ang) <= 45 else "to the right" if 45 < ang <= 135 else "to the left" if -135 <= ang < -45 else "behind"


class App:
    def __init__(self, a):
        self.a = a
        if a.refiner.startswith("eden"):
            # EdenLive resizes its conditioning frames. Only its output and clock are fixed.
            a.res, a.fps = a.res or "1280x704", 24.0
        else:
            a.res = a.res or "832x480"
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
        self.edit_q: list[str] = []                     # changes asked for while playing, done one at a time
        self.edit_task: asyncio.Task | None = None
        self.last_tick_hz = 0.0
        self.vf0 = None                                 # app tick of the running rollout's video frame 0
        self.refdbg = RefDebug(self, a) if a.reference_debug else None
        self.reset_world("", None)

    # ------------------------------------------------------------------ state
    def reset_world(self, prompt, d: Path | None):
        self.refiner.stop()
        self.wid += 1
        self.cancel_edits()
        self.prompt, self.dir = prompt, d
        self.scene_text = self.code = self.help = self.hud = ""
        self.edits: list[str] = []         # the changes applied to this world, in order
        self.cam = None                    # [x, y, z, yaw, pitch, fov] once the logic runs
        self.setcam = None
        self.from_start = True
        self.t_live = 0.0
        self.fixes = 0
        self.cost = 0.0
        self.concept = None                # {"jpg": base64 JPEG, "info": concept.json} of this world's picture
        self.mirror.reset()
        self.layout_dirty = True
        if self.refdbg:
            self.refdbg.reset("new world")

    def full_prompt(self, pending=None):
        """The world's prompt plus the changes made while playing (what the model is told the world is)."""
        ch = self.edits + ([pending] if pending else [])
        return self.prompt + ("\nChanges made while playing: " + "; ".join(f"({i}) {e}" for i, e in enumerate(ch, 1))
                              if ch else "")

    def cancel_edits(self, why=None):
        """Drop the queued changes and stop the one being written (a new world, or the page asked)."""
        self.edit_q = []
        self.commit = None
        if self.edit_task and not self.edit_task.done():
            self.edit_task.cancel()
        self.edit_task = None
        self.mirror.end_preview()
        self.edit_status = {"state": why or "idle", "detail": "", "request": "", "queue": 0}
        if why:
            self.broadcast({"t": "edit", **self.edit_status})

    def edit_state(self, state, detail="", request=None):
        if request is not None:
            self.edit_status["request"] = request
        self.edit_status.update(state=state, detail=str(detail)[:3000], queue=len(self.edit_q))
        short = self.edit_status["detail"].splitlines()[-1][:120] if self.edit_status["detail"] else ""
        print(f"[app] edit {state}" + (f": {short}" if short else ""), flush=True)
        self.broadcast({"t": "edit", **self.edit_status})

    def set_phase(self, name, detail=""):
        self.phase, self.detail = name, str(detail)[:3000]
        short = self.detail.splitlines()[-1][:120] if self.detail else ""
        print(f"[app] {name}" + (f": {short}" if short else ""), flush=True)
        self.broadcast({"t": "phase", "phase": name, "detail": self.detail, "cost": self.world_cost()})

    def set_concept(self, jpeg: bytes, info: dict):
        self.concept = {"jpg": base64.b64encode(jpeg).decode(), "info": info}
        self.broadcast({"t": "concept", **self.concept})

    def concept_cover(self):
        """The concept picture as the refiner's first frame (uint8 [704, 1280, 3]), or None: only for a rollout that
        starts where the picture was taken (the world's start, not a camera kept across a fix)."""
        if not self.dir or not self.from_start or not (self.dir / "concept.png").exists():
            return None
        return concepts.load_rgb(self.dir / "concept.png")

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

    def broadcast_ref(self, obj):
        """To the pages that have the reference debug panel open."""
        for c in self.clients:
            if c.dbg_on:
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
                out.append({"dir": d.name, "prompt": prompt[:120], "ok": ok, "cost": cost, "edits": len(_edits(d))})
        return out

    def hello(self):
        return {"t": "hello", "cfg": {"W": self.W, "H": self.H, "fps": self.a.fps, "hfov": self.a.hfov,
                                      "device": str(self.renderer.device), "refiner": self.refiner.name,
                                      "model": self.a.model, "concept_model": self.a.concept_model,
                                      "refdbg": self.refdbg.config() if self.refdbg else None},
                "refiner": self.refiner.status(),
                "phase": self.phase, "detail": self.detail, "prompt": self.prompt,
                "dir": self.dir.name if self.dir else "", "scene": self.scene_text, "logic": self.code,
                "help": self.help, "hud": self.hud, "cost": self.world_cost(), "session_cost": self.session_cost,
                "layout": self.mirror.layout(), "worlds": self.worlds(), "edits": self.edits, "edit": self.edit_status,
                "concept": self.concept}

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
        gen = WorldGen(self.a.model, self.a.effort, self.a.fallback, client=self.api, example=self.a.example,
                       concept_model=self.a.concept_model, concept_quality=self.a.concept_quality,
                       concept_image_model=self.a.concept_image_model)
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
        self.set_phase("imagining" if self.a.concept_model != "none" else "writing",
                       "" if self.a.concept_model != "none" else "scene")   # the tick loop stops calling the old logic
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
            ok, code, tests = await test_and_repair(gen, self.full_prompt(), self.scene_text, self.code, self.dir,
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
        if WORLDS not in d.parents:                     # work on a copy: fixes and edits rewrite logic.py
            nd = WORLDS / f"{time.strftime('%Y%m%d-%H%M%S')}-{d.name}"
            nd.mkdir(parents=True)
            for f in ("prompt.txt", "scene.dsl", "logic.py", "edits.jsonl", "concept.png", "concept.json",
                      "video_prompt.txt"):
                if (d / f).exists():
                    (nd / f).write_bytes((d / f).read_bytes())
            d = nd
        prompt = (d / "prompt.txt").read_text().strip() if (d / "prompt.txt").exists() else d.name
        self.reset_world(prompt, d)
        self.edits = _edits(d)
        self.set_phase("starting", "loading a saved world")
        await self.stop_logic()
        self.scene_text, self.code = (d / "scene.dsl").read_text(), (d / "logic.py").read_text()
        for ln in self.scene_text.splitlines():
            self.mirror.scene_line(ln)
        self.broadcast({"t": "world", "prompt": prompt, "dir": d.name, "scene": self.scene_text, "logic": self.code,
                        "edits": self.edits})
        if (d / "concept.png").exists():
            try:
                info = json.loads((d / "concept.json").read_text()) if (d / "concept.json").exists() else {}
                self.set_concept(concepts.to_jpeg((d / "concept.png").read_bytes(), concepts.SIZE), info)
            except (OSError, ValueError) as e:
                print(f"[app] concept picture of {d.name} not shown: {e}", flush=True)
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
        self.from_start = not keep_cam                  # this rollout starts where the concept picture was taken
        self.t_live = 0.0
        self.vf0 = None                                 # video frame 0: the rollout's first rendered live tick
        if self.refdbg:
            self.refdbg.reset("new rollout")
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

    # ------------------------------------------------------------------ changes while playing
    def describe_view(self) -> str:
        """For the model: where the player is, what the crosshair is on, what is around them."""
        if not self.cam:
            return "not in the world yet."
        x, y, z, yaw, pitch, _ = self.cam
        rooms = self.mirror.header.rooms()
        inside = next((q for q in rooms if q.x0 - 0.01 <= x <= q.x1 + 0.01 and q.z0 - 0.01 <= z <= q.z1 + 0.01), None)
        place = ("" if not rooms else " in a doorway" if inside is None else " in the room" if inside.id == "room"
                 else f" in annex {inside.id}")
        look = "up" if pitch > 12 else "down" if pitch < -12 else "ahead"
        out = [f"stands at x={x:.2f} z={z:.2f}{place}, eyes at y={y:.2f}, facing yaw {yaw % 360:.0f} "
               f"(0 = toward +z, 90 = toward +x), looking {look} (pitch {pitch:.0f})."]
        objs = [p for p in self.mirror.objs.values() if getattr(p, "visible", True)]
        org, d = view_ray(x, y, z, yaw, pitch)
        hit, dist = pick(objs + self.mirror.header.shell(), org, d)
        if hit is None:
            out.append("The crosshair points at nothing (open sky or far away).")
        else:
            hx, hy, hz = (org[i] + d[i] * dist for i in range(3))
            what = {"floor": "the floor", "ceiling": "the ceiling", "wall": "a wall", "ground": "the ground"}.get(
                hit.group, f"{hit.id} (object {hit.group})")
            out.append(f"The crosshair is on {what}, {dist:.1f} m away, at x={hx:.2f} y={hy:.2f} z={hz:.2f}.")
        walls = [p for p in self.mirror.header.shell() if p.group == "wall"]
        around = []
        for name, turn in (("ahead", 0), ("behind", 180), ("to the left", -90), ("to the right", 90)):
            o2, d2 = view_ray(x, y, z, yaw + turn, 0.0)
            wall, wd = pick(walls, o2, d2)
            if wall is not None:
                hx, hz = x + d2[0] * wd, z + d2[2] * wd
                plane = f"x={hx:.2f}" if wall.w < wall.d else f"z={hz:.2f}"     # thin along x: the wall runs along z
                around.append(f"{name} the wall {plane} at {wd:.1f} m")
        if around:
            out.append("Walls around the player: " + ", ".join(around) + ".")
        groups = {}
        for p in objs:
            g = groups.setdefault(p.group, [math.inf, 0.0, 0.0, 0])
            g[0] = min(g[0], footprint_dist(x, z, p))
            g[1], g[2], g[3] = g[1] + p.x, g[2] + p.z, g[3] + 1
        near = sorted((g[0], name, g[1] / g[3], g[2] / g[3]) for name, g in groups.items() if g[0] < 4.0)[:10]
        if near:
            out.append("Near: " + ", ".join(f"{name} {dd:.1f} m {_bearing(cx - x, cz - z, yaw)}"
                                            for dd, name, cx, cz in near) + ".")
        return " ".join(out)

    def queue_edit(self, text):
        if self.phase != "live" or not self.dir or self.logic is None:
            self.broadcast({"t": "edit", "state": "rejected", "detail": "no world is running", "request": text,
                            "queue": len(self.edit_q)})
            return
        if len(self.edit_q) >= MAX_QUEUED_EDITS:
            self.broadcast({"t": "edit", "state": "rejected", "detail": f"{len(self.edit_q)} changes are waiting already",
                            "request": text, "queue": len(self.edit_q)})
            return
        self.edit_q.append(text)
        if self.edit_task is None or self.edit_task.done():
            self.edit_task = asyncio.create_task(self._edit_loop())
        else:
            self.edit_state(self.edit_status["state"], self.edit_status["detail"])    # tell the page the queue grew

    async def _edit_loop(self):
        while self.edit_q:
            text = self.edit_q.pop(0)
            try:
                await self.edit(text)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                traceback.print_exc()
                self.mirror.end_preview()
                self.edit_state("failed", f"{type(e).__name__}: {e}", text)

    async def edit(self, text):
        """One change to the running world. The model writes the SCENE lines that change (they appear in the view as
        they stream) and the new LOGIC; the result is tested headless, switching from the current world the way the
        live one will; then the tick loop swaps it in between two ticks. The world keeps running throughout."""
        wid, t0, d = self.wid, time.time(), self.dir
        base_scene, base_code = self.scene_text, self.code
        n = len([p for p in (d / "edits").glob("[0-9]*")]) + 1 if (d / "edits").exists() else 1
        edir = d / "edits" / f"{n:02d}"
        edir.mkdir(parents=True, exist_ok=True)
        where = self.describe_view()
        (edir / "request.txt").write_text(text + "\n")
        (edir / "where.txt").write_text(where + "\n")
        self.edit_state("writing", "scene", text)
        self.broadcast({"t": "edit_line", "sec": "start", "request": text})
        self.mirror.begin_preview(base_scene)
        self.layout_dirty = True
        cb = EditCB(self, wid, base_scene)
        gen = self.new_gen()
        ok, err, tests, new_scene, new_code = False, None, [], base_scene, base_code
        try:
            r = await gen.edit(self.prompt, base_scene, base_code, text, where, self.edits, cb)
            (edir / "raw.txt").write_text(r["raw"])
            new_scene = merge_scene(base_scene, r["scene_lines"])
            new_code = r["code"] or base_code
            (edir / "scene.dsl").write_text(new_scene)
            (edir / "logic.py").write_text(new_code)
            if not r["scene_lines"] and r["code"] is None:
                err = "the model wrote no change"
            else:
                ok, new_code, tests = await test_and_repair(gen, self.full_prompt(text), new_scene, new_code, edir, cb,
                                                            self.a.repairs, log_path=self.logpath(),
                                                            before=(base_scene, base_code))
                err = None if ok else tests[-1]["error"]
        finally:
            self.end_gen(gen, wid)
        rec = {"n": n, "request": text, "where": where, "ok": ok, "error": err, "t_write_test": round(time.time() - t0, 2),
               "cost_usd": gen.cost, "calls": gen.calls, "repairs": max(0, len(tests) - 1)}
        if wid != self.wid:
            return
        if not ok:
            self.mirror.end_preview()
            self.layout_dirty = True
            self._log_edit(d, {**rec, "applied": False})
            self.edit_state("failed", err, text)
            return
        self.edit_state("applying", "", text)
        fut = asyncio.get_running_loop().create_future()
        self.commit = {"scene": new_scene, "code": new_code, "n": n, "text": text, "rec": rec, "t0": t0,
                       "edir": edir, "base": (base_scene, base_code), "fut": fut}
        while not fut.done():                   # applied between two ticks (or dropped if the world stops)
            if self.phase not in ("live", "fixing", "starting"):
                self.commit = None
                self.mirror.end_preview()
                self._log_edit(d, {**rec, "applied": False, "error": f"the world stopped ({self.phase})"})
                self.edit_state("failed", f"the world stopped ({self.phase})", text)
                return
            await asyncio.sleep(0.05)

    async def apply_commit(self):
        """Swap the finished edit into the running logic process (called by the tick loop, between two ticks)."""
        c, self.commit = self.commit, None
        if c["code"] == c["base"][1] and self.code != c["base"][1]:
            c["code"] = self.code               # the change kept the logic, which a live fix replaced meanwhile
        try:
            r = await self.logic.edit(c["scene"], c["code"], seed=c["n"])
        except (TimeoutError, RuntimeError) as e:
            r = {"ok": False, "error": str(e)}
        if not r["ok"]:
            self.mirror.end_preview()
            self.layout_dirty = True
            self._log_edit(self.dir, {**c["rec"], "applied": False, "error": r["error"]})
            self.edit_state("failed", f"while switching the running world:\n{r['error']}", c["text"])
            c["fut"].set_result(False)
            return
        if self.rec:
            self.say("Recording stopped: the world changed.")
            self.stop_rec()
        (c["edir"] / "scene_before.dsl").write_text(c["base"][0])
        (c["edir"] / "logic_before.py").write_text(c["base"][1])
        self.scene_text, self.code = c["scene"], c["code"]
        (self.dir / "scene.dsl").write_text(self.scene_text)
        (self.dir / "logic.py").write_text(self.code)
        self.edits.append(c["text"])
        self.mirror.reset()
        for ln in self.scene_text.splitlines():
            self.mirror.scene_line(ln)
        self.mirror.set_all(r["objs"])
        self.cam, self.help, self.hud = r["cam"], r["help"], r.get("hud", self.hud)
        self.layout_dirty = True
        secs = round(time.time() - c["t0"], 2)
        self._log_edit(self.dir, {**c["rec"], "applied": True, "t_total": secs})
        self.broadcast({"t": "world_update", "scene": self.scene_text, "logic": self.code, "help": self.help,
                        "hud": self.hud, "edits": self.edits, "cost": self.world_cost(),
                        "session_cost": round(self.session_cost, 5)})
        self.broadcast({"t": "worlds", "list": self.worlds()})
        for s in r["say"]:
            self.say(s)
        self.edit_state("applied", f"{secs:.1f} s", c["text"])
        c["fut"].set_result(True)

    def _log_edit(self, d: Path, rec: dict):
        try:
            with open(d / "edits.jsonl", "a") as f:
                f.write(json.dumps({**rec, "time": time.strftime("%F %T")}) + "\n")
        except OSError:
            pass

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
        if live and self.commit is not None:          # a finished change to the world: swap it in between two ticks
            await self.apply_commit()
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
            torch.cuda.current_stream().synchronize()   # only this stream: the reference workers have their own
        self.timing["render"] += (time.perf_counter() - t0) * 1000
        self.timing["n"] += 1
        if self.phase == "live" and not hold:
            if self.vf0 is None:                       # the rollout's first rendered live tick (nothing is
                self.vf0 = self.idx                    # rendered while no page is open)
            self.refiner.push(self.idx, out, {"t": t, "pose": pose.as_list(), "c2w": c2w_opencv(pose),
                                              "K": intrinsics(self.W, self.H, hfov)})
            if self.refdbg and self.cam is not None:
                self.refdbg.on_tick(out, pose, hfov, self.t_live, self.idx, self.idx - self.vf0)
        cam = [round(pose.x, 3), round(pose.eye, 3), round(pose.z, 3), round(pose.yaw, 2), round(pose.pitch, 2), hfov]
        t0 = time.perf_counter()
        jpgs = {}
        for c in self.clients:
            if c.inflight["proxy"] >= MAX_INFLIGHT:
                continue
            if c.view not in jpgs:
                jpgs[c.view] = jpeg_bytes(self.renderer.colorize(out, c.view), self.a.jpeg)
            c.post_frame("proxy", {"s": "proxy", "f": self.idx, "ts": c.ts, "cam": cam, "rec": bool(self.rec),
                                   "overview": self.cam is None}, jpgs[c.view])
        for fi, img in self.refiner.pop(self.idx):
            jpg = img if isinstance(img, (bytes, bytearray)) else jpeg_bytes(img, self.a.jpeg)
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
                self.last_tick_hz = round(max(tm["n"], tm["ln"]) / (now - last_stats), 1)
                if self.refdbg:
                    self.broadcast_ref(self.refdbg.status())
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
            if s == "dbg" and self.refdbg:
                self.refdbg.on_ack(c, m)
        elif t == "ref":
            if self.refdbg:
                self.refdbg.control(c, m)
        elif t == "view" and m.get("v") in VIEWS:
            c.view = m["v"]
        elif t == "prompt":
            text = str(m.get("text", "")).strip()[:1500]
            if text:
                self.run_task(self.build(text))
        elif t == "edit":
            text = str(m.get("text", "")).strip()[:1500]
            if text:
                self.queue_edit(text)
        elif t == "edit_cancel":
            if self.edit_task and not self.edit_task.done():
                self.cancel_edits("cancelled")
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
        if app.refdbg:
            app.refdbg.loop = asyncio.get_running_loop()
        if a.world:
            app.run_task(app.load(Path(a.world).resolve()))
        try:
            await app.run()
        finally:
            await app.stop_logic()
            app.stop_rec()
            app.refiner.close()
            if app.refdbg:
                app.refdbg.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--token", default=None, help="access token (default: random, printed)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--fallback", default=DEFAULT_FALLBACK, help="model used when --model refuses a prompt")
    ap.add_argument("--effort", default=DEFAULT_EFFORT, help="reasoning effort (none | low | medium | high)")
    ap.add_argument("--repairs", type=int, default=2, help="fix attempts after a failed headless test")
    ap.add_argument("--live-repairs", type=int, default=2, help="automatic fixes of errors that happen while playing")
    ap.add_argument("--tick-timeout", type=float, default=0.5, help="seconds the logic may take for one tick")
    ap.add_argument("--world", default=None, help="start with a saved world (a proxyworld/worlds/<dir>)")
    ap.add_argument("--example", action="store_true",
                    help="put the example world (prompts/example_study) in the system prompt (default: the model only "
                         "gets the format, the API and the rules)")
    ap.add_argument("--concept-model", default=concepts.DEFAULT_CONCEPT_MODEL,
                    help="draws each new world first; the world LLM builds the scene after the picture and EdenLive "
                         "starts from it (none = text only, FLUX cover)")
    ap.add_argument("--concept-quality", default=concepts.DEFAULT_QUALITY, help="low | medium | high")
    ap.add_argument("--concept-image-model", default=None, help="image model of the tool (default: the API's)")
    ap.add_argument("--res", help="proxy WxH (default 832x480, or 1280x704 with EdenLive). "
                                 "Use 640x352 to reduce GPU load. EdenLive output stays 1280x704.")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--hfov", type=float, default=75.0, help="field of view of the overview camera")
    ap.add_argument("--jpeg", type=int, default=85)
    ap.add_argument("--device", default=None)
    ap.add_argument("--refiner", default="none",
                    help="none | eden (EdenLive 5B worker on the app's GPU, or $EDEN_GPU) | eden@SOCKET (running "
                         "worker) | echo[:chunk[:delay]] | module:fn[:chunk[:stride]]")
    ap.add_argument("--look-model", default=None, help="LLM that writes the refiner's look (default: --model)")
    ap.add_argument("--no-flux", action="store_true",
                    help="skip loading FLUX in the EdenLive worker. Without a concept image, start from the proxy.")
    ap.add_argument("--runs", default=str(HERE / "runs"))
    g = ap.add_argument_group("reference memory debug (refdebug.py; proxy-only unless a refiner pairs real frames)")
    g.add_argument("--reference-debug", action="store_true",
                   help="record reference frames while playing and show the Reference Debug panel")
    g.add_argument("--ref-res", default=None, help="reference / warp resolution (default: half the stream)")
    g.add_argument("--ref-hz", type=float, default=6.0, help="debug query + warp refresh rate")
    g.add_argument("--ref-capture-hz", type=float, default=6.0, help="reference captures per simulated second")
    g.add_argument("--ref-window", type=float, default=4.0, help="rolling window, simulated seconds")
    g.add_argument("--ref-max", type=int, default=8, help="guard on references per query (the count adapts below)")
    g.add_argument("--ref-pool-mode", default="optimize", choices=("optimize", "append_only"))
    ap.add_argument("--export-on-stop", action="store_true")
    a = ap.parse_args()
    try:
        asyncio.run(amain(a))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
