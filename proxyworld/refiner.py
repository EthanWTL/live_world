"""Refiner slot: where the video model plugs in (not real-time yet).

Every tick the server calls push(idx, proxy, cam) with the proxy render (GPU tensors:
rgb/depth/seg/normal) and camera, then streams what pop(now_idx) returns as a second
"refined" stream.  Any latency and any chunking is allowed; refined frames are released
at a constant delay so playback stays smooth, and the client shows the lag.

A video model is plugged in as a function  fn(chunk, cams) -> rgb uint8 [T',H,W,3]
where chunk = {"rgb": [T,H,W,3] uint8, "depth": [T,H,W], "seg": [T,H,W], "normal": [T,H,W,3]}
(stacked, still on the GPU) and cams = list of {"K", "c2w", "pose", "t"}.  Select it with
    --refiner some.module:fn            (optionally  some.module:fn:chunk:stride)
It runs on a worker thread, so a slow model never stalls input/render; if it falls
behind, whole chunks are dropped (counted in stats).
"""
from __future__ import annotations

import importlib
import queue
import threading
import time

import torch


class Refiner:
    name = "none"
    dropped = 0
    lag = 0

    def push(self, idx: int, proxy: dict, cam: dict):
        pass

    def pop(self, now_idx: int) -> list:
        """[(frame, rgb uint8 tensor [H,W,3] or JPEG bytes)] to show now."""
        return []

    def hold(self) -> bool | str:
        """Truthy while the world must wait for the refiner (no logic tick, no frame pushed):
        'wait' keeps the player's input for later, 'pause' drops it."""
        return False

    async def gate(self, max_s: float) -> float:
        """Awaited before every tick; may delay the tick by up to max_s (the app shifts its clock by the
        returned seconds) so the world keeps exactly the refiner's pace instead of losing whole ticks."""
        return 0.0

    def world_live(self):
        """A world started or restarted."""

    def stop(self):
        """The world stopped (a new build, a failure)."""

    def status(self) -> dict:
        return {}

    async def astart(self):
        pass

    def close(self):
        pass


class ChunkRefiner(Refiner):
    def __init__(self, fn, chunk=16, stride=2, max_pending=2, name="chunk"):
        self.fn, self.chunk, self.stride, self.name = fn, chunk, stride, name
        self.buf, self.cams, self.idxs = [], [], []
        self.inq: queue.Queue = queue.Queue(maxsize=max_pending)
        self.outq: queue.Queue = queue.Queue()
        self.ready = []           # (idx, frame) waiting for release
        self.lag = None           # frames between source and release, set by the first result
        self.dropped = 0
        self.th = threading.Thread(target=self._work, daemon=True)
        self.th.start()

    def push(self, idx, proxy, cam):
        if idx % self.stride:
            return
        self.buf.append({k: v.clone() for k, v in proxy.items()})
        self.cams.append(cam)
        self.idxs.append(idx)
        if len(self.buf) >= self.chunk:
            job = ({k: torch.stack([b[k] for b in self.buf]) for k in self.buf[0]}, self.cams, self.idxs)
            self.buf, self.cams, self.idxs = [], [], []
            try:
                self.inq.put_nowait(job)
            except queue.Full:
                self.dropped += 1

    def _work(self):
        while True:
            job = self.inq.get()
            if job is None:
                return
            chunk, cams, idxs = job
            try:
                frames = self.fn(chunk, cams)
            except Exception as e:  # keep the live loop alive whatever the model does
                print(f"[refiner {self.name}] error: {type(e).__name__}: {e}")
                continue
            n = len(frames)
            for j in range(n):    # if the model returns a different count, spread over the chunk
                self.outq.put((idxs[min(len(idxs) - 1, j * len(idxs) // n)], frames[j]))

    def pop(self, now_idx):
        while True:
            try:
                self.ready.append(self.outq.get_nowait())
            except queue.Empty:
                break
        if not self.ready:
            return []
        first = self.ready[0][0]
        if self.lag is None or now_idx - first > self.lag + 2 * self.stride * self.chunk:
            self.lag = now_idx - first          # (re)sync the delay when results arrive late
        out = []
        while self.ready and self.ready[0][0] + self.lag <= now_idx:
            out.append(self.ready.pop(0))
        return out[-1:]                         # at most one per tick; older ones are skipped

    def close(self):
        self.inq.put(None)


def echo(delay=1.0):
    """Stand-in for a video model: waits `delay` s per chunk and returns the proxy with depth fog."""
    def fn(chunk, cams):
        time.sleep(delay)
        rgb = chunk["rgb"].float()
        fog = (chunk["depth"] / 12.0).clamp(0, 0.6)[..., None]
        fog = torch.where(chunk["depth"][..., None] > 0, fog, torch.zeros_like(fog))
        return (rgb * (1 - fog) + 200.0 * fog).to(torch.uint8)
    return fn


def make(spec: str | None, app=None) -> Refiner:
    """'none' | 'eden[@socket]' | 'echo[:chunk[:delay]]' | 'module:function[:chunk[:stride]]'"""
    if not spec or spec == "none":
        return Refiner()
    if spec == "eden" or spec.startswith("eden@"):
        from .eden_refiner import EdenRefiner      # EdenLive 5B in its own process/env (eden_worker.py)
        return EdenRefiner(app, spec)
    parts = spec.split(":")
    if parts[0] == "echo":
        chunk = int(parts[1]) if len(parts) > 1 else 16
        delay = float(parts[2]) if len(parts) > 2 else 1.0
        return ChunkRefiner(echo(delay), chunk=chunk, stride=2, name=spec)
    fn = getattr(importlib.import_module(parts[0]), parts[1])
    chunk = int(parts[2]) if len(parts) > 2 else 16
    stride = int(parts[3]) if len(parts) > 3 else 2
    return ChunkRefiner(fn, chunk=chunk, stride=stride, name=spec)
