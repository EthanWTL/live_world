"""Live check of Reference Debug (spec 10.7): drives the running app over its websocket like the page does.

  # 1. the app (any saved world; proxy only):
  proxyworld/run.sh app --world proxyworld/worlds/<dir> --reference-debug --port 8793 --token reftest1
  # 2. this (from live_world/):
  python proxyworld/tests/live_refdebug.py 8793 reftest1 OUT_DIR            # full script, ~45 s
  python proxyworld/tests/live_refdebug.py 8793 reftest1 OUT_DIR --quick    # explore / turn back / still only
  python proxyworld/tests/live_refdebug.py 8793 reftest1 OUT_DIR --noref    # same path, panel closed (FPS only)

Walks a script (explore, turn back, stand still, freeze writes, pool only, pin, append_only, clear, save, restart) and
checks every debug bundle (one message per query): query ids increase; the meta and the image parts agree; each target
is exactly the streamed frame of the same tick (same camera); every reference is strictly earlier than its target and
of the same world / rollout; thumbnails come once per page; frozen phases keep one pool version; pool-only phases use
pool frames only; a pinned selection stays the same; after a clear no older frame comes back; video frames are never
negative and advance with the app tick; after the restart (also with --quick) the new rollout's video frame 0 is its
first rendered live tick.  Writes bundles.jsonl, report.json, summary.json and the first / last images of each phase
to OUT_DIR; exits 1 on any error.
"""
import asyncio
import json
import struct
import sys
import time
from pathlib import Path

import websockets

PORT, TOKEN, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3])
QUICK = "--quick" in sys.argv
NOREF = "--noref" in sys.argv
OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()
ERRORS = []
ts = lambda: round(time.time() - T0, 2)


