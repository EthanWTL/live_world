"""Reference memory, query: pick a complementary set of earlier pictures for the current view and warp them into it.

  target (one frozen instant: camera + every part where it is) ──► G-buffer at the reference resolution
     ──► recall: frames whose coverage signature shares cells with what the target sees: the best overlaps, then
         what adds cells those miss, so near-copies of one view do not fill the budget (coarse, per item too)
     ──► exact check: every recalled frame is warped (refgeo.warp_batch: the same part version then, the point moved
         with its part to the part's pose then, in front of the camera and inside the picture, its normal (turned with
         the part) faces that camera (cos > GeoCfg.face_cos), same surface id, z-depth agrees) -> which target pixels
         it can really give, and how well
     ──► greedy: each step takes the frame that adds the most still-uncovered weight (each visible object item has
         an equal share of weight on top of its pixels, so a small object is not averaged away by walls and floor);
         once the view total is met, or while nothing adds enough to it, the frame that adds the most to an object
         still below its target; stops when the view is covered (total and every object) or nothing adds enough or
         the guard is full; then drops references no target needs (the greedy's own tests in reverse) and tries to
         merge two into one; if that frees room under a full guard, the greedy goes on from there
     ──► composite: per pixel the best valid source, kept the same over a surface cell where it can (no averaging
         of different pictures), holes stay holes; plus per-reference warps, valid mask and source map.
Frames used are always finished and strictly earlier than the target (no copy of the target itself).
"""
from __future__ import annotations

import heapq
import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass

import numpy as np
import torch
import torch.nn.functional as Fn
from torchvision.io import decode_jpeg

from .camera import Pose
from .refgeo import GeoCfg, Ledger, Snap, boundary, cam_rows, fx_of, gbuffer, local_points, warp_batch
from .refmem import Frame

PALETTE = ((230, 25, 75), (60, 180, 75), (255, 225, 25), (0, 130, 200), (245, 130, 48), (145, 30, 180),
           (70, 240, 240), (240, 50, 230), (210, 245, 60), (250, 190, 212), (0, 128, 128), (170, 110, 40))


@dataclass
class QueryCfg:
    target_total: float = 0.95      # of the visible pixels
    target_item: float = 0.90       # of each visible object (with at least min_item_px pixels)
    max_refs: int = 8               # guard for the real-time budget; the count adapts below it (limit_hit: the set is
                                    # full while a target is missed and the greedy would still take another frame)
    recall: int = 24                # frames warped exactly: the recall_top best coarse overlaps, then one at a time
    recall_top: int = 12            # the one adding the most target pixels in cells none taken shows ...
    recall_per_item: int = 3        # ... plus the best few for each visible object
    max_check: int = 48
    min_item_px: int = 60           # effective pixels (reference resolution); objects in view with fewer (also none:
                                    # seen on id edges only) are listed as too small to judge
    item_weight: float = 1.0        # each judged object's extra share of the weight, relative to the whole view
    min_score: float = 0.1          # a pixel counts as covered by a frame if its quality score is at least this
    min_gain: float = 0.003         # of the total weight: what a reference must add to be taken for the view total
    min_item_gain: float = 0.03     # what it must add to an object still below target (or what that object still
                                    # lacks, if less): tried once the view total is met, or before that when nothing
                                    # adds min_gain.  The prune drops a reference only if no met target flips
                                    # without it and these two would not take it back
    stay_bonus: float = 0.05        # among the candidates that pass those, last query's references win near-ties


