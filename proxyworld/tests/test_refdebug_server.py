"""Behaviour tests of the server side of Reference Debug (refdebug.RefDebug: the main loop's hook, the two workers,
the panel's controls and the messages to the pages), beyond the memory and query tests: the event-loop thread never
waits for the memory's lock, 'clear memory' and a reset fence off work in flight (also a query already running: its
result of the cleared memory reaches no page, pin or save), results of an old world / rollout never reach a page or
the saved snapshot, a reset publishes the empty memory's statistics, the empty state names its real cause (also
'nothing is in view' / 'nothing in view can be counted'), a page can drop thumbnails, the JPEG bytes of the workers
and the main loop are right while the main loop's stream is busy and the main loop waits at most for the worker
picture in progress, and the warm-up runs every branch of the selection and counts nothing.

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q

A RefDebug is built on a small stand-in for the app; its worker threads are stopped after their warm-up and the tests
drive it themselves: the test's own thread stands for the event loop, other threads for the workers.
"""
from __future__ import annotations

import json
import queue
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from test_refdebug import BASIC, DEV, EPOCH, HFOV, HR, WR, World, into_pool   # (puts the repo on sys.path)

from proxyworld import refdebug as R        # noqa: E402
from proxyworld.camera import Pose          # noqa: E402
from proxyworld.runtime import Mirror       # noqa: E402

ARGS = SimpleNamespace(ref_res=None, ref_capture_hz=6.0, ref_window=4.0, ref_pool_mode="optimize", ref_max=8,
                       ref_hz=6.0)
LOOP = "MainThread"                          # the thread that stands for the event loop


class Client:
    """What RefDebug uses of app.Client.  Every message goes through JSON, as on the websocket, and remembers the
    thread that posted it (the pages' queues belong to the event loop)."""

    def __init__(self):
        self.dbg_on, self.dbg_thumbs, self.dbg_sent = True, set(), 0.0
        self.inflight = {"proxy": 0, "refined": 0, "cover": 0, "dbg": 0, "dbgfull": 0}
        self.msgs, self.frames, self.threads = [], [], set()

    def post(self, obj):
        self.threads.add(threading.current_thread().name)
        self.msgs.append(json.loads(json.dumps(obj)))

    def post_frame(self, stream, hdr, data):
        self.threads.add(threading.current_thread().name)
        self.inflight[stream] += 1
        self.frames.append((stream, json.loads(json.dumps(hdr)), bytes(data)))

    def dbg(self):
        return [(h, d) for s, h, d in self.frames if s == "dbg"]


class Loop:
    """Stands in for the asyncio loop: what other threads hand over runs when its thread calls run()."""

    def __init__(self):
        self.q = queue.SimpleQueue()

    def call_soon_threadsafe(self, fn, *args):
        self.q.put((fn, args))

    def run(self):
        while True:
            try:
                fn, args = self.q.get_nowait()
            except queue.Empty:
                return
            fn(*args)


class App:
    """What RefDebug uses of app.App."""

    def __init__(self, text=BASIC, runs=None):
        self.W, self.H = WR, HR
        self.renderer = SimpleNamespace(device=DEV)
        self.clients = []
        self.wid, self.phase, self.last_tick_hz, self.dir = 1, "live", 30.0, None
        self.a = SimpleNamespace(runs=str(runs))
        self.mirror = Mirror()
        for ln in text.splitlines():
            self.mirror.scene_line(ln)

    def broadcast_ref(self, obj):
        for c in self.clients:
            if c.dbg_on:
                c.post(obj)


def _stop_workers(rd):
    """Let the worker threads finish their warm-up, then stop them (the tests drive the RefDebug themselves)."""
    rd.close()
    for th in threading.enumerate():
        if th.name in ("ref-capture", "ref-query"):
            th.join(120)
    assert not [th for th in threading.enumerate() if th.name in ("ref-capture", "ref-query")]
    while not rd.cap_q.empty():                           # (close()'s stop mark)
        rd.cap_q.get_nowait()


def make_rig(tmp_path, text=BASIC):
    app = App(text=text, runs=tmp_path)
    rd = R.RefDebug(app, ARGS)
    _stop_workers(rd)
    rd.loop = Loop()
    rd.reset("test")                                  # world 1, rollout 1
    assert rd.epoch == EPOCH
    w = World(text)
    w.led = rd.ledger                                 # frames and targets register in the debug's own ledger
    c = Client()
    app.clients.append(c)
    return SimpleNamespace(app=app, rd=rd, w=w, c=c, loop=rd.loop)


