"""App side of the EdenLive refiner (runs inside proxyworld.app; the model itself is proxyworld.eden_worker).

  --refiner eden            spawn the worker on the app's own GPU (EDEN_GPU=<physical index> for another) and
                            connect to it
  --refiner eden@SOCK       connect to a worker that is already running

Frame rhythm (24 fps; one app tick = one video frame v):
  * a rollout starts when a world goes live: the LLM writes the look from the current frame (look.py), the worker
    makes the FLUX cover and resets the model; the world is paused meanwhile. A world that has a concept picture
    (concept.py) and starts at its start pose gets that picture as the cover instead (no FLUX)
  * every tick the logic runs and the proxy is rendered; frames with v % 4 == 0 condition the model (one per latent
    frame: v = 0,4,8 | 12,16,20 | ...)
  * when a chunk's last conditioning frame is rendered (v = 8, 20, 32, ...) its 3 frames go to the worker; it returns
    the chunk's 9 / 12 JPEGs (~0.41 s) and then spends ~0.1 s on the KV-cache update the next chunk needs
  * just-in-time gate: at the tick that sends chunk k, if the model is still busy with chunk k-1, the tick waits
    until the model is about to be free (the worker's prediction minus LEAD_MS). The world thus runs at exactly the
    model's pace (sub-tick waits; the app shifts its clock) and chunk k never waits in a queue
  * playout: every refined frame is shown a constant `delay` ticks after its proxy frame, SPAN (a chunk spans 12
    frames) + ceil((frames_ms + MARGIN_MS) / tick) + JITTER. A late chunk lengthens the delay (frames are never
    rushed); when chunks keep arriving with spare ticks the delay shrinks again, one skipped frame per chunk
  * a model a whole chunk behind (a hiccup) makes the world wait whole ticks ('wait', the playout goes on); with no
    page connected the world pauses ('pause') and the playout clock skips the paused ticks
"""
from __future__ import annotations

import asyncio
import collections
import hashlib
import json
import math
import os
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path

from .refiner import Refiner

HERE = Path(__file__).resolve().parent
FPS = 24
MAX_OUT = 2          # chunks the model has not finished before the world waits whole ticks
SPAN = 11            # ticks from a chunk's first frame to its last conditioning frame
MARGIN_MS = 40       # transfer + app loop, on top of the worker's frames_ms
JITTER = 1           # spare ticks of playout delay
LEAD_MS = 20         # a chunk leaves this long before the model is predicted free (render + transfer)


def last_of(k: int) -> int:
    """Last video frame of chunk k (its 3rd conditioning frame)."""
    return 8 if k == 0 else 12 * k + 8


def pack(hdr: dict, data: bytes = b"") -> bytes:
    h = json.dumps(hdr).encode()
    return struct.pack("<I", len(h)) + h + struct.pack("<I", len(data)) + data



def _app_gpu(device) -> str:
    """The physical GPU the app renders on (--device cuda:N, of CUDA_VISIBLE_DEVICES if set): the worker shares it."""
    i = int(device.split(":")[1]) if device and device.startswith("cuda:") else 0
    vis = [v.strip() for v in os.environ.get("CUDA_VISIBLE_DEVICES", "").split(",") if v.strip()]
    return vis[i] if i < len(vis) else str(i)


