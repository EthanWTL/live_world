"""Reference debug: the live service around refgeo / refmem / refquery (app.py --reference-debug).

  main loop (each tick, cheap): at capture times hand the frame + a frozen snapshot to the capture worker; at the debug
      rate, if the query worker is idle and the pages took the last result, freeze the target and hand it over.
      Nothing on the event-loop thread waits for the memory's lock: the status reads the published numbers, and
      'clear memory' and the full-size picture run on short threads
  capture worker (thread, own CUDA stream): G-buffer + coverage signature + JPEG -> window; judge candidates -> pool
  query worker (thread, own CUDA stream, latest-only): select + warp + composite + encode -> one message per query

Proxy-only mode (no refiner): the pictures in the memory are the proxy frames themselves, so everything shown is a
geometry check of the memory, not a realistic-appearance result.  Each query's pictures and numbers travel as one
binary message (stream 'dbg': JSON header with the parts' lengths + the JPEGs back to back), so a page can only ever
show one query's target, references, warps, composite, mask and source map together; reference thumbnails are sent
once per page.  Every message carries the query id, the world/rollout epoch and the pool version.
"""
from __future__ import annotations

import json
import math
import queue
import threading
import time
import traceback
from collections import deque
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as Fn
from torchvision.io import decode_jpeg, encode_jpeg

from .refgeo import GeoCfg, Ledger, Snap, boundary, gbuffer, signature
from .refmem import Frame, MemCfg, Memory
from .refquery import PALETTE, GpuCache, QueryCfg, query, usable
from .camera import Pose
from .render import Renderer
from .scene import Scene

SOURCES = ("both", "pool", "window")


def _mp95(xs):
    xs = list(xs)
    if not xs:
        return None
    a = np.asarray(xs, float)
    return [round(float(a.mean()), 2), round(float(np.percentile(a, 95)), 2), len(a)]


class _Encoder:
    """The process's CUDA JPEG encoder, taken one picture at a time (see _jpegs).  The main loop goes first: it marks
    that it wants the encoder before it waits and clears the mark once it has it, and a worker does not start its next
    picture while the mark is set, so the main loop waits at most for the picture in progress.  (A plain Lock is not
    first come, first served: a worker looping over its pictures took it again before the woken main loop ran, which
    then waited through the rest of a query's batch, measured.)  Also counts the main loop's waits (stats())."""

    def __init__(self):
        self.cv = threading.Condition(threading.Lock())
        self.busy = False
        self.wants = 0                       # main-loop encodes waiting for the encoder
        self.n_main = self.n_waited = 0      # the main loop's encodes, and those that found the encoder busy
        self.waits = deque(maxlen=300)       # how long (ms) the last of those waited

    def take(self, main):
        with self.cv:
            if main:
                self.n_main += 1
                if self.busy:
                    t0 = time.perf_counter()
                    self.wants += 1
                    try:
                        self.cv.wait_for(lambda: not self.busy)
                    finally:
                        self.wants -= 1
                    self.n_waited += 1
                    self.waits.append((time.perf_counter() - t0) * 1000)
            else:
                self.cv.wait_for(lambda: not self.busy and not self.wants)
            self.busy = True

    def give(self):
        with self.cv:
            self.busy = False
            self.cv.notify_all()


_ENC = _Encoder()                         # every CUDA JPEG encode of the process goes through it (see _jpegs)


def _jpegs(imgs, quality, dev, main=False) -> list[bytes]:
    """JPEG bytes of uint8 [3, H, W] images, from any thread (the workers and, main=True, the main loop's frames).
    torchvision 0.21's CUDA encoder reads its input on a stream of its own without waiting for the caller's stream,
    and copies each picture's bytes out of one shared buffer on the legacy default stream (the main loop's): while
    that stream has work queued, the copy runs late and the next encode, from any thread, overwrites the buffer first
    (measured on the GPU: wrong bytes otherwise).  So: finish this thread's work, then encode one picture at a time
    with the default stream current and read its bytes before the encoder is given back (one picture per hold, and
    the main loop goes before a worker's next picture: it waits at most for the one in progress, see _Encoder)."""
    imgs = [i.contiguous() for i in imgs]
    if dev.type != "cuda":
        return [b.numpy().tobytes() for b in encode_jpeg(imgs, quality=quality)] if imgs else []
    torch.cuda.current_stream(dev).synchronize()
    out = []
    with torch.cuda.stream(torch.cuda.default_stream(dev)):
        for img in imgs:
            _ENC.take(main)
            try:
                out.append(encode_jpeg([img], quality=quality)[0].cpu().numpy().tobytes())
            finally:
                _ENC.give()
    return out


