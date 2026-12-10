"""Runtime for LLM-written world logic.

The LLM writes two things per world: the SCENE (scene.py line format) and the LOGIC, a Python program
with  setup(w)  and  update(w, inp, dt).  This module is everything the logic can touch (World / Obj /
Cam / Input), and it runs that code in a separate process so a crash or an endless loop never takes
the server down:

    python -m proxyworld.runtime        (started by the server; one JSON message per line on stdin/stdout)
    -> {"op": "load", "scene": str, "code": str, "seed": int}
    <- {"ok": true, "objs": [...all...], "cam": [...], "help": str, "say": [...]}
    -> {"op": "tick", "dt": f, "held": [...], "pressed": [...], "mdx": f, "mdy": f, "click": b, "setcam": [...]?}
    <- {"ok": true, "upd": [...changed objects...], "del": [ids], "cam": [...], "say": [...]}
    on any error: {"ok": false, "error": "<short traceback pointing at the logic's lines>"}

The code is checked before it runs (no imports, no dunder/frame attributes, no eval/exec/open/...), gets
only math, random and a small set of builtins, and its process has no API keys in its environment.
That stops accidents; it is not a hardened sandbox against a hostile author.

Object wire format: [id, kind, x, y, z, w, h, d, yaw, r, g, b, visible, solid]   camera: [x, y, z, yaw, pitch, fov]
"""
from __future__ import annotations

import ast
import asyncio
import builtins as _builtins
import json
import math
import os
import random
import sys
import traceback
from dataclasses import replace
from pathlib import Path

from .scene import Prim, Scene, parse_color

# --------------------------------------------------------------------------- code checks
FORBIDDEN_NAMES = {"eval", "exec", "compile", "open", "input", "globals", "locals", "vars", "getattr",
                   "setattr", "delattr", "breakpoint", "exit", "quit", "help", "memoryview", "__import__"}
FORBIDDEN_ATTRS = {"gi_frame", "gi_code", "gi_yieldfrom", "cr_frame", "cr_code", "ag_frame", "ag_code",
                   "f_globals", "f_locals", "f_back", "f_builtins", "f_code", "tb_frame", "tb_next",
                   "co_code", "func_globals", "mro", "format_map"}
_SAFE = ["abs", "all", "any", "bool", "callable", "chr", "dict", "divmod", "enumerate", "filter", "float",
         "format", "frozenset", "hash", "int", "isinstance", "issubclass", "iter", "len", "list", "map", "max",
         "min", "next", "object", "ord", "pow", "property", "range", "repr", "reversed", "round", "set", "slice",
         "sorted", "staticmethod", "classmethod", "str", "sum", "super", "tuple", "type", "zip",
         "Exception", "ValueError", "KeyError", "IndexError", "TypeError", "ZeroDivisionError",
         "StopIteration", "ArithmeticError", "AttributeError", "RuntimeError", "NotImplementedError"]
SAFE_BUILTINS = {k: getattr(_builtins, k) for k in _SAFE}
SAFE_BUILTINS["__build_class__"] = _builtins.__build_class__
SAFE_BUILTINS["print"] = lambda *a, **k: None


def check_code(code: str):
    """Parse and vet the logic. Raises ValueError with a short, fixable reason."""
    try:
        tree = ast.parse(code, "<logic>")
    except SyntaxError as e:
        raise ValueError(f"SyntaxError on logic line {e.lineno}: {e.msg}") from None
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ValueError(f"logic line {node.lineno}: no imports (math and random are already available)")
        if isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in FORBIDDEN_ATTRS):
            raise ValueError(f"logic line {node.lineno}: attribute '{node.attr}' is not allowed")
        if isinstance(node, ast.Name) and (node.id in FORBIDDEN_NAMES or node.id.startswith("__")):
            raise ValueError(f"logic line {node.lineno}: '{node.id}' is not allowed")
    if "update" not in {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}:
        raise ValueError("the logic must define update(w, inp, dt)")
    return tree


