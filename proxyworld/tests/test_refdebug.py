"""Behaviour tests of the reference memory behind Reference Debug (proxy-only: everything here is computed).

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q

Each test names the item of notes/live_world_reference_debug_agent_prompt.md section 10 it covers.  The scenes are
small controlled rooms (walls / floor / boxes) whose answers are known; the live part (10.7, the panel in the running
app) is proxyworld/tests/live_refdebug.py.
"""
from __future__ import annotations

import itertools
import math
import sys
import threading
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import torch
from torchvision.io import encode_jpeg

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from proxyworld import refgeo as G          # noqa: E402
from proxyworld import refmem as M          # noqa: E402
from proxyworld import refquery as Q        # noqa: E402
from proxyworld.camera import Pose, c2w_opencv   # noqa: E402
from proxyworld.render import Renderer      # noqa: E402
from proxyworld.scene import Scene          # noqa: E402

DEV = torch.device("cuda" if torch.cuda.is_available() else "cpu")
W, H, HFOV = 416, 240, 75.0      # reference (G-buffer) resolution, as the app's default for an 832 x 480 stream
WR, HR = 832, 480                # the pictures' resolution
EPOCH = (1, 1)


class World:
    """A controlled scene plus what the capture worker and a query need."""

    def __init__(self, text):
        self.sc = Scene.parse(text)
        self.shell, self.objs = self.sc.shell(), list(self.sc.prims)
        self.rooms = [(q.x0, q.z0, q.x1, q.z1) for q in self.sc.rooms()]
        self.led, self.gc, self.qc = G.Ledger(), G.GeoCfg(), Q.QueryCfg()
        self.ren = Renderer(None, DEV)

    def part(self, pid, objs=None):
        return next(p for p in (self.objs if objs is None else objs) if p.id == pid)

    def uid(self, pid, objs=None):
        return self.led.by_key[G.Ledger.key(self.part(pid, objs), False)].uid

    def gb(self, pose, objs=None, tick=0):
        objs = self.objs if objs is None else objs
        return G.gbuffer(self.ren, G.Snap(self.shell + objs, self.sc.sky()), pose, HFOV, W, H, self.led, self.shell,
                         objs, self.rooms, tick=tick)

    def frame(self, tick, pose, objs=None, t=None, epoch=EPOCH):
        """A frame exactly as the capture worker makes it (refdebug.RefDebug._capture)."""
        objs = self.objs if objs is None else objs
        gb = self.gb(pose, objs, tick)
        cells, tiers, _ = G.signature(gb, self.gc)
        sid = torch.where(gb["hit"] & ~G.boundary(gb["sid"]), gb["sid"], torch.full_like(gb["sid"], -1))
        g = {"depth": gb["depth"].to(torch.float16), "sid": sid.to(torch.int32),
             "cos": (gb["cos"] * 255).round().clamp(0, 255).to(torch.uint8)}
        self.ren.set_scene(G.Snap(self.shell + objs, self.sc.sky()))
        rgb = self.ren.render(pose, 0.0, WR, HR, HFOV)["rgb"]                   # [HR, WR, 3] uint8
        F = M.Frame(key=tuple(epoch) + (tick,), tick=tick, t=tick / 6 if t is None else t, pose=pose, hfov=HFOV,
                    Wg=W, Hg=H, Wr=WR, Hr=HR, depth=g["depth"].cpu().numpy(), sid=g["sid"].cpu().numpy(),
                    cos=g["cos"].cpu().numpy(), uids=gb["uids"], poses=gb["poses"], cells=cells, tiers=tiers,
                    uidset=frozenset(np.unique(self.led.uid[cells]).tolist()) if len(cells) else frozenset(),
                    rgb_jpeg=encode_jpeg(rgb.permute(2, 0, 1).contiguous(), quality=95).cpu().numpy().tobytes(),
                    paired=True)
        F.gb, F.g, F.rgb = gb, g, rgb                       # (test-only extras)
        return F

    def req(self, pose, tick, objs=None):
        return {"qid": 1, "tick": tick, "t": tick / 6, "vf": tick, "pose": pose, "hfov": HFOV, "Wg": W, "Hg": H,
                "shell": self.shell, "objs": self.objs if objs is None else objs, "rooms": self.rooms,
                "area_rect": None, "sky": self.sc.sky(), "epoch": EPOCH}

    def query(self, pose, frames, tick=10_000, objs=None, qcfg=None, **kw):
        return Q.query(self.req(pose, tick, objs), self.ren, self.led, [(F, "pool") for F in frames], Q.GpuCache(),
                       self.gc, qcfg or self.qc, **kw)

    def target(self, pose, objs=None, tick=10_000):
        """The target side of the warp, as query() builds it -> (T, pix)."""
        gb = self.gb(pose, objs, tick)
        pix = torch.nonzero(gb["hit"].reshape(-1))[:, 0]
        T = {"P": gb["pos"].reshape(-1, 3)[pix], "N": gb["nrm"].reshape(-1, 3)[pix], "uid": gb["uid"].reshape(-1)[pix],
             "sid": gb["sid"].reshape(-1)[pix], "z": gb["depth"].reshape(-1)[pix], "fx": G.fx_of(W, HFOV),
             "uids_t": torch.from_numpy(gb["uids"]).to(DEV), "poses_t": torch.from_numpy(gb["poses"]).to(DEV)}
        T["L"], T["NL"] = G.local_points(T), G.local_points(T, normals=True)
        return T, pix

    def warp(self, T, F):
        """The exact check of query() for one frame -> valid, score, source G-buffer index, source picture index."""
        B = Q.GpuCache().batch([F], DEV)
        valid, score, lin_g, lin_r = G.warp_batch(T, B, self.gc)
        return valid[0], score[0], lin_g[0], lin_r[0]


