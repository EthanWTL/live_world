"""Geometry of the reference memory: open-area ground in the ledger, pose-dependent exclusion rules, and the warp on
thin round parts (whose whole side is one surface id).

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from proxyworld import refgeo as G          # noqa: E402
from proxyworld import refmem as M          # noqa: E402
from proxyworld.camera import Pose          # noqa: E402
from test_refdebug import DEV, EPOCH, H, HFOV, W, World, into_pool, mk   # noqa: E402


class AreaWorld(World):
    """World that passes the open area's rectangle on, as refdebug.RefDebug._snapshot does."""

    def __init__(self, text):
        super().__init__(text)
        self.area = (0.0, 0.0, self.sc.W, self.sc.D) if self.sc.kind == "area" else None

    def gb(self, pose, objs=None, tick=0):
        objs = self.objs if objs is None else objs
        return G.gbuffer(self.ren, G.Snap(self.shell + objs, self.sc.sky()), pose, HFOV, W, H, self.led, self.shell,
                         objs, self.rooms, self.area, tick=tick)

    def req(self, pose, tick, objs=None):
        return {**super().req(pose, tick, objs), "area_rect": self.area}


def _cells(pv):
    return np.arange(pv.off, pv.off + pv.n, dtype=np.int32)


# ============================================================================ open areas: the ground in the ledger
AREA = """area 30 30
box crate.body 15 0 15 1 1 1 #c03030
"""


def test_open_area_ground_counts_in_the_effective_statistics_per_region():
    w = AreaWorld(AREA)
    F = w.frame(1, Pose(15.0, 10.0, 0.0, -35.0, 1.6))          # the ground in front of the crate (and the crate)
    A = w.led.arrays()
    ground = next(pv for pv in w.led.parts if pv.group == "ground")
    gc = _cells(ground)
    top = gc[A["face"][gc] == 2]
    window = (30 + 2 * w.gc.ground_margin) ** 2               # recorded up to ground_margin past the border
    assert float(A["area"][top].sum()) == pytest.approx(window)
    assert A["eff"][top].all()                                 # the top of the ground is what is seen
    names = {w.led.items[i]["name"] for i in A["item"][top]}
    assert len(names) >= (30 / w.gc.region) ** 2 and all(n.startswith("ground x") for n in names)   # 2 m regions
    # the crate alone in the pool: the crate is complete, the scene is not (the ground counts, none of it is seen)
    mem = M.Memory(w.led, M.MemCfg(mode="append_only", window_s=0.0), epoch=EPOCH)
    crate = w.led.parts[w.uid("crate.body")]
    into_pool(mem, [mk(w, [_cells(crate)])])
    cov = mem.coverage(force=True)
    assert [o[:2] for o in cov["objects"]] == [["crate", 1.0]]
    assert cov["area_eff"] == pytest.approx(window + 5.0, rel=1e-3)      # ground top + the crate without its bottom
    assert cov["regions"]["ground"] == {"n": len(names), "reached": 0, "cov": 0.0}
    assert not cov["reached"] and cov["eff"] < 0.01
    # a picture of the ground counts in the regions it shows
    into_pool(mem, [F])
    seen = np.intersect1d(F.cells, top)
    assert len(seen) > 500
    cov2 = mem.coverage(force=True)
    assert cov2["regions"]["ground"]["cov"] == pytest.approx(float(A["area"][seen].sum()) / window, abs=1e-3)
    assert cov2["eff"] > 10 * cov["eff"]