# --------------------------------------------------------------------------- API the logic sees
def _f(v, default=0.0):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default


def _rgb(c):
    if isinstance(c, str):
        return parse_color(c) or (0.7, 0.7, 0.7)
    try:
        r, g, b = (_f(v) for v in c)
    except (TypeError, ValueError):
        return (0.7, 0.7, 0.7)
    if max(r, g, b) > 1.0:
        r, g, b = r / 255, g / 255, b / 255
    return tuple(min(max(v, 0.0), 1.0) for v in (r, g, b))


class Obj:
    """One primitive. x z = footprint center, y = bottom; w h d (sphere/cyl: w = d = 2r); all writable."""

    def __init__(self, kind, id, x, y, z, w, h, d, yaw=0.0, color=(0.7, 0.7, 0.7), solid=False, visible=True):
        self.kind, self.id = kind, id
        self.x, self.y, self.z, self.w, self.h, self.d, self.yaw = x, y, z, w, h, d, yaw
        self.color, self.solid, self.visible = color, solid, visible
        self.base = (x, y, z, yaw)          # pose in the scene: place / offset / swing work from it

    def wire(self):
        r, g, b = _rgb(self.color)
        s = lambda v: round(min(max(_f(v, 0.01), 0.001), 500.0), 4)
        kind = self.kind if self.kind in ("box", "sphere", "cyl") else "box"
        return [self.id, kind, round(_f(self.x), 4), round(_f(self.y), 4), round(_f(self.z), 4), s(self.w), s(self.h),
                s(self.d), round(_f(self.yaw), 3), round(r, 3), round(g, 3), round(b, 3),
                1 if self.visible else 0, 1 if self.solid else 0]


class Cam:
    def __init__(self, x, y, z, yaw, pitch=0.0, fov=75.0):
        self.x, self.y, self.z, self.yaw, self.pitch, self.fov = x, y, z, yaw, pitch, fov

    def wire(self):
        return [round(_f(self.x), 4), round(_f(self.y, 1.6), 4), round(_f(self.z), 4), round(_f(self.yaw), 3),
                round(max(-89.0, min(89.0, _f(self.pitch))), 3), round(max(20.0, min(120.0, _f(self.fov, 75.0))), 2)]


class Input:
    def __init__(self, held=(), pressed=(), mouse_dx=0.0, mouse_dy=0.0, click=False):
        self.held, self.pressed = set(held), set(pressed)
        self.mouse_dx, self.mouse_dy, self.click = _f(mouse_dx), _f(mouse_dy), bool(click)


def _seg_box(px, pz, o):
    """Closest point of a box/circle footprint to (px, pz) -> (qx, qz, inside)."""
    if o.kind != "box":
        dx, dz = px - o.x, pz - o.z
        r, dist = o.w / 2, math.hypot(px - o.x, pz - o.z)
        if dist <= r:
            return px, pz, True
        return o.x + dx / dist * r, o.z + dz / dist * r, False
    a = math.radians(_f(o.yaw))
    c, s = math.cos(a), math.sin(a)
    ox, oz = px - o.x, pz - o.z
    lx, lz = ox * c - oz * s, ox * s + oz * c
    hx, hz = o.w / 2, o.d / 2
    qx, qz = max(-hx, min(hx, lx)), max(-hz, min(hz, lz))
    return o.x + qx * c + qz * s, o.z - qx * s + qz * c, (abs(lx) <= hx and abs(lz) <= hz)


