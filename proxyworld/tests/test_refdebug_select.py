"""Reference selection of a query (refquery.query): the greedy's floor, stay bonus and object test, the prune and the
two -> one merge, the guard (room those free under it is filled again), and what the panel is told (gaps, too small,
the guard, the total).

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q

Most tests use crafted exact checks: the target is a real G-buffer of a small room, but which target pixels each
candidate can give is set by hand (refgeo.warp_batch replaced), so every coverage number is known exactly.
Once any object is judged the total weight is 2 x the effective pixels (item_weight 1), so min_gain (0.3 %) is 0.6 %
of them.
"""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import torch

from test_refdebug import DEV, World

from proxyworld import refgeo as G
from proxyworld import refquery as Q
from proxyworld.camera import Pose

ROOM = """room 6 6 3
box crate.body 3 0 3.5 1 1 1 #c03030
box lamp.body 1.6 0 3 0.25 0.25 0.25 #e0e040
"""
MORE = ROOM + """box b1.body 4.4 0 3 0.4 0.4 0.4 #30a040
box b2.body 2.2 0 4.6 0.5 0.5 0.5 #3060c0
box b3.body 3.9 0 5 0.5 0.5 0.5 #a040a0
"""
BUSY = ROOM + "".join(f"box o{i}.body {1.0 + 0.45 * i} 0 {4.0 + 0.05 * (i % 2)} 0.3 0.3 0.3 #{40 * i % 256:02x}a040\n"
                      for i in range(9))                           # many small boxes: many judged objects
VIEW = Pose(3.0, 0.6, 0.0, -10.0, 1.5)


class _Cache(Q.GpuCache):
    """The real cache; each batch also names its frames (for the crafted exact check)."""

    def batch(self, frames, *a, **k):
        B = super().batch(frames, *a, **k)
        B["frames"] = list(frames)
        return B


class Crafted:
    """A real target view whose candidates give exactly the target pixels a test says."""

    def __init__(self, monkeypatch, text=ROOM, pose=VIEW, n=4):
        self.w, self.pose = World(text), pose
        gb = self.w.gb(pose, tick=10_000)
        pix = torch.nonzero(gb["hit"].reshape(-1))[:, 0]
        self.ef = ~G.boundary(gb["sid"]).reshape(-1)[pix]
        A = self.w.led.arrays()
        cell = gb["cell"].reshape(-1)[pix]
        of = torch.from_numpy(A["item"]).to(DEV, torch.long)
        item = torch.where(cell >= 0, of[cell.clamp(min=0)], torch.full_like(cell, -1))
        names = [it["name"] for it in A["items"]]
        objs = [i for i, it in enumerate(A["items"]) if it["kind"] == "object"]
        self.obj = {names[i]: torch.nonzero((item == i) & self.ef)[:, 0] for i in objs}
        self.room = torch.nonzero(self.ef & ~torch.isin(item, torch.tensor(objs, device=DEV)))[:, 0]
        self.Nh, self.Ne = int(pix.numel()), int(self.ef.sum())
        self.F = [self.w.frame(i + 1, pose) for i in range(n)]
        self.masks = {F.keystr: torch.zeros(self.Nh, dtype=torch.bool, device=DEV) for F in self.F}
        monkeypatch.setattr(Q, "warp_batch", self._warp)

    def _warp(self, T, B, gcfg, *a, **k):
        V = torch.stack([self.masks[F.keystr] for F in B["frames"]])
        z = torch.zeros(V.shape, dtype=torch.long, device=V.device)
        return V.clone(), V.float(), z, z.clone()

    def gives(self, i, *parts):
        """Frame i gives exactly the union of these index sets (plus nothing else)."""
        m = torch.zeros(self.Nh, dtype=torch.bool, device=DEV)
        for p in parts:
            m[p] = True
        self.masks[self.F[i].keystr] = m

    def n(self, frac):
        return int(round(frac * self.Ne))

    def query(self, frames=None, qcfg=None, **kw):
        frames = self.F if frames is None else [self.F[i] for i in frames]
        meta, images, keep = Q.query(self.w.req(self.pose, 10_000), self.w.ren, self.w.led,
                                     [(F, "pool") for F in frames], _Cache(), self.w.gc, qcfg or self.w.qc, **kw)
        return meta, images, [self.F.index(F) for F in keep["sel"]]