def test_open_area_ground_far_from_the_area_is_not_recorded_on_any_face():
    w = AreaWorld(AREA)
    gb = w.gb(Pose(15.0, 0.5, 180.0, -12.0, 1.6), tick=1)      # out over the border: far ground in view
    A = w.led.arrays()
    ground = next(pv for pv in w.led.parts if pv.group == "ground")
    gc = _cells(ground)
    faces = A["face"][gc]
    m = w.gc.ground_margin
    window = (30 + 2 * m) ** 2
    assert set(np.unique(faces).tolist()) == {2, 3}            # its sides, 150 m out, have no cells at all
    for f in (2, 3):                                           # top and bottom: the same window
        assert float(A["area"][gc[faces == f]].sum()) == pytest.approx(window)
    cov = M.Memory(w.led, epoch=EPOCH).coverage(force=True)
    assert cov["area_raw"] == pytest.approx(2 * window + 6.0, rel=1e-3)  # raw: the recorded ground + the crate
    # a pixel on an unrecorded part has no cell (its surface id stays: older pictures can still be warped there)
    on = gb["hit"] & (gb["uid"] == ground.uid)
    far, near = on & (gb["pos"][..., 2] < -m - 0.3), on & (gb["pos"][..., 2] > -m + 0.3)
    assert int(far.sum()) > 1000 and int(near.sum()) > 1000
    assert (gb["cell"][far] == -1).all() and (gb["sid"][far] == ground.uid * 8 + 2).all()
    assert (gb["cell"][near] >= 0).all()
    # seen from outside its far +x side and from under it: no cell on the side, the bottom only within the window
    side = w.gb(Pose(181.0, 15.0, -90.0, 0.0, -0.1), tick=2)
    s_on = side["hit"] & (side["uid"] == ground.uid)
    assert int(s_on.sum()) > 1000 and (side["sid"][s_on] == ground.uid * 8).all() and (side["cell"][s_on] == -1).all()
    assert len(G.signature(side, w.gc)[0]) == 0
    under = w.gb(Pose(15.0, 25.0, 0.0, 3.0, -1.0), tick=3)
    u_on = under["hit"] & (under["uid"] == ground.uid)
    x, z = under["pos"][..., 0], under["pos"][..., 2]
    inside = u_on & (x > -m + 0.1) & (x < 30 + m - 0.1) & (z > -m + 0.1) & (z < 30 + m - 0.1)
    outside = u_on & ((x < -m - 0.1) | (x > 30 + m + 0.1) | (z < -m - 0.1) | (z > 30 + m + 0.1))
    assert int(inside.sum()) > 1000 and int(outside.sum()) > 1000
    assert (under["cell"][inside] >= 0).all() and (under["cell"][outside] == -1).all()
    # a query of that view: the warp still gives the far ground (by surface id), the cell-based prediction skips it
    S = w.frame(4, Pose(15.0, 0.6, 180.0, -12.0, 1.6))
    meta, _, keep = w.query(Pose(15.0, 0.5, 180.0, -12.0, 1.6), [S])
    tpix = keep["pix"]
    ef = ~G.boundary(gb["sid"]).reshape(-1)[tpix]
    with_cell = float(((gb["cell"].reshape(-1)[tpix] >= 0) & ef).sum()) / float(ef.sum())
    assert keep["sel"] == [S] and keep["any_valid"][far.reshape(-1)[tpix]].float().mean() > 0.6
    assert meta["query_cov"]["predicted"] <= with_cell + 1e-4 and meta["query_cov"]["actual"] > with_cell + 0.2


# ============================================================================ exclusion rules follow the part
CART = """room 6 6 3
box cart.body 5.6 0 3 0.8 0.6 1.2 #806040
"""