BASIC = """room 6 6 3
box crate.body 3 0 3 1 1 1 #c03030
sphere ball.b 1.5 0 4 0.4 #3060c0
cyl drum.d 4.5 0 4.5 0.4 1.0 #30a040
"""


def group_cells(w: World, group: str):
    A = w.led.arrays()
    isg = np.array([w.led.items[i]["group"] == group for i in A["item"]], bool)
    return np.nonzero(isg & A["eff"] & A["alive"])[0].astype(np.int32)


_keys = itertools.count(1)


def mk(w: World, cells, tier=2):
    """A frame with a given coverage signature (no picture needed for pool decisions)."""
    c = np.unique(np.concatenate(cells)).astype(np.int32)
    k = next(_keys)
    return M.Frame(key=EPOCH + (k,), tick=k, t=float(k), pose=Pose(), hfov=HFOV, Wg=W, Hg=H, cells=c,
                   tiers=np.full(len(c), tier, np.int8), uidset=frozenset(np.unique(w.led.uid[c]).tolist()),
                   paired=True)


_flush = itertools.count(1)


def into_pool(mem: M.Memory, frames):
    """The public path: frames enter the window, a later capture pushes them out, process() judges them."""
    for F in frames:
        assert mem.add(F)
    s = next(_flush)
    mem.add(M.Frame(key=EPOCH + (-s,), tick=-s, t=1e6 * s, pose=Pose(), hfov=HFOV, Wg=W, Hg=H,
                    cells=np.zeros(0, np.int32), tiers=np.zeros(0, np.int8), paired=True))
    mem.process(budget_s=10.0)


# ============================================================================ 10.1 frames and coordinates
def test_projection_round_trip_z_depth_y_flip_and_pixel_centres():
    w = World(BASIC)
    pose = Pose(3.0, 0.4, 10.0, -12.0, 1.6)
    gb = w.gb(pose, tick=1)
    hit = gb["hit"].cpu().numpy()
    depth = gb["depth"].cpu().numpy().astype(np.float64)
    pos = gb["pos"].cpu().numpy().astype(np.float64)
    assert hit.mean() > 0.99                                  # a closed room: every pixel sees a surface
    assert np.abs(G.unproject(depth, pose, HFOV) - pos)[hit].max() < 2e-3
    ii, jj = np.nonzero(hit)
    xy, Z = G.project(pos[hit], pose, W, H, HFOV)
    assert np.abs(xy[:, 0] - (jj + 0.5)).max() < 0.02          # back onto the pixel centres
    assert np.abs(xy[:, 1] - (ii + 0.5)).max() < 0.02
    assert np.abs(Z - depth[hit]).max() < 2e-3                 # depth is z-depth ...
    o, _ = G.cam_rows(pose)
    ray = np.linalg.norm(pos[hit] - np.asarray(o), axis=1)
    edge = np.abs(jj + 0.5 - W / 2) > W / 3
    assert (ray[edge] > 1.05 * depth[hit][edge]).all()         # ... not the distance along the ray
    # OpenCV camera-to-world (x right, y down, z forward): the same pixels give the same points, y flipped
    Mx = np.asarray(c2w_opencv(pose), np.float64)
    fx = G.fx_of(W, HFOV)
    d = np.stack([(jj + 0.5 - W / 2) / fx, (ii + 0.5 - H / 2) / fx, np.ones(len(jj))], 1) * depth[hit][:, None]
    Pw = (Mx[:3, :3] @ d.T).T + Mx[:3, 3]
    assert np.abs(Pw * np.array([1.0, -1.0, 1.0]) - pos[hit]).max() < 2e-3