def _ray_hit(o, org, d):
    """Distance along unit ray (org, d) to object o, or None."""
    ox, oy, oz = org
    dx, dy, dz = d
    if o.kind == "sphere":
        r = o.w / 2
        cx, cy, cz = ox - o.x, oy - (o.y + r), oz - o.z
        b = dx * cx + dy * cy + dz * cz
        disc = b * b - (cx * cx + cy * cy + cz * cz - r * r)
        if disc < 0:
            return None
        t = -b - math.sqrt(disc)
        return t if t > 0 else (-b + math.sqrt(disc) if -b + math.sqrt(disc) > 0 else None)
    if o.kind == "cyl":
        r, best = o.w / 2, None
        cx, cz = ox - o.x, oz - o.z
        a = dx * dx + dz * dz
        if a > 1e-12:
            b = dx * cx + dz * cz
            disc = b * b - a * (cx * cx + cz * cz - r * r)
            if disc >= 0:
                t = (-b - math.sqrt(disc)) / a
                if t > 0 and o.y <= oy + t * dy <= o.y + o.h:
                    best = t
        if abs(dy) > 1e-9:
            for yc in (o.y, o.y + o.h):
                t = (yc - oy) / dy
                if t > 0 and (cx + t * dx) ** 2 + (cz + t * dz) ** 2 <= r * r and (best is None or t < best):
                    best = t
        return best
    a = math.radians(_f(o.yaw))
    c, s = math.cos(a), math.sin(a)
    px, py, pz = ox - o.x, oy - (o.y + o.h / 2), oz - o.z
    lo = (px * c - pz * s, py, px * s + pz * c)
    ld = (dx * c - dz * s, dy, dx * s + dz * c)
    tn, tf = -math.inf, math.inf
    for l0, l1, h in zip(lo, ld, (o.w / 2, o.h / 2, o.d / 2)):
        if abs(l1) < 1e-12:
            if abs(l0) > h:
                return None
            continue
        t1, t2 = (-h - l0) / l1, (h - l0) / l1
        tn, tf = max(tn, min(t1, t2)), min(tf, max(t1, t2))
        if tn > tf:
            return None
    if tf < 0:
        return None
    return max(tn, 0.0)