def _empty_why(refs, src, pinned, n_win, n_pool, visible_px, effective_px) -> str:
    """Why a query has no reference, from what its target shows (visible_px / effective_px: pixels that see a
    surface / the counted ones, not on a surface edge) and the frames it could use (n_win / n_pool: the window's /
    the pool's frames usable for its target; the source filter and the pin decide which it may use)."""
    if refs:
        return ""
    if not visible_px:
        return "nothing is in view"
    if not effective_px:                                  # (the selection takes a frame only for what it adds there)
        return "nothing in view can be counted (only surface edges are visible)"
    if pinned is not None:
        return "the pinned selection is empty"
    if src == "both":
        return "the memory has no earlier frames yet" if not n_win and not n_pool else \
            "no earlier frame shows what is in view"
    if src == "pool":
        why = "the pool is empty" if not n_pool else "no pool frame shows what is in view"
        k, other = n_win, "window"
    else:
        why = "the window has no earlier frame" if not n_win else "no window frame shows what is in view"
        k, other = n_pool, "pool"
    if k:
        why += f" ({k} {'frame' if k == 1 else 'frames'} in the {other} {'is' if k == 1 else 'are'} not used)"
    return f"{src} only: {why}"


def ref_res(a, W, H):
    """The reference / debug resolution: --ref-res, else half the stream (1280x704 -> 640x352, 832x480 -> 416x240).
    It must keep the stream's aspect ratio (the same field of view in both directions)."""
    if a.ref_res:
        w, h = map(int, a.ref_res.lower().split("x"))
    else:
        w, h = W // 2, H // 2
    if abs(w / h - W / H) > 0.005 * W / H:
        raise SystemExit(f"--ref-res {w}x{h} does not keep the aspect ratio of {W}x{H}")
    return w, h