def test_axes_and_resolution():
    pose = Pose(2.0, 1.0, 30.0, 10.0, 1.5)
    o, (r, u, f) = G.cam_rows(pose)
    o, r, u, f = (np.asarray(v, np.float64) for v in (o, r, u, f))
    pts = np.stack([o + 3 * f, o + 3 * f + 0.5 * u, o + 3 * f + 0.5 * r])
    xy, Z = G.project(pts, pose, W, H, HFOV)
    assert np.allclose(xy[0], [W / 2, H / 2], atol=1e-6) and np.allclose(Z, 3.0, atol=1e-9)
    assert xy[1, 1] < H / 2 and abs(xy[1, 0] - W / 2) < 1e-6      # world up is up in the picture (y flips)
    assert xy[2, 0] > W / 2 and abs(xy[2, 1] - H / 2) < 1e-6      # right is right
    assert abs(G.fx_of(W, HFOV) - (W / 2) / math.tan(math.radians(HFOV / 2))) < 1e-9
    xy2, _ = G.project(pts, pose, 2 * W, 2 * H, HFOV)              # the picture is the G-buffer at 2x:
    assert np.allclose(xy2, 2 * xy, atol=1e-6)                     # same point, coordinates exactly x2


def test_pictures_pair_by_key_epochs_are_kept_apart_and_the_window_runs_on_simulated_time():
    led = G.Ledger()
    mem = M.Memory(led, M.MemCfg(window_s=1.0), epoch=(7, 2))
    e = np.zeros(0, np.int32)

    def fr(vf, t, tick, ep=(7, 2)):
        return M.Frame(key=ep + (vf,), tick=tick, t=t, pose=Pose(), hfov=HFOV, Wg=W, Hg=H, cells=e,
                       tiers=e.astype(np.int8))

    a, b, c = fr(0, 0.0, 40), fr(1, 0.2, 47), fr(2, 0.4, 51)    # video frame 0 is a normal frame; app ticks differ
    assert mem.add(a) and mem.add(b) and mem.add(c)
    assert not mem.add(fr(3, 0.6, 55, ep=(7, 1)))                # another rollout: refused
    assert mem.pair((7, 2, 2), b"C", WR, HR) and mem.pair((7, 2, 0), b"A", WR, HR)   # late and out of order
    assert (a.rgb_jpeg, a.paired, b.paired, c.rgb_jpeg, c.paired) == (b"A", True, False, b"C", True)
    assert not mem.pair((7, 1, 1), b"X", WR, HR) and not mem.pair((8, 2, 1), b"X", WR, HR)   # other rollout / world
    assert not mem.pair((7, 2, 99), b"X", WR, HR) and b.rgb_jpeg is None                  # no such frame
    # a query uses only paired frames, strictly before its own instant, of its own world and rollout
    fs = [(a, "window"), (b, "window"), (c, "window")]
    assert [F for F, _ in Q.usable(fs, tick=51, epoch=(7, 2))] == [a]      # c is the target instant itself
    assert [F for F, _ in Q.usable(fs, tick=52, epoch=(7, 2))] == [a, c]
    assert Q.usable(fs, tick=52, epoch=(7, 1)) == []
    # simulated time: nothing leaves the window while no new frame comes (a pause), however long it lasts
    assert len(mem.window) == 3
    assert mem.add(fr(4, 1.3, 60))                                # 1.3 s later: what is older than 0.3 s leaves
    assert [F.key[2] for F in mem.window] == [2, 4] and [F.key[2] for F in mem.cand] == [0, 1]
    mem.process(budget_s=1.0)
    assert mem.n["unpaired_dropped"] == 1 and b.where == "" and b not in mem.pool


