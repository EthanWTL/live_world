"""Part versions that keep changing.  A pool picture of a part version not in the scene right now is kept only while
that version may come back (refgeo.Ledger's valued cells: the versions alive now, the few of the same part alive most
recently, and the one alive longest in all), so a part whose colour keeps changing neither fills the pool nor locks it
('full'), while a colour that toggles, or one that lasts (a TV's 'off' while it pulses), keeps its picture.

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q
"""
from __future__ import annotations

import itertools
import math
from dataclasses import replace

import numpy as np

from test_refdebug import EPOCH, World, group_cells, into_pool, mk   # (puts the repo on sys.path)
from test_refdebug_pool import _best, _greedy, _mkt

from proxyworld import refmem as M          # noqa: E402
from proxyworld.camera import Pose          # noqa: E402

LAMP_SHELF = """room 6 6 3
box lamp.body 3 0.8 5.0 0.6 0.6 0.1 #e0e040
box shelf.body 3 0 0.4 2 1.6 0.5 #8a6a40
"""
TV = """room 6 6 3
box tv.panel 3 0.8 5.6 1.4 0.8 0.08 #151b20
"""
AT_LAMP, AT_SHELF = Pose(3.0, 2.5, 0.0, -5.0, 1.5), Pose(3.0, 3.0, 180.0, -10.0, 1.5)
SMALL = 5     # most frames a still view keeps for one part: the version shown, keep_dead (3) recent ones, the longest


def _recolour(w, pid, color):
    return [replace(p, color=color) if p.id == pid else p for p in w.objs]


def _tv_colours(schedule, fps=30):
    """The TV of bench_worlds/20261209-set2/worlds/1-a-living-room-where-gpt-6.1-terra/logic.py, tick by tick:
    its glow eases toward on / off at 2 per second; on, it pulses through integer RGB colours.
    schedule: [(on, seconds)] -> [colour per tick]."""
    glow, t, out = 0.0, 0.0, []
    for on, secs in schedule:
        for _ in range(round(secs * fps)):
            glow += max(-2 / fps, min(2 / fps, float(on) - glow))
            g = glow * (0.85 + 0.15 * math.sin(t * 2))
            out.append((int(21 + 55 * g) / 255, int(27 + 105 * g) / 255, int(32 + 140 * g) / 255))
            t += 1 / fps
    return out


def _cells(pv):
    return np.arange(pv.off, pv.off + pv.n, dtype=np.int32)


# ============================================================================ the pool stays small and open
def test_a_part_whose_colour_changes_at_every_capture_neither_fills_nor_locks_the_pool():
    w = World(LAMP_SHELF)
    mem = M.Memory(w.led, M.MemCfg(window_s=0.0, prune_every_s=1e9, max_pool=8), epoch=EPOCH)
    sizes = []
    for k in range(1, 41):                                     # a new colour (a 3-decimal step) at every capture,
        objs = _recolour(w, "lamp.body", (0.5, 0.5, 0.2 + 0.001 * k))
        assert mem.add(w.frame(5 * k, AT_LAMP if k <= 32 else AT_SHELF, objs=objs, t=k / 6))   # then a new view
        mem.process(budget_s=1.0)
        if k % 12 == 0:                                        # (the app prunes every 2 s)
            mem.prune()
        sizes.append(len(mem.pool))
    assert max(sizes[:32]) <= SMALL, sizes                     # not one frame per colour
    shelf = {o[0]: o[1] for o in mem.coverage(force=True)["objects"]}["shelf"]
    assert mem.n["full"] == 0 and shelf > 0.2, (mem.n, shelf)  # and the new view still joins


def test_the_bench_tv_pulsing_through_its_colours_keeps_the_pool_small():
    w = World(TV)
    mem = M.Memory(w.led, M.MemCfg(prune_every_s=1e9), epoch=EPOCH)   # the app's window (4 s)
    cols = _tv_colours([(True, 16)])
    seen, sizes = set(), []
    for k in range(1, 91):                                     # 15 s of a still camera on the TV at 6 Hz
        seen.add(cols[5 * k])
        objs = _recolour(w, "tv.panel", cols[5 * k])
        assert mem.add(w.frame(5 * k, Pose(3.0, 2.0, 0.0, -5.0, 1.5), objs=objs, t=k / 6))
        mem.process(budget_s=1.0)
        if k % 12 == 0:
            mem.prune()
        sizes.append(len(mem.pool))
    assert len(seen) > 40 and max(sizes) <= SMALL, (len(seen), sizes)


