"""Reference memory, geometry: the surface ledger, G-buffers with stable surface identity, projection and the warp.

Conventions are the renderer's (camera.py, render.py):
  - plan frame: x right, y up, z forward; a camera is Pose(x, z, yaw, pitch, eye), axes from camera.basis();
  - image of W x H pixels: pixel (i, j) looks through its centre, i.e. continuous image coordinates (j + .5, i + .5);
    fx = fy = (W / 2) / tan(hfov / 2), principal point (W / 2, H / 2);
  - a point with camera coordinates X (along right), Y (along up), Z (along forward) lands at
    x = fx X / Z + W / 2, y = -fx Y / Z + H / 2, so in pixel (floor(y), floor(x));
  - depth is z-depth along the camera axis (Z above), not the length of the ray.
  (camera.c2w_opencv gives the same camera in OpenCV axes and the world W' = (x, -y, z); tests check both agree.)

Surface identity:
  - a *part* is one primitive (an object part "fridge.door", or a shell piece: floor / wall / ceiling / ground);
  - a *part version* (uid) is part id + shape + colour: moving or turning a part keeps its uid (its surface cells are
    in the part's own frame), resizing or recolouring it makes a new uid (old pictures of it no longer count),
    switching back reuses the old uid.  Shell pieces are static; their uid includes where they are;
  - every part version is cut into a fixed grid of surface cells (box: 6 face grids; sphere: latitude x longitude;
    cylinder: side angle x height plus two polar caps), with each cell's real area.  The ledger is the finite set of
    all cells of the scene, built from the scene itself (not from what has been seen): coverage is cells seen / cells
    that exist;
  - a part version not in the scene right now may come back (a lamp switched off and on), so pool pictures of it are
    worth keeping, but not one per colour of a part whose colour keeps changing: the *valued* cells are those of the
    versions in the scene now and, of each part's other versions, of the keep_dead ones there most recently and of
    the one there longest in all (a TV's 'off' colour while it pulses through its 'on' colours);
  - a pixel's surface id (sid) is uid * 8 + face; its cell is a global cell index (or -1: no surface / not recorded).
"""
from __future__ import annotations

import itertools
import math
import threading
from dataclasses import dataclass, field

import numpy as np
import torch

from .camera import Pose, basis

KINDS = ("box", "sphere", "cyl")
SHELL_GROUPS = ("floor", "wall", "ceiling", "ground")
# box faces: 0 +x, 1 -x, 2 +y, 3 -y, 4 +z, 5 -z (part-local axes); sphere: 0; cylinder: 0 side, 1 top, 2 bottom
BOX_NORMALS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


@dataclass
class GeoCfg:
    cell_obj: float = 0.08          # m, surface cell size on objects
    cell_shell: float = 0.25        # m, on floor / walls / ceiling / ground
    max_cells_axis: int = 256       # per face axis (a bigger face gets bigger cells)
    region: float = 2.0             # m, floor / wall / ceiling statistics are kept per region of this size
    ground_margin: float = 3.0      # m, open areas: the ground is recorded this far past the area's border
    keep_dead: int = 3              # a part's gone versions whose pictures stay valued: the latest (+ the longest one)
    # a pixel counts as a sample of its cell when it is not on an id boundary and it is not seen too obliquely
    cos_min: float = 0.15
    min_samples: int = 3            # tier 1 ("usable"): at least this many samples of the cell in one picture
    good_samples: int = 12          # tier 2 ("good"): this many samples ...
    good_cos: float = 0.5           # ... and seen at most ~60 degrees off the normal on average
    # warp: a source pixel matches a target point when its surface id is the same and its z-depth agrees within
    dz_abs: float = 0.02            # m
    dz_rel: float = 0.01            # x depth, plus half a pixel's depth change on a slanted surface
    face_cos: float = 0.02          # and the point's own normal faces the source camera (cosine above this)


def fx_of(W: int, hfov: float) -> float:
    return (W / 2) / math.tan(math.radians(hfov) / 2)


def cam_rows(pose: Pose):
    """Camera origin (plan frame) and the 3x3 matrix whose rows are right, up, forward."""
    f, r, u = basis(float(pose.yaw), float(pose.pitch))
    return (float(pose.x), float(pose.eye), float(pose.z)), (r, u, f)


def project(points: np.ndarray, pose: Pose, W: int, H: int, hfov: float):
    """Plan-frame points (n, 3) -> continuous image coordinates (n, 2) and z-depth (n,). (numpy, for tests/tools)"""
    o, R = cam_rows(pose)
    q = np.asarray(points, np.float64) - np.asarray(o)
    cam = q @ np.asarray(R, np.float64).T
    fx = fx_of(W, hfov)
    Z = cam[:, 2]
    xy = np.stack([fx * cam[:, 0] / Z + W / 2, -fx * cam[:, 1] / Z + H / 2], 1)
    return xy, Z


def unproject(depth: np.ndarray, pose: Pose, hfov: float) -> np.ndarray:
    """z-depth image (H, W) -> plan-frame points (H, W, 3) through the pixel centres. (numpy, for tests/tools)"""
    H, W = depth.shape
    fx = fx_of(W, hfov)
    jj, ii = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
    X, Y = (jj - W / 2) / fx * depth, -(ii - H / 2) / fx * depth
    o, (r, u, f) = cam_rows(pose)
    return (np.asarray(o) + X[..., None] * np.asarray(r) + Y[..., None] * np.asarray(u)
            + depth[..., None] * np.asarray(f))


