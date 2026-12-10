"""Reference memory: frames, the rolling window and the long-term pool.

  capture (6 Hz of simulated time) ──► window (everything of the last window_s seconds of simulated time)
        frames that leave the window ──► candidates ──► pool (judged against the pool, not against their neighbours)

Every frame keeps its picture once (JPEG on the CPU) plus what is needed to use it later: the camera, a G-buffer at the
reference resolution (z-depth, surface id with id boundaries removed, viewing angle), where every part was, and its
coverage signature (the ledger cells it shows usably, tier 1, or well, tier 2: refgeo.signature).

Pool (coverage of the scene's surface cells, area-weighted; refgeo.Ledger has the denominators):
  - the pool's quality of a cell is the best tier any pool frame has for it (counts per tier, so adding/removing a
    frame is O(its cells));
  - a candidate N may replace a set R of pool frames only if no valued cell's best tier drops: every one that R alone
    provided at its tier must come back from N at that tier or better (U(R) - U(P - R) must be inside U(N), per tier);
    all cells of all parts are checked, not only the part N shows best.  Valued (refgeo.Ledger) are the cells of the
    part versions in the scene now and of the few versions of each part seen most recently or longest (a colour that
    toggles, a part hidden for a while: switching back reuses them); not those of a colour long gone, so a part whose
    colour keeps changing does not keep one frame per colour.  Gains count valued cells only, and prunes keep them;
  - optimize: N joins if it adds coverage (>= min_gain m^2: new cells, or a tier 1 -> 2 upgrade counted half), taking
    out every frame it can replace safely; with no gain it joins only if it replaces two or more (a tie keeps the
    old frame); every prune_every_s the pool also drops frames that are fully redundant.  One judge checks at most
    replace_examine pool frames (the ones N covers most) for at most judge_budget_ms, and a prune stops at its
    budget, so neither holds the lock long; whatever is checked is checked exactly;
  - append_only: N joins iff it adds coverage, nothing is ever replaced.  optimize falls back to it by itself while
    it is too slow for the capture rate (the candidate queue backs up or a candidate takes > optimize_budget_ms).
The statistics shown (coverage) count the part versions in the scene now.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from .camera import Pose
from .refgeo import Ledger


@dataclass
class MemCfg:
    capture_hz: float = 6.0          # pictures per second of simulated time
    window_s: float = 4.0            # rolling window, simulated seconds
    pool_target: float = 0.90        # per item / region (effective statistics)
    mode: str = "optimize"           # or "append_only"
    min_gain: float = 0.005          # m^2: what a candidate must add to join (about one 8 cm cell)
    cand_max: int = 64               # candidates waiting to be judged; beyond, append_only until it drains
    optimize_budget_ms: float = 60.0
    replace_examine: int = 64        # pool frames one candidate is checked against for replacement (most covered first)
    judge_budget_ms: float = 20.0    # and for at most this long (the lock is held meanwhile)
    prune_every_s: float = 2.0
    max_pool: int = 3000             # memory guard only (no quota): when full, new frames are refused and reported


@dataclass(eq=False)
class Frame:
    key: tuple                       # (world epoch, rollout, video frame): stable, unique
    tick: int                        # app tick when it was captured
    t: float                         # simulated time (s) in the rollout
    pose: Pose
    hfov: float
    Wg: int                          # G-buffer size
    Hg: int
    Wr: int = 0                      # colour picture size (0 = not paired yet)
    Hr: int = 0
    depth: np.ndarray = None         # float16 [Hg, Wg] z-depth (0 = nothing)
    sid: np.ndarray = None           # int32 [Hg, Wg] surface id, -1 = nothing or id boundary
    cos: np.ndarray = None           # uint8 [Hg, Wg] viewing angle cosine x 255
    uids: np.ndarray = None          # int64 sorted: every part version present at that instant
    poses: np.ndarray = None         # float32 [n, 4] x, y, z, yaw(deg) of each of those parts then
    cells: np.ndarray = None         # int32 sorted: coverage signature
    tiers: np.ndarray = None         # int8 (1 usable, 2 good)
    uidset: frozenset = frozenset()  # part versions it covers
    rgb_jpeg: bytes | None = None    # the picture (proxy-only mode: the proxy frame, labelled as such)
    thumb: bytes | None = None
    source: str = "proxy"            # proxy | refined
    paired: bool = False             # the picture belongs to this metadata (Eden mode pairs it later by key)
    where: str = ""                  # window | cand | pool | "" (dropped)
    t_capture: float = 0.0           # wall clock, for the panel
    meta: dict = field(default_factory=dict)

    @property
    def keystr(self):
        return "-".join(str(k) for k in self.key)

    def tier_of(self, cells: np.ndarray) -> np.ndarray:
        """This frame's tier for each of the given cells (0 = not covered)."""
        if len(self.cells) == 0:
            return np.zeros(len(cells), np.int8)
        pos = np.searchsorted(self.cells, cells).clip(max=len(self.cells) - 1)
        return np.where(self.cells[pos] == cells, self.tiers[pos], 0).astype(np.int8)


