"""Behaviour tests of how query results are handed over (spec: the shown target, selection and warp belong together;
临时固定当前选图集合; 冻结记忆写入).  Found by the live UI test while the GPU was shared (queries ~200 ms):
- the main loop starts a query only once the last result reached the pages: else the next query's tie-break
  ('prev') was the selection of the query before the last one, and the selection flipped between two sets every
  query while the camera stood still;
- 'pin' keeps the selection of the query the page shows, not a newer one the page has not shown yet;
- a result says 'frozen' only if the memory it used was frozen (all results of one freeze: one pool version).

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q
"""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager

import pytest

from test_refdebug import HFOV, into_pool                                    # (puts the repo on sys.path)
from test_refdebug_server import TP, launch, look, make_rig, rgb_of, until

from proxyworld import refdebug as R        # noqa: E402


@pytest.fixture
def rig(tmp_path):
    return make_rig(tmp_path)


@contextmanager
def query_worker(rd):
    """The real query worker thread (the rig stopped it after its warm-up)."""
    rd.alive = True
    th = threading.Thread(target=rd._q_loop, name="ref-query", daemon=True)
    th.start()
    try:
        yield th
    finally:
        rd.close()
        th.join(60)
        while not rd.cap_q.empty():
            rd.cap_q.get_nowait()


def main_tick(r, i, pose=TP):
    """The main loop's hook at tick i, a launch due."""
    r.rd.next_launch = 0.0
    r.rd.on_tick({"rgb": rgb_of(r.w, pose)}, pose, HFOV, i / 6, i, i)


def test_the_next_query_starts_only_once_the_last_result_reached_the_pages(rig):
    rd, w, c, loop = rig.rd, rig.w, rig.c, rig.loop
    into_pool(rd.mem, [w.frame(i + 1, look(i)) for i in range(3)])
    jobs, real = [], rd._query
    rd._query = lambda job: (jobs.append(job), real(job))[1]
    with query_worker(rd):
        main_tick(rig, 10)
        assert until(lambda: not loop.q.empty(), timeout=120)    # the worker handed its result to the event loop ...
        main_tick(rig, 11)                                       # ... and the main loop ticks before it is posted
        time.sleep(0.2)
        assert len(jobs) == 1, "a query started before the last result reached the pages"
        loop.run()                                               # posted
        (hdr, _), = rig.c.dbg()
        shown = [r["key"] for r in hdr["meta"]["refs"]]
        assert shown
        c.inflight["dbg"] = 0                                    # the page took it
        main_tick(rig, 12)
        assert until(lambda: len(jobs) == 2, timeout=10)
        assert jobs[1]["prev"] == shown, "the next query's tie-break is not the selection the page shows"
        assert until(lambda: not loop.q.empty(), timeout=120)
        loop.run()
        assert len(c.dbg()) == 2


def test_queries_go_on_after_a_result_that_reaches_no_page_or_no_result(rig):
    rd, w, c, loop = rig.rd, rig.w, rig.c, rig.loop
    into_pool(rd.mem, [w.frame(i + 1, look(i)) for i in range(3)])
    with query_worker(rd):
        main_tick(rig, 10)
        assert until(lambda: not loop.q.empty(), timeout=120)
        rd.control(c, {"op": "clear"})                           # the result is of the cleared memory: dropped
        assert until(lambda: rd.clearing.is_set() and rd.n["stale_dropped"] == 1, loop, timeout=60)
        main_tick(rig, 11)
        assert until(lambda: rd.n["queries"] == 2 and not loop.q.empty(), timeout=120), "queries stopped"
        loop.run()
        c.inflight["dbg"] = 0
        rd._query = lambda job: None                             # (a job of an old rollout, or a failed query)
        main_tick(rig, 12)
        assert until(lambda: rd.n["queries"] == 3 and not rd.q_busy, timeout=10), "queries stopped"
        main_tick(rig, 13)
        assert rd.n["queries"] == 4


def test_pin_keeps_the_selection_the_page_shows(rig):
    rd, w, c, loop = rig.rd, rig.w, rig.c, rig.loop
    into_pool(rd.mem, [w.frame(i + 1, look(i)) for i in range(6)])
    res1 = rd._query(launch(rig, look(0), 10))
    rd._deliver(res1)                                            # the page shows q1 ...
    res2 = rd._query(launch(rig, look(5), 11))                   # ... q2 is done, on its way
    s1 = {r["key"] for r in res1["meta"]["refs"]}
    s2 = {r["key"] for r in res2["meta"]["refs"]}
    assert s1 and s2 and s1 != s2
    rd.control(c, {"op": "pin", "on": True, "q": res1["qid"]})  # the user pins what the page shows
    assert {F.keystr for F in rd.pinned} == s1, "pin took a selection the page has not shown"
    rd._deliver(res2)
    res3 = rd._query(launch(rig, look(5), 12))                   # turned away: still the pinned frames
    assert res3["meta"]["pinned"] and {r["key"] for r in res3["meta"]["refs"]} <= s1
    rd.control(c, {"op": "pin", "on": False})
    assert rd.pinned is None
    rd.control(c, {"op": "pin", "on": True})                     # (no query id: the newest result)
    assert {F.keystr for F in rd.pinned} == {r["key"] for r in res3["meta"]["refs"]}
    rd.control(c, {"op": "pin", "on": False})
    rd.control(c, {"op": "clear"})                               # a cleared memory: nothing of it can be pinned
    assert until(rd.clearing.is_set, loop, timeout=60)
    rd.control(c, {"op": "pin", "on": True, "q": res1["qid"]})
    assert rd.pinned == []


def test_a_result_is_marked_frozen_only_if_the_memory_it_used_was(rig, monkeypatch):
    rd, w = rig.rd, rig.w
    into_pool(rd.mem, [w.frame(i + 1, look(i)) for i in range(3)])
    real, metas = R.query, []

    def query(*a, **kw):                     # while the first query runs (its snapshot taken), a capture joins the
        if not metas:                        # pool, then the page freezes writes
            v = rd.mem.version
            into_pool(rd.mem, [w.frame(4, look(3)), w.frame(5, look(-3))])
            assert rd.mem.version > v
            rd.mem.frozen = True
        return real(*a, **kw)

    monkeypatch.setattr(R, "query", query)
    for k in range(2):
        metas.append(rd._query(launch(rig, TP, 10 + k))["meta"])
    vers = {m["pool_ver"] for m in metas if m["frozen"]}
    assert len(vers) == 1, f"results marked frozen have pool versions {[(m['frozen'], m['pool_ver']) for m in metas]}"
