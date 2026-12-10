"""Recall of a query (which frames get the exact check) and the GPU cache the two workers share (its streams and its
least-recently-used slots).

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
import torch

from test_refdebug import BASIC, DEV, EPOCH, World

from proxyworld import refmem as M
from proxyworld import refquery as Q
from proxyworld.camera import Pose


class _Checked(Q.GpuCache):
    """The real cache; remembers which frames the exact check looked at."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.frames = []

    def batch(self, frames, *a, **k):
        self.frames += list(frames)
        return super().batch(frames, *a, **k)


# ============================================================================ recall
def _frozen_memory(w, P, win):
    """A real memory: P went through the window into the pool, then 4 s of captures; then writes are frozen."""
    mem = M.Memory(w.led, M.MemCfg(), epoch=EPOCH)
    assert mem.add(P)
    for F in win:
        assert mem.add(F)
    mem.process(budget_s=10.0)
    mem.frozen = True
    return mem


def test_near_copies_in_the_window_do_not_crowd_a_complementary_pool_frame_out_of_the_check():
    w = World("room 6 6 3\n")
    P = w.frame(1, Pose(1.0, 3.0, 90.0, -10.0, 1.6), t=0.0)                       # saw the right wall
    win = [w.frame(10 + i, Pose(2.9 + 0.004 * i, 0.9 + 0.004 * i, -20.0 + 0.5 * i, -10.0, 1.6), t=10 + i / 6)
           for i in range(24)]                                                    # standing, turning a little
    mem = _frozen_memory(w, P, win)
    tp = Pose(3.0, 1.0, 15.0, -10.0, 1.6)                                         # turned right: P's wall
    assert not mem.add(w.frame(40, tp, t=14.0))                                   # frozen: the window stays
    window, pool, _ = mem.snapshot()
    assert window == win and pool == [P]
    frames = [(F, "window") for F in window] + [(F, "pool") for F in pool]       # as refdebug passes them
    cache = _Checked()
    meta, _, keep = Q.query(w.req(tp, 10_000), w.ren, w.led, frames, cache, w.gc, w.qc)
    qc = meta["query_cov"]
    assert qc["candidates"] == w.qc.recall < len(frames)                          # the budget is full ...
    assert P in cache.frames and meta["timing"]["recall_marginal"] >= 1          # ... P is checked (was: left out)
    assert P in keep["sel"] and qc["reached"] and qc["actual"] >= 0.95           # (was: 64 %, not reached)
    # the window alone cannot: what P gives is needed
    meta2, _, _ = Q.query(w.req(tp, 10_000), w.ren, w.led, frames[:-1], Q.GpuCache(), w.gc, w.qc)
    assert not meta2["query_cov"]["reached"] and meta2["query_cov"]["actual"] < 0.8


def test_recall_takes_the_best_overlaps_when_nothing_adds_a_new_cell():
    w = World(BASIC)
    view = Pose(3.0, 0.6, 0.0, -10.0, 1.6)
    Fs = [w.frame(i + 1, view) for i in range(30)]                                # 30 equal frames
    qcfg = replace(w.qc, recall=6, recall_top=2, recall_per_item=0)
    cache = _Checked()
    meta, _, keep = Q.query(w.req(view, 10_000), w.ren, w.led, [(F, "pool") for F in Fs], cache, w.gc, qcfg)
    assert cache.frames == Fs[:6] and meta["timing"]["recall_marginal"] == 0      # ties: the first in the list
    assert len(keep["sel"]) == 1


# ============================================================================ the GPU cache
class _BusyWriter(Q.GpuCache):
    """The real cache whose first writer's stream stays busy (~0.1 s) right before it writes its slot: a stand-in
    for a GPU that has not run that stream's work yet when the other stream gets to the same slots."""

    delayed = 0

    def _alloc(self, *a, **k):
        super()._alloc(*a, **k)
        torch.cuda._sleep(200_000_000)                   # device side only: the host goes on
        _BusyWriter.delayed += 1