class EdenRefiner(Refiner):
    name = "eden"

    def __init__(self, app, spec: str):
        self.app = app
        user = os.environ.get("USER", "user")
        self.spawn = "@" not in spec
        self.sock = spec.split("@", 1)[1] if not self.spawn else f"/tmp/proxyworld-{user}/eden-{app.a.port}.sock"
        self.gpu = os.environ.get("EDEN_GPU") or _app_gpu(app.a.device)
        self.proc = None
        self.writer = None
        self.state, self.detail = "starting", ""
        self.worker = {}
        self.looks: dict[str, dict] = {}
        self.look = None
        self.rid = 0
        self.want = False            # a live world wants a rollout
        self.ready_fut: asyncio.Future | None = None
        self.timings = collections.deque(maxlen=48)
        self.dropped = 0
        self.steady: dict = {}       # the worker's warm-up medians (frames_ms, wall_ms) at a full KV window
        self.arrived: asyncio.Event | None = None
        self._new_rollout()

    def _new_rollout(self):
        self.v = 0                   # next video frame to push
        self.cond = []               # conditioning frames of the open chunk
        self.sent = self.recv = self.done = 0     # chunks sent / frames back / finished by the model
        self.vtick: dict[int, int] = {}           # video frame -> app tick it was rendered at (until played)
        self.t_sent: dict[int, float] = {}
        self.free_at: dict[int, float] = {}       # chunk -> when the worker predicts the model is free again
        self.part: dict[int, dict] = {}           # chunk -> timing so far
        self.play = collections.deque()
        self.delay = None            # playout delay in ticks, set by the first chunk
        self.hold_ticks = 0
        self.waiting = False
        self.paused = 0
        self.gate_s = 0.0
        self.slack = collections.deque(maxlen=4)  # spare ticks of the last chunks when their frames arrived
        self.skip = self.skipped = 0
        self.lag = 0

    # ------------------------------------------------------------------ worker process + socket
    async def astart(self):
        asyncio.create_task(self._connect())

    async def _connect(self):
        if self.spawn:
            env = {k: v for k, v in os.environ.items() if not any(s in k.upper() for s in ("KEY", "TOKEN", "SECRET"))}
            env["CUDA_VISIBLE_DEVICES"] = self.gpu
            log_path = Path(self.app.a.runs) / "eden_worker.log"
            cmd = [os.environ.get("EDEN_PY") or sys.executable, "-m", "proxyworld.eden_worker",
                   "--sock", self.sock, "--parent", str(os.getpid()),
                   "--proxy-size", str(self.app.W), str(self.app.H)]
            if self.app.a.no_flux:
                cmd.append("--no-flux")
            try:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with log_path.open("a") as log:
                    self.proc = subprocess.Popen(cmd, cwd=str(HERE.parent), env=env, stdout=log,
                                                 stderr=subprocess.STDOUT, start_new_session=True)
            except OSError as e:
                self._set("error", f"cannot start EdenLive: {e}. Check EDEN_PY and --runs.")
                return
            self._set("loading", f"loading the video model on GPU {self.gpu} (log: {log_path})")
        t0 = time.time()
        while True:
            if self.proc and self.proc.poll() is not None:
                self._set("error", f"the worker exited ({self.proc.returncode}). See {log_path}")
                return
            try:
                reader, self.writer = await asyncio.open_unix_connection(self.sock, limit=2 ** 26)
                break
            except (FileNotFoundError, ConnectionRefusedError):
                self.detail = f"loading the video model on GPU {self.gpu} ({time.time() - t0:.0f} s)"
                await asyncio.sleep(1.0)
        try:
            while True:
                n = struct.unpack("<I", await reader.readexactly(4))[0]
                hdr = json.loads(await reader.readexactly(n))
                m = struct.unpack("<I", await reader.readexactly(4))[0]
                self._on_msg(hdr, await reader.readexactly(m) if m else b"")
        except (asyncio.IncompleteReadError, ConnectionError) as e:
            self.writer = None
            self._set("error", f"lost the worker: {e!r}")

    def _send(self, hdr, data=b""):
        if self.writer is not None:
            self.writer.write(pack(hdr, data))

    def _set(self, state, detail=""):
        self.state, self.detail = state, detail
        print(f"[eden] {state}" + (f": {detail}" if detail else ""), flush=True)
        self.app.broadcast({"t": "refiner", **self.status()})

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    # ------------------------------------------------------------------ messages from the worker
    def _on_msg(self, hdr, data):
        t = hdr.get("t")
        if t == "hello":
            self.worker = hdr
            self.steady = hdr.get("steady") or {}
            per = f" · {self.steady['wall_ms']:.0f} ms per 12 frames" if self.steady.get("wall_ms") else ""
            self._set("idle", f"{hdr.get('gpu')} · load {hdr.get('load_s')} s · warm-up {hdr.get('warm_s')} s{per}")
        elif t == "ready":
            if hdr["rid"] == self.rid and self.ready_fut and not self.ready_fut.done():
                self.ready_fut.set_result(hdr)
            for c in self.app.clients:
                c.post_frame("cover", {"s": "cover", "f": -1, "rid": hdr["rid"]}, data)
        elif t in ("frames", "done"):
            if hdr["rid"] != self.rid:
                return
            k, tm = hdr["k"], hdr["timing"]
            if t == "frames":
                tm["rtt_ms"] = round((time.perf_counter() - self.t_sent.pop(k, time.perf_counter())) * 1000, 1)
                if "free_at" in tm:
                    self.free_at[k] = tm.pop("free_at")
                self.part[k] = tm
                self.recv += 1
                first = 0 if k == 0 else 12 * k - 3
                off = 0
                for i, size in enumerate(hdr["sizes"]):
                    self.play.append((first + i, data[off:off + size]))
                    off += size
                if self.delay is None:
                    took = self.app.idx - self.vtick.get(last_of(k), self.app.idx)     # ticks this chunk took
                    fm = self.steady.get("frames_ms")
                    need = math.ceil((fm + MARGIN_MS) * FPS / 1000) if fm else took + 1
                    self.delay = SPAN + max(need, took) + JITTER
                    print(f"[eden] playout delay {self.delay} ticks ({self.delay * 1000 // FPS} ms)", flush=True)
                elif first in self.vtick:
                    self.slack.append(self.vtick[first] + self.delay - self.app.idx)
                    if len(self.slack) == self.slack.maxlen and min(self.slack) >= JITTER + 2:
                        self.delay -= 1               # chunks keep arriving early: show frames one tick sooner
                        self.skip += 1                # (pop skips one frame to get there)
                        self.slack = collections.deque((x - 1 for x in self.slack), maxlen=self.slack.maxlen)
            else:
                self.timings.append({**self.part.pop(k, {}), **tm})
                self.done += 1
                self.free_at.pop(k, None)
            if self.arrived is not None:
                self.arrived.set()
        elif t == "error":
            print(f"[eden] worker error: {hdr}", flush=True)
            if hdr.get("rid") == self.rid:
                self._set("error", hdr.get("error", ""))
                if self.ready_fut and not self.ready_fut.done():
                    self.ready_fut.set_exception(RuntimeError(hdr.get("error")))

    # ------------------------------------------------------------------ hooks called by the app
    def world_live(self):
        """A world (re)started: the next tick begins a new rollout from the current frame."""
        self.stop()
        self.want = True

    def stop(self):
        if self.state in ("look", "cover", "running"):
            self._send({"t": "stop", "rid": self.rid})
            self._set("idle")
        self.want = False
        self.rid += 1
        self._new_rollout()

    def hold(self):
        """'pause' while a rollout is prepared or nobody watches, 'wait' while the model has MAX_OUT unfinished
        chunks (only after a hiccup: the gate keeps it at <= 1), else False."""
        if self.want and self.state in ("idle", "error") and self.writer is not None:
            self.want = False
            self.rid += 1
            self._new_rollout()
            self._set("look", "preparing the video prompt from the first frame")
            asyncio.create_task(self._prepare(self.rid))
        if self.state in ("look", "cover") or (self.state == "running" and not self.app.clients):
            if self.state == "running":
                self.paused += 1
            return "pause"                    # preparing, or nobody watching: generate nothing, keep the world still
        if self.paused:                       # resumed: frames rendered before the pause play as if no time passed
            self.vtick = {v: t + self.paused for v, t in self.vtick.items()}
            self.paused = 0
        if self.state == "running" and self.sent - self.done >= MAX_OUT:
            if not self.waiting:
                print(f"[eden] world waits: the model has not finished chunk {self.done} "
                      f"(sent {self.sent}, frames back {self.recv})", flush=True)
            self.waiting = True
            self.hold_ticks += 1
            return "wait"
        self.waiting = False
        return False

    async def gate(self, max_s):
        """At the tick that sends chunk k: if the model is still on chunk k-1, wait (at most max_s) until it is
        about to be free, so chunk k reaches it just in time (no idle model, no queued chunk)."""
        if (self.state != "running" or not self.app.clients or self.done >= self.sent
                or self.v != last_of(self.sent)):
            return 0.0
        if self.arrived is None:
            self.arrived = asyncio.Event()
        t0 = time.perf_counter()
        end, k, rid = t0 + max_s, self.sent - 1, self.rid
        while self.rid == rid and self.state == "running" and self.done <= k:
            fa = self.free_at.get(k)
            left = (end if fa is None else min(end, fa - LEAD_MS / 1000)) - time.perf_counter()
            if left <= 0:
                break
            self.arrived.clear()
            try:
                await asyncio.wait_for(self.arrived.wait(), left)
            except asyncio.TimeoutError:
                break
        waited = time.perf_counter() - t0
        self.gate_s += waited
        return waited

    async def _prepare(self, rid):
        from .look import write_look
        app = self.app
        try:
            rgb = app.frame_rgb()                           # exactly what the next pushed frame (v=0) shows
            jpg = app.jpeg(rgb)
            cover = app.concept_cover()                     # the concept picture as frame 0, or None: FLUX c2f
            cover_jpg = app.jpeg(cover) if cover is not None else None
            key = hashlib.sha1(rgb.tobytes() + (cover.tobytes() if cover is not None else b"")).hexdigest()
            # A packaged world can supply both inputs for offline playback. An edit or a
            # different starting view requires a new look for the updated scene.
            saved = app.dir / "video_prompt.txt" if app.dir and cover is not None and not app.edits else None
            prompt = saved.read_text().strip() if saved and saved.is_file() else ""
            look = ({"video_prompt": prompt, "caption": "", "model": "video_prompt.txt", "t": 0}
                    if prompt else self.looks.get(key))
            if look is None:
                look = await write_look(app.openai(), app.a.look_model or app.a.model, app.a.fallback, jpg,
                                        app.prompt, app.scene_text, effort=app.a.effort, concept_jpeg=cover_jpg)
                app.add_cost(look["cost_usd"])
                self.looks[key] = look
                if app.dir:
                    (app.dir / "look.json").write_text(json.dumps(look, indent=1))
            if rid != self.rid:
                return
            self.look = look
            src = "the concept picture" if cover is not None else (
                "FLUX c2f" if self.worker.get("flux", True) else "the proxy")
            self._set("cover", f"first frame ({src}) · look by {look['model']} in {look['t']} s")
            self.ready_fut = asyncio.get_running_loop().create_future()
            first = cover if cover is not None else rgb
            self._send({"t": "start", "rid": rid, "prompt": look["video_prompt"], "caption": look["caption"],
                        "seed": 12345, "h": first.shape[0], "w": first.shape[1], "given": cover is not None},
                       first.tobytes())
            ready = await asyncio.wait_for(self.ready_fut, 300)
            if rid != self.rid:
                return
            self.vtick[0] = app.idx - 1                     # frame 0 = the tick before the first pushed one
            self.cond = [rgb]
            self.v = 1
            self._set("running", f"cover: {src}, {ready['cover_s']} s{' (cached)' if ready.get('cached') else ''} · "
                                 f"reset {ready['start_s']} s")
        except Exception as e:
            if rid == self.rid:
                self._set("error", f"{type(e).__name__}: {e}")

    def push(self, idx, proxy, cam):
        if self.state != "running":
            return
        v = self.v
        self.vtick[v] = idx
        if v % 4 == 0:
            self.cond.append(self.app.renderer.colorize(proxy, "rgb").cpu().numpy())
        if v == last_of(self.sent):
            data = b"".join(f.tobytes() for f in self.cond)
            h, w = self.cond[0].shape[:2]
            self._send({"t": "chunk", "rid": self.rid, "k": self.sent, "n": len(self.cond), "h": h, "w": w}, data)
            self.t_sent[self.sent] = time.perf_counter()
            self.sent += 1
            self.cond = []
        self.v += 1

    def pop(self, now_idx):
        if not self.play or self.delay is None:
            return []
        if self.skip and len(self.play) > 1:          # the delay shrank by one tick: drop one frame
            v, _ = self.play.popleft()
            self.vtick.pop(v, None)
            self.skip -= 1
            self.skipped += 1
        v, jpg = self.play[0]
        vt = self.vtick.get(v, now_idx - self.delay)
        if now_idx < vt + self.delay:
            return []
        if now_idx - vt > self.delay:                 # late: the playout runs that much later from now on
            print(f"[eden] frame {v} late by {now_idx - vt - self.delay} ticks: playout delay {self.delay} -> "
                  f"{now_idx - vt} ticks", flush=True)
            self.delay = now_idx - vt
            self.slack.clear()
        self.play.popleft()
        self.vtick.pop(v, None)
        self.lag = now_idx - vt
        return [(v, jpg)]

    def status(self):
        st = {"state": self.state, "detail": self.detail, "rid": self.rid}
        if self.timings:
            last = list(self.timings)[-12:]
            med = {k: round(statistics.median(t[k] for t in last if k in t), 1)
                   for k in ("dino_ms", "gen_diffuse_ms", "gen_decode_ms", "jpeg_ms", "frames_ms", "finalize_ms",
                             "wall_ms", "rtt_ms", "queued_ms") if any(k in t for t in last)}
            st["chunk_ms"] = med
            st["model_fps"] = round(12 / (med["wall_ms"] / 1000), 1) if med.get("wall_ms") else None
        st.update({"sent": self.sent, "recv": self.recv, "done": self.done, "queue": len(self.play), "v": self.v,
                   "delay_ms": round(self.delay * 1000 / FPS) if self.delay else None,
                   "lag_ms": round(self.lag * 1000 / FPS), "hold_ticks": self.hold_ticks, "skipped": self.skipped,
                   "gate_ms": round(self.gate_s * 1000)})
        if self.steady:
            st["steady"] = self.steady
        if self.look:
            st["look"] = {k: self.look[k] for k in ("video_prompt", "caption", "model")}
        return st