def _gaps(meta):
    return [g[0] for g in meta["query_cov"]["gaps"]]


# ============================================================================ prune: the greedy in reverse
def test_prune_keeps_a_reference_that_holds_the_met_view_total_while_an_object_is_missed(monkeypatch):
    c = Crafted(monkeypatch)
    lamp, room = c.obj["lamp"], c.room
    half = len(lamp) // 2
    hole = c.n(0.055) - (len(lamp) - half)                   # A: 94.5 % (the lamp half: nobody has the rest)
    c.gives(0, room[hole:], c.obj["crate"], lamp[:half])
    c.gives(1, room[:c.n(0.008)])                            # B: +0.8 % -> 95.3 %, the view total is met
    meta, _, sel = c.query([0, 1])
    qc = meta["query_cov"]
    assert sel == [0, 1] and qc["actual"] >= 0.95            # (was: B dropped, 94.5 %)
    assert not qc["reached"] and _gaps(meta) == ["lamp"]


def test_prune_keeps_a_reference_that_holds_a_met_object_while_another_is_missed(monkeypatch):
    c = Crafted(monkeypatch)
    lamp, crate = c.obj["lamp"], c.obj["crate"]
    miss = len(crate) - math.floor(0.893 * len(crate))
    c.gives(0, c.room[c.n(0.01):], crate[miss:], lamp[:len(lamp) // 2])    # crate 89.3 %, lamp 50 %
    c.gives(1, crate[:round(0.012 * len(crate))])                          # +1.2 % of the crate -> 90.5 %
    meta, _, sel = c.query([0, 1])
    assert sel == [0, 1] and _gaps(meta) == ["lamp"]                       # (was: crate back to 89.3 %, a gap)
    assert dict((x[0], x[2]) for x in meta["query_cov"]["items"])["crate"] >= 0.9


def test_prune_keeps_what_the_greedy_would_take_again_for_the_missed_view_total(monkeypatch):
    c = Crafted(monkeypatch)
    room = c.room
    c.gives(0, room[c.n(0.10):], c.obj["crate"], c.obj["lamp"])    # 90 %: nobody has most of the rest
    c.gives(1, room[:c.n(0.008)])                                  # +0.8 % (0.4 % of the weight >= min_gain)
    meta, _, sel = c.query([0, 1])
    assert sel == [0, 1] and not meta["query_cov"]["reached"]      # (was: dropped again, under min_unique)
    assert meta["query_cov"]["actual"] == round((c.Ne - c.n(0.10) + c.n(0.008)) / c.Ne, 4)


def test_prune_keeps_what_the_greedy_would_take_again_for_a_missed_object(monkeypatch):
    c = Crafted(monkeypatch, MORE)
    J = len([x for x in c.obj.values() if len(x) >= c.w.qc.min_item_px])
    lamp = c.obj["lamp"]
    half, k = len(lamp) // 2, math.ceil(0.034 * len(lamp))         # 3.4 % of the lamp >= min_item_gain (3 %) ...
    assert J >= 5 and k * (1 + c.Ne / J / len(lamp)) < 0.005 * 2 * c.Ne    # ... but a small part of the weight
    everything = torch.nonzero(c.ef)[:, 0]
    c.gives(0, everything[~torch.isin(everything, lamp[half:])])   # all but half the lamp: the total is met
    c.gives(1, lamp[half:half + k])
    meta, _, sel = c.query([0, 1])
    assert sel == [0, 1] and _gaps(meta) == ["lamp"]               # still short, but closer (was: dropped)


def test_prune_still_drops_a_reference_no_target_needs(monkeypatch):
    for lamp_part in (1.0, 0.5):                                   # every target met / the lamp missed anyway
        c = Crafted(monkeypatch)
        r, lamp = c.room, c.obj["lamp"]
        nl = int(lamp_part * len(lamp))
        objs = (c.obj["crate"], lamp[:nl])
        n = len(r)
        c.gives(0, r[int(0.2 * n):int(0.8 * n)], *objs)            # the widest: taken first ...
        c.gives(1, r[:int(0.5 * n)], *objs)
        c.gives(2, r[int(0.5 * n):], *objs)                        # ... but these two have all of it
        meta, _, sel = c.query([0, 1, 2])
        assert sorted(sel) == [1, 2], lamp_part
        assert meta["query_cov"]["actual"] == round((c.Ne - len(lamp) + nl) / c.Ne, 4)
        assert meta["query_cov"]["reached"] == (lamp_part == 1.0)


def test_merge_never_trades_a_met_target_for_one_reference(monkeypatch):
    c = Crafted(monkeypatch)
    room, lamp = c.room, c.obj["lamp"]
    hole, b, x = c.n(0.06) - (len(lamp) - len(lamp) // 2), c.n(0.011), c.n(0.005)
    A = (room[hole:], c.obj["crate"], lamp[:len(lamp) // 2])       # 94 %
    c.gives(0, *A)
    c.gives(1, room[:b])                                           # A + B: 95.1 %, the view total met
    c.gives(2, room[:b], room[hole + x:], *A[1:])                  # all A + B give but 0.5 %: 94.6 % alone
    prev = [c.F[0].keystr, c.F[1].keystr]                          # (so the greedy takes A and B)
    meta, _, sel = c.query([0, 1, 2], prev=prev)
    assert sel == [0, 1] and meta["query_cov"]["actual"] >= 0.95   # (was: merged into C, 94.6 %)
    c.gives(2, room[:b], room[hole:], *A[1:])                      # all of it: the merge keeps every target
    meta, _, sel = c.query([0, 1, 2], prev=prev)
    assert sel == [2] and meta["query_cov"]["actual"] >= 0.95


# ============================================================================ greedy: floor before the stay bonus
def test_a_previous_reference_below_the_floor_does_not_stop_the_greedy(monkeypatch):
    c = Crafted(monkeypatch)
    room = c.room
    floor_px = c.w.qc.min_gain * 2 * c.Ne                          # (the total weight is 2 x Ne)
    q, p = math.ceil(1.02 * floor_px), math.floor(0.98 * floor_px)
    assert p * (1 + c.w.qc.stay_bonus) > q                         # P with its bonus would beat Q
    h = math.floor(0.05 * c.Ne) + q // 2                           # A: just under 95 %, A + Q: at least 95 %
    c.gives(0, room[h:], c.obj["crate"], c.obj["lamp"])
    c.gives(1, room[:q])                                           # Q: above the floor
    c.gives(2, room[q:q + p])                                      # P: just below it, but last query's
    for prev in ([], [c.F[2].keystr]):
        meta, _, sel = c.query([0, 1, 2], prev=prev)
        assert sel == [0, 1] and meta["query_cov"]["reached"], prev            # (was: [A], not reached)


def test_a_previous_reference_below_the_object_floor_does_not_stop_the_greedy(monkeypatch):
    c = Crafted(monkeypatch)
    crate = c.obj["crate"]
    n = len(crate)
    a = math.floor(0.85 * n)                                       # 85 %: what it must add is min_item_gain (3 %)
    q, p = math.ceil(1.01 * 0.03 * n), math.floor(0.97 * 0.03 * n)
    assert p * (1 + c.w.qc.stay_bonus) > q                         # P with its bonus would beat Q
    c.gives(0, c.room, c.obj["lamp"], crate[:a])
    c.gives(1, crate[a:a + q])                                     # Q: 3.03 % of the crate: taken
    c.gives(2, crate[a + q:a + q + p])                             # P: 2.91 %: not yet, but last query's
    meta, _, sel = c.query([0, 1, 2], prev=[c.F[2].keystr])
    assert sel == [0, 1, 2] and meta["query_cov"]["reached"]       # P is taken once it completes the crate
    assert _gaps(meta) == []                                       # (was: [A], crate 85 %)


def test_an_object_gap_is_closed_while_the_view_total_is_still_missed(monkeypatch):
    c = Crafted(monkeypatch, BUSY, n=2)
    J = [k for k, v in c.obj.items() if len(v) >= c.w.qc.min_item_px]
    x = max((k for k in J if k != "crate"), key=lambda k: len(c.obj[k]))
    X = c.obj[x]
    a = math.floor(0.86 * len(X))
    k = math.ceil(0.9 * len(X)) - a                                # exactly what X lacks: 4 % of it, more than
    assert len(J) >= 6 and k * (1 + c.Ne / len(J) / len(X)) < c.w.qc.min_gain * 2 * c.Ne    # 3 %, under the floor
    c.gives(0, c.room[c.n(0.06):], *[v for o, v in c.obj.items() if o != x], X[:a])  # 6 % of the room: nobody has it
    c.gives(1, X[a:a + k])
    meta, _, sel = c.query()
    assert sel == [0, 1] and x not in _gaps(meta)                  # (was: [A], X a gap at 86 %)
    assert not meta["query_cov"]["reached"] and not meta["query_cov"]["total_met"]


# ============================================================================ the guard on the number of references
def test_a_slot_the_prune_frees_under_the_guard_is_filled_again(monkeypatch):
    c = Crafted(monkeypatch, n=5)
    f = lambda a, b: c.room[c.n(a):c.n(b)]                         # (shares of the effective pixels)
    c.gives(0, f(0.0, 0.50), c.obj["crate"], c.obj["lamp"])        # A
    c.gives(1, f(0.50, 0.55), f(0.55, 0.60))                       # B: +10 %, taken second ...
    c.gives(2, f(0.50, 0.55), f(0.60, 0.645))                      # C
    c.gives(3, f(0.55, 0.60), f(0.645, 0.69))                      # D: ... but C and D have all of it
    c.gives(4, f(0.70, 0.72))                                      # E: +2 %, well above the floor (0.6 %)
    assert len(c.room) > c.n(0.72)
    want = round((c.n(0.69) + c.n(0.72) - c.n(0.70) + len(c.obj["crate"]) + len(c.obj["lamp"])) / c.Ne, 4)
    for max_refs in (4, 5):                                        # A B D C fill the guard of 4, then B is dropped
        meta, _, sel = c.query(qcfg=replace(c.w.qc, max_refs=max_refs))
        qc = meta["query_cov"]
        assert sorted(sel) == [0, 2, 3, 4] and qc["actual"] == want, max_refs     # (was, with 4: [A, D, C])
        assert not qc["reached"] and not meta["limit_hit"]         # nothing more the greedy would take


def test_the_guard_is_reported_only_when_it_held_a_frame_back(monkeypatch):
    c = Crafted(monkeypatch, n=2)
    c.gives(0, c.room[:c.n(0.5)], c.obj["crate"], c.obj["lamp"])
    c.gives(1, c.room[c.n(0.5):c.n(0.7)])                          # and no other frame gives anything
    for max_refs in (2, 3):
        meta, _, sel = c.query(qcfg=replace(c.w.qc, max_refs=max_refs))
        assert sel == [0, 1] and not meta["query_cov"]["reached"]
        assert not meta["limit_hit"], max_refs                     # (was, with 2: 'hit the guard of 2 references')


def test_nothing_countable_in_view_takes_no_reference():
    w = World("area 24 20\nbox crate.body 12 0 11 2 2.2 1 #c03030\n")
    Fs = [w.frame(i + 1, Pose(12.0 + 0.2 * (i - 5), 9.0, 3.0 * (i - 5), -5.0, 1.6)) for i in range(10)]
    for pitch in np.arange(44.0, 47.0, 0.05):                      # looking up: a sliver of the crate's top edge
        tp = Pose(12.0, 9.0, 0.0, float(pitch), 1.6)
        gb = w.gb(tp, tick=10_000)
        if gb["hit"].any() and not (gb["hit"] & ~G.boundary(gb["sid"])).any():
            break
    else:
        raise AssertionError("no view with visible but no effective pixels")
    meta, _, keep = w.query(tp, Fs)
    assert meta["visible_px"] > 0 and meta["effective_px"] == 0 and meta["query_cov"]["candidates"] > 0
    assert keep["sel"] == [] and not meta["limit_hit"]             # (was: every candidate, each adding nothing)


# ============================================================================ edge cases and what the panel is told
def test_pinned_selection_with_nothing_in_view_is_a_normal_empty_result():
    w = World("area 24 20\nbox crate.body 12 0 14 1 1 1 #c03030\n")
    F = w.frame(1, Pose(12.0, 10.0, 0.0, -10.0, 1.6))
    up = Pose(12.0, 10.0, 0.0, 40.0, 1.6)                          # sky only
    meta, images, keep = w.query(up, [F], pinned=[F], focus=F.keystr)    # (was: IndexError)
    assert meta["visible_px"] == 0 and meta["pinned"] and keep["sel"] == [F]
    assert [r["key"] for r in meta["refs"]] == [F.keystr] and meta["refs"][0]["valid"] == 0
    assert not meta["query_cov"]["reached"] and meta["query_cov"]["actual"] == 0.0
    assert "warp0" in images and images["warp0"].shape == images["target"].shape
    assert meta["focus"] == F.keystr and "focus_src" in images and "focus_tgt" in images
    meta2, _, keep2 = w.query(up, [F])
    assert keep2["sel"] == [] and meta2["visible_px"] == 0


def test_meta_has_the_guard_and_the_too_small_threshold(monkeypatch):
    c = Crafted(monkeypatch)
    lamp, room = c.obj["lamp"], c.room
    half = len(lamp) // 2
    c.gives(0, room[c.n(0.055) - (len(lamp) - half):], c.obj["crate"], lamp[:half])
    c.gives(1, room[:c.n(0.008)])
    c.gives(2, room[c.n(0.008):c.n(0.015)])                        # +0.7 %: above the floor (0.6 %), after B
    qcfg = replace(c.w.qc, max_refs=2, target_total=0.99, min_item_px=50)
    meta, _, sel = c.query([0, 1, 2], qcfg=qcfg)
    assert meta["limit_hit"] and meta["max_refs"] == 2 and meta["min_item_px"] == 50
    assert sel == [0, 1] and meta["n_refs"] == 2                   # (was: B dropped after the guard: n_refs 1)
    meta, _, sel = c.query([0, 1, 2], qcfg=replace(qcfg, max_refs=3))
    assert sel == [0, 1, 2] and not meta["limit_hit"]              # the one the guard of 2 held back


def test_gaps_use_the_same_unrounded_test_as_reached(monkeypatch):
    c = Crafted(monkeypatch)
    crate = c.obj["crate"]
    n = len(crate)
    for got, gap in ((math.ceil(0.9 * n) - 1, True), (math.ceil(0.9 * n), False)):
        assert round(got / n, 3) == 0.9                            # both show as 90 %
        c.gives(0, c.room, c.obj["lamp"], crate[:got])
        meta, _, _ = c.query([0])
        qc = meta["query_cov"]
        assert qc["reached"] != gap and (_gaps(meta) == ["crate"]) == gap, got     # (was: no gap, not reached)


def test_a_view_total_just_short_of_its_target_is_marked_missed(monkeypatch):
    c = Crafted(monkeypatch, n=1)
    objs = len(c.obj["crate"]) + len(c.obj["lamp"])
    need = next(k for k in range(math.floor(0.95 * c.Ne) - 2, c.Ne) if k / c.Ne >= 0.95)   # the fewest that meet it
    for got, met in ((need - 1, False), (need, True)):
        c.gives(0, c.room[:got - objs], c.obj["crate"], c.obj["lamp"])
        qc = c.query()[0]["query_cov"]
        assert qc["actual"] == 0.95 and qc["gaps"] == []          # both show as 95 %, and no object is short
        assert qc["total_met"] == met == qc["reached"], got        # (was: nothing said the total was the miss)


def test_an_object_seen_only_on_id_edges_is_listed_as_too_small():
    w = World("""room 10 10 3
box crate.body 3 0 5 1 1 1 #c03030
box bead.body 6 0.9 7 0.04 0.04 0.04 #e0e040
box pea.body 5 0.9 7 0.08 0.08 0.08 #40e0e0
""")
    tp = Pose(6.0, 1.0, 0.0, -2.0, 1.0)
    meta, _, _ = w.query(tp, [w.frame(1, tp)])
    qc = meta["query_cov"]
    small = {x[0]: x[1:] for x in qc["too_small"]}                 # name -> [effective px, visible px]
    assert [x[0] for x in qc["items"]] == ["crate"] and set(small) == {"bead", "pea"}
    assert small["bead"][0] == 0 and small["bead"][1] > 0          # (was: missing from both lists)
    assert 0 < small["pea"][0] < meta["min_item_px"] and small["pea"][1] > small["pea"][0]
