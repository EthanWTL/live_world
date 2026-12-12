"""EdenLive worker: the realistic-video refiner process (edenlive env, one GPU, one app).

Started by `python -m proxyworld.app --refiner eden` (or by hand, then `--refiner eden@SOCK`):
  CUDA_VISIBLE_DEVICES=1 .../envs/edenlive/bin/python -m proxyworld.eden_worker --sock /tmp/proxyworld-$USER/eden.sock

Protocol (Unix socket, private to the user): every message is
  [u32 len][JSON header][u32 len][binary payload]
app -> worker
  start  {rid, prompt, caption, seed, h, w, given}  + coarse proxy frame, raw RGB  -> FLUX c2f cover + new rollout
                                             (given: the payload is the cover itself, e.g. the concept picture)
  chunk  {rid, k, n, h, w}                   + n proxy frames, raw RGB      -> 9 / 12 frames
  prompt {rid, text}                                                        -> new prompt, history kept
  stop   {rid}
worker -> app
  hello  {state, load_s, warm_s, gpu, mem_gib, steady}   steady = warm-up medians at a full KV window
  ready  {rid, cover_s, start_s, cached}     + cover JPEG
  frames {rid, k, sizes, timing}             + JPEGs back to back     (as soon as the frames exist;
                                               timing.free_at = when the model will be free, perf_counter s)
  done   {rid, k, timing}                    the KV-cache update after it is done: the model is free again
  error  {rid, k?, error}
All GPU work runs on one thread in arrival order; chunks of a replaced rollout are dropped.
"""
from __future__ import annotations

import argparse
import asyncio
import gc
import hashlib
import json
import os
import queue
import struct
import sys
import threading
import time
import traceback

import numpy as np


REHEARSAL_PROMPT = (
    "Cinematic photorealism. A quiet grey room with plaster walls, a wooden table, two chairs, a shelf with jars, a "
    "window with soft daylight and a doorway to a corridor. Warm light mixes with cool daylight; dust drifts slowly "
    "in the air while the room stays calm and still. The camera moves slowly through the room, revealing its layout. "
    "Keep the layout and identities of objects; no text, and no people or creatures that are not part of this world.")


def quiet_gc():
    """torch.compile leaves millions of Python objects; a full collection over them stalls the model thread for
    ~0.25 s (a late chunk). Freeze what exists now so later collections only scan new objects; log slow ones."""
    gc.collect()
    gc.freeze()
    if not getattr(quiet_gc, "hooked", False):
        quiet_gc.hooked, t = True, [0.0]

        def cb(phase, info):
            if phase == "start":
                t[0] = time.perf_counter()
            elif (ms := (time.perf_counter() - t[0]) * 1000) > 20:
                print(f"[eden-worker] slow gc: generation {info['generation']}, {ms:.0f} ms, "
                      f"{info['collected']} collected", flush=True)
        gc.callbacks.append(cb)


def pack(hdr: dict, data: bytes = b"") -> bytes:
    h = json.dumps(hdr).encode()
    return struct.pack("<I", len(h)) + h + struct.pack("<I", len(data)) + data


async def read_msg(reader: asyncio.StreamReader):
    n = struct.unpack("<I", await reader.readexactly(4))[0]
    hdr = json.loads(await reader.readexactly(n))
    m = struct.unpack("<I", await reader.readexactly(4))[0]
    return hdr, (await reader.readexactly(m) if m else b"")


def jpeg(img: np.ndarray, q: int = 90) -> bytes:
    import cv2
    ok, buf = cv2.imencode(".jpg", img[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, q])
    return buf.tobytes()