class World:
    """What the logic gets as `w`. Names: "door" means every part "door.*" (and an object called "door")."""

    def __init__(self, scene: Scene):
        self.kind = scene.kind or "room"
        self.W, self.D, self.H = scene.W, scene.D, scene.H
        x, z, yaw = scene.start_pose()
        self.cam = Cam(x, 1.6, z, yaw)
        self.t = 0.0
        self.state = {}
        self.hud = ""
        self._objs = {p.id: Obj(p.kind, p.id, p.x, p.y, p.z, p.w, p.h, p.d, p.yaw, p.color, p.solid) for p in scene.prims}
        self._gone = set()
        self._says = []

    # -- lookup
    def has(self, name):
        return bool(self.objs(name))

    def obj(self, id):
        o = self._objs.get(id)
        if o is None:
            raise KeyError(self._unknown(id))
        return o

    def objs(self, name):
        if name.endswith("."):
            return [o for i, o in self._objs.items() if i.startswith(name)]
        return [o for i, o in self._objs.items() if i == name or i.startswith(name + ".")]

    def _unknown(self, name):
        ids = list(self._objs)
        like = [i for i in ids if name.split(".")[0][:4] in i][:10] or ids[:10]
        return f"no object '{name}' in the scene (ids like: {', '.join(like)})"

    def _group(self, name):
        g = self.objs(name)
        if not g and not any(i == name or i.startswith(name + ".") for i in self._gone):
            raise KeyError(self._unknown(name))
        return g

    # -- change the world
    def add(self, kind, id, x, y, z, size, color="#b0b0b0", yaw=0.0, solid=False):
        kind = {"cylinder": "cyl"}.get(kind, kind)
        if kind == "box":
            w, h, d = size
        elif kind == "sphere":
            r = size[0] if isinstance(size, (list, tuple)) else size
            w = h = d = 2 * r
        elif kind == "cyl":
            r, h = size
            w = d = 2 * r
        else:
            raise ValueError("kind must be 'box', 'sphere' or 'cyl'")
        o = Obj(kind, str(id), x, y, z, w, h, d, yaw, color, solid)
        self._objs[o.id] = o
        self._gone.discard(o.id)
        return o

    def remove(self, name):
        for o in self.objs(name):
            del self._objs[o.id]
            self._gone.add(o.id)

    def say(self, text):
        self._says.append(str(text)[:200])

    def swing(self, name, hx, hz, deg):
        a = math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        for o in self._group(name):
            bx, _, bz, byaw = o.base
            ox, oz = bx - hx, bz - hz
            o.x, o.z, o.yaw = hx + ox * c + oz * s, hz - ox * s + oz * c, byaw + deg

    def place(self, name, x, z, yaw=0.0, dy=0.0):
        """Move a whole object rigidly: its center to (x, z), turned yaw and raised dy from its scene pose."""
        g = self._group(name)
        if not g:
            return
        xs, zs = [o.base[0] for o in g], [o.base[2] for o in g]
        cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
        a = math.radians(yaw)
        c, s = math.cos(a), math.sin(a)
        for o in g:
            ox, oz = o.base[0] - cx, o.base[2] - cz
            o.x, o.z, o.yaw = x + ox * c + oz * s, z - ox * s + oz * c, o.base[3] + yaw
            o.y = o.base[1] + dy

    def offset(self, name, dx=0.0, dy=0.0, dz=0.0):
        """Shift a whole object from its scene pose."""
        for o in self._group(name):
            o.x, o.y, o.z, o.yaw = o.base[0] + dx, o.base[1] + dy, o.base[2] + dz, o.base[3]

    # -- queries
    def dist(self, name):
        best = math.inf
        for o in self._group(name):
            if o.visible:
                qx, qz, inside = _seg_box(self.cam.x, self.cam.z, o)
                best = min(best, 0.0 if inside else math.hypot(self.cam.x - qx, self.cam.z - qz))
        return best

    def near(self, name, dist=1.5):
        return self.dist(name) <= dist

    def looking_at(self, name, max_dist=3.0):
        targets = {o.id for o in self._group(name)}
        y, p = math.radians(_f(self.cam.yaw)), math.radians(_f(self.cam.pitch))
        d = (math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p))
        org = (self.cam.x, self.cam.y, self.cam.z)
        best, hit = math.inf, None
        for o in self._objs.values():
            if o.visible:
                t = _ray_hit(o, org, d)
                if t is not None and t < best:
                    best, hit = t, o.id
        return hit in targets and best <= max_dist

    def collide(self, x, z, r=0.25):
        for _ in range(3):
            for o in self._objs.values():
                if not (o.solid and o.visible):
                    continue
                qx, qz, inside = _seg_box(x, z, o)
                dx, dz = x - qx, z - qz
                dist = math.hypot(dx, dz)
                if inside or dist < 1e-6:
                    a = math.radians(_f(o.yaw))
                    c, s = math.cos(a), math.sin(a)
                    ox, oz = x - o.x, z - o.z
                    lx, lz = ox * c - oz * s, ox * s + oz * c
                    if o.kind != "box":
                        n = math.hypot(ox, oz) or 1.0
                        x, z = o.x + ox / n * (o.w / 2 + r), o.z + oz / n * (o.w / 2 + r)
                        continue
                    if o.w / 2 - abs(lx) < o.d / 2 - abs(lz):
                        lx = math.copysign(o.w / 2 + r, lx or 1.0)
                    else:
                        lz = math.copysign(o.d / 2 + r, lz or 1.0)
                    x, z = o.x + lx * c + lz * s, o.z - lx * s + lz * c
                elif dist < r:
                    x, z = qx + dx / dist * r, qz + dz / dist * r
            x, z = max(r, min(self.W - r, x)), max(r, min(self.D - r, z))
        return x, z