class C:
    def __init__(self, ws):
        self.ws = ws
        self.held, self.dx = set(), 0.0
        self.phase, self.cam = None, None
        self.bundles, self.status, self.stats, self.saved, self.resets = [], [], [], [], []
        self.thumbs_seen, self.errors = set(), []
        self.last_q = 0
        self.frames = 0
        self.cam_of = {}                    # app tick -> camera of the streamed frame
        self.label = ""
        self.keep = {}
        self.last_f = None                  # the last streamed frame (app tick)
        self.went_live = []                 # [last frame before, first frame after] each time the phase turns live

    def err(self, msg):
        print(f"[{ts()}] ERROR {msg}", flush=True)
        self.errors.append(msg)

    async def reader(self):
        async for m in self.ws:
            if isinstance(m, bytes):
                n = struct.unpack("<I", m[:4])[0]
                hdr = json.loads(m[4:4 + n])
                s = hdr.get("s")
                if s == "proxy":
                    if self.went_live and self.went_live[-1][1] is None:
                        self.went_live[-1][1] = hdr.get("f")
                    self.last_f = hdr.get("f")
                    self.cam = hdr.get("cam")
                    self.frames += 1
                    if self.cam is not None:
                        self.cam_of[hdr.get("f")] = self.cam
                        if len(self.cam_of) > 600:
                            self.cam_of.pop(next(iter(self.cam_of)))
                    await self.ws.send(json.dumps({"t": "ack", "s": "proxy", "f": hdr.get("f")}))
                elif s == "dbg":
                    self.on_bundle(hdr, m[4 + n:])
                    await self.ws.send(json.dumps({"t": "ack", "s": "dbg", "f": hdr["q"]}))
                else:
                    await self.ws.send(json.dumps({"t": "ack", "s": s, "f": hdr.get("f")}))
                continue
            j = json.loads(m)
            t = j.get("t")
            if t in ("phase", "hello"):
                if t == "phase" and j["phase"] == "live" and self.phase != "live":
                    self.went_live.append([self.last_f, None])
                self.phase = j["phase"]
            elif t == "stats":
                self.stats.append((ts(), j.get("tick_hz"), j.get("world_hz"), j.get("render_ms"), j.get("encode_ms")))
            elif t == "ref_status":
                self.status.append((ts(), j))
            elif t == "ref_saved":
                self.saved.append(j)
                print(f"[{ts()}] saved: {j}", flush=True)
            elif t == "ref_reset":
                self.resets.append((ts(), j))
                print(f"[{ts()}] ref_reset {j}", flush=True)

    def on_bundle(self, hdr, payload):
        meta = hdr["meta"]
        q = hdr["q"]
        if q <= self.last_q:
            self.err(f"query id not increasing: {q} after {self.last_q}")
        self.last_q = q
        if meta["qid"] != q:
            self.err(f"meta qid {meta['qid']} != header {q}")
        parts, off = {}, 0
        for name, ln in hdr["parts"]:
            parts[name] = payload[off:off + ln]
            off += ln
        if off != len(payload):
            self.err(f"q{q}: parts {off} bytes, payload {len(payload)}")
        need = ["target", "composite", "mask", "sources"] + [r["img"] for r in meta["refs"]]
        miss = [k for k in need if k not in parts]
        if miss:
            self.err(f"q{q}: missing parts {miss}")
        cam = self.cam_of.get(meta["tick"])
        if cam is not None and (max(abs(a - b) for a, b in zip(cam[:3], meta["cam"][:3])) > 0.01 or
                                max(abs(a - b) for a, b in zip(cam[3:5], meta["cam"][3:5])) > 0.05):
            self.err(f"q{q}: target camera {meta['cam']} is not the streamed frame {meta['tick']}'s {cam[:5]}")
        self.n_cam_checked = getattr(self, "n_cam_checked", 0) + (cam is not None)
        if meta["f"] < 0 or any(r["f"] < 0 for r in meta["refs"]):
            self.err(f"q{q}: a negative video frame: target {meta['f']}, references {[r['f'] for r in meta['refs']]}")
        for r in meta["refs"]:
            if r["t"] >= meta["t"] or r["tick"] >= meta["tick"]:
                self.err(f"q{q}: reference {r['key']} (t {r['t']}, tick {r['tick']}) not earlier than the target "
                         f"(t {meta['t']}, tick {meta['tick']})")
            if r["key"] not in self.thumbs_seen and ("thumb:" + r["key"]) not in parts:
                self.err(f"q{q}: no thumbnail for new reference {r['key']}")
            if r["key"].split("-")[:2] != [str(x) for x in meta["epoch"]]:
                self.err(f"q{q}: reference {r['key']} from another epoch {meta['epoch']}")
        for name in parts:
            if name.startswith("thumb:"):
                k = name[6:]
                if k in self.thumbs_seen:
                    self.err(f"q{q}: thumbnail {k} sent twice")
                self.thumbs_seen.add(k)
        b = {"ts": ts(), "q": q, "label": self.label, "t": meta["t"], "f": meta["f"], "tick": meta["tick"],
             "cam": meta["cam"], "refs": [(r["key"], r["src"], r["valid"], r["unique"], r["age"]) for r in meta["refs"]],
             "actual": meta["query_cov"]["actual"], "pred": meta["query_cov"]["predicted"],
             "reached": meta["query_cov"]["reached"], "gaps": meta["query_cov"]["gaps"], "empty": meta["empty"],
             "pool": meta["pool"], "window": meta["window"], "pool_ver": meta["pool_ver"], "frozen": meta["frozen"],
             "source": meta["source"], "pinned": meta["pinned"], "timing": meta["timing"],
             "pool_eff": meta["pool_cov"].get("eff"), "pool_raw": meta["pool_cov"].get("raw"), "epoch": meta["epoch"],
             "stats": meta.get("stats", {})}
        self.bundles.append(b)
        if self.label and self.label not in self.keep:          # keep the first bundle of each phase (+ the last)
            self.keep[self.label] = (meta, parts)
        self.keep[self.label + "_last"] = (meta, parts)

    async def inputs(self):
        while True:
            await self.ws.send(json.dumps({"t": "in", "held": sorted(self.held), "pressed": [], "dx": self.dx, "dy": 0,
                                           "click": 0, "ts": 0}))
            self.dx = 0.0
            await asyncio.sleep(1 / 60)

    async def ref(self, **kw):
        await self.ws.send(json.dumps({"t": "ref", **kw}))

    async def walk(self, keys, secs, turn=0.0):
        """Hold keys for secs, turning by `turn` mouse units per second meanwhile."""
        self.held = set(keys)
        t_end = time.time() + secs
        while time.time() < t_end:
            self.dx += turn / 60
            await asyncio.sleep(1 / 60)
        self.held = set()

    def phase_summary(self, label):
        bs = [b for b in self.bundles if b["label"] == label]
        if not bs:
            return f"{label}: no bundles"
        nref = [len(b["refs"]) for b in bs]
        act = [b["actual"] for b in bs]
        return (f"{label}: {len(bs)} bundles, refs/query min {min(nref)} max {max(nref)} mean {sum(nref)/len(nref):.1f}, "
                f"actual cov mean {sum(act)/len(act):.3f} last {act[-1]:.3f}, pool {bs[-1]['pool']} window {bs[-1]['window']} "
                f"pool v{bs[0]['pool_ver']}->{bs[-1]['pool_ver']}, pool eff {bs[-1]['pool_eff']:.3f}, empty {sum(b['empty'] for b in bs)}")