class Snap:
    """A frozen scene for a renderer working off the main thread: the primitives of one instant (the main loop takes
    them from the Mirror in one go; Mirror replaces Prim objects instead of changing them, so the list stays put)."""
    _ids = itertools.count(1)

    def __init__(self, prims, sky):
        self.prims, self._sky = prims, tuple(sky)
        self.version = next(Snap._ids)        # unique: the renderer caches its packs by (id, version)

    def prims_at(self, t=0.0):
        return self.prims, []

    def sky(self):
        return self._sky


# --------------------------------------------------------------------------------------------- the ledger
@dataclass(eq=False)
class PartV:
    uid: int
    pid: str
    group: str
    kind: str
    dims: tuple             # w, h, d
    color: tuple
    shell: bool
    off: int                # first global cell
    n: int                  # number of cells
    grid: tuple             # box: 6 x (nu, nv, face offset, u0, u1, v0, v1); sphere: (nlat, nlon); cyl: (na, nh, nr)
    item: int               # objects: their group's item; shell: -1 (regions per cell)
    rules: dict = field(default_factory=dict)    # exclusion rule -> faces it left out (effective statistics)
    at: tuple = ()          # what its rules were computed for: objects their pose (x, y, z, yaw) and rooms, shell rooms
    # its life at the newest instants (ticks): alive since (-1: not now), last alive, alive in all (stretches ended)
    since: int = -1
    last: int = -1
    life: int = 0


@dataclass
class _Hist:
    """The versions of one part id over time (see Ledger.sync): which ones are alive, the dead ones in the order they
    were last alive (the latest last), and which ones' cells are valued."""
    alive: set = field(default_factory=set)
    dead: dict = field(default_factory=dict)     # uid -> None
    best: int = -1                               # the dead version alive longest in all (-1: none)
    val: set = field(default_factory=set)


def _n(size, cs, cap, lo=1):
    return int(min(cap, max(lo, math.ceil(size / cs - 1e-9))))


def _inside(rooms, x, z, pad=0.0):
    return any(x0 - pad <= x <= x1 + pad and z0 - pad <= z <= z1 + pad for x0, z0, x1, z1 in rooms)