@pytest.fixture
def rig(tmp_path):
    return make_rig(tmp_path)


def until(cond, loop=None, timeout=10.0):
    """Wait for cond(), running the loop's handed-over work meanwhile (as the event loop would)."""
    t_end = time.monotonic() + timeout
    while True:
        if loop is not None:
            loop.run()
        if cond():
            return True
        if time.monotonic() > t_end:
            return False
        time.sleep(0.002)


def launch(r, pose, tick, **kw):
    """A query job exactly as the main loop hands it over (RefDebug._launch); no worker takes it."""
    w = r.w
    r.rd._launch(pose, HFOV, tick / 6, tick, tick, (w.shell, w.objs, w.rooms, None, w.sc.sky()))
    with r.rd.q_lock:
        job, r.rd.q_job, r.rd.q_busy = r.rd.q_job, None, False
    job.update(kw)
    return job


TP = Pose(3.0, 0.5, 0.0, -10.0, 1.6)                  # a view of BASIC's room and its three objects


def look(i):
    """Earlier views around TP."""
    return Pose(3.0 + 0.1 * i, 0.4, -15.0 + 10.0 * i, -10.0, 1.6)


def rgb_of(w, pose):
    """The proxy picture of a view (what the main loop renders)."""
    w.ren.set_scene(R.Snap(w.shell + w.objs, w.sc.sky()))
    return w.ren.render(pose, 0.0, WR, HR, HFOV)["rgb"]


# ============================================================================ the warm-up
@pytest.mark.skipif(not torch.cuda.is_available(), reason="the warm-up runs on CUDA only "
                    "(it pays the first use of the GPU kernels)")
def test_the_warm_up_query_runs_every_branch_of_the_selection(monkeypatch, tmp_path):
    """The first live query that chose two references, or met the view total with an object still short, used to pay
    the first use of those steps' GPU kernels: the warm-up query had a single candidate."""
    seen = []

    def spy(req, *a, **kw):
        meta, images, keep = query(req, *a, **kw)
        seen.append(meta)
        return meta, images, keep

    query = R.query
    monkeypatch.setattr(R, "query", spy)
    t0 = time.perf_counter()
    rd = R.RefDebug(App(runs=tmp_path), ARGS)
    _stop_workers(rd)
    warm_s = time.perf_counter() - t0
    assert len(seen) == 1, "the warm-up queries once"
    m, q = seen[0], rd.qcfg
    qc = m["query_cov"]
    assert m["n_refs"] >= 2 and not m["limit_hit"]               # two references after the drop / merge steps
    assert qc["actual"] >= q.target_total and qc["gaps"]          # the total met, an object short of its target:
    assert m["focus"] is not None                                 # the second phase ran; the focus pictures too
    assert all(v == 0 for v in rd.n.values()) and all(len(d) == 0 for d in rd.lat.values())   # nothing counted
    assert warm_s < 30, f"warm-up {warm_s:.1f} s"


@pytest.mark.skipif(not torch.cuda.is_available(), reason="the warm-up runs on CUDA only "
                    "(it pays the first use of the GPU kernels)")
def test_live_counts_made_while_the_warm_up_runs_are_kept(monkeypatch, tmp_path):
    """The counters used to be reset once the query worker's warm-up was done: a world that went live within about a
    second of the start lost its first captures and the main loop's timings from the panel."""
    real, held, go = R.query, threading.Event(), threading.Event()

    def slow_warm_up(req, *a, **kw):                      # the warm-up query (the first use of its kernels) is slow
        if req["qid"] == 0:
            held.set()
            go.wait(60)
        return real(req, *a, **kw)

    monkeypatch.setattr(R, "query", slow_warm_up)
    rd = R.RefDebug(App(runs=tmp_path), ARGS)
    try:
        rd.reset("test")
        assert held.wait(120)                             # the capture worker is ready, the query worker is not
        done, cap = threading.Event(), rd._capture

        def capture(job, warm=False):                     # (to know when the capture worker is through with it)
            F = cap(job, warm)
            done.set()
            return F

        rd._capture = capture
        w, pose = World(BASIC), look(0)
        rd.on_tick({"rgb": rgb_of(w, pose)}, pose, HFOV, 1 / 6, 1, 1)      # the world is live: one capture
        assert done.wait(60) and rd.mem.n["captured"] == 1
        live = lambda: (rd.n["captures"], len(rd.lat["capture"]), len(rd.lat["pool"]), len(rd.lat["freeze"]))
        assert live() == (1, 1, 1, 1), live()
        go.set()
        assert until(lambda: rd.warm_frames is None, timeout=60)           # the warm-up is over
        assert live() == (1, 1, 1, 1), f"live counts lost after the warm-up: {live()}"
    finally:
        go.set()
        _stop_workers(rd)