class Worker:
    def __init__(self, a):
        from .eden_core import EdenCore
        import torch
        t = time.perf_counter()
        self.core = EdenCore(flux=not a.no_flux, jpeg_quality=a.jpeg)
        self.load_s = round(time.perf_counter() - t, 1)
        self.gpu = torch.cuda.get_device_name()
        self.covers: dict[str, np.ndarray] = {}
        self.rid = -1
        self.jobs: queue.Queue = queue.Queue()
        self.out: asyncio.Queue | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.steady: dict = {}
        self.fin_ms = 100.0                                    # last KV-cache update time: predicts free_at
        self.warm_s = self.warmup(a.warm_chunks, a.proxy_size)
        self.mem = round(torch.cuda.memory_reserved() / 2**30, 1)
        quiet_gc()
        print(f"[eden-worker] ready: load {self.load_s} s, warm-up {self.warm_s} s, {self.gpu}, "
              f"{self.mem} GiB reserved", flush=True)

    def warmup(self, chunks: int, proxy_size: tuple[int, int]) -> float:
        """Run every shape once (torch.compile, cuDNN autotune) so the first real chunk is fast.
        Rollout 0 compiles, rollout 1 measures the steady pace, rollout 2 rehearses a real world start (full FLUX cover,
        new long prompt): without it the first real rollout stalls once for 0.1-0.26 s around chunks 3-4."""
        t = time.perf_counter()
        from .eden_core import H, W, cond_frames
        gray = np.full((H, W, 3), 128, np.uint8)
        # DINO compiles for its input shape. Use the app's proxy resolution even when the cover is full size.
        w, h = proxy_size
        rng = np.random.default_rng(0)
        if self.core.flux is not None:
            self.core.make_cover(gray, "A forward-facing camera looks into an empty room.", steps=4)
        prompts = ["An empty room.", "An empty room.", REHEARSAL_PROMPT]
        for rep in range(3):
            if rep == 2 and self.core.flux is not None:
                self.core.make_cover(gray, "A forward-facing camera looks across a plain grey room with a doorway.")
            self.core.start(prompts[rep], gray)
            rows_rep = []
            for k in range(chunks if rep < 2 else 8):
                frames = rng.integers(0, 255, (len(cond_frames(k)), h, w, 3), dtype=np.uint8)
                _, tm = self.core.step(self.core.pinned(frames))
                rows_rep.append(tm)
                print(f"[eden-worker] warm-up {rep}.{k}: frames {tm['frames_ms']} ms, chunk {tm['wall_ms']} ms",
                      flush=True)
            if rep == 1:
                rows = rows_rep
        full = [r for r in rows if r["k"] >= 6] or rows[-1:]       # KV window (12 + 6 sink latents) is full from k=6
        self.fin_ms = rows[-1]["finalize_ms"]
        self.steady = {key: round(float(np.median([r[key] for r in full])), 1) for key in ("frames_ms", "wall_ms")}
        self.core.cache = None
        return round(time.perf_counter() - t, 1)

    # ------------------------------------------------------------------ model thread
    def model_thread(self):
        while True:
            hdr, data, t_in = self.jobs.get()
            t = hdr.get("t")
            rid = hdr.get("rid", -1)
            try:
                if t == "start":
                    self.rid = rid
                    self.do_start(hdr, data)
                elif rid != self.rid:
                    continue                                   # belongs to a replaced rollout
                elif t == "chunk":
                    self.do_chunk(hdr, data, t_in)
                elif t == "prompt":
                    s = self.core.set_prompt(hdr["text"])
                    self.send({"t": "prompt_ok", "rid": rid, "s": round(s, 3)})
                elif t == "stop":
                    self.core.cache = None
            except Exception as e:
                traceback.print_exc()
                self.send({"t": "error", "rid": rid, "k": hdr.get("k"), "error": f"{type(e).__name__}: {e}"})

    def do_start(self, hdr, data):
        coarse = np.frombuffer(data, np.uint8).reshape(hdr["h"], hdr["w"], 3)
        caption, seed = hdr.get("caption") or "", int(hdr.get("seed", 12345))
        key = hashlib.sha1(data + caption.encode() + str(seed).encode()).hexdigest()
        t = time.perf_counter()
        cached = key in self.covers
        if hdr.get("given"):
            cover, cached = self.core.fit(coarse), False      # the app sent the first frame itself: no FLUX
        elif cached:
            cover = self.covers[key]
        elif caption and self.core.flux is not None:
            cover, _ = self.core.make_cover(coarse, caption, seed=seed)
        else:
            cover = self.core.fit(coarse)                      # no caption: start from the proxy itself
        self.covers = {key: cover, **{k: v for k, v in list(self.covers.items())[:7]}}
        cover_s = time.perf_counter() - t
        start_s = self.core.start(hdr["prompt"], cover)
        quiet_gc()                                             # FLUX + UMT5 made new garbage; freeze before chunks
        print(f"[eden-worker] rollout {hdr['rid']}: cover {cover_s:.2f} s{' (cached)' if cached else ''}, "
              f"start {start_s:.2f} s", flush=True)
        self.send({"t": "ready", "rid": hdr["rid"], "cover_s": round(cover_s, 2), "start_s": round(start_s, 2),
                   "cached": cached}, jpeg(cover))

    def do_chunk(self, hdr, frames, t_in):
        if hdr["k"] != self.core.k:
            raise RuntimeError(f"chunk {hdr['k']} arrived, expected {self.core.k}")
        queued = round((time.perf_counter() - t_in) * 1000, 1)

        def emit(jpgs, tm):                                    # frames first, the KV-cache update after
            tm["queued_ms"] = queued
            tm["free_at"] = time.perf_counter() + self.fin_ms / 1000   # CLOCK_MONOTONIC: same clock in the app
            self.send({"t": "frames", "rid": hdr["rid"], "k": hdr["k"], "sizes": [len(j) for j in jpgs],
                       "timing": tm}, b"".join(jpgs))
        _, tm = self.core.step(frames, emit=emit)
        self.fin_ms = tm["finalize_ms"]
        tm["queued_ms"] = queued
        k = hdr["k"]
        slow = bool(self.steady.get("wall_ms")) and tm["wall_ms"] > 1.15 * self.steady["wall_ms"]
        if k < 12 or k % 40 == 0 or slow:
            print(f"[eden-worker] chunk {k}: queued {queued} ms, frames {tm['frames_ms']} ms, chunk {tm['wall_ms']} ms "
                  f"(dino {tm['dino_ms']}, generate {tm['generate_ms']}, jpeg {tm['jpeg_ms']}, "
                  f"kv {tm['finalize_ms']}){' SLOW' if slow else ''}", flush=True)
        self.send({"t": "done", "rid": hdr["rid"], "k": hdr["k"], "timing": tm})

    def send(self, hdr, data=b""):
        if self.loop and self.out:
            self.loop.call_soon_threadsafe(self.out.put_nowait, pack(hdr, data))

    # ------------------------------------------------------------------ socket
    async def serve(self, sock: str, parent: int | None):
        self.loop = asyncio.get_running_loop()
        threading.Thread(target=self.model_thread, daemon=True).start()
        current: list[asyncio.StreamWriter] = []

        async def handle(reader, writer):
            for w in current:                                  # one app at a time: the newest wins
                w.close()
            current[:] = [writer]
            self.out = asyncio.Queue()
            out = self.out

            async def pump():
                while True:
                    writer.write(await out.get())
                    await writer.drain()
            pump_task = asyncio.create_task(pump())
            out.put_nowait(pack({"t": "hello", "state": "ready", "flux": self.core.flux is not None,
                                 "load_s": self.load_s, "warm_s": self.warm_s,
                                 "gpu": self.gpu, "mem_gib": self.mem, "steady": self.steady}))
            print("[eden-worker] app connected", flush=True)
            try:
                while True:
                    hdr, data = await read_msg(reader)
                    t_in = time.perf_counter()
                    if hdr.get("t") == "chunk":                # page-locked copy here, while the GPU is busy
                        data = self.core.pinned(np.frombuffer(data, np.uint8).reshape(hdr["n"], hdr["h"], hdr["w"], 3))
                    self.jobs.put((hdr, data, t_in))
            except (asyncio.IncompleteReadError, ConnectionError):
                pass
            finally:
                pump_task.cancel()
                self.rid = -1                                  # drop whatever is still queued
                print("[eden-worker] app disconnected", flush=True)

        os.makedirs(os.path.dirname(sock), mode=0o700, exist_ok=True)
        os.chmod(os.path.dirname(sock), 0o700)
        if os.path.exists(sock):
            os.unlink(sock)
        server = await asyncio.start_unix_server(handle, path=sock, limit=2 ** 26)
        os.chmod(sock, 0o600)
        print(f"[eden-worker] listening on {sock}", flush=True)
        async with server:
            while True:
                await asyncio.sleep(2)
                if parent and not _alive(parent):
                    print("[eden-worker] parent exited; stopping", flush=True)
                    os._exit(0)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sock", required=True)
    ap.add_argument("--parent", type=int, default=None, help="exit when this process exits")
    ap.add_argument("--jpeg", type=int, default=88)
    ap.add_argument("--proxy-size", type=int, nargs=2, default=(1280, 704), metavar=("WIDTH", "HEIGHT"),
                    help="conditioning frame size for warm-up")
    ap.add_argument("--warm-chunks", type=int, default=10, help="chunks per warm-up rollout (>= 7 for steady timings)")
    ap.add_argument("--no-flux", action="store_true", help="skip the FLUX first frame (the proxy frame is the cover)")
    a = ap.parse_args()
    w = Worker(a)
    asyncio.run(w.serve(a.sock, a.parent))


if __name__ == "__main__":
    sys.exit(main())
