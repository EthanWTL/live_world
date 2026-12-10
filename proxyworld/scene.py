"""Proxy scene: boxes / spheres / cylinders described by a tiny line format.

The same text format is what the LLM will write later, so it is kept short,
positional and forgiving (bad lines are skipped and reported, never fatal).

    room   W D H [floor=#hex] [wall=#hex] [ceil=#hex]   enclosed room: floor/walls/ceiling are automatic
    area   W D [ground=#hex] [sky=#hex]                 open area: automatic ground, invisible border
    start  x z [yaw]                                    first-person spawn
    box    id x y z w h d #hex [yaw=deg] [solid=0|1]
    sphere id x y z r #hex [solid=0|1]
    cyl    id x y z r h #hex [solid=0|1]                upright cylinder
    move   group speed x1 z1 x2 z2 ...                  loop through floor waypoints (m/s), facing travel
    spin   group deg_per_s                              turn around the group's own vertical axis

Frame, meters: x to the right, z forward (away from the entrance wall z=0), y up.
A room's inside is x in [0, W], z in [0, D], floor at y = 0.
(x, z) is the footprint center and y is the BOTTOM of the primitive, so anything
standing on the floor has y = 0.  yaw turns clockwise seen from above
(yaw = 90 turns the object's +z side toward +x).
id is "group.part": parts that share a group are one object (one seg id; move/spin
act on the whole group, which should be written facing +z at its first waypoint).
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path

NAMED_COLORS = {
    "white": "#f0f0f0", "black": "#161616", "gray": "#808080", "grey": "#808080",
    "red": "#c0392b", "green": "#3c8d40", "blue": "#2f5fb3", "yellow": "#e5c33a",
    "brown": "#7a5230", "wood": "#a0784f", "orange": "#e07b2a", "beige": "#d8c8a8",
    "pink": "#e59ab5", "purple": "#7b4fa0", "cyan": "#3fb6c6", "silver": "#b8bcc2",
}
DEFAULT_COLORS = {
    "floor": "#9c8466", "wall": "#e6e2da", "ceil": "#f2f2f0",
    "ground": "#6f8f55", "sky": "#9cc4e8",
}
SHELL_T = 0.2          # wall / floor slab thickness (m)
AREA_MARGIN = 150.0    # how far the ground of an open area extends past its border


def parse_color(s: str):
    s = NAMED_COLORS.get(s.strip().lower(), s.strip().lower())
    m = re.fullmatch(r"#?([0-9a-f]{6}|[0-9a-f]{3})", s)
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(round(int(h[i:i + 2], 16) / 255, 4) for i in (0, 2, 4))


def _num(tok: str) -> float:
    v = float(tok.strip(",;()[]"))
    if not math.isfinite(v):
        raise ValueError(tok)
    return v


def _split(toks):
    pos, kw = [], {}
    for t in toks:
        if "=" in t:
            k, v = t.split("=", 1)
            kw[k.strip().lower()] = v.strip()
        else:
            pos.append(t)
    return pos, kw


@dataclass
class Prim:
    kind: str            # "box" | "sphere" | "cyl"
    id: str
    x: float             # footprint center
    y: float             # bottom
    z: float
    w: float             # size along x (sphere/cyl: 2r)
    h: float             # height (sphere: 2r)
    d: float             # size along z (sphere/cyl: 2r)
    color: tuple
    yaw: float = 0.0     # degrees, clockwise from above
    solid: bool = True   # blocks the walker
    group: str = ""
    gid: int = 0         # segmentation id (0 = nothing / sky)

    @property
    def top(self):
        return self.y + self.h

    def half_xz(self):
        """Half extents of the axis-aligned footprint (accounts for yaw)."""
        if self.kind != "box" or abs(self.yaw) % 180 < 1e-6:
            return self.w / 2, self.d / 2
        if abs(abs(self.yaw) % 180 - 90) < 1e-6:
            return self.d / 2, self.w / 2
        c, s = abs(math.cos(math.radians(self.yaw))), abs(math.sin(math.radians(self.yaw)))
        return (self.w * c + self.d * s) / 2, (self.w * s + self.d * c) / 2


@dataclass
class Motion:
    kind: str                 # "move" | "spin"
    speed: float              # m/s for move, deg/s for spin
    path: list                # [(x, z), ...] for move


class Scene:
    def __init__(self, name: str = "scene"):
        self.name = name
        self.kind = None            # "room" | "area" | None until the header line arrives
        self.W, self.D, self.H = 8.0, 8.0, 3.0
        self.colors = {k: parse_color(v) for k, v in DEFAULT_COLORS.items()}
        self.start = None           # (x, z, yaw)
        self.prims: list[Prim] = []
        self.motions: dict[str, Motion] = {}
        self.gids = {"_none": 0, "floor": 1, "wall": 2, "ceiling": 3, "ground": 4}
        self.lines: list[str] = []  # accepted lines, as written
        self.warnings: list[str] = []
        self.version = 0            # bumped on every change (renderer re-packs)
        self._centers = None

    # ---------------------------------------------------------------- parsing
    @classmethod
    def parse(cls, text: str, name: str = "scene") -> "Scene":
        sc = cls(name)
        for ln in text.splitlines():
            sc.add_line(ln)
        return sc

    @classmethod
    def load(cls, path) -> "Scene":
        path = Path(path)
        if path.suffix == ".json":
            return cls.from_json(json.loads(path.read_text()))
        return cls.parse(path.read_text(), name=path.stem)

    def _gid(self, group: str) -> int:
        return self.gids.setdefault(group, len(self.gids))

    def add_line(self, line: str) -> bool:
        """Parse one line. Returns True if the scene changed. Never raises."""
        s = line.strip().strip("`").strip()
        if not s or s.startswith(("#", "//", "--")):          # comment lines / markdown fences
            return False
        s = re.split(r"\s(?:#|//)(?=\s|$)", s)[0].strip()      # trailing " # comment" (colors are #hex)
        toks = s.split()
        cmd = toks[0].lower()
        try:
            ok = self._cmd(cmd, toks[1:])
        except (ValueError, IndexError) as e:
            ok = False
            self.warnings.append(f"bad line ({type(e).__name__}): {s}")
        if ok:
            self.lines.append(s)
            self.version += 1
            self._centers = None
        return ok

    def _cmd(self, cmd, toks) -> bool:
        pos, kw = _split(toks)
        if cmd in ("room", "area"):
            self.kind = cmd
            self.W, self.D = max(1.0, _num(pos[0])), max(1.0, _num(pos[1]))
            if cmd == "room":
                self.H = max(1.8, _num(pos[2])) if len(pos) > 2 else 2.8
            else:
                self.H = 0.0
            for k in ("floor", "wall", "ceil", "ground", "sky"):
                if k in kw and parse_color(kw[k]):
                    self.colors[k] = parse_color(kw[k])
            for p in self.prims:
                self._fit(p)
            return True
        if cmd == "start":
            self.start = (_num(pos[0]), _num(pos[1]), _num(pos[2]) if len(pos) > 2 else 0.0)
            return True
        if cmd in ("box", "sphere", "cyl", "cylinder"):
            return self._add_prim("cyl" if cmd == "cylinder" else cmd, pos, kw)
        if cmd == "move":
            nums = [_num(t) for t in pos[2:]]
            path = list(zip(nums[0::2], nums[1::2]))
            if len(path) < 2:
                raise ValueError("move needs >= 2 waypoints")
            self.motions[pos[0]] = Motion("move", max(0.0, _num(pos[1])), path)
            return True
        if cmd == "spin":
            self.motions[pos[0]] = Motion("spin", _num(pos[1]), [])
            return True
        self.warnings.append(f"unknown command: {cmd}")
        return False

    def _add_prim(self, kind, pos, kw) -> bool:
        pid = pos[0]
        nums, color, rest = [], None, []
        for t in pos[1:]:
            c = parse_color(t) if (t.startswith("#") or t.lower() in NAMED_COLORS) else None
            if c is not None and color is None:
                color = c
                continue
            (rest if color is not None else nums).append(t)
        nums = [_num(t) for t in nums]
        yaw = _num(kw["yaw"]) if "yaw" in kw else (_num(rest[0]) if rest else 0.0)
        if kind == "box":
            x, y, z, w, h, d = nums[:6]
        elif kind == "sphere":
            x, y, z, r = nums[:4]
            w = h = d = 2 * r
        else:
            x, y, z, r, h = nums[:5]
            w = d = 2 * r
        w, h, d = (min(max(abs(v), 0.01), 200.0) for v in (w, h, d))
        group = pid.split(".", 1)[0]
        p = Prim(kind, pid, x, max(0.0, y), z, w, h, d, color or (0.7, 0.7, 0.7),
                 yaw if kind == "box" else 0.0, group=group, gid=self._gid(group))
        p.solid = (kw["solid"] not in ("0", "false", "no")) if "solid" in kw else (p.y < 1.5 and p.top > 0.3)
        self._fit(p)
        self.prims = [q for q in self.prims if q.id != pid] + [p]   # same id again = replace
        return True

    def _fit(self, p: Prim):
        """Keep primitives inside the room (shift, then shrink). Notes what it changed."""
        if self.kind != "room":
            return
        hx, hz = p.half_xz()
        fixed = False
        for attr, half, lim in (("x", hx, self.W), ("z", hz, self.D)):
            v = getattr(p, attr)
            if 2 * half > lim:  # wider than the room: center it (renderer clips at walls)
                if abs(v - lim / 2) > 1e-6:
                    setattr(p, attr, lim / 2)
                    fixed = True
            elif v - half < -1e-6:
                setattr(p, attr, half)
                fixed = True
            elif v + half > lim + 1e-6:
                setattr(p, attr, lim - half)
                fixed = True
        if p.top > self.H + 1e-6:
            p.y = max(0.0, self.H - p.h)
            p.h = min(p.h, self.H)
            fixed = True
        if fixed:
            self.warnings.append(f"moved inside room: {p.id}")

    # ------------------------------------------------------------- geometry
    def shell(self) -> list[Prim]:
        """Automatic floor / walls / ceiling (room) or ground (area)."""
        t, W, D, H, c = SHELL_T, self.W, self.D, self.H, self.colors
        if self.kind == "area":
            m = AREA_MARGIN
            return [Prim("box", "ground", W / 2, -t, D / 2, W + 2 * m, t, D + 2 * m, c["ground"],
                         solid=False, group="ground", gid=4)]
        if self.kind != "room":
            return []
        wall = lambda i, x, z, w, d: Prim("box", i, x, 0.0, z, w, H, d, c["wall"], solid=False, group="wall", gid=2)
        return [
            Prim("box", "floor", W / 2, -t, D / 2, W + 2 * t, t, D + 2 * t, c["floor"], solid=False, group="floor", gid=1),
            Prim("box", "ceiling", W / 2, H, D / 2, W + 2 * t, t, D + 2 * t, c["ceil"], solid=False, group="ceiling", gid=3),
            wall("wall_s", W / 2, -t / 2, W + 2 * t, t),
            wall("wall_n", W / 2, D + t / 2, W + 2 * t, t),
            wall("wall_w", -t / 2, D / 2, t, D),
            wall("wall_e", W + t / 2, D / 2, t, D),
        ]

    def sky(self):
        return self.colors["sky"] if self.kind == "area" else (0.0, 0.0, 0.0)

    def _group_centers(self):
        if self._centers is None:
            acc = {}
            for p in self.prims:
                hx, hz = p.half_xz()
                b = acc.setdefault(p.group, [1e9, 1e9, -1e9, -1e9])
                b[0], b[1] = min(b[0], p.x - hx), min(b[1], p.z - hz)
                b[2], b[3] = max(b[2], p.x + hx), max(b[3], p.z + hz)
            self._centers = {g: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for g, b in acc.items()}
        return self._centers

    def group_pose(self, group: str, t: float):
        """(cx, cz, yaw_deg) of a moving group at time t, or None if it is static."""
        m = self.motions.get(group)
        c0 = self._group_centers().get(group)
        if m is None or c0 is None:
            return None
        if m.kind == "spin":
            return c0[0], c0[1], m.speed * t
        pts = m.path + [m.path[0]]
        seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
        L = sum(seg)
        if L < 1e-6:
            return pts[0][0], pts[0][1], 0.0

        def at(s):
            s %= L
            for (a, b), l in zip(zip(pts, pts[1:]), seg):
                if s <= l and l > 0:
                    u = s / l
                    return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
                s -= l
            return pts[0]

        s = m.speed * t
        x, z = at(s)
        ax, az = at(s - 0.3)            # heading from a short chord: rounds the corners
        bx, bz = at(s + 0.3)
        return x, z, math.degrees(math.atan2(bx - ax, bz - az))

    def prims_at(self, t: float, include_shell=True):
        """All primitives with motions applied at time t -> (static, dynamic)."""
        static = self.shell() if include_shell else []
        dynamic = []
        centers = self._group_centers()
        poses = {g: self.group_pose(g, t) for g in self.motions}
        for p in self.prims:
            gp = poses.get(p.group)
            if gp is None:
                static.append(p)
                continue
            (cx, cz, gyaw), (c0x, c0z) = gp, centers[p.group]
            a = math.radians(gyaw)
            ox, oz = p.x - c0x, p.z - c0z
            dynamic.append(replace(p, x=cx + ox * math.cos(a) + oz * math.sin(a),
                                   z=cz - ox * math.sin(a) + oz * math.cos(a), yaw=p.yaw + gyaw))
        return static, dynamic

    def footprints(self, t: float = 0.0):
        """Solid 2D footprints for the walker: ("obb", x, z, hx, hz, yaw_rad) or ("circ", x, z, r)."""
        st, dy = self.prims_at(t, include_shell=False)
        out = []
        for p in st + dy:
            if not p.solid:
                continue
            if p.kind == "box":
                out.append(("obb", p.x, p.z, p.w / 2, p.d / 2, math.radians(p.yaw)))
            else:
                out.append(("circ", p.x, p.z, p.w / 2))
        return out

    def start_pose(self):
        if not self.start:
            x, z, yaw = self.W / 2, min(1.0, self.D / 2), 0.0
        else:
            x, z, yaw = self.start
        if self.kind:
            x, z = min(max(x, 0.3), self.W - 0.3), min(max(z, 0.3), self.D - 0.3)
            cx, cz = self.W / 2 - x, self.D / 2 - z
            to_c = math.degrees(math.atan2(cx, cz))
            off = abs((yaw - to_c + 180) % 360 - 180)
            if math.hypot(cx, cz) > 0.25 * min(self.W, self.D) and off > 100:   # spawn looks away: face the center
                yaw = to_c
                self._warn_once("start turned toward the scene")
            x0, z0 = x, z
            x, z = self._free_spot(x, z)
            if (x, z) != (x0, z0):          # the model's spawn was inside something; its direction means nothing now
                yaw = self._best_view(x, z)
            elif self._open(x, z, yaw, [p for p in self.prims if p.y < 1.7 and p.top > 1.5]) < 1.0:
                yaw = self._best_view(x, z)
                self._warn_once("start turned away from a wall")
        return (x, z, yaw)

    def _warn_once(self, msg):
        if msg not in self.warnings:
            self.warnings.append(msg)

    def _clearance(self, x, z, parts=None):
        """Distance from (x, z) to the nearest footprint of `parts` (default: the solid ones; negative inside)."""
        best = math.inf
        for p in (parts if parts is not None else self.prims):
            if parts is None and not p.solid:
                continue
            if p.kind != "box":
                best = min(best, math.hypot(x - p.x, z - p.z) - p.w / 2)
                continue
            a = math.radians(p.yaw)
            ox, oz = x - p.x, z - p.z
            lx, lz = abs(ox * math.cos(a) - oz * math.sin(a)) - p.w / 2, abs(ox * math.sin(a) + oz * math.cos(a)) - p.d / 2
            best = min(best, math.hypot(max(lx, 0), max(lz, 0)) if (lx > 0 or lz > 0) else max(lx, lz))
        return best

    def _free_spot(self, x, z, r=0.35):
        """The spawn the model chose, or the most open free floor near it (models often put it inside furniture)."""
        if self._clearance(x, z) >= r:
            return x, z
        for ring in range(1, 40):
            rad, n, best = 0.2 * ring, 8 * ring, None
            for k in range(n):
                a = 2 * math.pi * k / n
                px, pz = x + rad * math.sin(a), z + rad * math.cos(a)
                if r <= px <= self.W - r and r <= pz <= self.D - r:
                    c = self._clearance(px, pz)
                    if c >= r and (best is None or c > best[0]):
                        best = (c, px, pz)
            if best:
                self._warn_once("start moved to free floor")
                return round(best[1], 3), round(best[2], 3)
        return x, z

    def _open(self, x, z, yaw, parts=None, far=30.0):
        """How far the floor ahead of (x, z) along yaw is free of `parts` (2D sphere tracing)."""
        dx, dz = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
        d = 0.0
        while d < far:
            px, pz = x + dx * d, z + dz * d
            if not (0.0 <= px <= self.W and 0.0 <= pz <= self.D):
                return d
            c = self._clearance(px, pz, parts)
            if c < 0.05:
                return d
            d += max(c, 0.05)
        return far

    def _best_view(self, x, z, eye=1.6):
        """The direction from (x, z) that shows the most objects, preferring open views."""
        tall = [p for p in self.prims if p.y < eye + 0.1 and p.top > eye - 0.1]       # parts at eye level block the view
        cs = [(cx, cz) for g, (cx, cz) in self._group_centers().items() if math.hypot(cx - x, cz - z) > 0.8]

        def score(a):
            seen = sum(abs((math.degrees(math.atan2(cx - x, cz - z)) - a + 180) % 360 - 180) < 33 for cx, cz in cs)
            return seen + 0.5 * min(self._open(x, z, a, tall), 4.0) / 4.0
        return max((k * 15.0 for k in range(24)), key=score)

    # ------------------------------------------------------------- io
    def to_json(self) -> dict:
        return {
            "name": self.name, "kind": self.kind, "W": self.W, "D": self.D, "H": self.H,
            "colors": self.colors, "start": self.start_pose(),
            "prims": [asdict(p) for p in self.prims],
            "motions": {g: asdict(m) for g, m in self.motions.items()},
            "groups": self.gids, "lines": self.lines, "warnings": self.warnings[-50:],
        }

    @classmethod
    def from_json(cls, js: dict) -> "Scene":
        return cls.parse("\n".join(js["lines"]), name=js.get("name", "scene"))