# ============================================================================ the event-loop thread and the memory's lock
@contextmanager
def judging(mem):
    """The capture worker in the middle of a long judge: it holds the memory's lock until the block ends."""
    held, release = threading.Event(), threading.Event()

    def judge():
        with mem.lock:
            held.set()
            release.wait(60)

    th = threading.Thread(target=judge, name="judge")
    th.start()
    assert held.wait(10)
    try:
        yield
    finally:
        release.set()
        th.join(60)


def on_loop_thread(fn, limit=1.0):
    """Run fn() on a thread that stands for the event loop, while the test thread waits; fails if it is still busy
    after `limit` seconds (it then finishes once the block that holds the lock ends)."""
    out = {}

    def run():
        t0 = time.perf_counter()
        out["v"] = fn()
        out["s"] = time.perf_counter() - t0

    th = threading.Thread(target=run, name=LOOP + "-standin")
    th.start()
    th.join(limit)
    assert not th.is_alive(), f"the event-loop thread waited more than {limit} s (for the memory's lock)"
    return out


def test_the_event_loop_thread_never_waits_for_the_memory_lock(rig):
    """status() once a second and every panel control run on the event loop; a judge of the capture worker can hold
    the memory's lock for long (seconds after a long append_only stretch, before the judge was bounded)."""
    rd, w, c, loop = rig.rd, rig.w, rig.c, rig.loop
    frames = [w.frame(i + 1, look(i)) for i in range(3)]
    for F in frames:
        assert rd.mem.add(F)
    status = rd.status()
    assert status["pool_cov"]["window"] == 3
    with judging(rd.mem):
        out = on_loop_thread(lambda: [rd.status()] + [rd.control(c, m) for m in (
            {"op": "panel", "on": True}, {"op": "source", "v": "pool"}, {"op": "source", "v": "both"},
            {"op": "freeze", "on": True}, {"op": "freeze", "on": False}, {"op": "pin", "on": True},
            {"op": "pin", "on": False}, {"op": "focus", "key": frames[0].keystr}, {"op": "pool_mode", "v": "optimize"},
            {"op": "hz", "v": 6}, {"op": "full", "key": frames[1].keystr}, {"op": "clear"})])
        assert out["s"] < 0.5
        time.sleep(0.05)
        assert len(rd.mem.window) == 3 and not rd.clearing.is_set()      # the clear waits for the lock, not the loop
    # once the judge is over: the clear has happened, its status went out, the full-size picture came
    assert until(lambda: rd.clearing.is_set() and any(m.get("t") == "ref_status" and m["pool_cov"]["window"] == 0
                                                       for m in c.msgs), loop)
    assert len(rd.mem.window) == 0 and rd.mem.gen == 1
    assert until(lambda: any(s == "dbgfull" for s, _, _ in c.frames), loop)
    (_, hdr, data), = [f for f in c.frames if f[0] == "dbgfull"]
    assert hdr["key"] == frames[1].keystr and data == frames[1].rgb_jpeg
    assert c.threads <= {LOOP, LOOP + "-standin"}, c.threads          # every message posted on the loop's thread
    st = rd.status()["pool_cov"]                                      # the cleared memory's statistics are published
    assert st["pool"] == 0 and st["area_version"] == [rd.mem.version, rd.ledger.version] and st["eff"] == 0.0


def test_status_shows_the_pool_statistics_the_capture_worker_publishes(rig):
    """status() no longer computes the statistics: the capture worker publishes them after each pool step."""
    rd, w = rig.rd, rig.w
    rd.mcfg.window_s = 0.0                                             # every capture goes on to the pool at once
    for i in range(3):
        pose = look(i)
        rd.on_tick({"rgb": rgb_of(w, pose)}, pose, HFOV, (i + 1) / 6, i + 1, i + 1)
        rd._capture(rd.cap_q.get_nowait())
    assert rd.mem.pool and rd.n["captures"] == 3
    st = rd.status()["pool_cov"]
    assert st["area_version"] == [rd.mem.version, rd.ledger.version] and st["pool"] == len(rd.mem.pool)
    assert st["eff"] == pytest.approx(rd.mem.coverage(force=True)["eff"]) and st["eff"] > 0