# ============================================================================ 10.2 occlusion
OCCL = """room 6 6 3
box crate.body 3 0 4 1.2 1 0.6 #c03030
box pillar.body 3 0 2.5 0.3 2 0.3 #3030c0
"""


def test_occluders_colour_is_never_taken_and_what_nobody_saw_stays_a_hole():
    w = World(OCCL)
    S = w.frame(1, Pose(3.0, 0.8, 0.0, -8.0, 1.0))        # the pillar hides x 2.72..3.28 of the crate's front
    tp = Pose(1.6, 1.4, 31.0, -10.0, 1.0)                  # the target sees that stripe, past the pillar
    T, pix = w.target(tp)
    valid, _, lin_g, lin_r = w.warp(T, S)
    crate, pillar = w.uid("crate.body"), w.uid("pillar.body")
    front = T["sid"] == crate * 8 + 5                      # the crate's -z face
    x = T["P"][:, 0]
    hidden = front & (x > 2.78) & (x < 3.22)
    seen = front & ((x < 2.62) | (x > 3.38))
    assert int(hidden.sum()) > 150 and int(seen.sum()) > 150
    assert not valid[hidden].any()                         # nothing taken through the pillar
    assert valid[seen].float().mean() > 0.9
    s_sid = torch.from_numpy(S.sid).to(DEV).reshape(-1)[lin_g]
    assert (s_sid[valid] == T["sid"][valid]).all()         # every valid pixel comes from its own surface
    col = S.rgb.reshape(-1, 3)[lin_r].float()[valid & front]
    assert (col[:, 0] > col[:, 2] + 40).all()              # crate red, never the pillar's blue
    # in a query: the pillar's side that S never saw is a hole (mask 0, checker), not a colour from behind it
    meta, images, keep = w.query(tp, [S])
    assert torch.equal(keep["pix"], pix)
    side = T["sid"] == pillar * 8 + 1                      # its -x face points away from S
    assert int(side.sum()) > 100 and not keep["any_valid"][side].any()
    c = images["composite"].reshape(3, -1)[:, pix][:, side]
    assert ((c[0] == c[1]) & (c[1] == c[2]) & ((c[0] == 52) | (c[0] == 74))).all()
    # the mask tells apart: valid 255, no source 0, no source on a surface edge (not counted) 96
    edge = G.boundary(w.gb(tp, tick=10_000)["sid"]).reshape(-1)[pix]
    m = images["mask"][0].reshape(-1)[pix]
    assert (m[side & ~edge] == 0).all() and (m[side & edge] == 96).all()
    assert (m[keep["any_valid"]] == 255).all() and (m[~keep["any_valid"] & edge] == 96).all()
    assert (m[~keep["any_valid"] & ~edge] == 0).all()
    # coverage counts the pixels off the edges; the raw number has them all
    assert float(keep["any_valid"].float().mean()) == pytest.approx(meta["query_cov"]["actual_raw"], abs=1e-4)
    assert float(keep["any_valid"][~edge].float().mean()) == pytest.approx(meta["query_cov"]["actual"], abs=1e-4)
    assert meta["query_cov"]["actual"] < 1.0