# --------------------------------------------------------------------------- worker process
def _short_tb(code: str) -> str:
    """Traceback limited to the logic's own frames, with the offending source lines."""
    et, ev, tb = sys.exc_info()
    lines = code.splitlines()
    out = []
    for fr in traceback.extract_tb(tb):
        if fr.filename == "<logic>":
            src = lines[fr.lineno - 1].strip() if 0 < fr.lineno <= len(lines) else ""
            out.append(f"  logic line {fr.lineno}, in {fr.name}: {src}")
    return "\n".join(out[-4:] + [f"{et.__name__}: {ev}"])


def worker_main():
    out = sys.stdout
    sys.stdout = sys.stderr                      # nothing the logic does can corrupt the protocol
    w = g = None
    code = hud = ""
    prev = {}
    for raw in sys.stdin:
        try:
            m = json.loads(raw)
        except ValueError:
            continue
        op = m.get("op")
        try:
            if op == "load":
                code = m["code"]
                w = World(Scene.parse(m["scene"]))
                g = {"__builtins__": SAFE_BUILTINS, "__name__": "logic", "math": math,
                     "random": random.Random(m.get("seed", 0))}
                exec(compile(check_code(code), "<logic>", "exec"), g)
                if callable(g.get("setup")):
                    g["setup"](w)
                prev = {o.id: o.wire() for o in w._objs.values()}
                hud = str(w.hud)[:200]
                resp = {"ok": True, "objs": list(prev.values()), "cam": w.cam.wire(),
                        "help": str(g.get("HELP", ""))[:300], "say": w._says, "hud": hud}
                w._says = []
            elif op == "tick":
                if w is None:
                    raise RuntimeError("no world loaded")
                if m.get("setcam"):
                    w.cam.x, w.cam.y, w.cam.z, w.cam.yaw, w.cam.pitch = m["setcam"][:5]
                dt = _f(m.get("dt"), 1 / 30)
                g["update"](w, Input(m.get("held", ()), m.get("pressed", ()), m.get("mdx", 0), m.get("mdy", 0),
                                     m.get("click", False)), dt)
                w.t += dt
                upd = []
                for o in w._objs.values():
                    wl = o.wire()
                    if prev.get(o.id) != wl:
                        upd.append(wl)
                        prev[o.id] = wl
                dels = [i for i in prev if i not in w._objs]
                for i in dels:
                    del prev[i]
                resp = {"ok": True, "upd": upd, "del": dels, "cam": w.cam.wire(), "say": w._says}
                if str(w.hud)[:200] != hud:
                    hud = resp["hud"] = str(w.hud)[:200]
                w._says = []
            else:
                resp = {"ok": False, "error": f"unknown op {op!r}"}
        except Exception:
            resp = {"ok": False, "error": _short_tb(code) if code else traceback.format_exc(limit=2)}
        out.write(json.dumps(resp) + "\n")
        out.flush()


# --------------------------------------------------------------------------- server side
def _limit_memory(nbytes=2 << 30):
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (nbytes, nbytes))


class LogicProcess:
    """Async handle on one `python -m proxyworld.runtime` process."""

    def __init__(self, proc):
        self.proc = proc

    @classmethod
    async def start(cls, log_path=None):
        env = {k: v for k, v in os.environ.items() if not any(s in k.upper() for s in ("KEY", "TOKEN", "SECRET"))}
        err = open(log_path, "a") if log_path else asyncio.subprocess.DEVNULL
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "proxyworld.runtime", stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=err, cwd=str(Path(__file__).resolve().parents[1]),
            env=env, limit=2 ** 24, preexec_fn=_limit_memory)
        return cls(proc)

    async def call(self, msg, timeout):
        try:
            self.proc.stdin.write((json.dumps(msg) + "\n").encode())
            await self.proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            raise RuntimeError("the logic process exited") from None
        try:
            line = await asyncio.wait_for(self.proc.stdout.readline(), timeout)
        except asyncio.TimeoutError:
            self.kill()
            raise TimeoutError(f"the logic did not answer within {timeout:.2f} s (endless loop or too slow?)") from None
        if not line:
            raise RuntimeError("the logic process exited")
        return json.loads(line)

    async def load(self, scene, code, seed=0, timeout=5.0):
        return await self.call({"op": "load", "scene": scene, "code": code, "seed": seed}, timeout)

    async def tick(self, inp: dict, dt: float, timeout=0.5, setcam=None):
        msg = {"op": "tick", "dt": dt, **inp}
        if setcam:
            msg["setcam"] = setcam
        return await self.call(msg, timeout)

    def kill(self):
        if self.proc.returncode is None:
            self.proc.kill()

    async def close(self):
        self.kill()
        try:
            await asyncio.wait_for(self.proc.wait(), 2)
        except asyncio.TimeoutError:
            pass


