"""GPU proxy renderer: exact ray casting of boxes / spheres / upright cylinders in torch.

No OpenGL / EGL / display: runs headless on any CUDA node (or CPU), and results stay
on the GPU as torch tensors, so a video model in the same process can take them
directly as conditioning.

render() returns (all H x W, on the renderer's device):
    rgb     uint8 [H,W,3]  flat-shaded proxy colors
    depth   float [H,W]    z-depth in meters along the camera axis (0 = nothing hit)
    seg     int32 [H,W]    group id (scene.gids; 0 = sky / nothing)
    normal  float [H,W,3]  surface normal in OpenCV camera axes (x right, y down, z fwd)
and with geo=True also (for the reference memory, refgeo.py):
    pos     float [H,W,3]  world (plan frame) point hit by each pixel's centre ray (0 where nothing is hit)
    nrm     float [H,W,3]  world (plan frame) unit surface normal at that point (0 where nothing is hit)
    cos     float [H,W]    cosine between the surface normal and the ray back to the camera (0 = nothing / grazing)
    kind    long  [H,W]    which pack (index into KINDS; -1 = nothing)
    index   long  [H,W]    which primitive of that pack
    prims   {kind: [Prim]} the primitives of each pack in pack order, so (kind, index) -> the Prim (stable id)
"""
from __future__ import annotations

import math

import torch

from .camera import Pose, basis

INF = float("inf")
EPS = 1e-4
_L = (0.35, 1.0, 0.25)
LIGHT = tuple(v / math.sqrt(sum(c * c for c in _L)) for v in _L)
KINDS = ("box", "sphere", "cyl")


def _pack(prims, device):
    """Primitives -> per-kind tensors."""
    out = {}
    f = lambda v: torch.tensor(v, dtype=torch.float32, device=device)
    for kind in KINDS:
        ps = [p for p in prims if p.kind == kind]
        if not ps:
            continue
        P = {"col": f([p.color for p in ps]),
             "gid": torch.tensor([p.gid for p in ps], dtype=torch.int32, device=device),
             "prims": ps}
        if kind == "box":
            P["ctr"] = f([[p.x, p.y + p.h / 2, p.z] for p in ps])
            P["half"] = f([[p.w / 2, p.h / 2, p.d / 2] for p in ps])
            yaw = f([math.radians(p.yaw) for p in ps])
            P["c"], P["s"] = yaw.cos(), yaw.sin()
        elif kind == "sphere":
            P["ctr"] = f([[p.x, p.y + p.h / 2, p.z] for p in ps])
            P["r"] = f([p.w / 2 for p in ps])
        else:
            P["ctr"] = f([[p.x, p.y, p.z] for p in ps])          # bottom center
            P["y1"] = f([p.y + p.h for p in ps])
            P["r"] = f([p.w / 2 for p in ps])
        out[kind] = P
    return out


def _cat(a, b):
    out = dict(a)
    for k, P in b.items():
        out[k] = {f: (a[k][f] + P[f] if isinstance(P[f], list) else torch.cat([a[k][f], P[f]])) for f in P} \
            if k in a else P
    return out


# ---- ray / primitive intersection: o (3,), d (R,3) -> (t_min (R,), index (R,)) ----
def _hit_box(o, d, P):
    c, s, half = P["c"], P["s"], P["half"]
    oc = o[None] - P["ctr"]
    lox, loz, loy = oc[:, 0] * c - oc[:, 2] * s, oc[:, 0] * s + oc[:, 2] * c, oc[:, 1]
    dx, dy, dz = d[:, 0:1], d[:, 1:2], d[:, 2:3]
    tn = tf = None
    for lo, ld, h in ((lox, dx * c - dz * s, half[:, 0]), (loy, dy, half[:, 1]), (loz, dx * s + dz * c, half[:, 2])):
        inv = 1.0 / torch.where(ld.abs() < 1e-9, torch.full_like(ld, 1e-9), ld)
        t1, t2 = (-h - lo) * inv, (h - lo) * inv
        a, b = torch.minimum(t1, t2), torch.maximum(t1, t2)
        tn = a if tn is None else torch.maximum(tn, a)
        tf = b if tf is None else torch.minimum(tf, b)
    t = torch.where(tn > EPS, tn, tf)
    return torch.where((tf >= tn) & (tf > EPS), t, INF).min(dim=1)


def _hit_sphere(o, d, P):
    oc = o[None] - P["ctr"]
    b = d @ oc.T
    disc = b * b - ((oc * oc).sum(1) - P["r"] ** 2)
    sq = disc.clamp(min=0).sqrt()
    t = torch.where(-b - sq > EPS, -b - sq, -b + sq)
    return torch.where((disc >= 0) & (t > EPS), t, INF).min(dim=1)


