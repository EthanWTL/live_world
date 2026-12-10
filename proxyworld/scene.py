"""Proxy scene: boxes / spheres / cylinders described by a tiny line format.

The same text format is what the LLM will write later, so it is kept short,
positional and forgiving (bad lines are skipped and reported, never fatal).

    room   W D H [floor=#hex] [wall=#hex] [ceil=#hex]   enclosed room: floor/walls/ceiling are automatic
    area   W D [ground=#hex] [sky=#hex]                 open area: automatic ground, invisible border
    annex  id x0 z0 W D [H] [floor= wall= ceil=]        one more room next to the room (inside x0..x0+W, z0..z0+D),
                                                        its own automatic floor/walls/ceiling; rooms only
    opening id x z w h [y]                              a hole through the wall nearest (x, z): w wide, h high, from
                                                        height y (0 = a doorway the player can walk through)
    start  x z [yaw]                                    first-person spawn
    box    id x y z w h d #hex [yaw=deg] [solid=0|1]
    sphere id x y z r #hex [solid=0|1]
    cyl    id x y z r h #hex [solid=0|1]                upright cylinder
    move   group speed x1 z1 x2 z2 ...                  loop through floor waypoints (m/s), facing travel
    spin   group deg_per_s                              turn around the group's own vertical axis
    remove name                                         delete parts / an annex / an opening written earlier (edits)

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
    raw: tuple = None    # (x, y, z, w, h, d) as written, before it was fitted into a room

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


@dataclass
class Room:
    """One enclosed room: inside x0..x1, z0..z1, floor at 0, ceiling at H. The main room is (0, 0, W, D)."""
    id: str
    x0: float
    z0: float
    x1: float
    z1: float
    H: float
    floor: tuple
    wall: tuple
    ceil: tuple

    def gap(self, x, z):
        """Distance from (x, z) to this room's inside (0 inside)."""
        return math.hypot(max(self.x0 - x, 0.0, x - self.x1), max(self.z0 - z, 0.0, z - self.z1))


@dataclass
class Opening:
    id: str
    x: float
    z: float
    w: float
    h: float
    y: float = 0.0