def _inp(held=(), pressed=(), mdx=0.0, mdy=0.0, click=False):
    return {"held": list(held), "pressed": list(pressed), "mdx": mdx, "mdy": mdy, "click": click}


async def dry_run(scene_text: str, code: str, log_path=None, max_probes=10) -> dict:
    """Run the logic in a throwaway process: setup, scripted input, then an interaction probe in front of every
    object the code names (stand 1 m away, look at it, press E, click, press F), then idle ticks.
    Returns {"ok": True, "moved", "says", "probed", "ticks", "ms_per_tick"} or {"ok": False, "error", "stage"}."""
    import time as _time
    try:
        check_code(code)
    except ValueError as e:
        return {"ok": False, "error": str(e), "stage": "check"}
    p = await LogicProcess.start(log_path)
    says, ticks, t0 = [], 0, _time.perf_counter()
    doing = "loading (module code and setup)"
    try:
        r = await p.load(scene_text, code)
        if not r["ok"]:
            return {"ok": False, "error": f"while {doing}:\n{r['error']}", "stage": "setup"}
        says += r["say"]
        cam0 = r["cam"]
        script = ([("idle", _inp())] * 10 + [("walking forward (w held)", _inp(held=["w"]))] * 30
                  + [("moving the mouse", _inp(mdx=12, mdy=-3))] * 10
                  + [("pressing e", _inp(held=["e"], pressed=["e"]))] + [("idle", _inp())] * 5
                  + [("clicking", _inp(click=True))] + [("running (w + shift)", _inp(held=["w", "shift"]))] * 15
                  + [(f"pressing {k}", _inp(pressed=[k], held=[k])) for k in ("f", "space", "r", "q", "1", "enter")]
                  + [("walking sideways (a)", _inp(held=["a"]))] * 10 + [("walking back (s)", _inp(held=["s"]))] * 10
                  + [("looking with arrow keys", _inp(held=["left", "up"]))] * 10)
        moved = 0.0
        for doing, inp in script:
            r = await p.tick(inp, 1 / 30)
            ticks += 1
            if not r["ok"]:
                return {"ok": False, "error": f"while {doing}:\n{r['error']}", "stage": "update"}
            says += r["say"]
            if doing.startswith("walking forward"):
                moved = math.hypot(r["cam"][0] - cam0[0], r["cam"][2] - cam0[2])
        sc = Scene.parse(scene_text)
        groups = {}
        for q in sc.prims:
            groups.setdefault(q.group, []).append(q)
        named = [gname for gname in groups if f'"{gname}' in code or f"'{gname}" in code][:max_probes]
        cx, cz = sc.W / 2, sc.D / 2
        for gname in named:
            ps = groups[gname]
            ox = sum(q.x for q in ps) / len(ps)
            oz = sum(q.z for q in ps) / len(ps)
            oy = sum(q.y + q.h / 2 for q in ps) / len(ps)
            vx, vz = cx - ox, cz - oz
            n = math.hypot(vx, vz) or 1.0
            ex, ez = ox + vx / n * 1.0, oz + vz / n * 1.0
            yaw = math.degrees(math.atan2(ox - ex, oz - ez))
            pitch = math.degrees(math.atan2(oy - 1.6, 1.0))
            for what, inp in [("pressing e", _inp(held=["e"], pressed=["e"])), ("idle", _inp()), ("clicking", _inp(click=True)),
                              ("idle", _inp()), ("pressing f", _inp(held=["f"], pressed=["f"])), ("idle", _inp())]:
                doing = f"{what} next to '{gname}'"
                r = await p.tick(inp, 1 / 30, setcam=[ex, 1.6, ez, yaw, pitch])
                ticks += 1
                if not r["ok"]:
                    return {"ok": False, "error": f"while {doing}:\n{r['error']}", "stage": "interact"}
                says += r["say"]
        doing = "idle after the interactions"
        for _ in range(30):                     # let animations run
            r = await p.tick(_inp(), 1 / 30)
            ticks += 1
            if not r["ok"]:
                return {"ok": False, "error": f"while {doing}:\n{r['error']}", "stage": "update"}
        return {"ok": True, "moved": round(moved, 2), "says": says[:20], "probed": named, "ticks": ticks,
                "ms_per_tick": round((_time.perf_counter() - t0) * 1000 / max(1, ticks), 2)}
    except (TimeoutError, RuntimeError) as e:
        return {"ok": False, "error": f"while {doing}: {e}", "stage": "timeout"}
    finally:
        await p.close()