def _hit_cyl(o, d, P):
    ctr, y1, r = P["ctr"], P["y1"], P["r"]
    ox, oz, oy = o[0] - ctr[:, 0], o[2] - ctr[:, 2], o[1]
    dx, dy, dz = d[:, 0:1], d[:, 1:2], d[:, 2:3]
    a = (dx * dx + dz * dz).clamp(min=1e-12)
    b = dx * ox + dz * oz
    disc = b * b - a * (ox * ox + oz * oz - r * r)
    ts = (-b - disc.clamp(min=0).sqrt()) / a
    ys = oy + ts * dy
    t = torch.where((disc >= 0) & (ts > EPS) & (ys >= ctr[:, 1]) & (ys <= y1), ts, INF)
    dyc = torch.where(dy.abs() < 1e-9, torch.full_like(dy, 1e-9), dy)
    for yc in (ctr[:, 1], y1):
        tc = (yc - oy) / dyc
        px, pz = ox + tc * dx, oz + tc * dz
        t = torch.minimum(t, torch.where((tc > EPS) & (px * px + pz * pz <= r * r), tc, INF))
    return t.min(dim=1)


HIT = {"box": _hit_box, "sphere": _hit_sphere, "cyl": _hit_cyl}


def _normals(kind, P, idx, p):
    """World normals at hit points p (M,3) of primitives idx (M,)."""
    if kind == "sphere":
        return (p - P["ctr"][idx]) / P["r"][idx, None]
    if kind == "cyl":
        q = p - P["ctr"][idx]
        r = P["r"][idx]
        n = torch.stack([q[:, 0] / r, torch.zeros_like(r), q[:, 2] / r], 1)
        top = (p[:, 1] - P["y1"][idx]).abs() < 1e-3
        bot = q[:, 1].abs() < 1e-3
        n[top] = torch.tensor([0.0, 1.0, 0.0], device=p.device)
        n[bot] = torch.tensor([0.0, -1.0, 0.0], device=p.device)
        return n
    c, s, half = P["c"][idx], P["s"][idx], P["half"][idx]
    q = p - P["ctr"][idx]
    loc = torch.stack([q[:, 0] * c - q[:, 2] * s, q[:, 1], q[:, 0] * s + q[:, 2] * c], 1)
    ax = (loc.abs() / half).argmax(1)
    nl = torch.zeros_like(loc)
    nl.scatter_(1, ax[:, None], torch.sign(loc.gather(1, ax[:, None])))
    return torch.stack([nl[:, 0] * c + nl[:, 2] * s, nl[:, 1], -nl[:, 0] * s + nl[:, 2] * c], 1)


def _turbo(x):
    x = x.clamp(0, 1)
    cr = (0.13572138, 4.61539260, -42.66032258, 132.13108234, -152.94239396, 59.28637943)
    cg = (0.09140261, 2.19418839, 4.84296658, -14.18503333, 4.27729857, 2.82956604)
    cb = (0.10667330, 12.64194608, -60.58204836, 110.36276771, -89.90310912, 27.34824973)
    poly = lambda c: sum(ci * x ** i for i, ci in enumerate(c))
    return torch.stack([poly(cr), poly(cg), poly(cb)], -1).clamp(0, 1)


def _palette(n, device):
    h = (torch.arange(n, device=device, dtype=torch.float32) * 0.6180339887) % 1.0
    s, v = 0.6, 0.95
    k = lambda m: (m + h * 6) % 6
    f = lambda m: v - v * s * torch.clamp(torch.minimum(k(m), 4 - k(m)), 0, 1)
    pal = torch.stack([f(5), f(3), f(1)], 1)
    pal[0] = 0
    return (pal * 255).to(torch.uint8)