class RefDebug:
    def __init__(self, app, a):
        self.app = app
        self.dev = app.renderer.device
        self.Wg, self.Hg = ref_res(a, app.W, app.H)
        self.gcfg = GeoCfg()
        self.mcfg = MemCfg(capture_hz=a.ref_capture_hz, window_s=a.ref_window, mode=a.ref_pool_mode)
        self.qcfg = QueryCfg(max_refs=a.ref_max)
        self.hz = a.ref_hz
        self.source = "both"
        self.pinned = None                 # frames kept as the selection (they stay alive while pinned)
        self.focus = None
        self.prev = []
        self.clearing = None               # 'clear memory' running (an Event, set when done): no query starts meanwhile
        self.clear_qid = 0                 # queries up to this one were launched before the last clear: never shown
        self.epoch = (0, 0)
        self.rollout = 0
        self.ledger = Ledger(self.gcfg)
        self.mem = Memory(self.ledger, self.mcfg, self.epoch)
        self.slot = -1
        self.qid = 0
        self.next_launch = 0.0
        self.launch_t: dict[int, float] = {}
        self.q_busy = False
        self.q_lock = threading.Lock()
        self.q_job = None
        self.q_ev = threading.Event()
        self.cap_q: queue.Queue = queue.Queue(maxsize=6)
        self.last = None                   # the last finished query (for saving)
        self.sels = {}                     # query id -> its selection, of the last 16 finished queries (for 'pin')
        self.last_lock = threading.Lock()
        self.lat = {k: deque(maxlen=300) for k in ("capture", "pool", "query", "encode", "e2e", "launch", "freeze")}
        self.done_t = deque(maxlen=60)
        self.n = {"captures": 0, "capture_dropped": 0, "queries": 0, "results": 0, "stale_dropped": 0}
        self.cache = GpuCache()                               # the capture worker puts, the query worker reads
        self.cache_epoch = None
        self.rc, self.rq = Renderer(None, self.dev), Renderer(None, self.dev)
        cuda = self.dev.type == "cuda"
        self.sc = torch.cuda.Stream(self.dev) if cuda else None
        self.sq = torch.cuda.Stream(self.dev) if cuda else None
        self.loop = None
        self.alive = True
        self.warm_ev = threading.Event()
        threading.Thread(target=self._cap_loop, name="ref-capture", daemon=True).start()
        threading.Thread(target=self._q_loop, name="ref-query", daemon=True).start()

    def config(self):
        g, m, q = self.gcfg, self.mcfg, self.qcfg
        return {"res": f"{self.Wg}x{self.Hg}", "capture_hz": m.capture_hz, "window_s": m.window_s,
                "pool_target": m.pool_target, "pool_mode": m.mode, "min_gain_m2": m.min_gain, "debug_hz": self.hz,
                "query_target": q.target_total, "item_target": q.target_item, "max_refs": q.max_refs,
                "cell_obj_m": g.cell_obj, "cell_shell_m": g.cell_shell, "region_m": g.region,
                "min_samples": g.min_samples, "good_samples": g.good_samples, "cos_min": g.cos_min,
                "good_cos": g.good_cos, "depth_tol": f"{g.dz_abs} m + {g.dz_rel} x depth + half-pixel slope",
                "face_cos": g.face_cos, "min_item_px": q.min_item_px, "min_score": q.min_score,
                "source_rgb": "proxy (geometry debug)"}

    # ------------------------------------------------------------------ main loop side
    def reset(self, why: str):
        """A new world or a new rollout (restart, fix): start from an empty memory; late work of the old one is
        dropped by its epoch."""
        app = self.app
        self.rollout += 1
        self.epoch = (app.wid, self.rollout)
        self.ledger = Ledger(self.gcfg)
        self.mem = Memory(self.ledger, self.mcfg, self.epoch)
        self.slot = -1
        self.pinned, self.focus, self.prev = None, None, []
        self.clearing = None                                  # (a clear of the old memory does not matter any more)
        with self.last_lock:
            self.last, self.clear_qid, self.sels = None, 0, {}
        try:                                  # the empty memory's statistics, published (no worker has it yet: no
            self.mem.coverage()               # wait, ~0.02 ms), so the pool box is not '(updating)' until a capture
        except Exception:
            traceback.print_exc()
        app.broadcast_ref({"t": "ref_reset", "epoch": list(self.epoch), "why": why})

    def _snapshot(self):
        m = self.app.mirror
        hdr = m.preview if m.preview is not None else m.header
        shell = list(m._pshell if m.preview is not None else m._shell)
        objs = m.visible()
        rooms = [(q.x0, q.z0, q.x1, q.z1) for q in hdr.rooms()]
        area = (0.0, 0.0, hdr.W, hdr.D) if hdr.kind == "area" else None
        return shell, objs, rooms, area, m.sky()

    def on_tick(self, out, pose, hfov, t_live, tick, vf):
        """Called by the main loop after rendering a live frame.  Only takes references and starts jobs."""
        t0 = time.perf_counter()
        slot = math.floor(t_live * self.mcfg.capture_hz + 1e-6)
        snap = None
        if slot > self.slot and not self.mem.frozen:
            self.slot = slot
            snap = self._snapshot()
            job = {"epoch": self.epoch, "ledger": self.ledger, "mem": self.mem, "gen": self.mem.gen,
                   "key": self.epoch + (vf,), "tick": tick, "t": t_live, "pose": pose, "hfov": hfov, "rgb": out["rgb"],
                   "snap": snap}
            try:
                self.cap_q.put_nowait(job)
            except queue.Full:
                self.n["capture_dropped"] += 1
        now = time.monotonic()
        panel = [c for c in self.app.clients if c.dbg_on]
        cleared = self.clearing is None or self.clearing.is_set()
        if panel and now >= self.next_launch and not self.q_busy and cleared:
            ready = all(c.inflight.get("dbg", 0) == 0 or now - c.dbg_sent > 2.0 for c in panel)
            if ready:
                self._launch(pose, hfov, t_live, tick, vf, snap or self._snapshot())
                # launches stay on a fixed grid (ticks jitter around 1/hz; "since the last launch" would round
                # most intervals up to one tick more), but never two quickly after a late one
                iv = 1.0 / max(0.1, self.hz)
                self.next_launch = max(self.next_launch + iv, now + 0.5 * iv)
        self.lat["freeze"].append((time.perf_counter() - t0) * 1000)

    def _launch(self, pose, hfov, t_live, tick, vf, snap):
        self.qid += 1
        self.launch_t[self.qid] = time.monotonic()
        for k in [k for k in self.launch_t if k < self.qid - 50]:
            del self.launch_t[k]
        shell, objs, rooms, area, sky = snap
        job = {"qid": self.qid, "epoch": self.epoch, "ledger": self.ledger, "mem": self.mem, "tick": tick, "t": t_live,
               "vf": vf, "pose": pose, "hfov": hfov, "Wg": self.Wg, "Hg": self.Hg, "shell": shell, "objs": objs,
               "rooms": rooms, "area_rect": area, "sky": sky, "source": self.source, "pinned": self.pinned,
               "focus": self.focus, "prev": list(self.prev)}
        with self.q_lock:
            self.q_busy = True
            self.q_job = job
        self.n["queries"] += 1
        self.q_ev.set()

    # ------------------------------------------------------------------ capture worker
    # First use of each GPU kernel, of the JPEG codec and of the cache's tables costs up to ~1 s; measured, that
    # made the first live queries stall the main loop for a moment.  So while the app starts, the capture worker
    # records two pictures of a small made-up room and the query worker queries the view between them (own ledger
    # and memory; none of it is counted).  That view needs both pictures (so the selection's drop and merge
    # steps run too), and the ball has changed colour since they were taken (so the view total is met while an
    # object is still below its target: the selection's second phase runs as well).
    WARM_ROOM = "room 4 4 3\nbox warm.box 2 0 2.6 1 1 1 #808080\nsphere warm.ball 1.2 0 3.2 0.3 #c04040\n"
    WARM_POSE = (2.0, 0.3, -8.0, 1.6)                 # x, z, pitch, eye of the view (yaw 0) and of the two pictures
    WARM_YAWS = (-22.0, 22.0)                         # the pictures' yaws

    def _warm_snap(self, then=False):
        """The made-up room -> (shell, objs, rooms, area, sky); then: as the pictures saw it."""
        sc = Scene.parse(self.WARM_ROOM)
        objs = [replace(p, color=(0.2, 0.3, 0.8)) if then and p.id == "warm.ball" else p for p in sc.prims]
        return sc.shell(), objs, [(q.x0, q.z0, q.x1, q.z1) for q in sc.rooms()], None, sc.sky()

    def _warm_jobs(self):
        ep, led = self.epoch, Ledger(self.gcfg)
        mem = Memory(led, self.mcfg, ep)
        snap = self._warm_snap(then=True)
        x, z, pitch, eye = self.WARM_POSE
        jobs = []
        for i, yaw in enumerate(self.WARM_YAWS):
            pose = Pose(x, z, yaw, pitch, eye)
            self.rc.set_scene(Snap(snap[0] + snap[1], snap[4]))
            rgb = self.rc.render(pose, 0.0, self.app.W, self.app.H, 75.0)["rgb"]
            jobs.append({"epoch": ep, "ledger": led, "mem": mem, "gen": mem.gen, "key": ep + (i - 2,), "tick": i - 2,
                         "t": 0.0, "pose": pose, "hfov": 75.0, "rgb": rgb, "snap": snap})
        return jobs

    def _cap_loop(self):
        if self.sc is not None:
            try:
                with torch.cuda.stream(self.sc):
                    self.warm_frames = [(job, self._capture(job, warm=True)) for job in self._warm_jobs()]
                    img = torch.zeros((3, 16, 16), dtype=torch.uint8, device=self.dev)
                    b = _jpegs([img], 80, self.dev)[0]
                    decode_jpeg(torch.frombuffer(bytearray(b), dtype=torch.uint8), device=self.dev)
                    self.sc.synchronize()
            except Exception:
                traceback.print_exc()
        self.warm_ev.set()
        while self.alive:
            job = self.cap_q.get()
            if job is None:
                return
            try:
                with torch.cuda.stream(self.sc) if self.sc is not None else _null():
                    self._capture(job)
            except Exception:
                traceback.print_exc()

    def _capture(self, job, warm=False):
        t0 = time.perf_counter()
        led, mem = job["ledger"], job["mem"]
        if job["epoch"] != self.epoch and not warm:
            return None
        shell, objs, rooms, area, sky = job["snap"]
        gb = gbuffer(self.rc, Snap(shell + objs, sky), job["pose"], job["hfov"], self.Wg, self.Hg, led, shell, objs,
                     rooms, area, tick=job["tick"])
        cells, tiers, _ = signature(gb, self.gcfg)
        sid = torch.where(gb["hit"] & ~boundary(gb["sid"]), gb["sid"], torch.full_like(gb["sid"], -1))
        rgb = job["rgb"]
        if rgb.is_cuda and self.sc is not None:
            rgb.record_stream(self.sc)
        img = rgb.permute(2, 0, 1).contiguous()
        th_w = 208
        th = Fn.interpolate(img[None].float(), size=(max(1, round(th_w * img.shape[1] / img.shape[2])), th_w),
                            mode="area")[0].round().clamp(0, 255).to(torch.uint8)
        jpg, tjpg = _jpegs([img, th], 90, self.dev)
        g = {"depth": gb["depth"].to(torch.float16), "sid": sid.to(torch.int32),           # as the frame stores them
             "cos": (gb["cos"] * 255).round().clamp(0, 255).to(torch.uint8)}
        F = Frame(key=tuple(job["key"]), tick=job["tick"], t=job["t"], pose=job["pose"], hfov=job["hfov"],
                  Wg=self.Wg, Hg=self.Hg, Wr=int(img.shape[2]), Hr=int(img.shape[1]),
                  depth=g["depth"].cpu().numpy(), sid=g["sid"].cpu().numpy(), cos=g["cos"].cpu().numpy(),
                  uids=gb["uids"], poses=gb["poses"], cells=cells, tiers=tiers,
                  uidset=frozenset(np.unique(led.uid[cells]).tolist()) if len(cells) else frozenset(),
                  rgb_jpeg=jpg, thumb=tjpg, source="proxy", paired=True, t_capture=time.time())
        if not mem.add(F, gen=job.get("gen")):                # (a clear since the job was made: refused)
            return
        self.cache.put(F, self.dev, gpu=g)                    # the query worker finds it on the GPU already
        t1 = time.perf_counter()
        mem.process(budget_s=0.05)
        mem.coverage()                                        # publish the statistics (the main loop only reads them)
        if not warm:                                          # (the warm-up counts nothing: live captures can be
            self.n["captures"] += 1                           # counted while it runs, so nothing is reset after it)
            self.lat["capture"].append((t1 - t0) * 1000)
            self.lat["pool"].append((time.perf_counter() - t1) * 1000)
        return F

    # ------------------------------------------------------------------ query worker
    def _q_loop(self):
        self.warm_ev.wait(timeout=30.0)
        warm = getattr(self, "warm_frames", None) or []
        frames = [F for _, F in warm if F is not None]
        if self.sq is not None and frames:
            try:
                with torch.cuda.stream(self.sq):
                    shell, objs, rooms, area, sky = self._warm_snap()              # the room now (the ball's colour)
                    x, z, pitch, eye = self.WARM_POSE
                    req = {"qid": 0, "tick": 10, "t": 1.0, "vf": 10, "pose": Pose(x, z, 0.0, pitch, eye),
                           "hfov": 75.0, "Wg": self.Wg, "Hg": self.Hg, "shell": shell, "objs": objs, "rooms": rooms,
                           "area_rect": area, "sky": sky, "epoch": warm[0][0]["epoch"]}
                    _, images, _ = query(req, self.rq, warm[0][0]["ledger"], [(F, "window") for F in frames],
                                         self.cache, self.gcfg, self.qcfg, focus=frames[0].keystr)
                    _jpegs(list(images.values()), 82, self.dev)
                    self.sq.synchronize()
            except Exception:
                traceback.print_exc()
        self.warm_frames = None
        while self.alive:
            self.q_ev.wait()
            self.q_ev.clear()
            with self.q_lock:
                job, self.q_job = self.q_job, None
            if job is None:
                continue
            res = None
            try:
                with torch.cuda.stream(self.sq) if self.sq is not None else _null():
                    res = self._query(job)
            except Exception:
                traceback.print_exc()
            if res is not None and self.loop is not None:
                # still busy until the event loop has posted it (_deliver): a query started before that would
                # break ties towards the selection before this one ('prev'; the selection then flipped between two
                # sets every query while the camera stood still, when queries took about a launch interval)
                self.loop.call_soon_threadsafe(self._deliver, res)
            else:
                with self.q_lock:
                    self.q_busy = False

    def _query(self, job):
        t0 = time.perf_counter()
        if job["epoch"] != self.epoch:
            return None
        mem, led = job["mem"], job["ledger"]
        if self.cache_epoch != job["epoch"]:                  # decoded pictures of an old rollout: not needed any more
            self.cache.clear_rgb()                            # (geometry slots go least-recently-used; keys differ)
            self.cache_epoch = job["epoch"]
        frozen = mem.frozen                   # read before the snapshot: once it is set no judge / prune commits, so
        win, pool, ver = mem.snapshot()       # every result marked frozen (in one freeze) has the same pool version
        src = job["source"]
        uw = usable([(F, "window") for F in win], job["tick"], job["epoch"])    # (query() checks again)
        up = usable([(F, "pool") for F in pool], job["tick"], job["epoch"])
        frames = (uw if src in ("both", "window") else []) + (up if src in ("both", "pool") else [])
        pinned = job["pinned"]
        meta, images, keep = query(job, self.rq, led, frames, self.cache, self.gcfg, self.qcfg, prev=job["prev"],
                                   pinned=pinned, focus=job["focus"])
        t1 = time.perf_counter()
        jpgs = dict(zip(images, _jpegs(list(images.values()), 82, self.dev)))
        t_enc = (time.perf_counter() - t1) * 1000
        cov = mem.coverage()
        tq = (time.perf_counter() - t0) * 1000
        self.lat["query"].append(tq)
        self.lat["encode"].append(t_enc)
        meta["timing"]["encode_ms"] = round(t_enc, 2)
        meta["timing"]["query_ms"] = round(tq, 2)
        meta.update(epoch=list(job["epoch"]), pool_ver=ver, source=src, frozen=frozen, pool_cov=cov,
                    window=len(win), pool=len(pool), empty=len(meta["refs"]) == 0,
                    empty_why=_empty_why(meta["refs"], src, pinned, len(uw), len(up), meta["visible_px"],
                                         meta["effective_px"]))
        thumbs = {F.keystr: F.thumb for F in keep["sel"] if F.thumb}
        res = {"qid": job["qid"], "epoch": job["epoch"], "meta": meta, "jpgs": jpgs, "thumbs": thumbs}
        with self.last_lock:
            # after a reset it belongs to the old world / rollout; launched before a clear, it shows the cleared memory
            if job["epoch"] == self.epoch and job["qid"] > self.clear_qid:
                self.last = {"meta": meta, "images": images, "keep": keep, "job_t": time.time()}
                self.sels[job["qid"]] = list(keep["sel"])               # (for 'pin': the one the page shows)
                for k in sorted(self.sels)[:-16]:
                    del self.sels[k]
        return res

    # ------------------------------------------------------------------ to the pages
    def _deliver(self, res):
        with self.q_lock:                                                        # the next query may start now
            self.q_busy = False
        if tuple(res["epoch"]) != self.epoch or res["qid"] <= self.clear_qid:   # (an old world / rollout, or the
            self.n["stale_dropped"] += 1                                         # cleared memory: see _query)
            return
        meta = res["meta"]
        self.prev = [r["key"] for r in meta["refs"]]         # ties go to these next time (less flicker)
        self.n["results"] += 1
        self.done_t.append(time.monotonic())
        meta["stats"] = self.stats()
        common = [(name, data) for name, data in res["jpgs"].items()]
        for c in self.app.clients:
            if not c.dbg_on:
                continue
            parts = list(common)
            for key, data in res["thumbs"].items():
                if key not in c.dbg_thumbs:
                    parts.append(("thumb:" + key, data))
                    c.dbg_thumbs.add(key)
            hdr = {"s": "dbg", "q": res["qid"], "meta": meta, "parts": [[n, len(d)] for n, d in parts]}
            c.dbg_sent = time.monotonic()
            c.post_frame("dbg", hdr, b"".join(d for _, d in parts))

    def on_ack(self, c, m):
        q = m.get("f")
        t = self.launch_t.get(q) if isinstance(q, int) else None
        if t is not None:
            self.lat["e2e"].append((time.monotonic() - t) * 1000)

    def stats(self):
        now = time.monotonic()
        rate = sum(1 for t in self.done_t if now - t < 5.0) / 5.0
        ms = {k: _mp95(v) for k, v in self.lat.items()}
        ms["main_jpeg_wait"] = _mp95(_ENC.waits)              # the main loop's frame encodes that found it busy
        return {"debug_hz": round(rate, 2), "target_hz": self.hz, "ms": ms,
                "counts": {**self.n, "main_jpegs": _ENC.n_main, "main_jpeg_waits": _ENC.n_waited},
                "main_tick_hz": self.app.last_tick_hz, "config": self.config()}

    def status(self):
        """A light status for pages with the panel open (once a second, also when no query runs).  The event-loop
        thread: never waits for the memory's lock (the pool statistics are the ones the workers published)."""
        cov = self.mem.coverage(nowait=True)
        return {"t": "ref_status", "epoch": list(self.epoch), "pool_cov": cov, "stats": self.stats(),
                "source": self.source, "frozen": self.mem.frozen, "pinned": self.pinned is not None,
                "pool_mode": self.mcfg.mode, "live": self.app.phase == "live"}

    # ------------------------------------------------------------------ controls
    def control(self, c, m):
        """A page's control message (the event-loop thread: nothing here waits for the memory's lock)."""
        op = m.get("op")
        if op == "panel":
            c.dbg_on = bool(m.get("on"))
            c.dbg_thumbs = set()
            c.inflight["dbg"] = 0
            if c.dbg_on:
                c.post(self.status())
        elif op == "source" and m.get("v") in SOURCES:
            self.source = m["v"]
        elif op == "freeze":
            self.mem.frozen = bool(m.get("on"))
        elif op == "clear":
            self.pinned, self.prev = None, []
            # every query launched so far saw the old memory (none starts until the clear is done): pin / save / the
            # pages never get them
            with self.last_lock:
                self.last, self.clear_qid, self.sels = None, self.qid, {}
            self.clearing = threading.Event()
            threading.Thread(target=self._clear, args=(self.mem, self.clearing), daemon=True).start()
            return                                            # (the status goes out once it is done)
        elif op == "forget_thumbs":                           # the page dropped these: send them again when needed
            if isinstance(m.get("keys"), list):
                c.dbg_thumbs.difference_update(str(k) for k in m["keys"])
            return
        elif op == "pin":
            if m.get("on"):
                with self.last_lock:          # the selection of the result the page shows ('q'); else the newest
                    sel = self.sels.get(m.get("q")) if isinstance(m.get("q"), int) else None
                    if sel is None:
                        sel = list(self.last["keep"]["sel"]) if self.last else []
                self.pinned = list(sel)
            else:
                self.pinned = None
        elif op == "focus":
            self.focus = str(m["key"]) if m.get("key") else None
        elif op == "pool_mode" and m.get("v") in ("optimize", "append_only"):
            self.mcfg.mode = m["v"]
        elif op == "hz":
            self.hz = min(30.0, max(0.5, float(m.get("v", self.hz))))
            self.next_launch = 0.0
        elif op == "full":                                    # (finding the frame takes the memory's lock)
            threading.Thread(target=self._send_full, args=(c, str(m.get("key", ""))), daemon=True).start()
        elif op == "save":
            threading.Thread(target=self._save, args=(c,), daemon=True).start()
            return
        self.app.broadcast_ref(self.status())

    def _to_loop(self, fn, *args):
        """fn(*args) on the event-loop thread (from a worker or a short thread: the pages' queues are the loop's)."""
        loop = self.loop
        if loop is not None:
            try:
                loop.call_soon_threadsafe(fn, *args)
            except RuntimeError:                              # the loop has closed (shutting down)
                pass

    def _clear(self, mem, done):
        """'clear memory', on a short thread: Memory.clear waits for the lock while a judge of the capture worker
        holds it.  It is one step under that lock; captures started before it are refused (their generation), and
        no query starts until it is done (on_tick waits for `done`)."""
        try:
            mem.clear()
            mem.coverage()                                    # publish the empty memory's statistics
        except Exception:
            traceback.print_exc()
        finally:
            done.set()
        self._to_loop(lambda: self.app.broadcast_ref(self.status()))

    def _find(self, key):
        win, pool, _ = self.mem.snapshot()
        for F in win + pool + (self.pinned or []):
            if F.keystr == key:
                return F
        with self.last_lock:
            for F in (self.last["keep"]["sel"] if self.last else []):
                if F.keystr == key:
                    return F
        return None

    def _send_full(self, c, key):
        """The full-size original of a reference (a short thread)."""
        F = self._find(key)
        if F is not None and F.rgb_jpeg:
            self._to_loop(c.post_frame, "dbgfull", {"s": "dbgfull", "key": key, "W": F.Wr, "H": F.Hr}, F.rgb_jpeg)

    def _save(self, c):
        """Everything of the last query into runs/<world>/refdebug/<time>-q<id>/: the target proxy, the selected
        originals, each warp (PNG with alpha = valid), the composite, mask, source map and meta.json."""
        from PIL import Image
        with self.last_lock:
            last = self.last
        if last is None:
            self._to_loop(c.post, {"t": "ref_saved", "ok": False, "why": "no query result yet"})
            return
        try:
            meta, images, keep = last["meta"], last["images"], last["keep"]
            app = self.app
            name = app.dir.name if app.dir else "world"
            d = Path(app.a.runs) / name / "refdebug" / f"{time.strftime('%Y%m%d-%H%M%S')}-q{meta['qid']}"
            d.mkdir(parents=True, exist_ok=True)
            Hg, Wg = keep["Hg"], keep["Wg"]
            np_img = lambda t: t.permute(1, 2, 0).contiguous().cpu().numpy()
            Image.fromarray(np_img(images["target"])).save(d / "target_proxy.png")
            full = torch.zeros(Hg * Wg, dtype=torch.bool, device=keep["pix"].device)
            full[keep["pix"][keep["any_valid"]]] = True
            alpha = (full.reshape(Hg, Wg).cpu().numpy() * 255).astype(np.uint8)
            comp = np_img(images["composite"])
            Image.fromarray(np.dstack([comp, alpha])).save(d / "composite.png")
            Image.fromarray(np_img(images["mask"])).save(d / "valid_mask.png")
            Image.fromarray(np_img(images["sources"])).save(d / "source_map.png")
            for s_i, (F, vm) in enumerate(zip(keep["sel"], keep["valid"])):
                m = torch.zeros(Hg * Wg, dtype=torch.bool, device=vm.device)
                m[keep["pix"][vm]] = True
                a = (m.reshape(Hg, Wg).cpu().numpy() * 255).astype(np.uint8)
                Image.fromarray(np.dstack([np_img(images[f"warp{s_i}"]), a])).save(d / f"warp_{s_i}_{F.keystr}.png")
                (d / f"original_{s_i}_{F.keystr}.jpg").write_bytes(F.rgb_jpeg)
            legend = [{"slot": i, "key": r["key"], "color": r["color"]} for i, r in enumerate(meta["refs"])]
            (d / "meta.json").write_text(json.dumps({**meta, "legend": legend, "saved": time.strftime("%F %T")},
                                                    indent=1, default=str))
            self._to_loop(c.post, {"t": "ref_saved", "ok": True, "dir": str(d), "qid": meta["qid"]})
            print(f"[refdebug] saved q{meta['qid']} -> {d}", flush=True)
        except Exception as e:
            traceback.print_exc()
            self._to_loop(c.post, {"t": "ref_saved", "ok": False, "why": f"{type(e).__name__}: {e}"})

    def close(self):
        self.alive = False
        try:
            self.cap_q.put_nowait(None)
        except queue.Full:
            pass
        self.q_ev.set()


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False