def _rows(B, j, want):
    return [k for k in ("depth", "sid", "cos", "uids", "poses", "o", "R") if not torch.equal(B[k][j], want[k][0])]


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA streams")
@pytest.mark.parametrize("n_geo", [8, 1])
def test_gpu_cache_orders_every_use_after_the_other_streams_writes(n_geo):
    w = World(BASIC)
    F_new, F_old = (w.frame(i + 1, Pose(1.0 + 0.5 * i, 1.0, 20.0 * i, -10.0, 1.6)) for i in range(2))
    ref = Q.GpuCache()
    want = {F.key: ref.batch([F], DEV) for F in (F_new, F_old)}
    torch.cuda.synchronize()
    c = _BusyWriter(n_geo=n_geo)
    sa, sb = torch.cuda.Stream(), torch.cuda.Stream()
    n0 = _BusyWriter.delayed
    with torch.cuda.stream(sa):                          # the capture worker puts its new frame
        c.put(F_new, DEV, gpu=F_new.g)
    assert _BusyWriter.delayed == n0 + 1 and not sa.query(), "the writer's stream is not busy: no test"
    with torch.cuda.stream(sb):                          # the query worker: F_old was pushed out, so it is put back
        if n_geo > 1:                                    # from the CPU on this stream (a write), then the gather
            B = c.batch([F_new, F_old], DEV)
        else:                                            # (one slot: it takes F_new's slot)
            B = c.batch([F_old], DEV)
        sb.synchronize()
    torch.cuda.synchronize()
    if n_geo > 1:                                        # the gather waited for the other stream's write
        assert _rows(B, 0, want[F_new.key]) == [] and _rows(B, 1, want[F_old.key]) == []
    else:                                                # the write into the slot waited for the other stream's
        assert _rows(B, 0, want[F_old.key]) == []
    B2 = c.batch([F_old], DEV)                           # and what stays in the slots is right
    torch.cuda.synchronize()
    assert _rows(B2, 0, want[F_old.key]) == []


CPU = torch.device("cpu")                                # (the slot bookkeeping is the same on any device)


def _tiny(i):
    """A frame with a tiny G-buffer whose every value is i."""
    return M.Frame(key=EPOCH + (i,), tick=i, t=i / 6, pose=Pose(0.0, 0.0, 0.0, 0.0, 1.5), hfov=75.0, Wg=4, Hg=3,
                   Wr=8, Hr=6, depth=np.full((3, 4), float(i), np.float16), sid=np.full((3, 4), i, np.int32),
                   cos=np.full((3, 4), 200, np.uint8), uids=np.array([i], np.int64),
                   poses=np.zeros((1, 4), np.float32), cells=np.zeros(0, np.int32), paired=True)


def _own(F):                                             # the capture worker's own copy: no copy up from the CPU
    return {k: torch.from_numpy(getattr(F, k)) for k in ("depth", "sid", "cos")}


class _Interleaved(Q.GpuCache):
    """The real cache; the capture worker puts frames of its own right before the query worker copies a frame up:
    first = {frame key: [frames the capture worker puts first]}."""

    def __init__(self, first, *a, **k):
        super().__init__(*a, **k)
        self.first = first

    def put(self, F, dev, gpu=None, **k):
        if gpu is None:
            for C in self.first.pop(F.key, ()):
                super().put(C, dev, gpu=_own(C))
        return super().put(F, dev, gpu=gpu, **k)


def test_a_batch_does_not_push_out_its_own_frames():
    c = Q.GpuCache(n_geo=6)
    a, b, cc, d, e, f, m = (_tiny(i) for i in range(7))
    for F in (a, b, cc, d, e):
        c.put(F, CPU)
    c.batch([a, b, cc, d, e], CPU)                       # gathered together earlier: now the oldest, in this order
    c.put(f, CPU)                                        # the cache is full
    m0 = Q.GpuCache.misses
    B = c.batch([e, d, cc, b, a, m], CPU)                # (was: RuntimeError, each copy up pushing out the next one)
    assert Q.GpuCache.misses - m0 == 1 and B["sid"][:, 0].tolist() == [4, 3, 2, 1, 0, 6]


def test_a_batch_keeps_its_frames_while_the_capture_worker_puts():
    p, m, *o = (_tiny(i) for i in range(8))
    c = _Interleaved({m.key: o[3:6]}, n_geo=4)
    for F in (p, *o[:3]):
        c.put(F, CPU, gpu=_own(F))                       # p is the oldest
    m0 = Q.GpuCache.misses
    B = c.batch([p, m], CPU)                             # three captures before m's copy up: p is the oldest again
    assert Q.GpuCache.misses - m0 == 1 and B["sid"][:, 0].tolist() == [0, 1]     # (was: p pushed out, copied again)


def test_the_miss_count_is_the_copies_up_made():
    m = _tiny(1)
    c = _Interleaved({m.key: [m]}, n_geo=4)              # the capture worker puts m just before the query worker would
    m0 = Q.GpuCache.misses
    B = c.batch([m], CPU)
    assert Q.GpuCache.misses == m0 and B["sid"][0, 0] == 1          # (was: counted as a copy up)