class Renderer:
    def __init__(self, scene=None, device=None):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self._dirs = {}
        self._static, self._static_key = None, None
        self.palette = _palette(4096, self.device)
        self.scene = None
        if scene is not None:
            self.set_scene(scene)

    def set_scene(self, scene):
        self.scene = scene
        self._static_key = None

    def _cam_dirs(self, W, H, hfov):
        key = (W, H, round(hfov, 4))
        if key not in self._dirs:
            fx = (W / 2) / math.tan(math.radians(hfov) / 2)
            j = (torch.arange(W, device=self.device, dtype=torch.float32) + 0.5 - W / 2) / fx
            i = (torch.arange(H, device=self.device, dtype=torch.float32) + 0.5 - H / 2) / fx
            ii, jj = torch.meshgrid(i, j, indexing="ij")
            d = torch.stack([jj, -ii, torch.ones_like(jj)], -1).reshape(-1, 3)   # x right, y up, z fwd
            self._dirs[key] = d / d.norm(dim=1, keepdim=True)
        return self._dirs[key]

    def _packs(self, t, hide_ceiling, hide=()):
        sc = self.scene
        static, dynamic = sc.prims_at(t)
        key = (id(sc), sc.version, hide_ceiling, tuple(hide))
        if self._static_key != key:
            if hide_ceiling or hide:
                static = [p for p in static if not ((hide_ceiling and p.group == "ceiling") or p.id in hide)]
            self._static, self._static_key = _pack(static, self.device), key
        return _cat(self._static, _pack(dynamic, self.device)) if dynamic else self._static

    @torch.no_grad()
    def render(self, pose: Pose, t: float = 0.0, W: int = 832, H: int = 480, hfov: float = 75.0,
               eye_y: float | None = None, hide_ceiling: bool = False, hide=(), geo: bool = False):
        """hide: ids of static parts to leave out (e.g. the near wall for an outside view).
        geo: also return pos / nrm / cos / kind / index / prims (see the module docstring)."""
        dev = self.device
        f32 = dict(dtype=torch.float32, device=dev)
        o = torch.tensor([float(pose.x), float(pose.eye if eye_y is None else eye_y), float(pose.z)], **f32)
        f, r, u = basis(float(pose.yaw), float(pose.pitch))
        dc = self._cam_dirs(W, H, hfov)
        d = dc @ torch.tensor([r, u, f], **f32)
        packs = self._packs(t, hide_ceiling, hide)
        R = d.shape[0]
        T = torch.full((R,), INF, device=dev)
        K = torch.full((R,), -1, dtype=torch.long, device=dev)
        I = torch.zeros(R, dtype=torch.long, device=dev)
        for k, kind in enumerate(KINDS):
            if kind in packs:
                tk, ik = HIT[kind](o, d, packs[kind])
                m = tk < T
                T, K, I = torch.where(m, tk, T), torch.where(m, k, K), torch.where(m, ik, I)
        sky = torch.tensor(self.scene.sky(), **f32)
        N = torch.zeros((R, 3), device=dev)
        C = sky.expand(R, 3).clone()
        G = torch.zeros(R, dtype=torch.int32, device=dev)
        for k, kind in enumerate(KINDS):
            m = K == k
            if kind in packs and bool(m.any()):
                P, idx = packs[kind], I[m]
                N[m] = _normals(kind, P, idx, o + T[m, None] * d[m])
                C[m], G[m] = P["col"][idx], P["gid"][idx]
        hit = K >= 0
        lam = (N @ torch.tensor(LIGHT, **f32)).clamp(min=0)
        head = (-(N * d).sum(1)).clamp(min=0)
        shade = torch.where(hit, 0.32 + 0.38 * lam + 0.30 * head, torch.ones_like(lam))
        rgb = (C * shade[:, None]).clamp(0, 1)
        depth = torch.where(hit, T * dc[:, 2], torch.zeros_like(T))
        Bm = torch.tensor([r, [-v for v in u], f], **f32)      # OpenCV camera axes as rows
        ncam = N @ Bm.T
        out = {"rgb": (rgb * 255 + 0.5).to(torch.uint8).reshape(H, W, 3),
               "depth": depth.reshape(H, W), "seg": G.reshape(H, W), "normal": ncam.reshape(H, W, 3)}
        if geo:
            pos = torch.where(hit[:, None], o + T.clamp(max=1e30)[:, None] * d, torch.zeros_like(d))
            out.update(pos=pos.reshape(H, W, 3), nrm=N.reshape(H, W, 3),
                       cos=torch.where(hit, head, torch.zeros_like(head)).reshape(H, W),
                       kind=K.reshape(H, W), index=I.reshape(H, W),
                       prims={kind: packs[kind]["prims"] for kind in KINDS if kind in packs})
        return out

    def colorize(self, out, view="rgb", max_depth=10.0):
        """One of the outputs as a displayable uint8 [H,W,3] image."""
        if view == "depth":
            z = out["depth"]
            img = _turbo(1.0 - (z / max_depth).clamp(0, 1)) * (z > 0)[..., None]
            return (img * 255).to(torch.uint8)
        if view == "seg":
            return self.palette[out["seg"].long() % self.palette.shape[0]]
        if view == "normal":
            return ((out["normal"] * 0.5 + 0.5).clamp(0, 1) * 255).to(torch.uint8)
        return out["rgb"]
