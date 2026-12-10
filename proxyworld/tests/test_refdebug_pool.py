"""Behaviour tests of the reference memory's pool and its panel numbers, beyond test_refdebug.py: part versions not in
the scene right now keep their pool coverage, the panel's counters are always fresh, the main loop never waits for
the memory, clear() fences off captures in flight, and one judge / one prune holds the memory's lock only briefly.

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q
"""
from __future__ import annotations

import gc
import itertools
import threading
import time
from dataclasses import replace

import numpy as np

from test_refdebug import EPOCH, HFOV, H, W, World, group_cells, into_pool, mk   # (puts the repo on sys.path)

from proxyworld import refmem as M          # noqa: E402
from proxyworld.camera import Pose          # noqa: E402

LAMP = """room 6 6 3
box lamp.body 3 0 3.6 0.25 0.25 0.25 #e0e040
"""


def _lamp_world():
    """A lamp that toggles between colour A and colour B (two part versions): both registered, A shown."""
    w = World(LAMP)
    A = w.objs
    B = [replace(p, color=(0.2, 0.3, 0.9)) if p.id == "lamp.body" else p for p in A]
    ticks = iter(range(1, 1000))

    def show(objs):                                    # the scene from the next tick on
        w.led.sync(w.shell, objs, w.rooms, tick=next(ticks))

    show(B)
    show(A)
    pa = w.led.parts[w.uid("lamp.body", A)]
    return w, A, B, show, np.arange(pa.off, pa.off + pa.n, dtype=np.int32), group_cells(w, "floor")


def _lamp_cov(mem):
    return {o[0]: o[1] for o in mem.coverage(force=True)["objects"]}["lamp"]


def _optimize(w):
    return M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=1e9), epoch=EPOCH)


# ============================================================================ part versions not in the scene now
def test_prune_keeps_the_only_picture_of_a_colour_not_shown_right_now():
    w, A, B, show, lampA, fl = _lamp_world()
    mem = _optimize(w)
    F_floor, F_lamp = mk(w, [fl[:60]]), mk(w, [lampA, fl[:30]])
    into_pool(mem, [F_floor, F_lamp])
    assert mem.pool == [F_floor, F_lamp] and _lamp_cov(mem) == 1.0
    show(B)                                                     # the lamp turns B
    assert _lamp_cov(mem) == 0.0                                # (the statistics count what is in the scene now)
    assert mem.prune() == 0 and F_lamp in mem.pool              # its only picture of A is not dropped as dead
    show(A)                                                     # A again: the old pictures apply again
    assert _lamp_cov(mem) == 1.0


def test_a_candidate_does_not_replace_the_only_picture_of_a_colour_not_shown_right_now():
    w, A, B, show, lampA, fl = _lamp_world()
    mem = _optimize(w)
    F_floor, F_lamp = mk(w, [fl[:60]]), mk(w, [lampA, fl[:30]])
    into_pool(mem, [F_floor, F_lamp])
    show(B)
    N = mk(w, [fl[:90]])                                        # more floor, no lamp
    assert mem.replaceable(N) == [F_floor]
    into_pool(mem, [N])
    assert mem.pool == [F_lamp, N]
    show(A)
    assert _lamp_cov(mem) == 1.0


def test_a_picture_of_a_colour_not_shown_when_it_is_judged_still_joins():
    w, A, B, show, lampA, fl = _lamp_world()
    mem = _optimize(w)
    into_pool(mem, [mk(w, [fl[:60]])])
    show(B)                                                     # captured while A was shown, judged while B is
    N = mk(w, [lampA, fl[:30]])
    assert mem.gain(N) > 0
    into_pool(mem, [N])
    assert N in mem.pool
    show(A)
    assert _lamp_cov(mem) == 1.0


# ============================================================================ the panel's numbers
def _room6():
    w = World("room 6 6 3\n")
    w.led.sync(w.shell, w.objs, w.rooms, tick=1)
    return w, group_cells(w, "floor")


def test_coverage_counters_mode_and_freeze_are_fresh_while_the_pool_stays_the_same():
    w, fl = _room6()
    mem = _optimize(w)
    into_pool(mem, [mk(w, [fl[:30]])])
    c0 = mem.coverage()
    ver = mem.version
    into_pool(mem, [mk(w, [fl[:30]])])                          # the same again: rejected, the pool stays
    mem.frozen, mem.cfg.mode = True, "append_only"              # 'freeze writes', then 'append_only'
    c1 = mem.coverage()
    assert mem.version == ver
    assert c1["counts"] == mem.n and c1["counts"]["rejected"] > c0["counts"]["rejected"]
    assert c1["cand_ms"][2] == len(mem.cand_ms) > c0["cand_ms"][2]
    assert (c1["frozen"], c1["mode"], c1["pool"], c1["window"], c1["cand"]) == \
           (True, "append_only", len(mem.pool), len(mem.window), len(mem.cand))
    assert c1["eff"] == c0["eff"] and c1["objects"] is c0["objects"]    # the area statistics: cached
    mem.cfg.mode, mem.degraded = "optimize", True
    assert mem.coverage()["mode"] == "optimize"                 # (frozen: no judge runs, so none is slow)
    mem.frozen = False
    assert mem.coverage()["mode"] == "optimize (degraded to append_only: too slow)"
    for k in range(3):                                          # captures (window -> candidates) move no version
        F = mk(w, [fl[40 + k:41 + k]])
        F.t = 1e12 + k
        assert mem.add(F)
    c2 = mem.coverage()
    assert mem.version == ver and len(mem.cand) >= 3
    assert (c2["window"], c2["cand"], c2["counts"]["captured"]) == (len(mem.window), len(mem.cand), mem.n["captured"])