# --------------------------------------------------------------------------- renderer-facing copy
PRIM_CMDS = ("box", "sphere", "cyl", "cylinder")


class Mirror:
    """The server's copy of the world for the renderer (Renderer accepts it in place of a Scene): the
    automatic shell from the scene header plus the objects, first from the scene lines while they stream
    in, then from the logic process every tick.  `version` bumps on every change, so the renderer re-packs
    only when something changed."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.header = Scene("world")
        self.objs: dict[str, Prim] = {}
        self.wires: dict[str, list] = {}        # latest wire state of every object the logic reported
        self._shell = []
        self.version = 0

    def scene_line(self, line: str) -> bool:
        if not self.header.add_line(line):
            return False
        cmd = line.split()[0].lower()
        if cmd in ("room", "area"):
            self._shell = self.header.shell()
            for p in self.header.prims:                  # the header may have moved them inside the room
                self.objs[p.id] = replace(p)
        elif cmd in PRIM_CMDS:
            p = self.header.prims[-1]
            self.objs[p.id] = replace(p)
        self.version += 1
        return True

    def apply(self, upd, dels=()):
        for wl in upd:
            i, kind, x, y, z, w, h, d, yaw, r, g, b, vis, solid = wl
            group = i.split(".", 1)[0]
            p = Prim(kind, i, x, y, z, w, h, d, (r, g, b), yaw, bool(solid), group, self.header._gid(group))
            p.visible = bool(vis)
            self.objs[i] = p
            self.wires[i] = wl
        for i in dels:
            self.objs.pop(i, None)
            self.wires.pop(i, None)
        if upd or dels:
            self.version += 1

    def set_all(self, objs):
        self.objs, self.wires = {}, {}
        self.apply(objs)
        self.version += 1

    def prims_at(self, t=0.0):
        return self._shell + [p for p in self.objs.values() if getattr(p, "visible", True)], []

    def sky(self):
        return self.header.sky()

    def layout(self):
        """Footprints for the client's minimap: [kind, x, z, w, d, yaw, [r, g, b], solid]."""
        room = self.header.kind == "room"
        return {"kind": self.header.kind, "W": self.header.W, "D": self.header.D,
                "floor": self.header.colors["floor" if room else "ground"],
                "objs": [[p.kind, round(p.x, 3), round(p.z, 3), round(p.w, 3), round(p.d, 3), round(p.yaw, 2),
                          [round(c, 3) for c in p.color], int(p.solid)]
                         for p in self.objs.values() if getattr(p, "visible", True) and not (room and p.y > 2.0)]}


if __name__ == "__main__":
    worker_main()