def test_a_long_lived_colour_keeps_its_picture_while_the_part_pulses_through_many():
    """The TV off for 10 s, then on (eased in, pulsing) for 20 s, then off again: its picture while off stays in the
    pool all along (the version alive longest), and it counts at once when the TV is off again; the pictures of the
    passing colours do not stay."""
    w = World(TV)
    cols = _tv_colours([(False, 10), (True, 20), (False, 2)])
    w.led.sync(w.shell, _recolour(w, "tv.panel", cols[0]), w.rooms, tick=0)
    floor = group_cells(w, "floor")[:60]
    mem = M.Memory(w.led, M.MemCfg(window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
    off = F_off = None
    sizes, pulse, kept = [], set(), []
    for k in range(1, len(cols) // 5):
        out = w.led.sync(w.shell, _recolour(w, "tv.panel", cols[5 * k]), w.rooms, tick=5 * k)
        tv = next(pv for pv in out.values() if pv.pid == "tv.panel")
        assert mem.add(mk(w, [_cells(tv), floor]))             # (as a still camera on the TV would record it)
        mem.process(budget_s=1.0)
        if k % 12 == 0:
            mem.prune()
        sizes.append(len(mem.pool))
        if k == 59:                                            # the TV has been off for 10 s
            off, F_off = tv, mem.pool[0]
            assert mem.pool == [F_off] and set(F_off.cells) >= set(_cells(off))
        elif off is not None and tv is not off:                # on: it pulses through its colours
            pulse.add(tv.uid)
            kept.append(F_off in mem.pool)
        elif off is not None:                                  # off again
            break
    assert len(pulse) > 40 and max(sizes) <= SMALL, (len(pulse), sizes)
    assert all(kept) and F_off in mem.pool                     # its picture while off never left ...
    assert {o[0]: o[1] for o in mem.coverage(force=True)["objects"]}["tv"] == 1.0     # ... and counts at once


def test_a_picture_of_a_colour_long_gone_adds_nothing_one_of_a_recent_colour_does():
    """The lamp went through six colours, none of them longer than the others; judged now, a picture of its first
    colour (more than keep_dead colours ago) gains nothing and does not join, one of a recent colour does."""
    w = World(LAMP_SHELF)
    uids = []
    for k in range(6):
        out = w.led.sync(w.shell, _recolour(w, "lamp.body", (0.1 * k, 0.5, 0.5)), w.rooms, tick=k + 1)
        uids.append(next(pv for pv in out.values() if pv.pid == "lamp.body"))
    fl = group_cells(w, "floor")
    mem = M.Memory(w.led, M.MemCfg(window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
    into_pool(mem, [mk(w, [fl[:60]])])
    old, recent = mk(w, [_cells(uids[0]), fl[:30]]), mk(w, [_cells(uids[3]), fl[:30]])
    assert mem.gain(old) == 0.0 and mem.gain(recent) > 0
    into_pool(mem, [old, recent])
    assert old not in mem.pool and recent in mem.pool


# ============================================================================ the valued cells, by their definition
TRIO = """room 6 6 3
box crate.body 2 0 2 0.5 0.5 0.5 #c03030
sphere ball.b 4 0 4 0.4 #3060c0
cyl drum.d 4.5 0 1.5 0.3 0.6 #30a040
"""


def _definition(led, newest, K):
    """Alive and valued cells by their definition, from the newest instants synced [(tick, {uid})]."""
    life, last = {}, {}
    for (t0, us), (t1, _) in zip(newest, newest[1:]):
        for u in us:
            life[u] = life.get(u, 0) + t1 - t0
    for t, us in newest:
        for u in us:
            last[u] = t
    now = newest[-1][1]
    dead = {}
    for u in last:
        if u not in now:
            dead.setdefault(led.parts[u].pid, []).append(u)
    val = set(now)
    for us in dead.values():
        val |= set(sorted(us, key=lambda u: (last[u], u))[-K:] if K else [])
        val.add(max(us, key=lambda u: (life.get(u, 0), last[u], u)))
    alive, valued = np.zeros(led.n, bool), np.zeros(led.n, bool)
    for us, a in ((now, alive), (val, valued)):
        for u in us:
            pv = led.parts[u]
            a[pv.off:pv.off + pv.n] = True
    return alive, valued


def test_valued_cells_are_the_alive_versions_the_recent_dead_ones_and_the_longest_lived_one():
    """Random histories of three parts whose colours change, come back and go (hidden), with older instants synced
    late (a capture still in the queue): after every sync the alive and valued cells are their definition worked out
    from the whole history, and the valued cells never change without a new ledger version."""
    rng = np.random.default_rng(5)
    palette = [(0.1 * i, 0.5, 0.5) for i in range(6)]
    checked = changed = gone = 0
    for keep in (3, 1, 0):
        w = World(TRIO)
        led = w.led
        led.cfg.keep_dead = keep
        newest, t = [], 0
        for step in range(250):
            late = t > 0 and rng.random() < 0.15
            tick = int(rng.integers(0, t)) if late else t + int(rng.integers(1, 9))
            n_col = min(len(palette), 2 + step // 40)              # (more colours as it goes on)
            objs = [replace(p, color=palette[rng.integers(0, n_col)]) for p in w.objs if rng.random() > 0.1]
            v0, val0 = led.version, led.arrays()["valued"]
            out = led.sync(w.shell, objs, w.rooms, tick=tick)
            if not late:
                t = tick
                newest.append((tick, {pv.uid for pv in out.values()}))
            A = led.arrays()
            alive, valued = _definition(led, newest, keep)
            assert (A["alive"] == alive).all() and (A["valued"] == valued).all(), (keep, step)
            if not np.array_equal(A["valued"][:len(val0)], val0):
                assert led.version > v0
                changed += 1
            checked += 1
            ever = set().union(*(us for _, us in newest))
            gone += any(not A["valued"][led.parts[u].off] for u in ever)     # (a version that was there, not valued)
    assert checked == 750 and changed > 150 and gone > 300, (changed, gone)


# ============================================================================ the replacement check, with them
def test_the_replacement_check_is_exact_when_some_cells_are_not_valued():
    """As test_refdebug_pool's exactness test, on cells of which some are not valued (colours of the lamp long gone):
    replaceable() equals the greedy spelled out with safe_replace (which only protects valued cells), also right after
    the valued cells change; and prune leaves every valued cell's best tier and no frame it could drop."""
    w = World(LAMP_SHELF)
    led = w.led
    ticks = itertools.count(1)
    palette = [(0.1 * i, 0.5, 0.5) for i in range(8)]
    for c in palette:                                          # 8 colours, one after another
        led.sync(w.shell, _recolour(w, "lamp.body", c), w.rooms, tick=next(ticks))
    lamp = np.concatenate([_cells(pv) for pv in led.parts if pv.pid == "lamp.body"])
    span = np.concatenate([np.arange(300, dtype=np.int32), lamp])
    assert 0 < led.arrays()["valued"][lamp].mean() < 0.7
    rng = np.random.default_rng(3)

    def rand_frame(lo_n, hi_n):
        k = int(rng.integers(lo_n, hi_n))
        a = int(rng.integers(0, len(span) - k))
        cells = np.unique(np.concatenate([span[a:a + k], span[rng.integers(0, len(span), 5)]])).astype(np.int32)
        return _mkt(w, cells, rng.integers(1, 3, len(cells)).astype(np.int8))

    checked = mattered = 0
    for trial in range(25):
        mem = M.Memory(led, M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
        with mem.lock:
            mem._fit()
            for _ in range(int(rng.integers(5, 30))):
                mem._add(rand_frame(40, 200))
        for _ in range(4):
            N = rand_frame(80, 400)
            for cap in (len(mem.pool), 3):
                mem.cfg.replace_examine = cap
                R = mem.replaceable(N)
                assert R == _greedy(mem, N, cap)
                checked += 1
                if R:                                          # would R have been refused if every cell counted?
                    rest = _best([F for F in mem.pool if F not in R], led.n)
                    lost = np.nonzero(rest < _best(mem.pool, led.n))[0]
                    mattered += bool((N.tier_of(lost) < _best(mem.pool, led.n)[lost]).any())
            mem.cfg.replace_examine = len(mem.pool)
            assert mem.replaceable(N, budget_s=0.0) == _greedy(mem, N, len(mem.pool), among=mem.pool[-16:])
            # the lamp changes colour (a newer instant): other cells are valued now, and the answers follow at once
            led.sync(w.shell, _recolour(w, "lamp.body", palette[int(rng.integers(0, 8))]), w.rooms, tick=next(ticks))
            assert (mem._valued() == led.arrays()["valued"]).all()
            assert mem.replaceable(N) == _greedy(mem, N, len(mem.pool))
            checked += 1
        val = led.arrays()["valued"]
        q0 = _best(mem.pool, led.n)
        while mem.prune(budget_s=10.0):
            pass
        assert (_best(mem.pool, led.n)[val] >= q0[val]).all()
        assert not any(mem.safe_replace([F], None) for F in mem.pool)
    assert checked == 300 and mattered > 20, mattered