class GpuCache:
    """Frames' geometry on the GPU, bounded (least recently used out); the CPU copy is the frame itself.
    It lives in fixed slots of a few big tensors, so a batch of any size is one indexed gather per field.
    The capture worker puts each new frame in from the G-buffer it already has on the GPU (put(F, gpu=...));
    the query worker only gathers.  Copying a frame up from its CPU arrays is the fallback for a frame that was
    pushed out: in the running app that costs ~30 ms per frame (measured), a gather well under 1 ms.
    Two workers on two CUDA streams share the slots (and the query worker also writes: the fallback): every write
    and every gather first waits for each other stream's last write or gather (one event per stream), so no stream
    reads or overwrites a slot another stream has not finished with."""
    misses = 0                                           # fallback copies up from the CPU (all caches)

    def __init__(self, n_geo=128, n_rgb=24):
        self.n_geo, self.n_rgb = n_geo, n_rgb
        self.lock = threading.Lock()
        self.slot: OrderedDict = OrderedDict()           # frame key -> slot (LRU order)
        self.free = list(range(n_geo))
        self.T = None                                    # the slot tensors (made on first use)
        self.Wg = self.Hg = None
        self.used = {}                                   # CUDA stream -> event after its last write or gather
        self.rgb = OrderedDict()                         # decoded pictures (query worker only)

    def _after_others(self, st):
        """(Lock held.)  Stream st waits for every other stream's last write or gather."""
        for s, ev in self.used.items():
            if s != st.cuda_stream:
                st.wait_event(ev)

    def _used(self, st):
        ev = torch.cuda.Event()
        ev.record(st)
        self.used[st.cuda_stream] = ev

    def _alloc(self, F: Frame, dev, nparts):
        """(Re)make the slot tables: empty, sized for this resolution and at least nparts parts per frame."""
        if self.T is not None and dev.type == "cuda":
            torch.cuda.synchronize(dev)                  # nothing may still read the old tables (rare: first use)
        n, P = F.Wg * F.Hg, max(256, 2 * nparts)
        f32 = dict(dtype=torch.float32, device=dev)
        self.T = {"depth": torch.zeros((self.n_geo, n), **f32),
                  "sid": torch.full((self.n_geo, n), -1, dtype=torch.int32, device=dev),
                  "cos": torch.zeros((self.n_geo, n), **f32),
                  "uids": torch.full((self.n_geo, P), torch.iinfo(torch.long).max, dtype=torch.long, device=dev),
                  "poses": torch.zeros((self.n_geo, P, 4), **f32),
                  "cam": torch.zeros((self.n_geo, 16), **f32)}      # o(3) R(9) fx_g fx_r Wr Hr
        self.Wg, self.Hg = F.Wg, F.Hg
        self.slot.clear()
        self.free = list(range(self.n_geo))

    def put(self, F: Frame, dev, gpu: dict | None = None, keep=()) -> int:
        """Store F's geometry in a slot unless it is there.  gpu: {depth f16, sid i32, cos u8} as stored in the
        frame, already on the device (the capture worker's own G-buffer: no host copy); else F's CPU arrays (a miss).
        keep: keys not to push out (the batch this put is for)."""
        with self.lock:
            if F.key in self.slot:
                self.slot.move_to_end(F.key)
                return self.slot[F.key]
        n = len(F.uids)
        o, R = cam_rows(F.pose)
        # every small value in one host->device copy (before the lock: copies up can be slow)
        small = np.concatenate([np.asarray(F.uids, np.float64).reshape(-1), np.asarray(F.poses, np.float64).reshape(-1),
                                np.asarray([*o, *np.ravel(R), fx_of(F.Wg, F.hfov), fx_of(F.Wr, F.hfov), F.Wr, F.Hr],
                                           np.float64)])
        small = torch.from_numpy(small).to(dev)
        miss = gpu is None
        if miss:
            gpu = {"depth": torch.from_numpy(F.depth).to(dev), "sid": torch.from_numpy(F.sid).to(dev),
                   "cos": torch.from_numpy(F.cos).to(dev)}
        st = torch.cuda.current_stream(dev) if dev.type == "cuda" else None
        with self.lock:
            if miss:
                GpuCache.misses += 1                     # a copy up was made (even if the other worker won the slot)
            if F.key in self.slot:
                self.slot.move_to_end(F.key)
                return self.slot[F.key]
            if self.T is None or (F.Wg, F.Hg) != (self.Wg, self.Hg) or n > self.T["uids"].shape[1]:
                self._alloc(F, dev, n)
            if st is not None:
                self._after_others(st)                   # another stream may still read or write the slot
            if not self.free:                            # the least recently used out, but none of `keep` (unless
                old = next((key for key in self.slot if key not in keep), None)    # all are: a batch too big)
                self.free.append(self.slot.pop(next(iter(self.slot)) if old is None else old))
            k = self.free.pop()
            T = self.T
            T["depth"][k] = gpu["depth"].reshape(-1).to(torch.float32)
            T["sid"][k] = gpu["sid"].reshape(-1).to(torch.int32)
            T["cos"][k] = gpu["cos"].reshape(-1).to(torch.float32) / 255.0
            T["uids"][k] = torch.iinfo(torch.long).max
            T["uids"][k, :n] = small[:n].to(torch.long)
            T["poses"][k] = 0
            T["poses"][k, :n] = small[n:5 * n].reshape(n, 4).to(torch.float32)
            T["cam"][k] = small[5 * n:].to(torch.float32)
            if st is not None:
                self._used(st)
            self.slot[F.key] = k
            return k

    def batch(self, frames: list, dev) -> dict:
        """The geometry of these frames as one batch for refgeo.warp_batch (frames not in the cache are copied up
        from the CPU first, pushing out none of the others)."""
        st = torch.cuda.current_stream(dev) if dev.type == "cuda" else None
        keep = {F.key for F in frames}
        for _ in range(4):
            with self.lock:                              # those here first to the most recently used end: copying
                for F in frames:                         # the others up then pushes out none of them
                    if F.key in self.slot:
                        self.slot.move_to_end(F.key)
                missing = [F for F in frames if F.key not in self.slot]
            for F in missing:
                self.put(F, dev, keep=keep)
            with self.lock:
                ks = [self.slot.get(F.key) for F in frames]
                if None in ks:                           # pushed out again meanwhile: put it back
                    continue
                for F in frames:
                    self.slot.move_to_end(F.key)
                if st is not None:
                    self._after_others(st)               # writes on every stream, not only the latest put
                idx = torch.tensor(ks, dtype=torch.long).to(dev)
                B = {name: t.index_select(0, idx) for name, t in self.T.items()}
                if st is not None:
                    self._used(st)
                Wg, Hg = self.Wg, self.Hg
            cam = B.pop("cam")
            B.update(sid=B["sid"].long(), o=cam[:, 0:3], R=cam[:, 3:12].reshape(-1, 3, 3), fx_g=cam[:, 12],
                     fx_r=cam[:, 13], Wr=cam[:, 14], Hr=cam[:, 15], Wg=Wg, Hg=Hg)
            return B
        raise RuntimeError("GpuCache: frames keep being pushed out (cache too small for one batch?)")

    def rgb_of(self, F: Frame, dev):
        v = self.rgb.get(F.key)
        if v is None:
            buf = torch.frombuffer(bytearray(F.rgb_jpeg), dtype=torch.uint8)
            v = self.rgb[F.key] = decode_jpeg(buf, device=dev)                  # [3, Hr, Wr]
            while len(self.rgb) > self.n_rgb:
                self.rgb.popitem(last=False)
        else:
            self.rgb.move_to_end(F.key)
        return v

    def clear_rgb(self):
        self.rgb.clear()