async def main():
    url = f"ws://127.0.0.1:{PORT}/ws?token={TOKEN}"
    async with websockets.connect(url, max_size=2 ** 26) as ws:
        c = C(ws)
        rt = asyncio.create_task(c.reader())
        it = asyncio.create_task(c.inputs())
        while c.phase != "live":
            await asyncio.sleep(0.2)
        print(f"[{ts()}] live; cam {c.cam}", flush=True)
        if NOREF:                                 # only measure the main loop: the same path, panel never opened
            c.label = "0_start_still"
            await asyncio.sleep(2.0)
            c.label = "1_explore"
            await c.walk(["w"], 2.5)
            await c.walk([], 2.0, turn=350)
            await c.walk(["w"], 2.0)
            await c.walk([], 2.0, turn=-500)
            await c.walk(["w"], 1.5)
            c.label = "2_turn_back"
            await c.walk([], 3.0, turn=-400)
            await c.walk(["s"], 2.0)
            c.label = "3_still"
            await asyncio.sleep(2.0)
        else:
            await c.ref(op="panel", on=True)
            c.label = "0_start_still"
            await asyncio.sleep(2.0)
            c.label = "1_explore"
            await c.walk(["w"], 2.5)
            await c.walk([], 2.0, turn=350)
            await c.walk(["w"], 2.0)
            await c.walk([], 2.0, turn=-500)
            await c.walk(["w"], 1.5)
            c.label = "2_turn_back"
            await c.walk([], 3.0, turn=-400)
            await c.walk(["s"], 2.0)
            c.label = "3_still"
            await asyncio.sleep(2.0)
            if not QUICK:
                await c.ref(op="freeze", on=True)
                await asyncio.sleep(0.4)
                c.label = "4_frozen_turning"
                await c.walk([], 3.0, turn=450)
                await c.walk(["w"], 1.0)
                await c.ref(op="source", v="pool")
                await asyncio.sleep(0.4)
                c.label = "5_frozen_pool_only"
                await c.walk([], 3.0, turn=-450)
                await c.ref(op="pin", on=True)
                await asyncio.sleep(0.4)
                c.label = "6_pinned"
                await c.walk([], 2.0, turn=300)
                await c.ref(op="pin", on=False)
                await c.ref(op="source", v="both")
                await c.ref(op="freeze", on=False)
                await c.ref(op="save")
                c.label = "7_resumed"
                await c.walk(["d"], 1.5)
                await c.walk([], 1.5, turn=-300)
                await c.ref(op="pool_mode", v="append_only")
                c.label = "8_append_only"
                await c.walk(["w"], 2.0, turn=200)
                await c.ref(op="pool_mode", v="optimize")
                await c.ref(op="clear")
                await asyncio.sleep(0.4)
                c.label = "9_after_clear"
                await asyncio.sleep(1.5)
            await c.ref(op="save")
            await asyncio.sleep(1.0)
            c.restart_from = c.bundles[-1]["epoch"] if c.bundles else None       # a new rollout while watching
            c.label = "10_restart"
            await ws.send(json.dumps({"t": "restart"}))
            t_end = time.time() + 20
            while time.time() < t_end and not any(b["label"] == "10_restart" and b["epoch"] != c.restart_from
                                                  for b in c.bundles):
                await asyncio.sleep(0.1)
            await asyncio.sleep(1.0)
        rt.cancel()
        it.cancel()
    # ---- whole-phase checks (the first bundle of a phase may come from a query started before the switch)
    def phase(label):
        return [b for b in c.bundles if b["label"] == label][1:]
    for label in ("4_frozen_turning", "5_frozen_pool_only", "6_pinned"):
        vers = sorted({b["pool_ver"] for b in phase(label)})
        if len(vers) > 1:
            c.err(f"{label}: the pool changed while writes were frozen: versions {vers}")
    for b in phase("5_frozen_pool_only"):
        if b["pinned"]:                     # (the pin of the next phase is sent before its label)
            continue
        if b["source"] != "pool" or any(r[1] != "pool" for r in b["refs"]):
            c.err(f"q{b['q']}: pool-only phase used {b['source']}: {[r[1] for r in b['refs']]}")
    pin = phase("6_pinned")
    if len({tuple(sorted(r[0] for r in b["refs"])) for b in pin}) > 1 or not all(b["pinned"] for b in pin):
        c.err("6_pinned: the pinned selection changed or was not marked pinned")
    pre = [b for b in c.bundles if b["label"] not in ("9_after_clear", "10_restart")]
    if pre and phase("9_after_clear"):
        v0 = max(b["pool_ver"] for b in pre)
        before = {r[0] for b in pre for r in b["refs"]}
        for b in phase("9_after_clear"):
            back = [r[0] for r in b["refs"] if r[0] in before]
            if b["pool_ver"] > v0 and back:
                c.err(f"q{b['q']}: frames from before the clear came back: {back}")
    # ---- video frames: one per app tick within a rollout; frame 0 of the restarted one is its first rendered live tick
    vf0 = {}
    for b in c.bundles:
        vf0.setdefault(tuple(b["epoch"]), set()).add(b["tick"] - b["f"])
    for ep, v in vf0.items():
        if len(v) > 1:
            c.err(f"rollout {list(ep)}: the video frame does not advance with the app tick (tick - frame {sorted(v)})")
    if not NOREF:
        new = [b for b in c.bundles if b["label"] == "10_restart" and b["epoch"] != c.restart_from]
        if not new or not c.went_live or c.went_live[-1][1] is None:
            c.err(f"restart: no result of the new rollout ({len(new)}) or no frame after it went live ({c.went_live})")
        else:
            before, first = c.went_live[-1]
            v0 = new[0]["tick"] - new[0]["f"]
            exact = before is not None and first == before + 1         # (no frame skipped around the switch)
            ok = v0 == first if exact else (before is None or before < v0) and v0 <= first
            if not ok:
                c.err(f"restart: video frame 0 of the new rollout is app tick {v0}, not its first rendered live tick "
                      f"{first} (the frame before: {before})")
            print(f"restart: video frame 0 of the new rollout is app tick {v0}; streamed frames around the switch: "
                  f"{before} | {first}", flush=True)
    print(f"targets checked against the streamed frame of the same tick: {getattr(c, 'n_cam_checked', 0)} of "
          f"{len(c.bundles)} bundles")
    # ---- report
    rep = {"errors": c.errors, "bundles": len(c.bundles), "frames": c.frames, "saved": c.saved,
           "stats": c.stats, "phases": [c.phase_summary(l) for l in dict.fromkeys(b["label"] for b in c.bundles)],
           "resets": c.resets}
    if c.bundles:
        last = c.bundles[-1]["stats"]
        rep["last_stats"] = last
    (OUT / "bundles.jsonl").write_text("\n".join(json.dumps(b) for b in c.bundles))
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    for label, (meta, parts) in c.keep.items():
        d = OUT / "phases" / label
        d.mkdir(parents=True, exist_ok=True)
        for name, data in parts.items():
            (d / (name.replace(":", "_") + ".jpg")).write_bytes(data)
        (d / "meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps({k: rep[k] for k in ("errors", "bundles", "frames", "phases", "saved")}, indent=1, default=str))
    ERRORS.extend(c.errors)
    hz = [s[1] for s in c.stats if s[1]]
    if hz:
        print("main tick_hz: mean %.1f min %.1f (n %d)" % (sum(hz) / len(hz), min(hz), len(hz)))
    summ = {"tick_hz": hz, "render_ms": [s[3] for s in c.stats if s[3] is not None],
            "encode_ms": [s[4] for s in c.stats if s[4] is not None]}
    if c.bundles:
        st = c.bundles[-1]["stats"]
        summ.update(debug_hz=st.get("debug_hz"), ms=st.get("ms"), counts=st.get("counts"),
                    query_ms=[b["timing"].get("query_ms") for b in c.bundles])
    (OUT / "summary.json").write_text(json.dumps(summ, default=str))
    if c.bundles:
        st = c.bundles[-1]["stats"]
        print("last debug stats:", json.dumps(st.get("ms"), indent=None))
        print("debug hz:", st.get("debug_hz"), "| counts:", json.dumps(st.get("counts")))
        n = st.get("counts", {})
        print(f"main loop's frame JPEGs: {n.get('main_jpegs')}, {n.get('main_jpeg_waits')} waited for a worker's "
              f"picture (ms mean / p95 / n of the last waits: {st.get('ms', {}).get('main_jpeg_wait')})")


asyncio.run(main())
sys.exit(1 if ERRORS else 0)