def test_a_reset_publishes_the_empty_memory_s_statistics(rig):
    """Nothing published the new memory's numbers until its first capture, so the pool box read '(updating)' through
    a whole world build.  reset() runs on the event loop: no worker has the new memory yet, so it does not wait."""
    rd = rig.rd
    for i in range(3):
        assert rd.mem.add(rig.w.frame(i + 1, look(i)))
    rd.mem.coverage()
    t0 = time.perf_counter()
    rd.reset("new world")
    dt = time.perf_counter() - t0
    st = rd.status()["pool_cov"]
    assert st["area_version"] == [rd.mem.version, rd.ledger.version], "the new memory's statistics are not published"
    assert st["eff"] == 0.0 and st["raw"] == 0.0 and st["window"] == st["pool"] == 0
    assert dt < 0.05, f"reset() held the event loop for {dt * 1000:.1f} ms"


def test_the_panel_s_config_lists_the_warp_s_facing_test(rig):
    """The warp also needs the point's normal to face the source camera; the panel prints config() as the adopted
    tolerances (spec 9)."""
    assert rig.rd.config()["face_cos"] == rig.rd.gcfg.face_cos


# ============================================================================ 'clear memory' and work in flight
def tick(r, i):
    """The main loop's hook at tick i (the view look(i)); a query it starts is taken off at once (no worker)."""
    rd = r.rd
    rd.next_launch = 0.0
    rd.on_tick({"rgb": rgb_of(r.w, look(i))}, look(i), HFOV, i / 6, i, i)
    with rd.q_lock:
        job, rd.q_job, rd.q_busy = rd.q_job, None, False
    return job


def test_a_clear_refuses_captures_started_before_it_and_holds_queries_until_it_is_done(rig):
    """'clear memory' waits for the memory's lock on its own thread: until it has run, no query starts (it would see
    the old memory), and no capture made before it joins the cleared memory."""
    rd, c, loop = rig.rd, rig.c, rig.loop
    assert tick(rig, 1) is not None
    early = rd.cap_q.get_nowait()                         # the capture worker is busy with this one ...
    n0 = rd.n["queries"]
    with judging(rd.mem):
        on_loop_thread(lambda: rd.control(c, {"op": "clear"}))       # ... when the page clears the memory
        assert tick(rig, 2) is None and rd.n["queries"] == n0, "a query started before the clear was done"
        assert not rd.clearing.is_set()
    assert until(rd.clearing.is_set, loop)
    rd._capture(early)
    rd._capture(rd.cap_q.get_nowait())                    # (made while the clear waited for the lock)
    assert len(rd.mem.window) == 0 and rd.mem.n["captured"] == 0, "a capture from before the clear came in"
    assert tick(rig, 3) is not None and rd.n["queries"] == n0 + 1    # queries run again
    rd._capture(rd.cap_q.get_nowait())                    # and captures made after it are kept
    assert [F.tick for F in rd.mem.window] == [3]


def test_a_query_running_when_the_memory_is_cleared_leaves_nothing_to_show_pin_or_save(rig, monkeypatch):
    """A query that took the memory's snapshot before 'clear memory' and finished after it: its references (frames
    of the cleared memory) reached the page after the clear's status, and 'pin' / 'save' picked them up."""
    rd, w, c, loop = rig.rd, rig.w, rig.c, rig.loop
    for i in range(3):
        assert rd.mem.add(w.frame(i + 1, look(i)))
    job = launch(rig, TP, 10)
    real, taken, go = R.query, threading.Event(), threading.Event()

    def held(*a, **kw):                                   # the snapshot is taken: the page clears the memory now
        taken.set()
        go.wait(60)
        return real(*a, **kw)

    monkeypatch.setattr(R, "query", held)
    out = {}
    th = threading.Thread(target=lambda: out.update(res=rd._query(job)), name="ref-query")
    th.start()
    assert taken.wait(60)
    rd.control(c, {"op": "clear"})                        # (the event loop)
    assert until(lambda: rd.clearing.is_set() and any(m.get("t") == "ref_status" for m in c.msgs), loop)
    go.set()
    th.join(60)
    res = out["res"]
    assert res is not None and res["meta"]["refs"]        # it did compute a result of the old memory ...
    assert rd.last is None, "the cleared memory's result came back"
    loop.call_soon_threadsafe(rd._deliver, res)          # (as the query worker hands it over)
    loop.run()
    assert c.dbg() == [] and rd.n["stale_dropped"] == 1 and rd.prev == []     # ... no page gets it
    rd.control(c, {"op": "pin", "on": True})              # ... nor the pin
    assert rd.pinned == []
    rd.control(c, {"op": "pin", "on": False})
    rd._save(c)                                           # ... nor the snapshot
    loop.run()
    saved = [m for m in c.msgs if m.get("t") == "ref_saved"]
    assert saved and saved[-1]["ok"] is False and saved[-1]["why"] == "no query result yet"
    monkeypatch.setattr(R, "query", real)                 # queries launched after the clear are shown
    for i in range(3):
        assert rd.mem.add(w.frame(20 + i, look(i)))
    res2 = rd._query(launch(rig, TP, 30))
    rd._deliver(res2)
    (hdr, _), = c.dbg()
    assert hdr["q"] == res2["qid"] and hdr["meta"]["refs"] and rd.last is not None and rd.prev