def test_pose_dependent_exclusions_follow_a_moved_or_turned_part():
    w = World(CART)
    look = Pose(3.0, 1.0, 20.0, -20.0, 1.6)
    w.gb(look, tick=1)
    pv = w.led.parts[w.uid("cart.body")]
    sl = slice(pv.off, pv.off + pv.n)
    eff_area = lambda: float(w.led.arrays()["area"][sl][w.led.arrays()["eff"][sl]].sum())
    full = 2 * (0.8 * 0.6 + 0.8 * 1.2 + 0.6 * 1.2)
    at_wall = {"stands on the floor": [3], "touches a wall": [0]}           # its +x side is flush with the east wall
    assert pv.rules == at_wall and eff_area() == pytest.approx(full - 0.8 * 1.2 - 0.6 * 1.2)
    # the pool has all of the cart but the side against the wall: complete, where it stands
    mem = M.Memory(w.led, M.MemCfg(mode="append_only", window_s=0.0), epoch=EPOCH)
    into_pool(mem, [mk(w, [_cells(pv)[w.led.arrays()["face"][sl] != 0]])])
    assert mem.coverage(force=True)["objects"][0][:2] == ["cart", 1.0]
    # rolled into the middle of the room and lifted: the same part version, and all six faces count now
    v0 = w.led.version
    moved = [replace(p, x=3.0, y=0.5) if p.id == "cart.body" else p for p in w.objs]
    w.gb(look, objs=moved, tick=2)
    assert w.uid("cart.body", moved) == pv.uid and pv.rules == {}
    assert eff_area() == pytest.approx(full) and w.led.version > v0
    cart = mem.coverage()["objects"][0]                        # (cached numbers follow the ledger version)
    assert cart[0] == "cart" and cart[1] < 0.9                 # its +x side is not in the pool
    # an older instant (a capture still in the queue) does not take it back; the newest one does
    w.gb(look, tick=1)
    assert pv.rules == {}
    w.gb(look, tick=3)
    assert pv.rules == at_wall and eff_area() == pytest.approx(full - 0.8 * 1.2 - 0.6 * 1.2)
    assert mem.coverage()["objects"][0][:2] == ["cart", 1.0]
    v = w.led.version                                          # nothing moved: nothing to do
    w.gb(look, tick=4)
    assert w.led.version == v
    # turned a quarter and parked against the north wall: its -x side (now facing +z) is the hidden one
    turned = [replace(p, x=3.0, z=5.6, yaw=90.0) if p.id == "cart.body" else p for p in w.objs]
    w.gb(look, objs=turned, tick=5)
    assert pv.rules == {"stands on the floor": [3], "touches a wall": [1]}
    # (one part version at two places in one instant: the later one wins)
    w.led.sync(w.shell, turned + moved, w.rooms, tick=6)
    assert pv.rules == {}


# ============================================================================ shell rules follow a rooms edit
ROOM = """room 6 6 3
box crate.a 2 0 2 1 1 1 #808080
"""
ANNEX = "annex a 6.2 0 4 6\n"                                  # east of the room: they share the wall at x 6..6.2
FARMER = Path(__file__).resolve().parents[1] / "worlds" / "20261210-020352-a-farmer-cabin-room-and-i-stand" / "edits"


def _shell_cells(led, w):
    """Each shell piece of w (by place) in led -> (its effective cells, its cells' region names)."""
    A = led.arrays()
    out = {}
    for p in w.shell:
        pv = led.by_key[G.Ledger.key(p, True)]
        sl = slice(pv.off, pv.off + pv.n)
        out[(p.id, round(p.x, 2), round(p.y, 2), round(p.z, 2))] = (
            A["eff"][sl].tolist(), [A["items"][i]["name"] for i in A["item"][sl]])
    return out


def _live_edit(before, after):
    """One ledger synced with the scene before a live edit and then after it (App.apply_commit keeps the reference
    memory), and a fresh ledger of the scene after it.  The arrays handed out before the edit stay as they were."""
    a, b = World(before), World(after)
    a.led.sync(a.shell, a.objs, a.rooms, tick=0)
    A = a.led.arrays()                                          # (a query or a coverage using them meanwhile)
    kept = {k: A[k].copy() for k in ("item", "eff", "alive", "valued") if k in A}
    a.led.sync(b.shell, b.objs, b.rooms, tick=1)
    assert all(np.array_equal(A[k], v) for k, v in kept.items())
    fresh = G.Ledger()
    fresh.sync(b.shell, b.objs, b.rooms, tick=1)
    return a, b, fresh


def _stats(led):
    c = M.Memory(led, epoch=EPOCH).coverage(force=True)
    return c["area_eff"], c["regions"]


@pytest.mark.parametrize("annex", [True, False], ids=["annex added", "annex removed"])
def test_shell_rules_follow_a_live_edit_that_adds_or_removes_a_room(annex):
    a, b, fresh = _live_edit(ROOM, ROOM + ANNEX) if annex else _live_edit(ROOM + ANNEX, ROOM)
    led = a.led
    pv = led.by_key[G.Ledger.key(b.part("wall_e", b.shell), True)]
    assert pv is led.by_key[G.Ledger.key(a.part("wall_e", a.shell), True)]     # the same wall piece, the same version
    sl = slice(pv.off, pv.off + pv.n)
    faces = set(led.face[sl][led.eff[sl]].tolist())
    assert faces == ({0, 1} if annex else {1})                 # its +x side faces the annex (if there is one)
    assert _shell_cells(led, b) == _shell_cells(fresh, b)       # every piece: as in a fresh ledger of the scene now
    assert _stats(led) == _stats(fresh)
    a.led.sync(a.shell, a.objs, a.rooms, tick=0)               # an older instant (a capture in the queue): no change
    assert _shell_cells(led, b) == _shell_cells(fresh, b)
    v = led.version                                            # rooms that change no piece's rules: no new version
    led.sync(b.shell, b.objs, b.rooms + [(40.0, 40.0, 44.0, 44.0)], tick=2)
    assert led.version == v and pv.at == tuple(map(tuple, b.rooms + [(40.0, 40.0, 44.0, 44.0)]))