# ============================================================================ 10.3 coverage
def test_coverage_counts_the_area_seen_with_a_fixed_denominator():
    w = World("room 10 10 3\n")
    mem = M.Memory(w.led, M.MemCfg(mode="append_only", window_s=0.0), epoch=EPOCH)
    look = Pose(1.5, 1.5, 45.0, -80.0, 1.0)                   # almost straight down at a corner of 100 m^2
    F = w.frame(1, look)
    A = w.led.arrays()
    floor = group_cells(w, "floor")
    # 100 m^2 of floor (cells whose centre is under a wall are not counted: within half a cell of the true area)
    assert float(A["area"][floor].sum()) == pytest.approx(100.0, rel=0.03)
    cov0 = mem.coverage(force=True)
    assert cov0["area_eff"] == pytest.approx(320.0, rel=0.03)  # floor + ceiling + four 10 x 3 walls, inside only
    into_pool(mem, [F])
    cov1 = mem.coverage(force=True)
    gb = F.gb
    on_floor = gb["hit"] & torch.isin(gb["cell"], torch.from_numpy(floor).to(DEV))
    fx = G.fx_of(W, HFOV)
    true_area = float(((gb["depth"] / fx) ** 2 / gb["cos"].clamp(min=0.05))[on_floor].sum())
    got = float(A["area"][np.intersect1d(F.cells, floor)].sum())
    assert 0.5 * true_area < got < 2.0 * true_area + 0.5      # the patch seen (plus partial border cells) ...
    assert cov1["regions"]["floor"]["cov"] < 0.05 and cov1["regions"]["floor"]["reached"] == 0   # ... not the floor
    assert cov1["area_eff"] == cov0["area_eff"]
    # seeing the same again adds nothing; more views grow the numerator only
    again = w.frame(2, look)
    assert mem.gain(again) == 0.0
    into_pool(mem, [again])
    assert mem.coverage(force=True)["eff"] == cov1["eff"] and len(mem.pool) == 1
    effs = []
    for i in range(6):
        a = i * 60.0
        into_pool(mem, [w.frame(10 + i, Pose(5 + 2 * math.sin(math.radians(a)), 5 - 2 * math.cos(math.radians(a)),
                                             a, -20.0, 1.6))])
        cv = mem.coverage(force=True)
        effs.append(cv["eff"])
        assert cv["area_eff"] == cov0["area_eff"] and cv["area_raw"] == cov0["area_raw"]
    assert all(b >= a for a, b in zip(effs, effs[1:])) and effs[-1] > 3 * cov1["eff"]


def test_cell_areas_add_up_to_the_true_surface_areas():
    w = World(BASIC)
    w.gb(Pose(3.0, 0.5, 0.0, -10.0, 1.6), tick=1)
    A = w.led.arrays()
    for pv in w.led.parts:
        if pv.pid not in ("crate.body", "ball.b", "drum.d"):
            continue
        d0, h, d2 = pv.dims
        want = {"box": 2 * (d0 * h + d0 * d2 + h * d2), "sphere": math.pi * d0 ** 2,
                "cyl": math.pi * d0 * h + math.pi * d0 ** 2 / 2}[pv.kind]
        assert float(A["area"][pv.off:pv.off + pv.n].sum()) == pytest.approx(want, rel=0.01)
        if pv.kind == "box":                                     # its bottom stands on the floor: excluded
            eff = float(A["area"][pv.off:pv.off + pv.n][A["eff"][pv.off:pv.off + pv.n]].sum())
            assert eff == pytest.approx(want - d0 * d2, rel=0.01)


# ============================================================================ 10.4 pool replacement
def _room():
    w = World("room 6 6 3\n")
    w.gb(Pose(3.0, 1.0, 0.0, -30.0, 1.6), tick=1)              # registers the room's cells
    fl = group_cells(w, "floor")
    return w, [fl[i * 30:(i + 1) * 30] for i in range(4)]


def test_replacement_never_loses_coverage_ab_bc():
    w, (A_, B_, C_, _) = _room()
    mem = M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=0.0), epoch=EPOCH)
    F1, F2 = mk(w, [A_, B_]), mk(w, [B_, C_])
    into_pool(mem, [F1, F2])
    assert mem.pool == [F1, F2]
    cov = mem.coverage(force=True)["eff"]
    N = mk(w, [A_, B_])                                         # a new A/B picture
    assert not mem.safe_replace([F2], N)                        # taking F2 out would lose C
    assert F2 not in mem.replaceable(N)
    into_pool(mem, [N])
    assert mem.pool == [F1, F2] and mem.coverage(force=True)["eff"] == cov   # refused; a tie keeps the old one
    N3 = mk(w, [A_, B_, C_])                                    # one picture of A/B/C: takes both places
    into_pool(mem, [N3])
    assert mem.pool == [N3] and mem.n["replaced"] == 2
    assert mem.coverage(force=True)["eff"] == pytest.approx(cov)