# ============================================================================ late results and resets
def test_a_query_finishing_after_a_reset_leaves_nothing_to_pin_or_save(rig, monkeypatch):
    rd, w, c, loop = rig.rd, rig.w, rig.c, rig.loop
    for i in range(3):
        assert rd.mem.add(w.frame(i + 1, look(i)))
    job = launch(rig, TP, 10)
    real = R.query

    def slow(*a, **kw):                                   # the page starts a new world while the query runs
        out = real(*a, **kw)
        rd.reset("new world")
        return out

    monkeypatch.setattr(R, "query", slow)
    res = rd._query(job)
    assert res is not None and res["meta"]["refs"]        # it did compute a result of world 1 ...
    assert rd.last is None, "the old world's result came back after the reset"
    rd.control(c, {"op": "pin", "on": True})
    assert rd.pinned == []
    rd._save(c)                                           # ... and 'save snapshot' cannot file it under the new world
    loop.run()
    saved = [m for m in c.msgs if m.get("t") == "ref_saved"]
    assert saved and saved[-1]["ok"] is False and saved[-1]["why"] == "no query result yet"
    rd._deliver(res)                                      # nor does any page get it
    assert c.dbg() == [] and rd.n["stale_dropped"] == 1 and rd.prev == []


def test_a_result_of_an_old_rollout_never_reaches_a_page(rig):
    rd, w, c = rig.rd, rig.w, rig.c
    for i in range(3):
        assert rd.mem.add(w.frame(i + 1, look(i)))
    res = rd._query(launch(rig, TP, 10))
    assert res["meta"]["refs"]
    rd.reset("new rollout")                               # restart while the result is on its way to the loop
    rd._deliver(res)
    assert c.dbg() == [] and rd.n["stale_dropped"] == 1 and rd.n["results"] == 0 and rd.prev == []
    w.led = rd.ledger                                     # the new rollout's own result does arrive
    for i in range(3):
        assert rd.mem.add(w.frame(i + 1, look(i), epoch=rd.epoch))
    res2 = rd._query(launch(rig, TP, 10))
    rd._deliver(res2)
    (hdr, _), = c.dbg()
    assert hdr["q"] == res2["qid"] and hdr["meta"]["epoch"] == list(rd.epoch) != list(EPOCH)
    assert rd.prev == [r["key"] for r in res2["meta"]["refs"]] and rd.n["results"] == 1


# ============================================================================ the empty state
BACK = Pose(3.0, 0.5, 180.0, -10.0, 1.6)              # TP turned round: none of the look(i) views shows any of it


def test_the_empty_state_names_the_cause_from_the_frames_the_query_could_use(rig):
    rd, w = rig.rd, rig.w
    q = lambda pose=TP, **kw: rd._query(launch(rig, pose, 100, **kw))["meta"]
    m = q()
    assert m["empty"] and m["empty_why"] == "the memory has no earlier frames yet"
    for i in range(3):
        assert rd.mem.add(w.frame(i + 1, look(i)))
    m = q(source="pool")                                  # 'pool only' while everything is still in the window
    assert m["empty"] and m["window"] == 3 and m["pool"] == 0
    assert m["empty_why"] == "pool only: the pool is empty (3 frames in the window are not used)"
    m = q(pinned=[])                                      # 'pin selection' when the last result had no references
    assert m["empty"] and m["empty_why"] == "the pinned selection is empty"
    m = q(BACK)
    assert m["empty"] and m["empty_why"] == "no earlier frame shows what is in view"
    into_pool(rd.mem, [])                                 # (the window's frames leave for the pool)
    n = len(rd.mem.pool)
    assert n >= 1 and len(rd.mem.window) == 1             # (the window keeps the frame that pushed them out)
    some = f"{n} frame{'' if n == 1 else 's'} in the pool {'is' if n == 1 else 'are'} not used"
    m = q(source="window")
    assert m["empty"] and m["empty_why"] == f"window only: no window frame shows what is in view ({some})"
    assert rd.mem.add(w.frame(200, look(0), t=rd.mem.window[-1].t + 10))   # the window: only a later frame
    m = q(source="window")
    assert m["empty"] and m["empty_why"] == f"window only: the window has no earlier frame ({some})"
    m = q(BACK, source="pool")
    assert m["empty"] and m["empty_why"] == "pool only: no pool frame shows what is in view"
    m = q(source="pool")
    assert not m["empty"] and m["empty_why"] == ""