def _inside_all(rooms, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    m = np.zeros(len(x), bool)
    for x0, z0, x1, z1 in rooms:
        m |= (x >= x0) & (x <= x1) & (z >= z0) & (z <= z1)
    return m


def _ground_window(p, f, area_rect, margin):
    """The part of box face f of an open area's ground (axis-aligned) within margin of the area -> (u0, u1, v0, v1)
    in the face's coordinates (as in Ledger._cells); all 0 (nothing recorded) for a side farther away."""
    ax0, az0, ax1, az1 = area_rect
    w, d = float(p.w), float(p.d)
    x0, z0 = float(p.x) - w / 2, float(p.z) - d / 2
    xa, xb = (ax0 - margin - x0) / w, (ax1 + margin - x0) / w       # the window, in 0..1 of the box along x / z
    za, zb = (az0 - margin - z0) / d, (az1 + margin - z0) / d
    cl = lambda v: min(1.0, max(0.0, v))
    if f in (2, 3):                                                 # top / bottom: u along x, v along z
        return cl(xa), cl(xb), cl(za), cl(zb)
    if f in (0, 1):                                                 # the +x / -x side: u along z, v along y
        return (cl(za), cl(zb), 0.0, 1.0) if xa <= (1.0 if f == 0 else 0.0) <= xb else (0.0, 0.0, 0.0, 0.0)
    return (cl(xa), cl(xb), 0.0, 1.0) if za <= (1.0 if f == 4 else 0.0) <= zb else (0.0, 0.0, 0.0, 0.0)


def _obj_rules(p, rooms) -> dict:
    """The exclusion rules of an object part where it is now -> {rule: [faces it leaves out]}."""
    rules = {}
    if p.y <= 0.01 and p.kind in ("box", "cyl"):
        rules["stands on the floor"] = [3 if p.kind == "box" else 2]
    if p.kind == "box" and rooms:
        yaw = math.radians(p.yaw)
        cy, sy = math.cos(yaw), math.sin(yaw)
        for f in (0, 1, 4, 5):
            nx, _, nz = BOX_NORMALS[f]
            lx, lz = nx * p.w / 2, nz * p.d / 2                    # the side's centre (part frame) and normal, in the world
            fx, fz = p.x + lx * cy + lz * sy, p.z - lx * sy + lz * cy
            wx, wz = nx * cy + nz * sy, -nx * sy + nz * cy
            if not _inside(rooms, fx + 0.04 * wx, fz + 0.04 * wz) and _inside(rooms, fx - 0.04 * wx, fz - 0.04 * wz):
                rules.setdefault("touches a wall", []).append(f)
    return rules


def _obj_eff(faces: np.ndarray, rules: dict) -> np.ndarray:
    eff = np.ones(len(faces), bool)
    for fs in rules.values():
        eff &= ~np.isin(faces, fs)
    return eff


def _shell_eff(group, faces, wc, nw, rooms):
    """The effective cells of a shell piece among the rooms there are now (cells' faces, world centres and normals)
    -> (eff, rules {rule: [faces it leaves out]})."""
    rules = {}
    if group in ("floor", "ground"):                       # seen from inside: the top of a floor / ground,
        eff = faces == 2
    elif group == "ceiling":                               # the bottom of a ceiling,
        eff = faces == 3
    else:                                                  # the wall faces that face a room
        out_pt = wc + 0.05 * nw
        eff = (faces != 2) & (faces != 3) & _inside_all(rooms, out_pt[:, 0], out_pt[:, 2])
    if group in ("floor", "ceiling") and rooms:            # the slab runs on under the walls: not visible
        under = ~_inside_all(rooms, wc[:, 0], wc[:, 2])
        eff &= ~under
        if under.any():
            rules["under a wall"] = [2 if group == "floor" else 3]
    rules["shell sides that cannot be seen from inside"] = sorted(set(faces[~eff].tolist()))
    return eff, rules


class Ledger:
    """The finite set of surface cells of the scene (see the module docstring) and per-cell facts:
    area (m^2), uid, face, item (an object group, or a region of floor / wall / ceiling), eff (counts in the
    'effective' statistics: see EXCLUSIONS), alive (belongs to a part version that is in the scene right now) and
    valued (pool pictures of it are worth keeping: its version is alive or, of its part's versions not alive now, one
    of the cfg.keep_dead alive most recently or the one alive longest in all).
    Alive and valued follow the newest instant synced; alive time is counted in ticks between newest instants."""

    EXCLUSIONS = (
        "shell faces that cannot be seen from inside (floor / ground bottom and sides, ceiling top/sides, wall "
        "tops/ends, wall faces that do not face a room)",
        "floor / ceiling cells whose centre is under a wall (outside every room)",
        "the bottom of a part standing on the floor where it is now (y <= 1 cm)",
        "a box side that touches a wall where the part is now (its outside, 4 cm out, is in no room)",
        "open areas: ground (any face of it) more than ground_margin past the area's border is not recorded at all",
    )

    def __init__(self, cfg: GeoCfg | None = None):
        self.cfg = cfg or GeoCfg()
        self.lock = threading.RLock()
        self.parts: list[PartV] = []
        self.by_key: dict = {}
        self.items: list[dict] = []                 # {name, kind: object|shell, group}
        self.item_ix: dict = {}
        self.n = 0
        cap = 1 << 14
        self.area = np.zeros(cap, np.float32)
        self.uid = np.zeros(cap, np.int32)
        self.face = np.zeros(cap, np.int8)
        self.item = np.zeros(cap, np.int32)
        self.eff = np.zeros(cap, bool)
        self.alive = np.zeros(cap, bool)
        self.valued = np.zeros(cap, bool)
        self.alive_tick = -1
        self.alive_uids: set = set()
        self.hist: dict[str, _Hist] = {}            # part id -> its versions over time
        self.version = 0

    # -- registration
    def _item(self, name, kind, group):
        i = self.item_ix.get(name)
        if i is None:
            i = self.item_ix[name] = len(self.items)
            self.items.append({"name": name, "kind": kind, "group": group})
        return i

    def _grow(self, need):
        cap = len(self.area)
        if need <= cap:
            return
        while cap < need:
            cap *= 2
        for k in ("area", "uid", "face", "item", "eff", "alive", "valued"):
            a = getattr(self, k)
            b = np.zeros(cap, a.dtype)
            b[:len(a)] = a
            setattr(self, k, b)

    @staticmethod
    def key(p, shell):
        r3 = lambda v: round(float(v), 3)
        col = tuple(r3(c) for c in p.color)
        k = (p.id, p.kind, r3(p.w), r3(p.h), r3(p.d), col)
        return ("shell",) + k + (round(p.x, 2), round(p.y, 2), round(p.z, 2)) if shell else k

    def sync(self, shell, objs, rooms, area_rect=None, tick=None):
        """Register every part version of one instant (shell pieces + object parts; rooms: [(x0, z0, x1, z1)]).
        Returns {id(prim): PartV}. With tick, if it is the newest instant, also: this instant's parts become the alive
        ones (and the valued cells follow), a part that moved or turned since gets the exclusion rules of where it is
        now, and a shell piece those among the rooms there are now (a live edit added or removed a room)."""
        out = {}
        with self.lock:
            newest = tick is not None and tick >= self.alive_tick
            rk = tuple(map(tuple, rooms))
            for sh, prims in ((True, shell), (False, objs)):
                for p in prims:
                    if p.kind not in KINDS:
                        continue
                    k = self.key(p, sh)
                    pv = self.by_key.get(k)
                    if pv is None:
                        pv = self._register(p, sh, k, rooms, area_rect)
                    elif newest and not sh and pv.at != (p.x, p.y, p.z, p.yaw, rk):
                        self._repose(pv, p, rooms, rk)
                    elif newest and sh and pv.at != rk:
                        self._reshell(pv, p, rooms, rk, area_rect)
                    out[id(p)] = pv
            if newest:
                uids = {pv.uid for pv in out.values()}
                if uids != self.alive_uids:
                    self._live(uids, tick)
                    self.version += 1
                self.alive_tick = tick
        return out

    def _live(self, uids, tick):
        """The part versions uids are the alive ones from the newest instant tick on: their cells, each version's
        life, and the valued cells of the part ids whose versions changed (only those are looked at)."""
        old, touched = self.alive_uids, set()
        for u in sorted(old - uids):                       # gone (alive until the last newest instant)
            pv = self.parts[u]
            self.alive[pv.off:pv.off + pv.n] = False
            pv.life += tick - pv.since
            pv.since, pv.last = -1, self.alive_tick
            h = self.hist[pv.pid]
            h.alive.discard(u)
            h.dead[u] = None
            if h.best < 0 or self._lived(u) > self._lived(h.best):
                h.best = u
            touched.add(pv.pid)
        for u in sorted(uids - old):                       # new, or back
            pv = self.parts[u]
            self.alive[pv.off:pv.off + pv.n] = True
            pv.since = tick
            h = self.hist.setdefault(pv.pid, _Hist())
            h.alive.add(u)
            if u in h.dead:
                del h.dead[u]
                if h.best == u:
                    h.best = max(h.dead, key=self._lived, default=-1)
            touched.add(pv.pid)
        for pid in touched:
            h = self.hist[pid]
            val = h.alive | set(itertools.islice(reversed(h.dead), self.cfg.keep_dead)) | ({h.best} - {-1})
            for u in h.val ^ val:
                pv = self.parts[u]
                self.valued[pv.off:pv.off + pv.n] = u in val
            h.val = val
        self.alive_uids = uids

    def _lived(self, u):
        """Which of two dead versions counts as alive longer: in all, then the one alive more recently."""
        pv = self.parts[u]
        return pv.life, pv.last, u

    def _repose(self, pv, p, rooms, rk):
        """An object part version somewhere else now (moved / turned, or the rooms changed): its rules again."""
        pv.at = (p.x, p.y, p.z, p.yaw, rk)
        rules = _obj_rules(p, rooms)
        if rules != pv.rules:
            sl = slice(pv.off, pv.off + pv.n)
            self.eff[sl] = _obj_eff(self.face[sl], rules)
            pv.rules = rules
            self.version += 1

    def _reshell(self, pv, p, rooms, rk, area_rect):
        """A shell piece among other rooms now (a live edit added or removed one next to it; its key has no rooms in
        it): which of its faces face a room and which cells lie under a wall again, and so its regions."""
        pv.at = rk
        _, _, faces, wc, nw = self._cells(p, pv.dims, True, pv.group, area_rect)
        eff, pv.rules = _shell_eff(pv.group, faces, wc, nw, rooms)
        item = self._regions(pv.group, wc, nw, eff)
        sl = slice(pv.off, pv.off + pv.n)
        if not (np.array_equal(eff, self.eff[sl]) and np.array_equal(item, self.item[sl])):
            self.item = self.item.copy()                   # (arrays() hands out views of item: they stay as they were)
            self.eff[sl], self.item[sl] = eff, item
            self.version += 1

    def _register(self, p, shell, key, rooms, area_rect):
        group = p.group if not shell else (p.group if p.group in SHELL_GROUPS else "wall")
        dims = (float(p.w), float(p.h), float(p.d))
        grid, areas, faces, wc, nw = self._cells(p, dims, shell, group, area_rect)
        n = len(areas)
        rk = tuple(map(tuple, rooms))
        if shell:                                                  # (the rooms now: sync updates them)
            eff, rules = _shell_eff(group, faces, wc, nw, rooms)
        else:                                                      # (where the part is now: sync updates them)
            rules = _obj_rules(p, rooms)
            eff = _obj_eff(faces, rules)
        with self.lock:
            off = self.n
            self._grow(off + n)
            uid = len(self.parts)
            sl = slice(off, off + n)
            self.area[sl], self.uid[sl], self.face[sl], self.eff[sl] = areas, uid, faces, eff
            if shell:
                self.item[sl] = self._regions(group, wc, nw, eff)
                item = -1
            else:
                item = self._item(p.group, "object", p.group)
                self.item[sl] = item
            pv = PartV(uid, p.id, group, p.kind, dims, tuple(p.color), shell, off, n, grid, item, rules,
                       rk if shell else (p.x, p.y, p.z, p.yaw, rk))
            self.parts.append(pv)
            self.by_key[key] = pv
            self.n = off + n
            self.version += 1
        return pv

    def _cells(self, p, dims, shell, group, area_rect):
        """The surface cells of a part version of size dims (w, h, d) where p is -> (grid, areas, faces, world
        centres, world normals)."""
        c = self.cfg
        cs = c.cell_shell if shell else c.cell_obj
        cap = c.max_cells_axis
        w, h, d = dims
        # per-cell: local centre (part frame, relative to the bottom centre), area, face
        if p.kind == "box":
            sizes = ((d, h), (d, h), (w, d), (w, d), (w, h), (w, h))
            grid, centers, areas, faces, off = [], [], [], [], 0
            for f, (su, sv) in enumerate(sizes):
                u0, u1, v0, v1 = 0.0, 1.0, 0.0, 1.0
                if shell and group == "ground" and area_rect is not None:       # record only near the area
                    u0, u1, v0, v1 = _ground_window(p, f, area_rect, c.ground_margin)
                rec = u1 > u0 and v1 > v0                                       # (else no cell on this face)
                nu, nv = (_n(su * (u1 - u0), cs, cap), _n(sv * (v1 - v0), cs, cap)) if rec else (0, 0)
                grid.append((nu, nv, off, u0, u1, v0, v1))
                iu, iv = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
                un = u0 + (iu.ravel() + 0.5) / max(nu, 1) * (u1 - u0)
                vn = v0 + (iv.ravel() + 0.5) / max(nv, 1) * (v1 - v0)
                if f in (0, 1):
                    lc = np.stack([np.full(un.shape, w / 2 if f == 0 else -w / 2), vn * h, un * d - d / 2], 1)
                elif f in (2, 3):
                    lc = np.stack([un * w - w / 2, np.full(un.shape, h if f == 2 else 0.0), vn * d - d / 2], 1)
                else:
                    lc = np.stack([un * w - w / 2, vn * h, np.full(un.shape, d / 2 if f == 4 else -d / 2)], 1)
                centers.append(lc)
                areas.append(np.full(nu * nv, su * (u1 - u0) / max(nu, 1) * sv * (v1 - v0) / max(nv, 1)))
                faces.append(np.full(nu * nv, f))
                off += nu * nv
            centers, areas, faces = np.concatenate(centers), np.concatenate(areas), np.concatenate(faces)
            grid = tuple(grid)
        elif p.kind == "sphere":
            r = w / 2
            nlat, nlon = _n(math.pi * r, cs, cap, 2), _n(2 * math.pi * r, cs, cap, 4)
            il, io = np.meshgrid(np.arange(nlat), np.arange(nlon), indexing="ij")
            la0, la1 = -math.pi / 2 + il.ravel() * math.pi / nlat, -math.pi / 2 + (il.ravel() + 1) * math.pi / nlat
            areas = r * r * (2 * math.pi / nlon) * (np.sin(la1) - np.sin(la0))
            la, lo = (la0 + la1) / 2, -math.pi + (io.ravel() + 0.5) * 2 * math.pi / nlon
            centers = np.stack([r * np.cos(la) * np.sin(lo), h / 2 + r * np.sin(la), r * np.cos(la) * np.cos(lo)], 1)
            faces = np.zeros(nlat * nlon, int)
            grid = (nlat, nlon)
        else:
            r = w / 2
            na, nh, nr = _n(2 * math.pi * r, cs, cap, 4), _n(h, cs, cap), _n(r, cs, cap)
            ia, ih = np.meshgrid(np.arange(na), np.arange(nh), indexing="ij")
            a = -math.pi + (ia.ravel() + 0.5) * 2 * math.pi / na
            side_c = np.stack([r * np.sin(a), (ih.ravel() + 0.5) * h / nh, r * np.cos(a)], 1)
            side_a = np.full(na * nh, 2 * math.pi * r / na * h / nh)
            ir, ia2 = np.meshgrid(np.arange(nr), np.arange(na), indexing="ij")
            r0, r1 = ir.ravel() * r / nr, (ir.ravel() + 1) * r / nr
            a2 = -math.pi + (ia2.ravel() + 0.5) * 2 * math.pi / na
            cap_a = math.pi / na * (r1 ** 2 - r0 ** 2)
            rc = (r0 + r1) / 2
            top_c = np.stack([rc * np.sin(a2), np.full(rc.shape, h), rc * np.cos(a2)], 1)
            bot_c = top_c * np.array([1.0, 0.0, 1.0])
            centers = np.concatenate([side_c, top_c, bot_c])
            areas = np.concatenate([side_a, cap_a, cap_a])
            faces = np.concatenate([np.zeros(na * nh, int), np.ones(nr * na, int), np.full(nr * na, 2)])
            grid = (na, nh, nr)
        # where the cells are (world) and which face way they point, for the effective rules and the regions
        yaw = math.radians(p.yaw)
        cy, sy = math.cos(yaw), math.sin(yaw)
        wc = np.stack([p.x + centers[:, 0] * cy + centers[:, 2] * sy, p.y + centers[:, 1],
                       p.z - centers[:, 0] * sy + centers[:, 2] * cy], 1)
        if p.kind == "box":
            nl = np.asarray(BOX_NORMALS, float)[faces]
        elif p.kind == "sphere":
            nl = centers - np.array([0.0, h / 2, 0.0])
            nl /= np.maximum(np.linalg.norm(nl, axis=1, keepdims=True), 1e-9)
        else:
            nl = np.where((faces == 1)[:, None], [0.0, 1.0, 0.0], np.where((faces == 2)[:, None], [0.0, -1.0, 0.0],
                                                                         centers * [1.0, 0.0, 1.0] / max(r, 1e-9)))
        nw = np.stack([nl[:, 0] * cy + nl[:, 2] * sy, nl[:, 1], -nl[:, 0] * sy + nl[:, 2] * cy], 1)
        return grid, areas, faces, wc, nw

    def _regions(self, group, wc, nw, eff):
        """Statistics regions of shell cells: floor / ceiling / ground tiles of region x region m, wall planes cut
        every region m along the wall; the sides not seen from inside are one region per group."""
        R = self.cfg.region
        n = len(wc)
        ax = np.abs(nw).argmax(1)
        ar = np.arange(n)
        plane = np.round(wc[ar, ax], 1)
        sign = nw[ar, ax] > 0
        ta = np.floor(np.where(ax == 0, wc[:, 2], wc[:, 0]) / R)
        tb = np.where(ax == 1, np.floor(wc[:, 2] / R), 0.0)
        rows = np.stack([eff, ax, sign, plane * 10, ta, tb], 1).astype(np.int64)
        rows[~eff, 1:] = 0
        uniq, inv = np.unique(rows, axis=0, return_inverse=True)
        names = []
        for e, a, sg, pl, u, v in uniq:
            if not e:
                names.append(f"{group} (sides not seen from inside)")
            elif a == 1:
                names.append(f"{group} x{u * R:g}..{u * R + R:g} z{v * R:g}..{v * R + R:g}")
            else:
                names.append(f"wall {'xz'[a // 2]}={pl / 10:g}{'+' if sg else '-'} "
                             f"{'z' if a == 0 else 'x'}{u * R:g}..{u * R + R:g}")
        ix = np.array([self._item(nm, "shell", group) for nm in names], np.int32)
        return ix[inv.ravel()]

    # -- statistics
    def arrays(self):
        """Consistent views of the per-cell arrays (cells 0..n-1; copies of the ones a later instant changes in place;
        a live edit of the rooms gives item a new array instead, as it is rare and item the biggest)."""
        with self.lock:
            n = self.n
            return {"n": n, "area": self.area[:n], "uid": self.uid[:n], "face": self.face[:n], "item": self.item[:n],
                    "eff": self.eff[:n].copy(), "alive": self.alive[:n].copy(), "valued": self.valued[:n].copy(),
                    "items": list(self.items)}


# --------------------------------------------------------------------------------------------- G-buffers
def _params(kind, pvs, poses, device):
    """Per-primitive tensors of one pack (pack order) for the per-pixel surface ids."""
    f32 = dict(dtype=torch.float32, device=device)
    P = {"uid": torch.tensor([pv.uid for pv in pvs], dtype=torch.long, device=device),
         "off": torch.tensor([pv.off for pv in pvs], dtype=torch.long, device=device),
         "ref": torch.tensor([ps[:3] for ps in poses], **f32),
         "dims": torch.tensor([pv.dims for pv in pvs], **f32)}
    yaw = torch.tensor([math.radians(ps[3]) for ps in poses], **f32)
    P["c"], P["s"] = yaw.cos(), yaw.sin()
    if kind == "box":
        g = torch.tensor([[list(fc) for fc in pv.grid] for pv in pvs], **f32)    # n x 6 x 7
        P["nu"], P["nv"], P["foff"] = g[..., 0].long(), g[..., 1].long(), g[..., 2].long()
        P["win"] = g[..., 3:7]
    else:
        g = torch.tensor([list(pv.grid) for pv in pvs], dtype=torch.long, device=device)
        P["g"] = g
    return P


def surface_ids(g: dict, pv_of: dict, pose_of=None):
    """Per-pixel surface identity of a geo render (render(..., geo=True)).
    pv_of: {id(prim): PartV} from Ledger.sync.  Returns int64 tensors [H, W]: uid, sid (uid * 8 + face) and cell
    (global cell index), all -1 where nothing (or an unrecorded far ground) is hit."""
    K, I, pos = g["kind"], g["index"], g["pos"]
    dev = K.device
    H, W = K.shape
    uid = torch.full((H, W), -1, dtype=torch.long, device=dev)
    sid = torch.full((H, W), -1, dtype=torch.long, device=dev)
    cell = torch.full((H, W), -1, dtype=torch.long, device=dev)
    for k, kind in enumerate(KINDS):
        prims = g["prims"].get(kind)
        if not prims:
            continue
        m = K == k
        if not bool(m.any()):
            continue
        pvs = [pv_of[id(p)] for p in prims]
        poses = [(p.x, p.y, p.z, p.yaw) for p in prims]
        P = _params(kind, pvs, poses, dev)
        idx = I[m]
        q = pos[m] - P["ref"][idx]
        c, s = P["c"][idx], P["s"][idx]
        lx, ly, lz = q[:, 0] * c - q[:, 2] * s, q[:, 1], q[:, 0] * s + q[:, 2] * c
        w, h, d = P["dims"][idx].unbind(1)
        if kind == "box":
            loc = torch.stack([lx, ly - h / 2, lz], 1)
            half = torch.stack([w / 2, h / 2, d / 2], 1).clamp(min=1e-6)
            ax = (loc.abs() / half).argmax(1)
            neg = (loc.gather(1, ax[:, None])[:, 0] < 0).long()
            face = 2 * ax + neg
            u = torch.where(ax == 0, (lz + d / 2) / d, (lx + w / 2) / w).clamp(0, 1)
            v = torch.where(ax == 1, (lz + d / 2) / d, ly / h).clamp(0, 1)
            fsel = face[:, None]
            nu = P["nu"][idx].gather(1, fsel)[:, 0]
            nv = P["nv"][idx].gather(1, fsel)[:, 0]
            win = P["win"][idx].gather(1, fsel[:, :, None].expand(-1, 1, 4))[:, 0]
            inwin = (nu > 0) & (u >= win[:, 0]) & (u <= win[:, 1]) & (v >= win[:, 2]) & (v <= win[:, 3])
            iu = ((u - win[:, 0]) / (win[:, 1] - win[:, 0]).clamp(min=1e-9) * nu).floor().long()
            iv = ((v - win[:, 2]) / (win[:, 3] - win[:, 2]).clamp(min=1e-9) * nv).floor().long()
            iu, iv = torch.minimum(iu.clamp(min=0), nu - 1), torch.minimum(iv.clamp(min=0), nv - 1)
            cl = P["off"][idx] + P["foff"][idx].gather(1, fsel)[:, 0] + iu * nv + iv
            cl = torch.where(inwin, cl, torch.full_like(cl, -1))
        elif kind == "sphere":
            nlat, nlon = P["g"][idx, 0], P["g"][idx, 1]
            yc = ly - h / 2
            rad = torch.sqrt(lx * lx + yc * yc + lz * lz).clamp(min=1e-9)
            lat = torch.asin((yc / rad).clamp(-1, 1))
            lon = torch.atan2(lx, lz)
            il = ((lat / math.pi + 0.5) * nlat).floor().long()
            io = ((lon / (2 * math.pi) + 0.5) * nlon).floor().long()
            il, io = torch.minimum(il.clamp(min=0), nlat - 1), torch.minimum(io.clamp(min=0), nlon - 1)
            cl = P["off"][idx] + il * nlon + io
            face = torch.zeros_like(cl)
        else:
            na, nh, nr = P["g"][idx, 0], P["g"][idx, 1], P["g"][idx, 2]
            r = (w / 2).clamp(min=1e-9)
            top, bot = ly >= h - 1e-3, ly <= 1e-3
            ang = torch.atan2(lx, lz)
            ia = torch.minimum(((ang / (2 * math.pi) + 0.5) * na).floor().long().clamp(min=0), na - 1)
            ih = torch.minimum((ly / h.clamp(min=1e-9) * nh).floor().long().clamp(min=0), nh - 1)
            ir = torch.minimum((torch.sqrt(lx * lx + lz * lz) / r * nr).floor().long().clamp(min=0), nr - 1)
            capc = ir * na + ia
            cl = P["off"][idx] + torch.where(top, na * nh + capc, torch.where(bot, na * nh + nr * na + capc, ia * nh + ih))
            face = torch.where(top, torch.ones_like(cl), torch.where(bot, torch.full_like(cl, 2), torch.zeros_like(cl)))
        u_ = P["uid"][idx]
        uid[m], sid[m], cell[m] = u_, u_ * 8 + face, cl
    return {"uid": uid, "sid": sid, "cell": cell}


def boundary(sid: torch.Tensor) -> torch.Tensor:
    """True where a pixel's 4-neighbourhood has another surface id (or nothing): unsafe to take colour from."""
    p = torch.nn.functional.pad(sid[None, None].float(), (1, 1, 1, 1), mode="replicate")[0, 0]
    c = p[1:-1, 1:-1]
    return (p[:-2, 1:-1] != c) | (p[2:, 1:-1] != c) | (p[1:-1, :-2] != c) | (p[1:-1, 2:] != c)


def gbuffer(renderer, snap: Snap, pose: Pose, hfov: float, W: int, H: int, ledger: Ledger, shell, objs, rooms,
            area_rect=None, tick=None):
    """Render one frozen instant at W x H with surface identity.  Returns a dict of GPU tensors:
    rgb uint8 [H,W,3], depth (z) [H,W], pos [H,W,3], nrm [H,W,3] (world normal), cos [H,W], uid / sid / cell int64
    [H,W], hit bool [H,W], plus 'parts' (uids sorted, poses [n, 4] = x, y, z, yaw degrees at this instant) and 'pv_of'."""
    pv_of = ledger.sync(shell, objs, rooms, area_rect, tick)
    renderer.set_scene(snap)
    g = renderer.render(pose, 0.0, W, H, hfov, geo=True)
    ids = surface_ids(g, pv_of)
    seen = {}
    for p in list(shell) + list(objs):
        pv = pv_of.get(id(p))
        if pv is not None:
            seen[pv.uid] = (p.x, p.y, p.z, p.yaw)
    uids = np.array(sorted(seen), np.int64)
    poses = np.array([seen[u] for u in uids], np.float32).reshape(-1, 4)
    out = {"rgb": g["rgb"], "depth": g["depth"], "pos": g["pos"], "nrm": g["nrm"], "cos": g["cos"],
           "hit": g["kind"] >= 0, **ids, "uids": uids, "poses": poses, "pv_of": pv_of}
    return out


def signature(gb: dict, cfg: GeoCfg):
    """Coverage of one picture: the cells it shows well enough, and how well (tier 1 usable, 2 good).
    -> (cells int32 sorted, tiers int8, samples int32) on the CPU."""
    ok = (gb["cell"] >= 0) & ~boundary(gb["sid"]) & (gb["cos"] >= cfg.cos_min)
    cells = gb["cell"][ok]
    if cells.numel() == 0:
        e = np.zeros(0, np.int32)
        return e, np.zeros(0, np.int8), e
    uniq, inv, cnt = torch.unique(cells, return_inverse=True, return_counts=True)
    cs = torch.zeros(uniq.shape, dtype=torch.float32, device=cells.device).scatter_add_(0, inv, gb["cos"][ok])
    mean_cos = cs / cnt
    tier = torch.where((cnt >= cfg.good_samples) & (mean_cos >= cfg.good_cos), 2, torch.where(cnt >= cfg.min_samples, 1, 0))
    keep = tier > 0
    return (uniq[keep].to(torch.int32).cpu().numpy(), tier[keep].to(torch.int8).cpu().numpy(),
            cnt[keep].to(torch.int32).cpu().numpy())


# --------------------------------------------------------------------------------------------- the warp
def local_points(T: dict, normals: bool = False):
    """Target pixels in their part's own frame (so a moved / turned part can be looked up where it was);
    normals=True: their surface normals T["N"] instead (turned only)."""
    uids, poses = T["uids_t"], T["poses_t"]
    k = torch.searchsorted(uids, T["uid"]).clamp(max=max(0, uids.numel() - 1))
    ps = poses[k]
    yaw = torch.deg2rad(ps[:, 3])
    c, s = yaw.cos(), yaw.sin()
    q = T["N"] if normals else T["P"] - ps[:, :3]
    return torch.stack([q[:, 0] * c - q[:, 2] * s, q[:, 1], q[:, 0] * s + q[:, 2] * c], 1)


def stack_sources(Ss: list) -> dict:
    """Source dicts (see warp) -> one batch: G-buffers flattened and stacked, part tables padded."""
    dev = Ss[0]["depth"].device
    M = len(Ss)
    Wg, Hg = Ss[0]["Wg"], Ss[0]["Hg"]
    assert all(S["Wg"] == Wg and S["Hg"] == Hg for S in Ss), "sources in one batch share the G-buffer size"
    nmax = max(1, max(S["uids"].numel() for S in Ss))
    uids = torch.full((M, nmax), torch.iinfo(torch.long).max, dtype=torch.long, device=dev)
    poses = torch.zeros((M, nmax, 4), dtype=torch.float32, device=dev)
    for k, S in enumerate(Ss):
        n = S["uids"].numel()
        uids[k, :n], poses[k, :n] = S["uids"], S["poses"]
    f = lambda key: torch.tensor([float(S[key]) for S in Ss], dtype=torch.float32, device=dev)
    return {"depth": torch.stack([S["depth"].reshape(-1) for S in Ss]), "sid": torch.stack([S["sid"].reshape(-1) for S in Ss]),
            "cos": torch.stack([S["cos"].reshape(-1) for S in Ss]), "uids": uids, "poses": poses,
            "o": torch.stack([S["o"] for S in Ss]), "R": torch.stack([S["R"] for S in Ss]),
            "fx_g": f("fx_g"), "fx_r": f("fx_r"), "Wr": f("Wr"), "Hr": f("Hr"), "Wg": Wg, "Hg": Hg}


def warp_batch(T: dict, B: dict, cfg: GeoCfg):
    """Look every target pixel up in M source pictures at once (B from stack_sources).

    T (target, GPU): P [N,3] plan-frame points of the target's visible pixels, L [N,3] the same in their part's frame,
      NL [N,3] their surface normals in that frame, uid / sid [N] int64, z [N] target z-depth, fx (target image).
    A source pixel gives a target point only if: the part (same uid: same part, shape and colour) existed then, the
    point (moved with its part to where the part was then) is in front of that camera and inside its picture, its own
    normal (turned with the part) faces that camera by more than face_cos (a sphere or a cylinder side is one surface
    id: this is what keeps a thin one's far side from matching the near side that camera saw), the nearest source
    pixel shows the same surface (sid; id boundaries are -1 in the source) and its z-depth agrees within
    dz_abs + dz_rel * z + half a pixel's depth change at its slant (so neither side's occluders leak through).
    Returns valid [M,N] bool, score [M,N] (0..1: source viewing angle x min(1, source px per m / target px per m)),
    lin_g [M,N] (source G-buffer pixel, flat) and lin_r [M,N] (source colour pixel, flat, nearest)."""
    M, N = B["uids"].shape[0], T["P"].shape[0]
    Wg, Hg = B["Wg"], B["Hg"]
    tu = T["uid"][None].expand(M, N).contiguous()
    k = torch.searchsorted(B["uids"], tu).clamp(max=B["uids"].shape[1] - 1)
    found = B["uids"].gather(1, k) == tu
    ps = B["poses"].gather(1, k[..., None].expand(M, N, 4))
    yaw = torch.deg2rad(ps[..., 3])
    c, s = yaw.cos(), yaw.sin()
    L, NL = T["L"][None], T["NL"][None]
    Ps = torch.stack([ps[..., 0] + L[..., 0] * c + L[..., 2] * s, ps[..., 1] + L[..., 1],
                      ps[..., 2] - L[..., 0] * s + L[..., 2] * c], -1)
    rel = Ps - B["o"][:, None]                                   # source camera -> the point
    cam = torch.einsum("mnc,mdc->mnd", rel, B["R"])
    nx = torch.addcmul(NL[..., 0] * c, NL[..., 2], s)            # the point's normal where its part was then
    nz = torch.addcmul(NL[..., 2] * c, NL[..., 0], s, value=-1.0)
    away = torch.addcmul(torch.addcmul(nx * rel[..., 0], NL[..., 1], rel[..., 1]), nz, rel[..., 2])   # normal . rel
    facing = away < rel.norm(dim=-1).mul_(-cfg.face_cos)          # cos(normal, the way to the camera) > face_cos
    Z = cam[..., 2]
    front = Z > 1e-3
    Zs = torch.where(front, Z, torch.ones_like(Z))
    fxg = B["fx_g"][:, None]
    x = fxg * cam[..., 0] / Zs + Wg / 2
    y = -fxg * cam[..., 1] / Zs + Hg / 2
    j, i = x.floor().long(), y.floor().long()
    inb = front & (j >= 0) & (j < Wg) & (i >= 0) & (i < Hg)
    lin = i.clamp(0, Hg - 1) * Wg + j.clamp(0, Wg - 1)
    ssid, sz, sc = B["sid"].gather(1, lin), B["depth"].gather(1, lin), B["cos"].gather(1, lin)
    tan = torch.sqrt((1 - sc * sc).clamp(min=0)) / sc.clamp(min=0.1)
    tol = cfg.dz_abs + cfg.dz_rel * Zs + 0.5 * Zs / fxg * tan
    valid = found & inb & facing & (ssid == T["sid"][None]) & ((Zs - sz).abs() <= tol)
    ratio = (B["fx_r"][:, None] / Zs) / (T["fx"] / T["z"].clamp(min=1e-3))[None]
    score = torch.where(valid, sc.clamp(0, 1) * ratio.clamp(max=1.0), torch.zeros_like(sc))
    Wr, Hr = B["Wr"][:, None], B["Hr"][:, None]
    jr = torch.minimum((x * (Wr / Wg)).floor().clamp(min=0), Wr - 1).long()
    ir = torch.minimum((y * (Hr / Hg)).floor().clamp(min=0), Hr - 1).long()
    return valid, score, lin, ir * Wr.long() + jr


def warp(T: dict, S: dict, cfg: GeoCfg):
    """One source picture (S: depth [Hg,Wg] z-depth, sid [Hg,Wg] int64 (-1: nothing or id boundary), cos [Hg,Wg],
    uids [n] int64 sorted + poses [n,4] (x, y, z, yaw deg: every part where it was), o [3], R [3,3] (rows right, up,
    forward), fx_g, Wg, Hg (the G-buffer) and fx_r, Wr, Hr (the colour picture; same field of view)).
    Same as warp_batch with M = 1; returns [N] tensors."""
    v, sc, lg, lr = warp_batch(T, stack_sources([S]), cfg)
    return v[0], sc[0], lg[0], lr[0]