class Memory:
    def __init__(self, ledger: Ledger, cfg: MemCfg | None = None, epoch=(0, 0)):
        self.ledger, self.cfg, self.epoch = ledger, cfg or MemCfg(), epoch
        self.lock = threading.RLock()
        self.window: deque[Frame] = deque()
        self.cand: deque[Frame] = deque()
        self.pool: list[Frame] = []
        self.cnt1 = np.zeros(1 << 14, np.int32)     # pool frames with tier >= 1 / >= 2 per cell
        self.cnt2 = np.zeros(1 << 14, np.int32)
        self.version = 0                            # pool snapshot version (bumps on every pool change)
        self.gen = 0                                # bumps on clear(): captures started before it are refused
        self.frozen = False
        self.degraded = False
        self.last_prune = 0.0
        self.n = {"captured": 0, "joined": 0, "replaced": 0, "rejected": 0, "pruned": 0, "degraded": 0, "full": 0,
                  "unpaired_dropped": 0}
        self.cand_ms = deque(maxlen=200)
        self.cov: dict | None = None                # the last published area statistics (see coverage)
        self.cov_version = None
        self.val = None                             # (ledger version, its valued cells): see _valued

    # ------------------------------------------------------------------ counts
    def _fit(self):
        n = self.ledger.n
        if n > len(self.cnt1):
            cap = len(self.cnt1)
            while cap < n:
                cap *= 2
            for k in ("cnt1", "cnt2"):
                a = getattr(self, k)
                b = np.zeros(cap, np.int32)
                b[:len(a)] = a
                setattr(self, k, b)

    def _q(self, cells, c1=None, c2=None):
        c1 = self.cnt1[cells] if c1 is None else c1
        c2 = self.cnt2[cells] if c2 is None else c2
        return np.where(c2 > 0, 2, np.where(c1 > 0, 1, 0)).astype(np.int8)

    def _add(self, F):
        self.cnt1[F.cells] += 1
        self.cnt2[F.cells[F.tiers >= 2]] += 1
        F.where = "pool"
        self.pool.append(F)

    def _remove(self, F):
        self.cnt1[F.cells] -= 1
        self.cnt2[F.cells[F.tiers >= 2]] -= 1
        F.where = ""
        self.pool.remove(F)

    def _valued(self):
        """The ledger's valued cells (bool per cell): one consistent copy per ledger version, which every change of
        them bumps, so a judge or a prune sees the same ones throughout unless the ledger moved on."""
        L, v = self.ledger, self.val
        if v is None or v[0] != L.version:
            with L.lock:
                v = self.val = (L.version, L.valued[:L.n].copy())
        return v[1]

    def gain(self, N: Frame) -> float:
        """m^2 N would add to the pool: new cells, plus half of tier 1 -> 2 upgrades (valued cells only: of the part
        versions in the scene now, or of a recent or long-lived one that may come back)."""
        if len(N.cells) == 0:
            return 0.0
        qp = self._q(N.cells)
        A = self.ledger.arrays()["area"][N.cells] * self._valued()[N.cells]
        return float((A * ((qp == 0) & (N.tiers >= 1))).sum() + 0.5 * (A * ((qp == 1) & (N.tiers >= 2))).sum())

    def dropped_by(self, R: list[Frame]):
        """Valued cells whose best pool tier would drop if R left the pool -> (cells, old tiers).  (A cell of a part
        version long gone may drop: see the module docstring.)"""
        if not R:
            return np.zeros(0, np.int32), np.zeros(0, np.int8)
        cells = np.unique(np.concatenate([F.cells for F in R]))
        c1, c2 = self.cnt1[cells].copy(), self.cnt2[cells].copy()
        for F in R:
            pos = np.searchsorted(cells, F.cells)
            c1[pos] -= 1
            c2[pos[F.tiers >= 2]] -= 1
        q_old, q_new = self._q(cells), self._q(cells, c1, c2)
        i = np.flatnonzero(q_new < q_old)
        i = i[self._valued()[cells[i]]]                 # (looked up for the few that drop only)
        return cells[i], q_old[i]

    def safe_replace(self, R: list[Frame], N: Frame | None) -> bool:
        """True if taking R out (and N in) loses no valued cell's best tier anywhere in the scene."""
        cells, q_old = self.dropped_by(R)
        if len(cells) == 0:
            return True
        if N is None:
            return False
        return bool((N.tier_of(cells) >= q_old).all())

    def replaceable(self, N: Frame, budget_s: float | None = None) -> list[Frame]:
        """Pool frames N can take the place of, together (greedy: the ones N covers most first; each addition is
        checked jointly with the ones before it, since two frames may share a cell nobody else has).  At most
        cfg.replace_examine frames are checked; with budget_s, scoring stops at half of it (newest frames first)
        and checking at all of it, never before 16 frames (so a small pool always gets the same answer).  Each
        check is exact: safe_replace(R + [F], N), done in O(F's cells)."""
        t0 = time.perf_counter()
        t_score = t_end = None
        if budget_s is not None:
            t_score, t_end = t0 + budget_s / 2, t0 + budget_s
        val = self._valued()                            # (the same ones for every check of this call)
        tN = np.zeros(len(self.cnt1), np.int8)          # N's tier of every cell
        tN[N.cells] = N.tiers
        scored = []
        for j, i in enumerate(range(len(self.pool) - 1, -1, -1)):
            if j >= 16 and t_score is not None and time.perf_counter() > t_score:
                break
            F = self.pool[i]
            if not F.uidset & N.uidset:
                continue
            share = np.count_nonzero(tN[F.cells] >= F.tiers) / len(F.cells) if len(F.cells) else 1.0
            if share > 0:
                scored.append((-share, i, F))
        scored.sort(key=lambda x: x[:2])                # most covered first; ties: older first
        R = []
        c1, c2 = self.cnt1.copy(), self.cnt2.copy()     # the pool's counts without R
        for k, (_, _, F) in enumerate(scored[:self.cfg.replace_examine]):
            if k >= 16 and t_end is not None and time.perf_counter() > t_end:
                break
            cells = F.cells
            n1, n2 = c1[cells] - 1, c2[cells] - (F.tiers >= 2)
            q_old = self._q(cells)
            lost = np.flatnonzero(self._q(cells, n1, n2) < q_old)   # R's other cells were checked when they joined R
            lost = lost[val[cells[lost]]]
            if (tN[cells[lost]] >= q_old[lost]).all():
                c1[cells], c2[cells] = n1, n2
                R.append(F)
        return R

    # ------------------------------------------------------------------ frames in
    def add(self, F: Frame, gen=None):
        """A new capture (the capture worker).  Joins the window; what leaves the window becomes a candidate.
        gen: self.gen when the capture was started; a capture started before a clear() is refused."""
        with self.lock:
            if F.key[:2] != self.epoch or self.frozen or (gen is not None and gen != self.gen):
                return False
            self._fit()
            F.where = "window"
            self.window.append(F)
            self.n["captured"] += 1
            while self.window and self.window[0].t < F.t - self.cfg.window_s:
                old = self.window.popleft()
                old.where = "cand"
                self.cand.append(old)
            return True

    def pair(self, key, rgb_jpeg: bytes, Wr: int, Hr: int, source="refined", thumb=None):
        """Eden mode: the refined picture of an earlier capture arrives; it is matched by key (never by 'the camera
        now').  Results of another world / rollout, or of a frame already dropped, are ignored."""
        with self.lock:
            if tuple(key[:2]) != self.epoch:
                return False
            for F in list(self.window) + list(self.cand):
                if F.key == tuple(key):
                    F.rgb_jpeg, F.Wr, F.Hr, F.source, F.paired = rgb_jpeg, Wr, Hr, source, True
                    if thumb is not None:
                        F.thumb = thumb
                    return True
            return False

    def process(self, budget_s=0.05):
        """Judge waiting candidates (the capture worker, after each capture) for at most about budget_s."""
        t_end = time.perf_counter() + budget_s
        did = False
        while time.perf_counter() < t_end:
            with self.lock:
                if self.frozen or not self.cand:
                    break
                N = self.cand.popleft()
                self._fit()
                t0 = time.perf_counter()
                self._judge(N)
                self.cand_ms.append((time.perf_counter() - t0) * 1000)
                did = True
        with self.lock:
            if (not self.frozen and self.cfg.mode == "optimize" and not self.degraded
                    and time.monotonic() - self.last_prune > self.cfg.prune_every_s):
                self.last_prune = time.monotonic()
                did |= self.prune(budget_s=0.02) > 0
        return did

    def _judge(self, N: Frame):
        if not N.paired:
            N.where = ""
            self.n["unpaired_dropped"] += 1
            return
        slow = len(self.cand) > self.cfg.cand_max // 2 or (
            len(self.cand_ms) >= 5 and np.mean(list(self.cand_ms)[-5:]) > self.cfg.optimize_budget_ms)
        optimize = self.cfg.mode == "optimize" and not slow
        if self.cfg.mode == "optimize" and slow:
            self.n["degraded"] += 1
        self.degraded = self.cfg.mode == "optimize" and slow
        g = self.gain(N)
        R = self.replaceable(N, budget_s=self.cfg.judge_budget_ms / 1000) if optimize else []
        if self.frozen:                 # writes were frozen meanwhile (the page sets it without the lock): N waits
            N.where = "cand"
            self.cand.appendleft(N)
            return
        if g >= self.cfg.min_gain or len(R) >= 2:
            if len(self.pool) - len(R) >= self.cfg.max_pool:
                N.where = ""
                self.n["full"] += 1
                return
            for F in R:
                self._remove(F)
            self._add(N)
            self.n["joined"] += 1
            self.n["replaced"] += len(R)
            self.version += 1
        else:
            N.where = ""
            self.n["rejected"] += 1

    def prune(self, budget_s=0.02) -> int:
        """Drop pool frames whose every valued cell (at its best tier) another pool frame also has.  Newest first,
        so of two equal frames the older one stays."""
        t_end = time.perf_counter() + budget_s
        k = 0
        with self.lock:
            for F in sorted(self.pool, key=lambda F: -F.t):
                if time.perf_counter() > t_end or self.frozen:
                    break
                if self.safe_replace([F], None) and not self.frozen:      # (frozen meanwhile: nothing more goes)
                    self._remove(F)
                    k += 1
            if k:
                self.n["pruned"] += k
                self.version += 1
        return k

    # ------------------------------------------------------------------ out
    def snapshot(self):
        """What a query may use right now: (window frames, pool frames, pool version).  Frames are immutable once
        paired, so the lists can be used without the lock."""
        with self.lock:
            return list(self.window), list(self.pool), self.version

    def clear(self):
        with self.lock:
            self.gen += 1
            for F in list(self.window) + list(self.cand) + self.pool:
                F.where = ""
            self.window.clear()
            self.cand.clear()
            self.pool = []
            self.cnt1[:] = 0
            self.cnt2[:] = 0
            self.version += 1

    def coverage(self, force=False, nowait=False):
        """Scene coverage of the pool.  Area statistics (raw = covered area / area of every cell of the parts in the
        scene now; effective = the same without the ledger's EXCLUSIONS; per object item and per floor/wall/ceiling
        region, effective) are cached per pool / ledger version; the rest (pool, window, waiting, mode, frozen,
        counts, timings) is read fresh on every call.
        nowait (the main loop): never waits for the lock and never computes: the last published area statistics
        (before the first: area_version None, no numbers) with fresh counters.  Otherwise (the workers): recompute
        if the versions moved (or force) and publish."""
        if not nowait:
            L = self.ledger
            with self.lock:
                ver = (self.version, L.version, self.cfg.pool_target)
                todo = force or ver != self.cov_version
                if todo:
                    A = L.arrays()
                    self._fit()
                    c1, c2 = self.cnt1[:A["n"]] > 0, self.cnt2[:A["n"]] > 0
            if todo:
                out = self._area(A, c1, c2, ver)
                with self.lock:
                    old = self.cov_version
                    if old is None or (ver[0] >= old[0] and ver[1] >= old[1]):   # never newer by older
                        self.cov, self.cov_version = out, ver
        cov = self.cov
        if cov is None:
            cov = {"area_version": None, "raw": None, "eff": None, "eff_good": None, "area_raw": None,
                   "area_eff": None, "target": self.cfg.pool_target, "objects": [], "objects_reached": 0,
                   "regions": {}, "reached": False}
        return {**cov, **self._live()}

    def _live(self):
        """What changes without a pool / ledger version (single reads, no lock)."""
        return {"pool": len(self.pool), "window": len(self.window), "cand": len(self.cand), "version": self.version,
                "gen": self.gen,
                "mode": self.cfg.mode + (" (degraded to append_only: too slow)" if self.degraded
                                         and self.cfg.mode == "optimize" and not self.frozen else ""),
                "frozen": self.frozen, "counts": dict(self.n), "cand_ms": _mean_p95(self.cand_ms),
                "exclusions": list(Ledger.EXCLUSIONS)}

    @staticmethod
    def _area(A, c1, c2, ver):
        """The area statistics of pool counts c1 / c2 (> 0 per cell) on ledger arrays A."""
        area, alive, eff, item = A["area"], A["alive"], A["eff"] & A["alive"], A["item"]
        tot_raw, tot_eff = float(area[alive].sum()), float(area[eff].sum())
        tgt = ver[2]
        out = {"area_version": list(ver[:2]),
               "raw": float(area[c1 & alive].sum()) / tot_raw if tot_raw else 0.0,
               "eff": float(area[c1 & eff].sum()) / tot_eff if tot_eff else 0.0,
               "eff_good": float(area[c2 & eff].sum()) / tot_eff if tot_eff else 0.0,
               "area_raw": round(tot_raw, 2), "area_eff": round(tot_eff, 2), "target": tgt}
        ni = len(A["items"])
        den = np.bincount(item[eff], weights=area[eff], minlength=ni)
        num = np.bincount(item[eff & c1], weights=area[eff & c1], minlength=ni)
        objs, regions = [], {"floor": [0, 0, 0.0, 0.0], "wall": [0, 0, 0.0, 0.0], "ceiling": [0, 0, 0.0, 0.0],
                             "ground": [0, 0, 0.0, 0.0]}
        for i, it in enumerate(A["items"]):
            if den[i] <= 0:
                continue
            cov = num[i] / den[i]
            if it["kind"] == "object":
                objs.append([it["name"], round(float(cov), 3), round(float(den[i]), 3)])
            else:
                r = regions.setdefault(it["group"], [0, 0, 0.0, 0.0])
                r[0] += 1
                r[1] += cov >= tgt
                r[2] += num[i]
                r[3] += den[i]
        objs.sort(key=lambda x: x[1])
        out["objects"] = objs
        out["objects_reached"] = sum(1 for o in objs if o[1] >= tgt)
        out["regions"] = {g: {"n": r[0], "reached": int(r[1]), "cov": round(float(r[2] / r[3]), 3) if r[3] else 0.0}
                          for g, r in regions.items() if r[0]}
        out["reached"] = bool(objs or out["regions"]) and out["objects_reached"] == len(objs) and all(
            r["reached"] == r["n"] for r in out["regions"].values())
        return out


def _mean_p95(xs):
    xs = list(xs)
    if not xs:
        return None
    a = np.asarray(xs)
    return [round(float(a.mean()), 2), round(float(np.percentile(a, 95)), 2), len(a)]