def test_replacement_respects_quality_tiers():
    w, (A_, B_, C_, _) = _room()
    cfg = M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=0.0)
    mem = M.Memory(w.led, cfg, epoch=EPOCH)
    F1, F2 = mk(w, [A_, B_], tier=2), mk(w, [C_], tier=2)
    into_pool(mem, [F1, F2])
    low = mk(w, [A_, B_, C_], tier=1)                           # sees everything, but only usably
    assert not mem.safe_replace([F1], low) and mem.replaceable(low) == []
    into_pool(mem, [low])
    assert mem.pool == [F1, F2]
    mem2 = M.Memory(w.led, cfg, epoch=EPOCH)                    # a better picture of a tier-1 area: joins, replaces
    G1 = mk(w, [A_], tier=1)
    into_pool(mem2, [G1])
    G2 = mk(w, [A_], tier=2)
    assert mem2.gain(G2) > 0
    into_pool(mem2, [G2])
    assert mem2.pool == [G2]


def test_replacement_is_checked_for_the_whole_set_together():
    w, (A_, B_, X_, _) = _room()
    mem = M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=0.0), epoch=EPOCH)
    F1, F2 = mk(w, [A_, X_]), mk(w, [B_, X_])                   # X: only these two have it
    into_pool(mem, [F1, F2])
    N = mk(w, [A_, B_])
    assert mem.safe_replace([F1], N) and mem.safe_replace([F2], N)
    assert not mem.safe_replace([F1, F2], N)                    # together they take X with them
    assert len(mem.replaceable(N)) == 1
    into_pool(mem, [N])
    assert set(mem.pool) == {F1, F2}                            # no gain, replaces one: a tie, refused


def test_tie_keeps_the_old_frame_and_prune_keeps_the_older_of_two_equal():
    w, (A_, B_, _, _) = _room()
    mem = M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
    old = mk(w, [A_])
    into_pool(mem, [old])
    into_pool(mem, [mk(w, [A_])])
    assert mem.pool == [old] and mem.n["rejected"] >= 1
    same = mk(w, [A_])                                          # (an equal frame forced in, newer)
    with mem.lock:
        mem._add(same)
    assert mem.prune() == 1 and mem.pool == [old]
    mem2 = M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
    big, sub = mk(w, [A_, B_]), mk(w, [B_])                     # sub: everything it has, big has too
    with mem2.lock:
        mem2._add(big)
        mem2._add(sub)
    assert mem2.prune() == 1 and mem2.pool == [big]


def test_append_only_keeps_what_adds_and_never_replaces():
    w, (A_, B_, C_, D_) = _room()
    mem = M.Memory(w.led, M.MemCfg(mode="append_only", window_s=0.0), epoch=EPOCH)
    F1, F2 = mk(w, [A_, B_]), mk(w, [B_, C_])
    into_pool(mem, [F1, F2])
    into_pool(mem, [mk(w, [A_, B_, C_])])                       # no new cells: not kept, nothing replaced
    D = mk(w, [D_])
    into_pool(mem, [D])
    assert mem.pool == [F1, F2, D] and mem.n["replaced"] == 0


def test_optimize_falls_back_to_append_only_when_it_falls_behind():
    w, cells = _room()
    fl = np.concatenate(cells)
    mem = M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, cand_max=4), epoch=EPOCH)
    into_pool(mem, [mk(w, [fl[i * 10:(i + 1) * 10]]) for i in range(8)])    # 8 waiting at once
    assert mem.n["degraded"] > 0 and mem.n["joined"] == 8


# ============================================================================ 10.5 choosing the references
ROW = """room 8 6 3
box a.body 2 0 4 1 1 1 #d04040
box b.body 4 0 4 1 1 1 #40d040
box c.body 6 0 4 1 1 1 #4040d0
"""
# the target looks at A, B, C from (4, 0.5); F1 / F2 stand just behind it turned 20 degrees left / right: together
# they see all of the target's view, F1 without C and F2 without A.  F3 is about F1 again.


def _items(meta):
    return {n: (px, c) for n, px, c in meta["query_cov"]["items"]}