def _sync(dev):
    """Wait for this thread's own GPU work only (the main loop renders on another stream)."""
    if dev.type == "cuda":
        torch.cuda.current_stream(dev).synchronize()


def _checker(H, W, dev, n=8):
    ii = torch.arange(H, device=dev)[:, None] // n
    jj = torch.arange(W, device=dev)[None, :] // n
    v = torch.where((ii + jj) % 2 == 0, 52, 74).to(torch.uint8)
    return v[None].expand(3, H, W).clone()


def usable(frames: list, tick: int, epoch=None) -> list:
    """[(frame, where)] a query of the instant at app tick `tick` may use: paired (picture and metadata of the same
    capture), strictly earlier (never the target instant itself or a later one) and of the same world / rollout."""
    return [(F, w) for F, w in frames
            if F.paired and F.tick < tick and (epoch is None or tuple(F.key[:2]) == tuple(epoch))]


def _spread(order: list, cells: list, w: np.ndarray, n: int, n_top: int) -> list:
    """Recall: which n of `order` (frames, best coarse overlap first) get the exact check.  The first n_top, then
    one at a time the frame whose cells (cells[i]) add the most target pixels (w: per cell) to the cells of those
    taken, so near-copies of one view cannot take the whole budget from a frame that sees the rest; then the next
    best overlaps.  Returned in `order`'s order."""
    if len(order) <= n:
        return list(order)
    taken = list(order[:min(n, n_top)])
    have = np.zeros(len(w), bool)
    for i in taken:
        have[cells[i]] = True
    rest = order[len(taken):]
    cs = [cells[i] for i in rest]
    allc = np.concatenate(cs)
    gain = np.bincount(np.repeat(np.arange(len(cs)), [len(c) for c in cs]), weights=w[allc] * ~have[allc],
                       minlength=len(cs))                # what each adds to the first ones
    heap = [(-g, r) for r, g in enumerate(gain.tolist()) if g > 0]
    heapq.heapify(heap)
    while heap and len(taken) < n:
        _, r = heapq.heappop(heap)
        c = cs[r]
        g = int(w[c[~have[c]]].sum())                    # gains only shrink as cells are taken: look again
        if g <= 0:
            continue
        if heap and g < -heap[0][0]:
            heapq.heappush(heap, (-g, r))
            continue
        taken.append(rest[r])
        have[c] = True
    if len(taken) < n:                                   # no new cell left: the next best overlaps
        got = set(taken)
        taken += [i for i in rest if i not in got][:n - len(taken)]
    pos = {i: p for p, i in enumerate(order)}
    return sorted(taken, key=pos.__getitem__)