def test_the_degraded_note_shows_only_while_optimize_runs_degraded():
    """'degraded' is what the last judge found.  No judge runs in append_only's place or while frozen, so the note
    must not stay on the panel then ('append_only (degraded to append_only: too slow)', or with writes frozen)."""
    w, fl = _room6()
    mem = M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, cand_max=4), epoch=EPOCH)
    for i in range(8):                                          # a burst: 7 candidates waiting
        assert mem.add(mk(w, [fl[i * 10:(i + 1) * 10]]))
    with mem.lock:                                              # the first judge of process(), 6 still waiting
        mem._judge(mem.cand.popleft())
    note = "optimize (degraded to append_only: too slow)"
    assert mem.degraded and mem.coverage(nowait=True)["mode"] == note
    mem.frozen = True                                           # 'freeze writes' lands between two judges ...
    assert mem.coverage(nowait=True)["mode"] == "optimize"
    mem.cfg.mode = "append_only"                                # ... then 'append_only'
    mem.process(budget_s=1.0)                                   # (frozen: nothing is judged, the flag stays)
    assert len(mem.cand) == 6 and mem.degraded
    assert mem.coverage(nowait=True)["mode"] == mem.coverage()["mode"] == "append_only"
    mem.frozen = False
    assert mem.coverage(nowait=True)["mode"] == "append_only"
    mem.cfg.mode = "optimize"
    assert mem.coverage(nowait=True)["mode"] == note            # (as the last judge found it)
    mem.process(budget_s=10.0)                                  # the queue drains: the last judges keep up
    assert not mem.cand and mem.coverage(nowait=True)["mode"] == "optimize"


def test_coverage_nowait_never_waits_for_the_lock_and_never_computes():
    w, fl = _room6()
    mem = _optimize(w)
    c = mem.coverage(nowait=True)                               # nothing published yet: an explicit placeholder
    assert c["area_version"] is None and c["eff"] is None and c["objects"] == [] and c["pool"] == 0
    into_pool(mem, [mk(w, [fl[:30]])])
    c = mem.coverage(nowait=True)
    assert c["area_version"] is None and c["pool"] == 1         # fresh counters, still no area statistics
    c1 = mem.coverage()                                         # a worker: computes them and publishes
    assert c1["area_version"] == [mem.version, w.led.version] and c1["eff"] > 0
    into_pool(mem, [mk(w, [fl[30:60]])])                        # the pool changes; nobody has recomputed
    assert mem.coverage(nowait=True)["area_version"] == c1["area_version"] != [mem.version, w.led.version]
    held, release = threading.Event(), threading.Event()

    def hold():                                                 # e.g. a long judge of the capture worker
        with mem.lock:
            held.set()
            release.wait(10)

    th = threading.Thread(target=hold)
    th.start()
    try:
        assert held.wait(10)
        mem.frozen = True
        t0 = time.perf_counter()
        c2 = mem.coverage(nowait=True)
        dt = time.perf_counter() - t0
    finally:
        release.set()
        th.join(10)
    assert dt < 0.5 and c2["frozen"] is True and c2["pool"] == len(mem.pool) and c2["eff"] == c1["eff"]
    c3 = mem.coverage()                                         # the versions moved: recomputed
    assert c3["area_version"] == [mem.version, w.led.version] and c3["eff"] > c1["eff"]
    assert mem.coverage(nowait=True)["eff"] == c3["eff"]


# ============================================================================ clear()
def test_clear_refuses_captures_started_before_it():
    w, fl = _room6()
    mem = M.Memory(w.led, M.MemCfg(window_s=1e9), epoch=EPOCH)
    g = mem.gen
    early = mk(w, [fl[:10]])                                    # being made by the capture worker ...
    mem.clear()                                                 # ... when the user clears the memory
    assert mem.gen == g + 1
    assert not mem.add(early, gen=g) and len(mem.window) == 0   # refused: it shows the time before the clear
    late = mk(w, [fl[10:20]])
    assert mem.add(late, gen=mem.gen) and list(mem.window) == [late]
    assert mem.add(mk(w, [fl[20:30]]))                          # (no generation given: as before)