def test_selection_is_complementary_and_a_single_full_view_wins():
    w = World(ROW)
    tp = Pose(4.0, 0.5, 0.0, -5.0, 1.2)
    F1 = w.frame(1, Pose(4.0, 0.3, -20.0, -5.0, 1.2))           # A and B
    F2 = w.frame(2, Pose(4.0, 0.3, 20.0, -5.0, 1.2))            # B and C
    F3 = w.frame(3, Pose(4.03, 0.33, -19.0, -5.0, 1.2))         # A and B again
    ua, ub, uc = (w.uid(p) for p in ("a.body", "b.body", "c.body"))
    assert uc not in F1.uidset and uc not in F3.uidset and ua not in F2.uidset
    meta, _, keep = w.query(tp, [F1, F2, F3])
    sel = keep["sel"]
    assert F2 in sel and len(sel) == 2 and (F1 in sel) != (F3 in sel)    # C covered; the second A/B left out
    it = _items(meta)
    assert all(it[k][1] >= 0.9 for k in ("a", "b", "c")) and meta["query_cov"]["reached"]
    # ties go to the previous choice (less flicker)
    for prev in (F1, F3):
        _, _, k2 = w.query(tp, [F1, F2, F3], prev=[prev.keystr, F2.keystr])
        assert prev in k2["sel"] and ({F1, F3} - {prev}).isdisjoint(k2["sel"])
    F4 = w.frame(4, Pose(4.0, 0.2, 0.0, -5.0, 1.2))             # further behind, facing ahead: sees it all alone
    meta, _, keep = w.query(tp, [F1, F2, F3, F4])
    assert keep["sel"] == [F4] and meta["query_cov"]["reached"]


SMALL = """room 6 6 3
box lamp.body 3 0 3.6 0.25 0.25 0.25 #e0e040
"""


def test_a_small_object_is_not_averaged_away_by_walls_and_floor():
    w = World(SMALL)
    tp = Pose(3.0, 0.6, 0.0, -10.0, 1.5)
    before = [replace(p, color=(0.25, 0.25, 0.25)) if p.id == "lamp.body" else p for p in w.objs]
    S_big = w.frame(1, Pose(3.0, 0.4, 0.0, -10.0, 1.5), objs=before)   # everything, but the lamp has changed since
    S_lamp = w.frame(2, Pose(3.0, 2.6, 0.0, -25.0, 1.0))               # a close look at the lamp as it is
    meta, _, keep = w.query(tp, [S_big, S_lamp])
    it = _items(meta)
    assert it["lamp"][0] >= w.qc.min_item_px
    assert set(keep["sel"]) == {S_big, S_lamp} and it["lamp"][1] >= 0.9
    total_only = replace(w.qc, target_item=0.0, item_weight=0.0)
    meta2, _, keep2 = w.query(tp, [S_big, S_lamp], qcfg=total_only)   # the view total alone would stop early
    assert keep2["sel"] == [S_big] and meta2["query_cov"]["actual"] >= 0.95
    meta3, _, _ = w.query(tp, [S_big])                                # without the close look: a reported gap
    assert not meta3["query_cov"]["reached"] and "lamp" in [g[0] for g in meta3["query_cov"]["gaps"]]


def test_the_target_instant_itself_and_later_frames_are_never_used():
    w = World(BASIC)
    tp = Pose(3.0, 0.5, 0.0, -10.0, 1.6)
    past = w.frame(5, Pose(1.0, 1.0, 40.0, -10.0, 1.6))
    same, later = w.frame(9, tp), w.frame(12, tp)
    meta, _, keep = w.query(tp, [past, same, later], tick=9)
    assert set(keep["sel"]) <= {past} and meta["timing"]["not_usable"] == 2
    assert meta["query_cov"]["actual"] < 0.95
    meta2, _, keep2 = w.query(tp, [same], tick=9)
    assert keep2["sel"] == [] and meta2["query_cov"]["actual"] == 0.0
    _, _, keep3 = w.query(tp, [], tick=9, pinned=[same, past])        # pinning does not let them in either
    assert keep3["sel"] == [past]


# ============================================================================ 10.6 rigid motion and versions
MOVE = """room 6 6 3
box crate.body 3 0 3 1 1 1 #c03030
box fridge.body 0.6 0 0.6 0.8 1.8 0.7 #d0d0d0
"""


def _local(P, p):
    c, s = math.cos(math.radians(p.yaw)), math.sin(math.radians(p.yaw))
    q = P - torch.tensor([p.x, p.y, p.z], device=P.device)
    return torch.stack([q[:, 0] * c - q[:, 2] * s, q[:, 1], q[:, 0] * s + q[:, 2] * c], 1)


