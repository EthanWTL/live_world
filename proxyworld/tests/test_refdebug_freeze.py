"""Behaviour tests of 'freeze memory writes' in the memory itself (spec: 冻结记忆写入: 停止 window/pool 新写入与替换):
once the freeze is in, the pool does not change any more, also by a judge or a prune that was already running when
it came (the page sets the flag from the event loop, without the memory's lock).  The frame being judged is not lost:
it is judged once writes are on again.  (That a result says 'frozen' only if the memory it used was frozen is in
test_refdebug_handover.py.)

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q
"""
from __future__ import annotations

from test_refdebug import EPOCH, World, group_cells, into_pool, mk   # (puts the repo on sys.path)

from proxyworld import refmem as M          # noqa: E402
from proxyworld.camera import Pose          # noqa: E402


def _room():
    w = World("room 6 6 3\n")
    w.gb(Pose(3.0, 1.0, 0.0, -30.0, 1.6), tick=1)              # registers the room's cells
    fl = group_cells(w, "floor")
    return w, [fl[i * 30:(i + 1) * 30] for i in range(4)]


def test_a_judge_running_when_writes_are_frozen_changes_nothing(monkeypatch):
    w, (A_, B_, _, _) = _room()
    mem = M.Memory(w.led, M.MemCfg(mode="optimize", window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
    F1 = mk(w, [A_])
    into_pool(mem, [F1])
    assert mem.pool == [F1]
    v0, N, real = mem.version, mk(w, [B_]), mem.gain            # N adds B: it would join

    def gain(F):                                                # the page freezes writes while N is judged
        g = real(F)
        if F is N:
            mem.frozen = True
        return g

    monkeypatch.setattr(mem, "gain", gain)
    into_pool(mem, [N])
    assert mem.version == v0 and mem.pool == [F1], "a judge running when writes were frozen changed the pool"
    assert N in mem.cand and N.where == "cand", "the frame being judged was lost"
    monkeypatch.setattr(mem, "gain", real)
    mem.process(budget_s=10.0)                                  # still frozen: nothing happens
    assert mem.version == v0 and N in mem.cand
    mem.frozen = False                                          # writes on again: N is judged and joins
    mem.process(budget_s=10.0)
    assert mem.pool == [F1, N] and mem.version == v0 + 1 and not mem.cand


def test_a_prune_running_when_writes_are_frozen_removes_nothing_after_it(monkeypatch):
    w, (A_, B_, _, _) = _room()
    mem = M.Memory(w.led, M.MemCfg(mode="append_only", window_s=0.0, prune_every_s=1e9), epoch=EPOCH)
    F1, F2, F3 = mk(w, [A_], tier=1), mk(w, [B_], tier=1), mk(w, [A_, B_], tier=2)
    into_pool(mem, [F1, F2, F3])                                # append_only: F3 joins (an upgrade), nothing goes
    assert mem.pool == [F1, F2, F3]
    mem.cfg.mode = "optimize"
    v0, real = mem.version, mem.safe_replace
    assert real([F2], None) and real([F1], None)                # F1 and F2 could both go (F3 has A and B)

    def safe_replace(R, N):                                     # the page freezes writes while the prune decides
        ok = real(R, N)
        if ok:
            mem.frozen = True
        return ok

    monkeypatch.setattr(mem, "safe_replace", safe_replace)
    assert mem.prune(budget_s=10.0) == 0, "a prune running when writes were frozen removed frames"
    assert mem.pool == [F1, F2, F3] and mem.version == v0
    monkeypatch.setattr(mem, "safe_replace", real)
    mem.frozen = False
    assert mem.prune(budget_s=10.0) == 2 and mem.pool == [F3] and mem.version == v0 + 1