class Scene:
    def __init__(self, name: str = "scene"):
        self.name = name
        self.kind = None            # "room" | "area" | None until the header line arrives
        self.W, self.D, self.H = 8.0, 8.0, 3.0
        self.colors = {k: parse_color(v) for k, v in DEFAULT_COLORS.items()}
        self.start = None           # (x, z, yaw)
        self.prims: list[Prim] = []
        self.annexes: list[Room] = []
        self.openings: list[Opening] = []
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
        if cmd == "annex":
            return self._add_annex(pos, kw)
        if cmd == "opening":
            if len(pos) < 5:
                raise ValueError("opening id x z w h [y]")
            x, z, w, h = (_num(t) for t in pos[1:5])
            o = Opening(pos[0], x, z, min(max(abs(w), 0.2), 50.0), min(max(abs(h), 0.2), 50.0),
                        max(0.0, _num(pos[5])) if len(pos) > 5 else 0.0)
            self.openings = [q for q in self.openings if q.id != o.id] + [o]
            return True
        if cmd == "remove":
            name = pos[0]
            hit = lambda i: i == name or i.startswith(name + ".")
            n = len(self.prims) + len(self.annexes) + len(self.openings)
            self.prims = [p for p in self.prims if not hit(p.id)]
            self.annexes = [r for r in self.annexes if not hit(r.id)]
            self.openings = [o for o in self.openings if not hit(o.id)]
            self.motions.pop(name, None)
            if len(self.prims) + len(self.annexes) + len(self.openings) == n:
                self.warnings.append(f"remove: nothing called {name}")
                return False
            for p in self.prims:          # parts of a removed annex go back into the remaining rooms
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
        p.raw = (p.x, p.y, p.z, p.w, p.h, p.d)
        p.solid = (kw["solid"] not in ("0", "false", "no")) if "solid" in kw else (p.y < 1.5 and p.top > 0.3)
        self._fit(p)
        self.prims = [q for q in self.prims if q.id != pid] + [p]   # same id again = replace
        return True

    def _add_annex(self, pos, kw) -> bool:
        if self.kind == "area":
            raise ValueError("annex needs a room (an area's walls are boxes)")
        rid = pos[0]
        x0, z0, W, D = (_num(t) for t in pos[1:5])
        W, D = min(max(abs(W), 1.0), 200.0), min(max(abs(D), 1.0), 200.0)
        H = max(1.8, _num(pos[5])) if len(pos) > 5 else self.H
        col = lambda k: parse_color(kw[k]) if k in kw and parse_color(kw[k]) else self.colors[k]
        r = Room(rid, x0, z0, x0 + W, z0 + D, H, col("floor"), col("wall"), col("ceil"))
        self.annexes = [a for a in self.annexes if a.id != rid]
        self._place_annex(r)
        self.annexes.append(r)
        for p in self.prims:                   # parts written before it may belong in it
            self._fit(p)
        return True

    def _place_annex(self, r: Room, reach=0.6):
        """Rooms share one wall SHELL_T thick: an annex written touching, slightly into or slightly away from
        another room is moved (at most `reach` m) so the wall between them is exactly SHELL_T."""
        t = SHELL_T
        for q in self.rooms():
            if q.id == r.id:
                continue
            ox = min(r.x1, q.x1) - max(r.x0, q.x0)       # overlap of the two insides along x / z
            oz = min(r.z1, q.z1) - max(r.z0, q.z0)
            moves = []
            if ox > 0.3:
                moves += [(0.0, q.z1 + t - r.z0), (0.0, q.z0 - t - r.z1)]   # north / south of q
            if oz > 0.3:
                moves += [(q.x1 + t - r.x0, 0.0), (q.x0 - t - r.x1, 0.0)]   # east / west of q
            ok = [m for m in moves if abs(m[0]) + abs(m[1]) <= reach]
            if ok:
                dx, dz = min(ok, key=lambda m: abs(m[0]) + abs(m[1]))
                if abs(dx) + abs(dz) > 1e-6:
                    r.x0, r.x1, r.z0, r.z1 = r.x0 + dx, r.x1 + dx, r.z0 + dz, r.z1 + dz
                    self.warnings.append(f"annex {r.id} moved {dx:+.2f} {dz:+.2f} to leave a {t} m wall")
                return

    def rooms(self) -> list[Room]:
        """The main room and its annexes (none for an open area)."""
        if self.kind != "room":
            return []
        c = self.colors
        return [Room("room", 0.0, 0.0, self.W, self.D, self.H, c["floor"], c["wall"], c["ceil"])] + self.annexes

    def _fit(self, p: Prim):
        """Keep a primitive inside the room it is in, or the nearest one (shift, then shrink). Always starts from
        the values as written, so it can run again when rooms arrive or change."""
        if p.raw is not None:
            p.x, p.y, p.z, p.w, p.h, p.d = p.raw
        if self.kind != "room":
            return
        q = min(self.rooms(), key=lambda r: r.gap(p.x, p.z))
        hx, hz = p.half_xz()
        fixed = False
        for attr, half, lo, hi in (("x", hx, q.x0, q.x1), ("z", hz, q.z0, q.z1)):
            v = getattr(p, attr)
            if 2 * half > hi - lo:  # wider than the room: center it (renderer clips at walls)
                if abs(v - (lo + hi) / 2) > 1e-6:
                    setattr(p, attr, (lo + hi) / 2)
                    fixed = True
            elif v - half < lo - 1e-6:
                setattr(p, attr, lo + half)
                fixed = True
            elif v + half > hi + 1e-6:
                setattr(p, attr, hi - half)
                fixed = True
        if p.top > q.H + 1e-6:
            p.y = max(0.0, q.H - p.h)
            p.h = min(p.h, q.H)
            fixed = True
        if fixed:
            self._warn_once(f"moved inside room: {p.id}")

    # ------------------------------------------------------------- geometry
    def _walls(self):
        """Wall bands of all rooms. A band is one straight wall SHELL_T thick: axis "x" runs along x with its
        near face at z = pos, axis "z" runs along z with its near face at x = pos.  A wall two rooms share is one
        band (as tall as the taller room).  Returns [{axis, pos, segs: [(a, b, H, color, id)], holes: [Opening]}]."""
        t, bands = SHELL_T, []
        for q in self.rooms():
            for side, axis, pos, a, b in (("s", "x", q.z0 - t, q.x0 - t, q.x1 + t), ("n", "x", q.z1, q.x0 - t, q.x1 + t),
                                          ("w", "z", q.x0 - t, q.z0, q.z1), ("e", "z", q.x1, q.z0, q.z1)):
                band = next((bd for bd in bands if bd["axis"] == axis and abs(bd["pos"] - pos) < 0.03), None)
                if band is None:
                    band = {"axis": axis, "pos": pos, "raw": [], "holes": []}
                    bands.append(band)
                band["raw"].append((a, b, q.H, q.wall, "wall_" + side))
        for bd in bands:                       # elementary intervals: tallest wall wins, the first room's color
            cuts = sorted({v for s in bd["raw"] for v in s[:2]})
            segs = []
            for u, v in zip(cuts, cuts[1:]):
                cover = [s for s in bd["raw"] if s[0] <= u + 1e-9 and s[1] >= v - 1e-9]
                if not cover:
                    continue
                H, color, wid = max(s[2] for s in cover), cover[0][3], cover[0][4]
                if segs and segs[-1][1] == u and segs[-1][2:] == (H, color, wid):
                    segs[-1] = (segs[-1][0], v, H, color, wid)
                else:
                    segs.append((u, v, H, color, wid))
            bd["segs"] = segs
        for o in self.openings:                # each opening cuts the band nearest to it
            best, bd_best = 0.6, None
            for bd in bands:
                along, across = (o.x, o.z) if bd["axis"] == "x" else (o.z, o.x)
                if any(s[0] - 0.05 <= along <= s[1] + 0.05 for s in bd["segs"]):
                    dist = abs(across - (bd["pos"] + t / 2))
                    if dist < best:
                        best, bd_best = dist, bd
            if bd_best is None:
                self._warn_once(f"opening {o.id}: no wall within 0.6 m of ({o.x}, {o.z})")
            else:
                bd_best["holes"].append(o)
        return bands

    def shell(self) -> list[Prim]:
        """Automatic floor / walls / ceiling of every room (walls with their openings cut out), or ground (area)."""
        t, c = SHELL_T, self.colors
        if self.kind == "area":
            m, W, D = AREA_MARGIN, self.W, self.D
            return [Prim("box", "ground", W / 2, -t, D / 2, W + 2 * m, t, D + 2 * m, c["ground"],
                         solid=False, group="ground", gid=4)]
        if self.kind != "room":
            return []
        out = []
        for q in self.rooms():
            W, D, cx, cz = q.x1 - q.x0, q.z1 - q.z0, (q.x0 + q.x1) / 2, (q.z0 + q.z1) / 2
            out.append(Prim("box", "floor", cx, -t, cz, W + 2 * t, t, D + 2 * t, q.floor, solid=False, group="floor", gid=1))
            out.append(Prim("box", "ceiling", cx, q.H, cz, W + 2 * t, t, D + 2 * t, q.ceil, solid=False, group="ceiling", gid=3))
        for bd in self._walls():
            pieces = [(a, b, 0.0, H, color, wid) for a, b, H, color, wid in bd["segs"]]
            for o in bd["holes"]:              # cut the hole out of every piece it overlaps
                along = o.x if bd["axis"] == "x" else o.z
                h0, h1, y0, y1 = along - o.w / 2, along + o.w / 2, o.y, o.y + o.h
                nxt = []
                for a, b, lo, hi, color, wid in pieces:
                    if h1 <= a or h0 >= b or y1 <= lo or y0 >= hi:
                        nxt.append((a, b, lo, hi, color, wid))
                        continue
                    ia, ib = max(a, h0), min(b, h1)
                    nxt += [(a, ia, lo, hi, color, wid), (ib, b, lo, hi, color, wid),
                            (ia, ib, lo, max(lo, y0), color, wid), (ia, ib, min(hi, y1), hi, color, wid)]
                pieces = [p for p in nxt if p[1] - p[0] > 0.005 and p[3] - p[2] > 0.005]
            for a, b, lo, hi, color, wid in pieces:
                if bd["axis"] == "x":
                    out.append(Prim("box", wid, (a + b) / 2, lo, bd["pos"] + t / 2, b - a, hi - lo, t, color,
                                    solid=False, group="wall", gid=2))
                else:
                    out.append(Prim("box", wid, bd["pos"] + t / 2, lo, (a + b) / 2, t, hi - lo, b - a, color,
                                    solid=False, group="wall", gid=2))
        return out

    def walk_spec(self):
        """Where the player may stand, before the body radius: ("room", x0, z0, x1, z1) per room and
        ("way", axis, pos, a, b) per opening that reaches the floor (the passage through its wall band)."""
        rooms = [("room", q.x0, q.z0, q.x1, q.z1) for q in self.rooms()]
        ways = []
        for bd in self._walls() if rooms else []:
            for o in bd["holes"]:
                if o.y <= 0.3 and o.h >= 1.4:
                    along = o.x if bd["axis"] == "x" else o.z
                    ways.append(("way", bd["axis"], bd["pos"], along - o.w / 2, along + o.w / 2))
        return rooms + ways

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