# ============================================================================ the lock
def _best(pool, n):
    """Each cell's best tier over the given frames."""
    q = np.zeros(n, np.int8)
    for F in pool:
        np.maximum.at(q, F.cells, F.tiers)
    return q


def test_one_judge_and_one_prune_hold_the_lock_briefly_after_append_only_built_a_big_pool():
    """A long append_only stretch leaves hundreds of redundant frames.  The first optimize judge used to check them
    all, each against all the ones it had accepted, under the lock (2.7 s here, replacing 398 frames at once)."""
    w = World("room 10 10 3\n")
    w.led.sync(w.shell, w.objs, w.rooms, tick=1)
    n = w.led.n
    cells = np.arange(n, dtype=np.int32)
    mem = M.Memory(w.led, M.MemCfg(mode="append_only", window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
    into_pool(mem, [mk(w, [cells[5 * k:5 * k + 2000]]) for k in range(400)])    # a slow pan: each adds a little
    assert len(mem.pool) == 400
    q0 = _best(mem.pool, n)
    mem.cfg.mode = "optimize"                                   # the panel's 'optimize'
    N = mk(w, [cells[1000:3010]])
    r0 = mem.n["replaced"]
    gc.collect()
    gc.disable()                                                # (no collector pause in the numbers)
    try:
        into_pool(mem, [N])
        judge_ms = mem.cand_ms[-1]                              # how long that judge held the lock
        prune_ms, pool_n = [], [len(mem.pool)]
        while True:
            t0 = time.perf_counter()
            k = mem.prune()
            prune_ms.append((time.perf_counter() - t0) * 1000)
            pool_n.append(len(mem.pool))
            if k == 0:
                break
    finally:
        gc.enable()
    assert judge_ms < 100, f"one judge held the lock {judge_ms:.0f} ms"
    replaced = mem.n["replaced"] - r0
    assert 2 <= replaced <= mem.cfg.replace_examine and pool_n[0] == 400 + 1 - replaced   # N joined, took some out
    assert max(prune_ms) < 100, f"one prune held the lock {max(prune_ms):.0f} ms"
    assert (_best(mem.pool, n) >= q0).all()                     # no cell lost its best tier on the way
    assert len(mem.pool) <= 10, pool_n                          # and the redundancy is gone after a few steps


_keys = itertools.count(10 ** 9)


def _mkt(w, cells, tiers):
    """A frame with the given cells (sorted, unique) and tiers."""
    k = next(_keys)
    return M.Frame(key=EPOCH + (k,), tick=k, t=float(k), pose=Pose(), hfov=HFOV, Wg=W, Hg=H, cells=cells, tiers=tiers,
                   uidset=frozenset(np.unique(w.led.uid[cells]).tolist()), paired=True)


def _greedy(mem, N, cap, among=None):
    """The replacement greedy spelled out: safe_replace(R + [F], N) over the cap most covered frames (of among)."""
    scored = []
    for i, F in enumerate(mem.pool):
        if F.uidset & N.uidset and (among is None or F in among):
            share = float((N.tier_of(F.cells) >= F.tiers).mean()) if len(F.cells) else 1.0
            if share > 0:
                scored.append((-share, i, F))
    scored.sort(key=lambda x: x[:2])
    R = []
    for _, _, F in scored[:cap]:
        if mem.safe_replace(R + [F], N):
            R.append(F)
    return R


def test_the_bounded_replacement_check_is_exact_for_the_frames_it_examines():
    w, _ = _room6()
    rng = np.random.default_rng(7)
    span = 400

    def rand_frame(lo_n, hi_n):
        k = int(rng.integers(lo_n, hi_n))
        a = int(rng.integers(0, span - k))
        cells = np.unique(np.concatenate([np.arange(a, a + k), rng.integers(0, span, 5)])).astype(np.int32)
        return _mkt(w, cells, rng.integers(1, 3, len(cells)).astype(np.int8))

    checked = nonempty = big = 0
    for trial in range(30):
        mem = _optimize(w)
        with mem.lock:
            mem._fit()
            for _ in range(int(rng.integers(5, 30))):
                mem._add(rand_frame(20, 120))
        big += len(mem.pool) > 16
        for _ in range(4):
            N = rand_frame(60, 250)
            for cap in (len(mem.pool), 3):
                mem.cfg.replace_examine = cap
                R = mem.replaceable(N)
                assert R == _greedy(mem, N, cap)
                checked += 1
                nonempty += len(R) >= 2
            # out of time at once: the 16 newest frames are still examined (a small pool: all of them, as before)
            mem.cfg.replace_examine = len(mem.pool)
            assert mem.replaceable(N, budget_s=0.0) == _greedy(mem, N, len(mem.pool), among=mem.pool[-16:])
    assert checked == 240 and nonempty > 20 and big > 5         # (real joint checks; pools the budget cuts)