BALL = "area 24 20\nsphere ball.b 9 1.6 11 0.5 #3060c0\n"


def test_the_empty_state_says_when_nothing_in_view_can_be_counted(tmp_path):
    """Looking up past a ball's top, the view shows only a sliver of its silhouette, all of it on a surface edge: no
    reference can add a counted pixel, so the selection is empty although every earlier frame shows that part of the
    ball.  The reason read 'no earlier frame shows what is in view'; for the sky too."""
    r = make_rig(tmp_path, BALL)
    rd, w = r.rd, r.w
    for i in range(10):                                   # the ball from the side, its upper half head-on
        assert rd.mem.add(w.frame(i + 1, Pose(9.0 + 0.15 * (i - 5), 8.0, 2.0 * (i - 5), 20.0, 1.6)))

    def edges_only(pose):
        gb = w.gb(pose, tick=10_000)
        return bool(gb["hit"].any()) and not bool((gb["hit"] & ~R.boundary(gb["sid"])).any())

    sliver = next(p for p in (Pose(9.0, 9.6, 0.0, float(a), 1.6) for a in np.arange(62.0, 64.0, 0.05))
                  if edges_only(p))
    m = rd._query(launch(r, sliver, 100))["meta"]
    assert m["visible_px"] > 0 and m["effective_px"] == 0 and m["query_cov"]["candidates"] > 0 and m["empty"]
    assert m["empty_why"] == "nothing in view can be counted (only surface edges are visible)", m["empty_why"]
    m = rd._query(launch(r, Pose(9.0, 9.6, 0.0, 80.0, 1.6), 100))["meta"]       # higher: only the sky
    assert m["visible_px"] == 0 and m["empty"] and m["empty_why"] == "nothing is in view", m["empty_why"]


# ============================================================================ thumbnails
def test_a_page_can_drop_thumbnails_and_gets_them_again_when_needed(rig):
    rd, c = rig.rd, rig.c
    k1, k2 = "1-1-5", "1-1-6"

    def res(q):
        return {"qid": q, "epoch": rd.epoch, "meta": {"qid": q, "refs": [{"key": k1}, {"key": k2}]},
                "jpgs": {"target": b"T"}, "thumbs": {k1: b"one", k2: b"two"}}

    thumbs = lambda: sorted(n[6:] for n, _ in c.dbg()[-1][0]["parts"] if n.startswith("thumb:"))
    rd._deliver(res(1))
    assert thumbs() == [k1, k2]
    rd._deliver(res(2))
    assert thumbs() == []                                 # once per page
    n_msgs = len(c.msgs)
    rd.control(c, {"t": "ref", "op": "forget_thumbs", "keys": [k1, "1-1-999"]})
    rd.control(c, {"t": "ref", "op": "forget_thumbs", "keys": "1-1-6"})          # (not a list: ignored)
    assert len(c.msgs) == n_msgs                          # (no status for it)
    rd._deliver(res(3))
    assert thumbs() == [k1]
    hdr, data = c.dbg()[-1]
    assert data.endswith(b"one") and sum(ln for _, ln in hdr["parts"]) == len(data)
    rd._deliver(res(4))
    assert thumbs() == []


# ============================================================================ JPEG bytes from the worker streams
SPIN = 1_000_000                                      # torch.cuda._sleep cycles: about 0.5 ms on these GPUs


@contextmanager
def busy_default_stream():
    """Meanwhile the main loop's stream (the legacy default stream) gets 2 ms more work whenever it is done."""
    stop = threading.Event()

    def busy():
        s0 = torch.cuda.default_stream(DEV)
        with torch.cuda.stream(s0):
            last = None
            while not stop.is_set():
                if last is None or last.query():
                    for _ in range(4):
                        torch.cuda._sleep(SPIN)
                    last = torch.cuda.Event()
                    last.record(s0)
                time.sleep(0.0002)

    th = threading.Thread(target=busy, name="main-loop-render")
    th.start()
    try:
        yield
    finally:
        stop.set()
        th.join(10)
        torch.cuda.synchronize()