def query(req: dict, renderer, ledger: Ledger, frames: list[tuple[Frame, str]], cache: GpuCache, gcfg: GeoCfg,
          qcfg: QueryCfg, prev=(), pinned=None, focus=None):
    """One query.  req: the frozen target {qid, tick, t, vf, pose, hfov, Wg, Hg, shell, objs, rooms, area_rect, sky}.
    frames: [(frame, 'window' | 'pool')] the memory had at the start; only usable() ones are looked at.
    pinned: frames to use as they are (no selection).  Returns (meta, images, keep) where images is
    {name: uint8 [3, H, W] GPU tensor} and keep has what a snapshot save needs."""
    tm = {}
    t0 = time.perf_counter()
    dev = renderer.device
    n_in = len(frames)
    frames = usable(frames, req["tick"], req.get("epoch"))
    if pinned is not None:
        pinned = [F for F, _ in usable([(F, "pinned") for F in pinned], req["tick"], req.get("epoch"))]
    tm["not_usable"] = n_in - len(frames)
    Wg, Hg, hfov, pose = req["Wg"], req["Hg"], req["hfov"], req["pose"]
    snap = Snap(list(req["shell"]) + list(req["objs"]), req["sky"])
    gb = gbuffer(renderer, snap, pose, hfov, Wg, Hg, ledger, req["shell"], req["objs"], req["rooms"],
                 req["area_rect"], tick=req["tick"])
    hit = gb["hit"].reshape(-1)
    pix = torch.nonzero(hit)[:, 0]                       # target pixels that see a surface
    Nh = int(pix.numel())
    A = ledger.arrays()
    item_of_cell = torch.from_numpy(A["item"]).to(dev, torch.long)
    cell_t = gb["cell"].reshape(-1)[pix]
    item_t = torch.where(cell_t >= 0, item_of_cell[cell_t.clamp(min=0, max=max(0, A["n"] - 1))],
                         torch.full_like(cell_t, -1)) if A["n"] else torch.full_like(cell_t, -1)
    T = {"P": gb["pos"].reshape(-1, 3)[pix], "N": gb["nrm"].reshape(-1, 3)[pix], "uid": gb["uid"].reshape(-1)[pix],
         "sid": gb["sid"].reshape(-1)[pix], "z": gb["depth"].reshape(-1)[pix], "fx": fx_of(Wg, hfov),
         "uids_t": torch.from_numpy(gb["uids"]).to(dev), "poses_t": torch.from_numpy(gb["poses"]).to(dev)}
    T["L"], T["NL"] = local_points(T), local_points(T, normals=True)
    # effective pixels: not on an id edge of the target.  No picture can give a one-surface colour within a pixel
    # of an edge (sources drop their own edge bands), so even the target's own earlier view leaves ~3-5% of the
    # pixels there uncovered.  The coverage targets and the selection count effective pixels; edge pixels are
    # still filled where a source is valid, and the raw numbers (all visible pixels) are reported too.
    ef = ~boundary(gb["sid"]).reshape(-1)[pix]
    Ne = int(ef.sum())
    _sync(dev)
    tm["target_ms"] = (time.perf_counter() - t0) * 1000

    # ---- recall (coarse: coverage signatures against the cells the target sees)
    t1 = time.perf_counter()
    cell_np = cell_t.cpu().numpy()
    item_np = item_t.cpu().numpy()
    ef_np = ef.cpu().numpy()
    items = A["items"]
    obj_items = {i for i, it in enumerate(items) if it["kind"] == "object"}
    vis_items, vis_px = np.unique(item_np[(item_np >= 0) & ef_np], return_counts=True)     # effective pixels
    judged = [int(i) for i, n in zip(vis_items, vis_px) if int(i) in obj_items and n >= qcfg.min_item_px]
    eff_n = dict(zip(vis_items.tolist(), vis_px.tolist()))
    seen, seen_px = np.unique(item_np[item_np >= 0], return_counts=True)                  # all visible pixels
    small = [[items[i]["name"], eff_n.get(i, 0), int(n)] for i, n in zip(seen.tolist(), seen_px)
             if i in obj_items and eff_n.get(i, 0) < qcfg.min_item_px]    # [name, effective px, visible px]
    cands, notes = [], []
    if pinned is not None:
        cands = [(F, "pinned") for F in pinned]
    elif frames and Nh:
        tmask = np.zeros(max(1, A["n"]), np.int32)
        tc, tn = np.unique(cell_np[cell_np >= 0], return_counts=True)
        tmask[tc] = tn
        loc = np.full(max(1, len(items)), -1, np.int64)
        for k, i in enumerate(judged):
            loc[i] = k
        item_cells = A["item"]
        ov = np.zeros(len(frames))
        ov_item = np.zeros((len(frames), max(1, len(judged))))
        shared = [None] * len(frames)                    # each frame's cells the target sees
        for fi, (F, _) in enumerate(frames):
            if len(F.cells) == 0:
                continue
            c = F.cells[F.cells < len(tmask)]
            w = tmask[c]
            m = w > 0
            if not m.any():
                continue
            shared[fi] = c = c[m]
            ov[fi] = w[m].sum()
            if judged:
                li = loc[item_cells[c]]
                ok = li >= 0
                if ok.any():
                    ov_item[fi] += np.bincount(li[ok], weights=w[m][ok], minlength=ov_item.shape[1])
        order = [i for i in np.argsort(-ov, kind="stable") if ov[i] > 0]
        pick = _spread(order, shared, tmask, qcfg.recall, qcfg.recall_top)
        tm["recall_marginal"] = len(set(pick) - set(order[:qcfg.recall]))       # (the best overlaps would not have)
        if judged:
            for k in range(len(judged)):
                col = ov_item[:, k]
                pick += [i for i in np.argsort(-col, kind="stable")[:qcfg.recall_per_item] if col[i] > 0]
        seen, chosen = set(), []
        for i in pick:
            if i not in seen:
                seen.add(i)
                chosen.append(i)
        if len(chosen) > qcfg.max_check:
            notes.append(f"recall cut {len(chosen)} -> {qcfg.max_check} frames (max_check)")
            chosen = chosen[:qcfg.max_check]
        cands = [frames[i] for i in chosen]
        tm["recall_overlapping"] = len(order)
    tm["recall_ms"] = (time.perf_counter() - t1) * 1000

    # ---- exact check: what each candidate really gives
    t2 = time.perf_counter()
    M = len(cands)
    V, Sc, LG, LR = [], [], [], []
    t_up = 0.0
    m0 = GpuCache.misses
    for c0 in range(0, M if Nh else 0, 16):                  # batches of 16 frames (bounded GPU memory)
        tu0 = time.perf_counter()
        B = cache.batch([F for F, _ in cands[c0:c0 + 16]], dev)
        _sync(dev)
        t_up += time.perf_counter() - tu0
        valid, score, lg, lr = warp_batch(T, B, gcfg)
        valid &= score >= qcfg.min_score
        V.append(valid), Sc.append(score * valid), LG.append(lg), LR.append(lr)
    if V:
        V, Sc, LG, LR = torch.cat(V), torch.cat(Sc), torch.cat(LG), torch.cat(LR)
    else:                                                    # no candidate, or nothing in view: an empty row each
        z = lambda dt: torch.zeros((M, Nh), dtype=dt, device=dev)
        V, Sc, LG, LR = z(torch.bool), z(torch.float32), z(torch.long), z(torch.long)
    _sync(dev)
    tm["check_ms"] = (time.perf_counter() - t2) * 1000
    tm["check_upload_ms"] = t_up * 1000
    tm["check_misses"] = GpuCache.misses - m0
    tm["checked"] = M

    # ---- greedy complementary set
    t3 = time.perf_counter()
    wpx = ef.float()                                             # edge pixels weigh nothing
    jt = on_j = n_j = None
    if judged:                                                   # (each has effective pixels, so Ne > 0)
        jt = torch.tensor(judged, device=dev, dtype=torch.long)
        on_j = ((item_t[:, None] == jt[None, :]) & ef[:, None]).float()      # Nh x J: each object's pixels
        n_j = on_j.sum(0).clamp(min=1)
        wpx = wpx + (on_j * (qcfg.item_weight * Ne / len(judged) / n_j)[None, :]).sum(1)
    Wsum = float(wpx.sum()) if Nh else 0.0
    floor_view = qcfg.min_gain * Wsum

    def item_cov(cov):
        """Share of each judged object covered by a mask [Nh] (or by each of n masks [n, Nh])."""
        if jt is None:
            return torch.zeros(cov.shape[:-1] + (0,), device=dev)
        return (cov.float() @ on_j) / n_j

    def met(cov):
        """[view total, each judged object]: is its target met by cov ([n, Nh]: a list per mask)?  The one test
        behind the greedy's stop, the prune, the merge, 'reached' and the gaps."""
        tot = (cov & ef).sum(-1).double() / max(1, Ne)
        return torch.cat([(tot >= qcfg.target_total)[..., None], item_cov(cov) >= qcfg.target_item], -1).tolist()

    def kept(ok, ok2):                   # no target met in ok is missed in ok2
        return all(b or not a for a, b in zip(ok, ok2))

    def gain_view(covered, rows):        # the weight each row adds (taken at floor_view)
        return (rows & ~covered[None]).float() @ wpx

    def gain_items(covered, rows):       # each row's best share of an object below target over what it must add:
        if jt is None:                   # min_item_gain of that object, or what it still lacks (taken at 1)
            return torch.zeros(rows.shape[0], device=dev)
        ic = item_cov(covered)
        per = (rows.float() @ (on_j * ~covered[:, None])) / n_j
        thr = (qcfg.target_item - ic).clamp(max=qcfg.min_item_gain, min=1e-4)
        return (per / thr).masked_fill(ic[None] >= qcfg.target_item, 0.0).max(1).values

    def takes(gains, floor_):            # the greedy's acceptance test
        return (gains >= floor_) & (gains > 0)

    sel = []
    limit = False
    prev_keys = set(prev)
    tm["select_rounds"] = 0                                     # greedy -> prune -> merge rounds (below)
    if pinned is not None:
        sel = list(range(M))
    elif M and Nh:
        bonus = torch.tensor([1.0 + qcfg.stay_bonus if F.keystr in prev_keys else 1.0 for F, _ in cands], device=dev)
        dropped = torch.zeros(M, dtype=torch.bool, device=dev)      # by this query's prune or merge: not taken again

        def step(sel, covered, ok):
            """The greedy's step at `covered` (ok = met(covered)) -> (gains, fit: the candidates it would take)."""
            free = ~dropped
            if sel:
                free[torch.tensor(sel, device=dev)] = False
            if not ok[0]:                        # the view is not covered yet: whatever adds the most weight
                gains = gain_view(covered, V)
                fit = takes(gains, floor_view) & free
                if all(ok[1:]) or bool(fit.any()):
                    return gains, fit
            gains = gain_items(covered, V)       # it is, or nothing adds enough to it: objects still below target
            return gains, takes(gains, 1.0) & free

        def prune(sel):
            """Drop what no target needs (newest additions first), the greedy in reverse: a reference stays if a
            target met with it is missed without it, or if the greedy would take it back for a target still missed."""
            changed = True
            while changed and len(sel) > 1:
                changed = False
                cnt = V[sel].sum(0)
                ok_all = met(cnt > 0)
                rest = (cnt > 0)[None] & ~(V[sel] & (cnt == 1)[None])          # covered without each of them
                ok_rest = met(rest)
                for i in reversed(range(len(sel))):
                    k, ok = sel[i], ok_rest[i]
                    if not kept(ok_all, ok):
                        continue
                    if not ok[0] and bool(takes(gain_view(rest[i], V[k][None]), floor_view)):
                        continue
                    if not all(ok[1:]) and bool(takes(gain_items(rest[i], V[k][None]), 1.0)):
                        continue
                    sel = sel[:i] + sel[i + 1:]
                    changed = True
                    break
            return sel

        def merge(sel):
            """Two -> one: a third gives (almost) all the pair alone gives, and no target met now is missed after."""
            merged = True
            while merged and len(sel) >= 2:
                merged = False
                cnt = V[sel].sum(0)
                ok_all = met(cnt > 0)
                for a_i in range(len(sel)):
                    for b_i in range(a_i + 1, len(sel)):
                        a, b = sel[a_i], sel[b_i]
                        need = (V[a] | V[b]) & ((cnt - V[a].int() - V[b].int()) == 0)
                        wneed = float(need.float() @ wpx)
                        if wneed <= 0:
                            continue
                        got = (V & need[None]).float() @ wpx
                        got[torch.tensor(sel, device=dev)] = -1
                        c = int(torch.argmax(got))
                        if float(got[c]) >= 0.99 * wneed:
                            trial = [s for s in sel if s not in (a, b)] + [c]
                            if kept(ok_all, met(V[trial].any(0))):
                                sel = trial
                                merged = True
                                break
                    if merged:
                        break
            return sel

        # greedy -> prune -> merge; if the greedy was stopped by the guard and the prune or the merge freed room
        # under it, the greedy goes on from what is left (never taking back what they dropped): at most max_refs rounds
        for rnd in range(1, max(1, qcfg.max_refs) + 1):
            tm["select_rounds"] = rnd
            covered = V[sel].any(0) if sel else torch.zeros(Nh, dtype=torch.bool, device=dev)
            full = False
            while True:
                ok = met(covered)
                if all(ok):
                    break
                gains, fit = step(sel, covered, ok)  # the floor first: the stay bonus only breaks near-ties above it
                if not bool(fit.any()):
                    break
                if len(sel) >= qcfg.max_refs:    # the guard holds back a frame the greedy would take
                    full = True
                    break
                k = int(torch.argmax((gains * bonus).masked_fill(~fit, -1.0)))
                sel.append(k)
                covered |= V[k]
            kept_sel = merge(prune(sel))
            gone = [k for k in sel if k not in kept_sel]
            if gone:
                dropped[torch.tensor(gone, device=dev)] = True
            sel = kept_sel
            limit = full and len(sel) >= qcfg.max_refs      # (still full: nothing dropped, the frame still held back)
            if limit or not full:
                break
    tm["select_ms"] = (time.perf_counter() - t3) * 1000

    # ---- composite and pictures
    t4 = time.perf_counter()
    S = len(sel)
    any_valid = V[sel].any(0) if S else torch.zeros(Nh, dtype=torch.bool, device=dev)
    chosen = torch.full((Nh,), -1, dtype=torch.long, device=dev)
    lin_g, lin_r = [LG[k] for k in sel], [LR[k] for k in sel]
    if S:
        Vs, Ss = V[sel], Sc[sel]
        # one source per surface where it can: the best source of the whole face (surface id), where it has no
        # valid pixel the best of the surface cell, else the best of the pixel (never a blend of pictures)
        ar = torch.arange(Nh, device=dev)
        chosen = Ss.argmax(0)
        for grp, ok in ((cell_t, cell_t >= 0), (T["sid"], T["sid"] >= 0)):
            gu, gi = torch.unique(grp, return_inverse=True)
            gs = torch.zeros((S, gu.numel()), device=dev).scatter_add_(1, gi[None].expand(S, -1), Ss)
            pref = gs.argmax(0)[gi]
            chosen = torch.where(Vs[pref, ar] & ok, pref, chosen)
        chosen = torch.where(any_valid, chosen, torch.full_like(chosen, -1))
    checker = _checker(Hg, Wg, dev)
    flat = lambda img: img.reshape(3, -1)

    def paint(base, idx_pix, colors):
        out = base.clone()
        flat(out)[:, pix[idx_pix]] = colors
        return out

    images = OrderedDict()
    images["target"] = gb["rgb"].permute(2, 0, 1).contiguous()
    comp = checker.clone()
    warps = []
    for s_i, k in enumerate(sel):
        F = cands[k][0]
        rgb = cache.rgb_of(F, dev)
        cols = flat(rgb)[:, lin_r[s_i]]                          # [3, Nh]
        vm = V[k]
        wimg = paint(checker, vm, cols[:, vm])
        warps.append(wimg)
        cm = chosen == s_i
        flat(comp)[:, pix[cm]] = cols[:, cm]
    images["composite"] = comp
    mask = torch.zeros((3, Hg * Wg), dtype=torch.uint8, device=dev)
    mask[:] = 28                                                 # nothing there (no surface in the target)
    mask[:, pix] = 0                                             # no valid source
    mask[:, pix[~ef & ~any_valid]] = 96                          # edge band, not counted (no valid source)
    mask[:, pix[any_valid]] = 255
    images["mask"] = mask.reshape(3, Hg, Wg)
    smap = torch.zeros((3, Hg * Wg), dtype=torch.uint8, device=dev)
    smap[:, pix] = 40
    pal = torch.tensor(PALETTE, dtype=torch.uint8, device=dev).T     # 3 x P
    for s_i in range(S):
        cm = chosen == s_i
        smap[:, pix[cm]] = pal[:, s_i % pal.shape[1], None]
    images["sources"] = smap.reshape(3, Hg, Wg)
    for s_i, wimg in enumerate(warps):
        images[f"warp{s_i}"] = wimg
    focus_i = next((s_i for s_i, k in enumerate(sel) if cands[k][0].keystr == focus), None)
    if focus_i is not None:
        F = cands[sel[focus_i]][0]
        rgb = cache.rgb_of(F, dev).float()[None]
        small_src = Fn.interpolate(rgb, size=(F.Hg, F.Wg), mode="area")[0]
        used = torch.zeros(F.Hg * F.Wg, dtype=torch.bool, device=dev)
        used[lin_g[focus_i][chosen == focus_i]] = True
        used = used.reshape(F.Hg, F.Wg)
        hi = torch.tensor([255.0, 220.0, 40.0], device=dev)[:, None, None]
        src_img = torch.where(used[None], 0.55 * small_src + 0.45 * hi, 0.3 * small_src)
        images["focus_src"] = src_img.clamp(0, 255).to(torch.uint8)
        tgt = comp.float()
        cm = torch.zeros(Hg * Wg, dtype=torch.bool, device=dev)
        cm[pix[chosen == focus_i]] = True
        cm = cm.reshape(Hg, Wg)
        images["focus_tgt"] = torch.where(cm[None], 0.55 * tgt + 0.45 * hi, 0.3 * tgt).clamp(0, 255).to(torch.uint8)
    _sync(dev)
    tm["warp_ms"] = (time.perf_counter() - t4) * 1000

    # ---- numbers
    names = lambda i: items[i]["name"] if 0 <= i < len(items) else "?"
    cov_actual = float((any_valid & ef).sum()) / Ne if Ne else 0.0
    cov_raw = float(any_valid.sum()) / Nh if Nh else 0.0
    if S:
        allc = np.unique(np.concatenate([cands[k][0].cells for k in sel]))
        pred_mask = np.isin(cell_np, allc) & (cell_np >= 0) & ef_np
        cov_pred = float(pred_mask.sum()) / Ne if Ne else 0.0
    else:
        cov_pred = 0.0
    ok_t = met(any_valid)                    # gaps by the same unrounded test as 'reached' (numbers rounded for show)
    ic = item_cov(any_valid).tolist() if judged else []
    per_item = sorted(([names(i), int(vis_px[list(vis_items).index(i)]), round(c, 3), m]
                       for i, c, m in zip(judged, ic, ok_t[1:])), key=lambda x: -x[1])
    gaps = [x[:3] for x in per_item if not x[3]]
    per_item = [x[:3] for x in per_item]
    refs = []
    cnt_sel = V[sel].sum(0) if S else None
    for s_i, k in enumerate(sel):
        F, src = cands[k]
        vm = V[k] & ef
        used = (chosen == s_i) & ef
        uniq = vm & (cnt_sel == 1)
        it_used = item_np[used.cpu().numpy()]
        top = []
        if len(it_used):
            u_i, u_n = np.unique(it_used[it_used >= 0], return_counts=True)
            top = [[names(int(i)), int(n)] for i, n in sorted(zip(u_i, u_n), key=lambda x: -x[1])[:5]]
        refs.append({"key": F.keystr, "src": src, "f": int(F.key[2]), "t": round(F.t, 3), "tick": F.tick,
                     "age": round(req["t"] - F.t, 2), "valid": round(float(vm.sum()) / max(1, Ne), 4),
                     "unique": round(float(uniq.sum()) / max(1, Ne), 4),
                     "unique_ratio": round(float(uniq.sum()) / max(1, float(vm.sum())), 3),
                     "used": round(float(used.sum()) / max(1, Ne), 4), "items": top,
                     "color": list(PALETTE[s_i % len(PALETTE)]), "source": F.source,
                     "pose": F.pose.as_list(), "img": f"warp{s_i}"})
    ok = all(ok_t) if Nh else False
    meta = {"qid": req["qid"], "tick": req["tick"], "f": req["vf"], "t": round(req["t"], 3),
            "cam": pose.as_list(), "hfov": hfov, "W": Wg, "H": Hg, "visible_px": Nh, "effective_px": Ne,
            "refs": refs, "n_refs": S, "limit_hit": limit, "max_refs": qcfg.max_refs,
            "min_item_px": qcfg.min_item_px, "pinned": pinned is not None,
            "query_cov": {"actual": round(cov_actual, 4), "predicted": round(cov_pred, 4), "reached": ok,
                          "total_met": bool(ok_t[0]) if Nh else False,     # (a missed total can show as the target)
                          "actual_raw": round(cov_raw, 4), "edge_px": Nh - Ne,
                          "counted": "effective pixels: visible, not on a surface-id edge (edge pixels: raw only)",
                          "target_total": qcfg.target_total, "target_item": qcfg.target_item,
                          "items": per_item[:40], "gaps": gaps, "too_small": small,
                          "candidates": M, "frames_available": len(frames)},
            "notes": notes, "focus": focus if focus_i is not None else None}
    tm["total_ms"] = (time.perf_counter() - t0) * 1000
    meta["timing"] = {k: round(v, 2) if isinstance(v, float) else v for k, v in tm.items()}
    keep = {"sel": [cands[k][0] for k in sel], "valid": [V[k] for k in sel], "pix": pix, "chosen": chosen,
            "any_valid": any_valid, "Hg": Hg, "Wg": Wg}
    return meta, images, keep