def test_a_moved_and_turned_part_is_reused_in_its_own_frame():
    w = World(MOVE)
    S = w.frame(1, Pose(1.5, 4.8, 150.0, -15.0, 1.6))
    moved = [replace(p, x=p.x + 0.7, z=p.z - 0.4, yaw=p.yaw + 35) if p.id == "crate.body" else p for p in w.objs]
    tp = Pose(4.5, 4.5, -140.0, -20.0, 1.4)
    T, _ = w.target(tp, objs=moved)
    cu = w.uid("crate.body", moved)
    assert cu == w.uid("crate.body")                               # a move keeps the part version
    valid, _, lin_g, _ = w.warp(T, S)
    on = T["uid"] == cu
    m = valid & on
    assert int(m.sum()) > 500
    Ps = S.gb["pos"].reshape(-1, 3)[lin_g]
    err = (_local(T["P"], w.part("crate.body", moved)) - _local(Ps, w.part("crate.body")))[m].norm(dim=1)
    assert float(err.quantile(0.99)) < 0.03                         # the same point of the crate
    src_uid = S.gb["uid"].reshape(-1)[lin_g]
    assert not (valid & ~on & (src_uid == cu)).any()               # its old place is not painted with it


def test_a_changed_shape_or_colour_is_a_new_version_and_old_pictures_do_not_apply():
    w = World(MOVE)
    S = w.frame(1, Pose(1.5, 4.8, 150.0, -15.0, 1.6))
    tp = Pose(4.5, 4.5, -140.0, -20.0, 1.4)
    old = w.uid("crate.body")
    T0, _ = w.target(tp)
    assert int((w.warp(T0, S)[0] & (T0["uid"] == old)).sum()) > 500    # unchanged: reused
    for change in ({"h": 1.3}, {"color": (0.1, 0.6, 0.9)}):
        changed = [replace(p, **change) if p.id == "crate.body" else p for p in w.objs]
        T, _ = w.target(tp, objs=changed)
        nu = w.uid("crate.body", changed)
        on = T["uid"] == nu
        assert nu != old and int(on.sum()) > 500
        assert not w.warp(T, S)[0][on].any()


# ============================================================================ the GPU cache the two workers share
def test_gpu_cache_put_from_gpu_equals_put_from_cpu_and_evicts_least_recently_used():
    w = World(BASIC)
    Fs = [w.frame(i, Pose(1.0 + i, 1.0, 20.0 * i, -10.0, 1.6)) for i in range(3)]
    a, b = Q.GpuCache(n_geo=2), Q.GpuCache(n_geo=8)
    for F in Fs[:2]:
        a.put(F, DEV, gpu=F.g)                                      # as the capture worker does
    m0 = Q.GpuCache.misses
    Ba, Bb = a.batch(Fs[:2], DEV), b.batch(Fs[:2], DEV)            # b: copied up from the CPU arrays
    assert Q.GpuCache.misses == m0 + 2                              # (b's two; a had them)
    for k, v in Bb.items():
        assert (torch.equal(Ba[k], v) if torch.is_tensor(v) else Ba[k] == v), k
    a.batch([Fs[2]], DEV)                                           # a third frame pushes out the oldest use
    assert Fs[0].key not in a.slot and Fs[1].key in a.slot and Fs[2].key in a.slot


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA streams")
def test_gpu_cache_shared_by_two_streams_and_threads():
    w = World(BASIC)
    Fs = [w.frame(i, Pose(1.0 + 0.15 * i, 1.0 + 0.1 * i, 12.0 * i, -10.0, 1.6)) for i in range(24)]
    ref = Q.GpuCache(n_geo=32)
    want = {F.key: ref.batch([F], DEV) for F in Fs}
    torch.cuda.synchronize()
    c = Q.GpuCache(n_geo=8)
    sa, sb = torch.cuda.Stream(), torch.cuda.Stream()
    errors = []

    def writer():
        with torch.cuda.stream(sa):
            for F in Fs:
                c.put(F, DEV, gpu=F.g)

    th = threading.Thread(target=writer)
    th.start()
    with torch.cuda.stream(sb):
        for _ in range(60):
            have = [F for F in Fs if F.key in c.slot][-2:]
            if not have:
                continue
            B = c.batch(have, DEV)
            for j, F in enumerate(have):
                for k in ("depth", "sid", "cos", "uids", "poses", "o", "R"):
                    if not torch.equal(B[k][j], want[F.key][k][0]):
                        errors.append((F.key, k))
    th.join()
    torch.cuda.synchronize()
    assert not errors