def ref_jpeg(img, quality):
    """The JPEG of one picture with nothing else on the GPU (the encoder is deterministic).  The copy that makes it
    contiguous is queued before the barrier: the encoder does not wait for this thread's stream."""
    from torchvision.io import encode_jpeg
    img = img.contiguous()
    torch.cuda.synchronize()
    b = encode_jpeg([img], quality=quality)[0]
    torch.cuda.synchronize()
    return b.cpu().numpy().tobytes()


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA streams")
def test_the_reference_jpeg_is_right_while_the_default_stream_is_busy():
    """The tests below compare with ref_jpeg: it made the contiguous copy after its barrier, so with work queued on
    the stream the encoder read the copy before it was written and blamed correct code."""
    from torchvision.io import encode_jpeg
    w = World(BASIC)
    imgs = [rgb_of(w, look(i)).permute(2, 0, 1) for i in range(3)]                # (not contiguous, as given)
    torch.cuda.synchronize()
    safe = []
    for im in imgs:                                                   # copy, wait for it, encode, wait
        x = im.contiguous()
        torch.cuda.synchronize()
        safe.append(encode_jpeg([x], quality=90)[0].cpu().numpy().tobytes())
    with busy_default_stream():
        got = [ref_jpeg(imgs[k % 3], 90) for k in range(30)]
    bad = [k for k, b in enumerate(got) if b != safe[k % 3]]
    assert not bad, f"ref_jpeg gave the wrong bytes for {len(bad)} of 30 pictures: {bad}"


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA streams")
def test_jpeg_bytes_of_the_workers_are_right_while_the_main_loop_stream_is_busy(rig, monkeypatch):
    """torchvision 0.21's CUDA encoder reads its input on a stream of its own and copies the bytes out of one shared
    buffer on the legacy default stream (the main loop's); the workers make the pictures and read the bytes on their
    own streams.  Every stored picture / thumbnail and every query picture must be the JPEG of its image."""
    import torch.nn.functional as Fn
    rd, w = rig.rd, rig.w
    pics = {}
    real = R.query

    def keep_pictures(req, *a, **kw):
        meta, images, keep = real(req, *a, **kw)
        pics[req["qid"]] = images
        return meta, images, keep

    monkeypatch.setattr(R, "query", keep_pictures)
    sig = R.signature

    def late_pictures(*a, **kw):                          # the capture worker's stream still has 2 ms of work
        out = sig(*a, **kw)                               # queued when it makes the picture and the thumbnail
        torch.cuda._sleep(4 * SPIN)
        return out

    monkeypatch.setattr(R, "signature", late_pictures)
    jobs = []
    for i in range(6):
        pose = look(i % 3)
        rd.slot = -1
        rd.on_tick({"rgb": rgb_of(w, pose)}, pose, HFOV, (i + 1) / 6, i + 1, i + 1)
        jobs.append(rd.cap_q.get_nowait())
    torch.cuda.synchronize()

    def on(fn, stream):
        """fn() on a worker thread with its own stream -> its value, or the exception it raised."""
        out = []

        def run():
            with torch.cuda.stream(stream):
                try:
                    out.append(fn())
                except Exception as e:                    # (a query cannot decode a stored picture that is wrong)
                    out.append(e)

        th = threading.Thread(target=run)
        th.start()
        th.join(120)
        return out[0]

    with busy_default_stream():
        frames = [on(lambda: rd._capture(job), rd.sc) for job in jobs]
        results = [on(lambda: rd._query(launch(rig, TP, 100 + k)), rd.sq) for k in range(3)]
    bad = []
    for job, F in zip(jobs, frames):
        if isinstance(F, Exception):
            bad.append(("capture", f"{type(F).__name__}: {str(F)[:60]}"))
            continue
        img = job["rgb"].permute(2, 0, 1).contiguous()
        th = Fn.interpolate(img[None].float(), size=(round(208 * HR / WR), 208), mode="area")[0].round().clamp(
            0, 255).to(torch.uint8)
        bad += [("capture", F.keystr)] * (F.rgb_jpeg != ref_jpeg(img, 90)) + \
            [("thumb", F.keystr)] * (F.thumb != ref_jpeg(th, 90))
    for res in results:
        if isinstance(res, Exception):
            bad.append(("query", f"{type(res).__name__}: {str(res)[:60]}"))
            continue
        assert len(res["jpgs"]) >= 6 and res["meta"]["refs"]
        bad += [(f"q{res['qid']}", n) for n, img in pics[res["qid"]].items() if res["jpgs"][n] != ref_jpeg(img, 82)]
    assert not bad, f"JPEG bytes read before the encoder had written them: {bad}"


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA streams")
def test_jpeg_bytes_are_right_when_the_main_loop_and_a_worker_encode_at_once():
    """The main loop encodes its frames on the legacy default stream (app.jpeg_bytes) while a worker encodes its
    pictures on its own stream (refdebug._jpegs).  The CUDA encoder has one shared buffer: every picture of both must
    still be its own JPEG, also when the main loop's picture is made just behind other queued work."""
    from proxyworld import app as A
    w = World(BASIC)
    imgs = [rgb_of(w, look(i)) for i in range(3)]                     # [H, W, 3] uint8
    want = [ref_jpeg(im.permute(2, 0, 1), 90) for im in imgs]
    bad, n, go, done = [], 30, threading.Barrier(2, timeout=60), {}

    def main_loop():                                                  # the legacy default stream, as in App.step
        go.wait()
        for k in range(n):
            torch.cuda._sleep(2 * SPIN)                               # work queued ahead of the picture
            img = imgs[k % 3] + 0                                     # made behind it (as colorize is)
            if A.jpeg_bytes(img, 90) != want[k % 3]:
                bad.append(("main loop", k))
            done["main loop"] = k + 1

    def worker():
        with torch.cuda.stream(torch.cuda.Stream(DEV)):
            go.wait()
            for k in range(n):
                torch.cuda._sleep(SPIN)
                img = imgs[(k + 1) % 3].permute(2, 0, 1) + 0
                if R._jpegs([img], 90, DEV)[0] != want[(k + 1) % 3]:
                    bad.append(("worker", k))
                done["worker"] = k + 1

    def run(name, body):                                              # (an exception in a thread fails the test)
        try:
            body()
        except Exception as e:
            bad.append((name, repr(e)[:120]))

    ths = [threading.Thread(target=run, args=a) for a in (("main loop", main_loop), ("worker", worker))]
    for th in ths:
        th.start()
    for th in ths:
        th.join(120)
    torch.cuda.synchronize()
    assert not bad, f"JPEG bytes of another picture, or read before the encoder had written them: {bad}"
    assert done == {"main loop": n, "worker": n}, f"pictures encoded: {done}"


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA streams")
def test_the_main_loop_waits_for_the_encoder_at_most_for_the_worker_picture_in_progress(monkeypatch):
    """The main loop's frames (app.jpeg_bytes) share the encoder with the workers, one picture at a time.  With a plain
    lock a worker looping over a query's pictures took it again before the woken main loop ran, which then waited
    through the rest of the batch (spec 8: the main tick does not wait for debug encoding)."""
    from proxyworld import app as A
    real = R.encode_jpeg
    log, started, slow, errors = [], threading.Event(), threading.Event(), []

    def enc(imgs, **kw):                                  # who starts an encode, in order
        name = threading.current_thread().name
        log.append(name)
        if name == "ref-query" and not started.is_set():  # the batch's first picture is still in progress when the
            started.set()                                 # main loop asks for the encoder
            slow.wait(10)
        return real(imgs, **kw)

    monkeypatch.setattr(R, "encode_jpeg", enc)
    frame = rgb_of(World(BASIC), TP)                      # the main loop's picture, [H, W, 3]
    pics = [frame.permute(2, 0, 1)[:, ::2, ::2].contiguous() for _ in range(10)]     # a query's 10 pictures

    def worker():
        try:
            with torch.cuda.stream(torch.cuda.Stream(DEV)):
                R._jpegs(pics, 82, DEV)
        except Exception as e:
            errors.append(repr(e))

    torch.cuda.synchronize()
    between = []
    for _ in range(5):
        log.clear()
        started.clear()
        slow.clear()
        th = threading.Thread(target=worker, name="ref-query")
        th.start()
        assert started.wait(30), errors
        threading.Timer(0.1, slow.set).start()            # (time for the main loop to get to its wait)
        n0 = len(log)
        A.jpeg_bytes(frame, 85)
        th.join(30)
        after = log[n0:]
        assert not errors and after.count("ref-query") == 9 and after.count("MainThread") == 1, (errors, after)
        between.append(after.index("MainThread"))         # worker pictures started after the call, before the main's
    assert max(between) <= 1, f"worker pictures encoded while the main loop waited, per try: {between}"