@pytest.mark.skipif(not (FARMER / "01").exists(), reason="the farmer-cabin world's edit is not in the repo")
@pytest.mark.parametrize("back", [False, True], ids=["edit", "edit undone"])
def test_shell_rules_follow_a_real_live_edit(back):
    """The farmer-cabin world's edit 01 ('i want to go outside') added a yard south of the room, with a door."""
    texts = [(FARMER / "01" / f).read_text() for f in ("scene_before.dsl", "scene.dsl")]
    a, b, fresh = _live_edit(*(texts[::-1] if back else texts))
    assert _shell_cells(a.led, b) == _shell_cells(fresh, b)
    assert _stats(a.led) == _stats(fresh)


# ============================================================================ the warp on thin round parts
THIN = """room 6 6 3
cyl pole.p 3 0 3 0.012 1.2 #303030
sphere bead.b 3.25 0.45 3 0.025 #c03030
"""


def _outward(w, pid, P):
    """Analytic outward normals at points P of a cylinder side / a sphere."""
    p = w.part(pid)
    n = P - torch.tensor([p.x, p.y + (p.h / 2 if p.kind == "sphere" else 0.0), p.z], device=P.device)
    if p.kind == "cyl":
        n[:, 1] = 0.0
    return n / n.norm(dim=1, keepdim=True)


@pytest.mark.parametrize("yaw", [0.0, 30.0, 90.0, 180.0])
def test_the_far_side_of_a_thin_pole_or_a_small_sphere_is_never_taken_from_its_near_side(yaw):
    w = World(THIN)
    objs = [replace(p, yaw=yaw) for p in w.objs]               # turned in place: looks the same, its own frame turned
    src = Pose(3.1, 2.0, 0.0, -20.0, 1.0)                     # from the south, 1 m away (about the pole's 2.4 cm)
    S = w.frame(1, src, objs=objs)
    o = torch.tensor(G.cam_rows(src)[0], device=DEV)
    for tp, far in ((Pose(3.1, 3.8, 180.0, -20.0, 1.0), True), (Pose(3.12, 2.2, 0.0, -20.0, 1.0), False)):
        T, pix = w.target(tp, objs=objs)
        valid, _, _, _ = w.warp(T, S)
        edge = G.boundary(w.gb(tp, objs=objs, tick=10_000)["sid"]).reshape(-1)[pix]
        meta, images, keep = w.query(tp, [S], objs=objs)
        mask = images["mask"][0].reshape(-1)[pix]
        comp = images["composite"].reshape(3, -1)[:, pix]
        for pid, n_min in (("pole.p", 1000), ("bead.b", 50)):
            on = (T["uid"] == w.uid(pid)) & ((T["sid"] & 7) == 0)          # the cylinder's side / the sphere
            toward = ((o - T["P"]) * _outward(w, pid, T["P"])).sum(1) > 0  # the side S could see
            assert not (valid & on & ~toward).any()            # whatever is taken, S saw that side of it
            if far:
                hid = on & ~toward
                assert int(hid.sum()) > n_min and not valid[hid].any()
                assert not keep["any_valid"][hid].any() and ((mask[hid] == 0) | (mask[hid] == 96)).all()
                c = comp[:, hid]                               # a hole (checker), not the near side's colour
                assert ((c[0] == c[1]) & (c[1] == c[2]) & ((c[0] == 52) | (c[0] == 74))).all()
            else:                                              # from the same side it is still found
                seen = on & toward & ~edge
                assert int(seen.sum()) > n_min // 2 and valid[seen].float().mean() > 0.8
                assert keep["any_valid"][seen].float().mean() > 0.8
