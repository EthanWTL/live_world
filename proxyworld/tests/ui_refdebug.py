"""Live UI check of the Reference Debug panel (spec 10.7) in headless Chromium, plus a screen recording.

  # 1. the app (any saved world; proxy only), from live_world/:
  proxyworld/run.sh app --world proxyworld/worlds/<dir> --reference-debug --port 8793 --token reftest1
  # 2. this:
  python proxyworld/tests/ui_refdebug.py 'http://127.0.0.1:8793/?token=reftest1' OUT_DIR [--chromium /usr/bin/chromium-browser]

Opens the page like a user, opens the panel and walks with the page's own input (held keys + mouse turns): freeze +
clear (the empty state), explore, turn back, pool only, pin, a click on a reference card (focus), save, a rate set
elsewhere, a reconnect, a restart (new rollout) with the drawer open and one with it closed, close.
Checks what the panel shows: query ids only increase, the shown target is the camera of a frame at most 1 s old,
frozen = one pool version, pool only = pool frames only, pinned = the same references, the empty state, the focus
row, the saved message, the Hz buttons follow the server, no page errors.  Bundles built like the server's and fed to
the page's own handler (its ACKs kept from the server) check the rest: a late result or one of another rollout does
not replace the shown one, thumbnails (kept from late results, capped least recently shown first, forget_thumbs),
the panel texts (the view total coloured by the server's total_met, a full pool), and that a reconnect / a new
rollout forgets the old query ids, pictures and numbers, also when the drawer was closed meanwhile (ref_reset only
reaches open drawers: the status on reopening does it).
Screenshots go to OUT_DIR/shots (about 4 per second, plus named ones); with ffmpeg on PATH (or --ffmpeg) they become
OUT_DIR/refdebug_demo.mp4.  Exits 1 on any failed check.
"""
import argparse
import asyncio
import base64
import json
import os
import re
import shutil
import signal
import subprocess
import time
import urllib.request
from pathlib import Path

import websockets

ap = argparse.ArgumentParser()
ap.add_argument("url")
ap.add_argument("out", type=Path)
ap.add_argument("--chromium", default=shutil.which("chromium-browser") or shutil.which("chromium") or "chromium")
ap.add_argument("--cdp-port", type=int, default=9341)
ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg"))
A = ap.parse_args()
OUT = A.out
(OUT / "shots").mkdir(parents=True, exist_ok=True)
T0 = time.time()
FAIL = []


def log(*a):
    print(f"[{time.time() - T0:6.1f}]", *a, flush=True)


def check(ok, what):
    log(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        FAIL.append(what)


STATE = """(() => {
  const m = rd.meta, $$ = s => document.querySelector(s);
  return {open: document.body.classList.contains('rdopen'), q: rd.q, frame: lastDrawn.proxy, cam: cam,
    meta: m ? {qid: m.qid, f: m.f, tick: m.tick, cam: m.cam, n: m.n_refs, empty: m.empty, pinned: m.pinned,
               source: m.source, pool_ver: m.pool_ver, frozen: m.frozen, actual: m.query_cov.actual,
               refs: m.refs.map(r => [r.key, r.src])} : null,
    rdq: $$('#rdq').textContent, age: $$('#rdage').textContent, stale: $$('#rdage').className.includes('warnl'),
    empty: getComputedStyle($$('#rdempty')).display !== 'none' ? $$('#rdempty').textContent : null,
    imgs: ['target', 'composite', 'mask', 'sources'].map(k => $$('#rdi_' + k).naturalWidth),
    cards: document.querySelectorAll('#rdcards .card').length,
    cardImgs: [...document.querySelectorAll('#rdcards .card .pair img')].filter(i => i.naturalWidth > 0).length,
    focus: getComputedStyle($$('#rdfocus')).display !== 'none',
    focusImgs: ['focus_src', 'focus_tgt'].map(k => $$('#rdi_' + k).naturalWidth), fsrc: $$('#rdc_fsrc').textContent,
    freeze: $$('#rdfreeze').classList.contains('on'), pin: $$('#rdpin').classList.contains('on'),
    qcov: $$('#rdqcov').textContent.replace(/\\s+/g, ' ').slice(0, 400),
    pcov: $$('#rdpcov').textContent.replace(/\\s+/g, ' ').slice(0, 400),
    log: $$('#log').textContent.slice(0, 600)};
})()"""

# The drawer as a page that has not been sent anything shows it (read before the panel opens).
BLANK = """(() => { const $$ = s => document.querySelector(s);
  return {qcov: $$('#rdqcov').textContent.trim(), pcov: $$('#rdpcov').textContent.trim(),
          legend: $$('#rdlegend').textContent.trim(), target: $$('#rdc_target').textContent.trim()}; })()"""

# Bundles exactly as the server sends them (refdebug._deliver + Client.post_frame: u32 LE header length, the JSON
# header, the parts back to back), fed to the page's own handler; their ACKs stay here (the server never sent them).
FAKE = """(async () => {
  const c = document.createElement('canvas'); c.width = 64; c.height = 36;
  const g = c.getContext('2d'); g.fillStyle = '#ff00ff'; g.fillRect(0, 0, 64, 36);
  const jpg = new Uint8Array(await (await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9))).arrayBuffer());
  window.__fake = {
    bundle(q, meta, thumbs = []) {
      const names = ['target', 'composite', 'mask', 'sources', ...meta.refs.map(r => r.img), ...thumbs.map(k => 'thumb:' + k)];
      const h = new TextEncoder().encode(JSON.stringify({s: 'dbg', q, meta, parts: names.map(n => [n, jpg.length])}));
      const buf = new ArrayBuffer(4 + h.length + names.length * jpg.length), u8 = new Uint8Array(buf);
      new DataView(buf).setUint32(0, h.length, true);
      u8.set(h, 4);
      names.forEach((_, i) => u8.set(jpg, 4 + h.length + i * jpg.length));
      return buf;
    },
    meta(base, q, epoch) {                   // a shown result as another query / rollout made it
      const m = JSON.parse(JSON.stringify(base));
      m.qid = q; m.epoch = epoch; m.f = m.tick = 999999;
      return m;
    },
    feed(buf) {
      const acks = [], sent = [], send0 = send;
      send = o => { if (o.t === 'ack' && o.s === 'dbg') acks.push(o.f); else { sent.push(o); send0(o); } };
      try { onFrame(buf); } finally { send = send0; }
      return {acks, sent};
    },
  };
  return jpg.length;
})()"""

SHOWN = """(() => { const $$ = s => document.querySelector(s);
  return [rd.q, rd.meta && rd.meta.qid, $$('#rdq').textContent, $$('#rdi_target').getAttribute('src'),
          $$('#rdcards').innerHTML, $$('#rdqcov').innerHTML].join('|'); })"""

# An older query of this rollout, then a result of the rollout before (a higher query id): neither may be shown.
LATE = """(() => {
  const F = window.__fake, m0 = rd.meta, q0 = rd.q, e = m0.epoch, eo = [e[0], e[1] - 1], shown = %s;
  const before = shown(), kl = e.join('-') + '-999990', ko = eo.join('-') + '-999991';
  const a = F.feed(F.bundle(q0 - 1, F.meta(m0, q0 - 1, e), [kl]));
  const b = F.feed(F.bundle(q0 + 1, F.meta(m0, q0 + 1, eo), [ko]));
  const out = {same: shown() === before, q: rd.q, q0, acks: a.acks.concat(b.acks), late: rd.thumbs.has(kl),
               other: rd.thumbs.has(ko)};
  for (const k of [kl, ko]) if (rd.thumbs.has(k)) { URL.revokeObjectURL(rd.thumbs.get(k)); rd.thumbs.delete(k); }
  return out;
})()""" % SHOWN

# The panel texts for a result that hit the reference guard and has objects too small to judge.
TEXTS = """(() => {
  const m = JSON.parse(JSON.stringify(rd.meta)), t = () => document.querySelector('#rdqcov').textContent.replace(/\\s+/g, ' ');
  m.limit_hit = true; m.max_refs = m.refs.length + 5; m.min_item_px = 61; m.query_cov.too_small = [['oven', 7], ['bead', 0, 4]];
  m.query_cov.items = [['crate', 900, 0.9], ['shelf', 800, 0.95]]; m.query_cov.gaps = [['crate', 900, 0.9]];
  rdShow(m, {});
  const a = t(), cls = n => [...document.querySelectorAll('#rdqcov span')].find(e => e.textContent.startsWith(n)).className;
  const colour = {crate: cls('crate'), shelf: cls('shelf')};
  delete m.max_refs; delete m.min_item_px;
  rdShow(m, {});
  const b = t();
  const pool0 = document.querySelector('#rdpcov').innerHTML, pt = () => document.querySelector('#rdpcov').textContent.replace(/\\s+/g, ' ');
  const c0 = {pool: 0, window: 0, cand: 0, version: 3, area_version: null, raw: null, eff: null, eff_good: null, area_raw: null,
              area_eff: null, target: 0.9, objects: [], objects_reached: 0, regions: {}, reached: false, mode: 'optimize',
              frozen: false, counts: {joined: 0, replaced: 0, pruned: 0, rejected: 0, full: 0}, exclusions: []};
  rdPool(c0);
  const pool = pt();
  rdPool(Object.assign({}, c0, {pool: 3000, counts: Object.assign({}, c0.counts, {full: 7})}));
  const full = pt(), fullCls = [...document.querySelectorAll('#rdpcov b')].filter(e => e.textContent.includes('refused')).map(e => e.className);
  document.querySelector('#rdpcov').innerHTML = pool0; rdShow(rd.meta, {});
  return {a, b, colour, pool, full, fullCls, guard: m.refs.length + 5};
})()"""

# The big view total for a result whose total met / missed its target (the server's query_cov.total_met) or that
# has no total_met (today's rendering).  0.95 is what a missed 0.94999 is sent as (rounded to 4 decimals).
TOTAL = """(() => {
  const m = JSON.parse(JSON.stringify(rd.meta)), qc = m.query_cov, out = {};
  const big = () => { const e = document.querySelector('#rdqcov .big'); return [e.textContent, e.className]; };
  qc.target_total = 0.95;
  for (const [k, v, met] of [['missed', 0.95, false], ['missed2', 0.9496, false], ['low', 0.5, false], ['met', 0.9512, true],
                             ['absent', 0.95, null]]) {
    qc.actual = v; if (met === null) delete qc.total_met; else qc.total_met = met;
    rdShow(m, {}); out[k] = big();
  }
  rdShow(rd.meta, {});
  return out;
})()"""

# Thumbnails: the shown references' are the most recently used; past 400 the least recently used go (one
# forget_thumbs message, URLs revoked).  The filler comes in a late result of this rollout (kept, not shown).
LRU = """(async () => {
  const F = window.__fake, e = rd.meta.epoch, cur = rd.meta.refs.map(r => r.key).filter(k => rd.thumbs.has(k));
  const order = [...rd.thumbs.keys()], tail = order.slice(order.length - cur.length);
  const fill = [];
  for (let i = 0; order.length + fill.length < 420; i++) fill.push(e.join('-') + '-' + (900000 + i));
  const want = order.concat(fill).slice(0, order.length + fill.length - 350), u0 = rd.thumbs.get(want[0]);
  const r = F.feed(F.bundle(rd.q - 1, F.meta(rd.meta, rd.q - 1, e), fill));
  const size = rd.thumbs.size;     // before the await: a live result may bring a new thumbnail meanwhile
  let revoked = false;
  try { await fetch(u0); } catch (err) { revoked = true; }
  return {recent: cur.every(k => tail.includes(k)), n: cur.length, size, revoked, want,
          forget: r.sent.filter(o => o.t === 'ref' && o.op === 'forget_thumbs').map(o => o.keys)};
})()"""

DRAWER = """{q: rd.q, epoch: rd.epoch, meta: !!rd.meta, thumbs: rd.thumbs.size, cards: $$('#rdcards').children.length,
  imgs: ['target', 'composite', 'mask', 'sources', 'focus_src', 'focus_tgt'].filter(k => $$('#rdi_' + k).hasAttribute('src')),
  qcov: $$('#rdqcov').textContent.trim(), pcov: $$('#rdpcov').textContent.trim(), legend: $$('#rdlegend').textContent.trim(),
  target: $$('#rdc_target').textContent.trim(), age: $$('#rdage').textContent, frame: lastDrawn.proxy}"""

# The drawer closed while the world / rollout changed: ref_reset reaches only open drawers, so on reopening the
# server's status is the first this page hears of the new epoch.  Fed to the page's handler: a status of the same
# epoch (a paused user) keeps the result, one of a new epoch empties the drawer.
CLOSED = """(() => {
  const $$ = s => document.querySelector(s), m0 = rd.meta, q0 = rd.q, cards0 = $$('#rdcards').children.length;
  const st = ep => ({t: 'ref_status', epoch: ep, pool_cov: null, stats: null, source: 'both', frozen: false, pinned: false,
                     pool_mode: 'optimize', live: true});
  onJson(st(m0.epoch));
  const same = rd.q === q0 && rd.meta === m0 && $$('#rdcards').children.length === cards0 && cards0 > 0;
  rdToggle(false);
  rdToggle(true);
  onJson(st([m0.epoch[0] + 1, 1]));
  return Object.assign(%s, {same, rdq: $$('#rdq').textContent, epoch0: m0.epoch});
})()""" % DRAWER

# A real restart while the drawer is closed: the drawer as the first status after reopening leaves it.
REOPEN = """(() => {
  window.__reopen = null;
  const on0 = onJson, $$ = s => document.querySelector(s);
  onJson = m => {
    on0(m);
    if (m.t !== 'ref_status') return;
    onJson = on0;
    window.__reopen = Object.assign(%s, {rdq: $$('#rdq').textContent, status_epoch: m.epoch});
  };
  rdToggle(true);
  return rd.meta && rd.meta.epoch;
})()""" % DRAWER

# A reconnect (here to the same app; a restarted app counts its query ids from 1 and its keys repeat): right after
# the hello the drawer has forgotten everything, and a first result with query id 1 is shown.
RECONNECT = """(() => {
  window.__hello = null;
  const on0 = onJson, F = window.__fake, m0 = rd.meta, $$ = s => document.querySelector(s);
  onJson = m => {
    on0(m);
    if (m.t !== 'hello') return;
    onJson = on0;
    const s = %s;
    s.acks = F.feed(F.bundle(1, F.meta(m0, 1, m0.epoch))).acks;
    s.shown1 = rd.q === 1 && !!rd.meta && rd.meta.qid === 1;
    window.__hello = s;
  };
  const q0 = rd.q;
  ws.close();
  return q0;
})()""" % DRAWER

# A new rollout (restart): right after its ref_reset the drawer shows nothing of the old one.
RESET = """(() => {
  window.__reset = null;
  const on0 = onJson, $$ = s => document.querySelector(s);
  onJson = m => {
    on0(m);
    if (m.t !== 'ref_reset') return;
    onJson = on0;
    window.__reset = Object.assign(%s, {rdq: $$('#rdq').textContent, why: m.why});
  };
  return rd.epoch;
})()""" % DRAWER

HZ = """(() => ({on: [...document.querySelectorAll('#rdhz button.on')].map(b => +b.dataset.v),
              label: document.querySelector('#rdhz .k').textContent}))()"""


class Page:
    def __init__(self, ws):
        self.ws, self.n, self.pending, self.errors = ws, 0, {}, []
        self.shot_i = 0
        self.t_shots = []

    async def reader(self):
        async for m in self.ws:
            j = json.loads(m)
            if "id" in j and j["id"] in self.pending:
                self.pending.pop(j["id"]).set_result(j)
            elif j.get("method") == "Runtime.exceptionThrown":
                d = j["params"]["exceptionDetails"]
                self.errors.append(("exception", d.get("exception", {}).get("description") or d.get("text")))
                log("PAGE EXCEPTION", self.errors[-1][1])
            elif j.get("method") == "Runtime.consoleAPICalled" and j["params"]["type"] in ("error", "warning"):
                txt = " ".join(str(a.get("value", a.get("description", ""))) for a in j["params"]["args"])
                self.errors.append((j["params"]["type"], txt))
                log("CONSOLE", j["params"]["type"], txt)

    async def call(self, method, **params):
        self.n += 1
        fut = asyncio.get_running_loop().create_future()
        self.pending[self.n] = fut
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        r = await asyncio.wait_for(fut, 30)
        if "error" in r:
            raise RuntimeError(r["error"])
        return r.get("result", {})

    async def js(self, expr):
        r = await self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")

    async def shot(self, name=None):
        r = await self.call("Page.captureScreenshot", format="jpeg", quality=85)
        data = base64.b64decode(r["data"])
        self.shot_i += 1
        self.t_shots.append(time.time())
        (OUT / "shots" / f"{self.shot_i:05d}.jpg").write_bytes(data)
        if name:
            (OUT / f"{name}.jpg").write_bytes(data)
            log("shot", name)

    async def until(self, expr, timeout, what):
        t0 = time.time()
        while time.time() - t0 < timeout:
            v = await self.js(expr)
            if v:
                return v
            await asyncio.sleep(0.2)
        raise TimeoutError(what)


class Watch:
    """Samples the panel while the camera moves; screenshots ~4 per second for the recording."""

    def __init__(self, p):
        self.p, self.samples = p, []

    async def run(self, secs, label):
        t_end = time.time() + secs
        while time.time() < t_end:
            s = await self.p.js(STATE)
            s["label"], s["t"] = label, time.time() - T0
            self.samples.append(s)
            await self.p.shot()
            await asyncio.sleep(0.15)

    def of(self, label):
        return [s for s in self.samples if s["label"] == label and s["meta"]]


async def move(p, keys=(), turn=0.0):
    """Hold keys / turn (mouse units per 16 ms) through the page's own input loop until the next move()."""
    await p.js(f"(() => {{ held.clear(); for (const k of {json.dumps(list(keys))}) held.add(k); "
               f"clearInterval(window.__turn); window.__turn = setInterval(() => {{ mdx += {turn}; }}, 16); }})()")


DEG_PER_UNIT = [None]                       # the world's mouse sensitivity (its own logic decides), measured


async def calibrate(p):
    y0 = (await p.js("cam"))[3]
    await move(p, [], turn=4.0)
    await asyncio.sleep(1.0)
    await move(p)
    await asyncio.sleep(0.3)
    y1 = (await p.js("cam"))[3]
    t_units = 4.0 * 1.0 / 0.016
    DEG_PER_UNIT[0] = (y1 - y0) / t_units if abs(y1 - y0) > 1 else 0.15
    log(f"mouse: {DEG_PER_UNIT[0]:.3f} deg per unit")
    await move(p, [], turn=-4.0)                # and back
    await asyncio.sleep(1.0)
    await move(p)


async def turn(p, w, label, deg, secs, keys=()):
    """Turn by about deg degrees over secs (holding keys meanwhile), sampling the panel."""
    await move(p, keys, turn=deg / secs * 0.016 / DEG_PER_UNIT[0])
    await w.run(secs, label)
    await move(p)


async def walk(p, w, label, keys, secs):
    await move(p, keys)
    await w.run(secs, label)
    await move(p)


async def poll(p, expr, done, timeout):
    """The value of expr once done(value), else the last one after timeout seconds."""
    t0 = time.time()
    while True:
        v = await p.js(expr)
        if done(v) or time.time() - t0 > timeout:
            return v
        await asyncio.sleep(0.2)


async def main():
    global fps
    fps = 4.0
    prof = OUT / "chrome_profile"
    chrome = subprocess.Popen([A.chromium, "--headless=new", f"--remote-debugging-port={A.cdp_port}",
                               f"--user-data-dir={prof}", "--no-first-run", "--disable-gpu", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=open(OUT / "chrome.log", "w"))
    try:
        for _ in range(50):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{A.cdp_port}/json"))
                break
            except OSError:
                await asyncio.sleep(0.2)
        page_t = next(t for t in targets if t["type"] == "page")
        async with websockets.connect(page_t["webSocketDebuggerUrl"], max_size=None) as ws:
            p = Page(ws)
            rd_task = asyncio.create_task(p.reader())
            await p.call("Runtime.enable")
            await p.call("Page.enable")
            await p.call("Emulation.setDeviceMetricsOverride", width=1600, height=1000, deviceScaleFactor=1,
                         mobile=False)
            await p.call("Page.navigate", url=A.url)
            await p.until("document.querySelector('#conn') && document.querySelector('#conn').textContent === "
                          "'connected'", 30, "connected")
            await p.until("phase === 'live' && lastDrawn.proxy > 0", 120, "live")
            check(await p.js("getComputedStyle(document.querySelector('#rdbtn')).display !== 'none'"),
                  "the 'reference debug' button is shown (app started with --reference-debug)")
            blank = await p.js(BLANK)
            await calibrate(p)
            await p.js("document.querySelector('#rdbtn').click()")
            await p.until("rd.q > 0 && document.querySelector('#rdi_composite').naturalWidth > 0", 10, "first bundle")
            s = await p.js(STATE)
            check(s["open"] and all(s["imgs"]), f"panel open, the four pictures shown ({s['imgs']})")
            await p.shot("ui_01_open")
            w = Watch(p)
            # -- the empty state: freeze writes, clear the memory
            await p.js("document.querySelector('#rdfreeze').click()")
            await asyncio.sleep(0.4)
            await p.js("document.querySelector('#rdclear').click()")
            await w.run(1.5, "empty")
            e = w.of("empty")[-1]
            check(e["empty"] is not None and e["meta"]["empty"] and e["meta"]["n"] == 0,
                  f"empty state shown after a clear while frozen: {e['empty']!r}")
            await p.shot("ui_02_empty")
            await p.js("document.querySelector('#rdfreeze').click()")
            # -- explore (the memory fills), then turn back to where it started
            await w.run(1.0, "explore")
            await walk(p, w, "explore", ["w"], 1.2)
            await turn(p, w, "explore", -60, 2.5)
            await walk(p, w, "explore", ["w"], 0.8)
            await p.shot("ui_03_explore")
            await turn(p, w, "explore", 130, 4.0)
            await walk(p, w, "explore", ["w"], 0.6)
            await turn(p, w, "turn_back", -70, 2.5)
            await walk(p, w, "turn_back", ["s"], 1.5)
            await w.run(1.0, "turn_back")
            await p.shot("ui_04_turned_back")
            # -- freeze writes + pool only, keep turning: warps must keep following the camera
            await p.js("document.querySelector('#rdfreeze').click()")
            await p.js("document.querySelector('#rdsrc button[data-v=pool]').click()")
            await p.until("rd.meta && rd.meta.frozen && rd.meta.source === 'pool'", 10, "a frozen pool-only result")
            await turn(p, w, "pool_only", 70, 2.5)
            await p.shot("ui_05_frozen_pool_only")
            await turn(p, w, "pool_only", -70, 2.5)
            # -- pin the selection and turn
            at_pin = await p.js("(() => { const s = {q: rd.q, keys: rd.meta.refs.map(r => r.key)}; "
                                "document.querySelector('#rdpin').click(); return s; })()")
            await p.until("rd.meta && rd.meta.pinned", 10, "a pinned result")
            await turn(p, w, "pinned", -45, 2.0)
            await p.shot("ui_06_pinned")
            await turn(p, w, "pinned", 45, 2.0)
            await p.js("document.querySelector('#rdpin').click()")
            await p.js("document.querySelector('#rdsrc button[data-v=both]').click()")
            await p.js("document.querySelector('#rdfreeze').click()")
            await p.until("rd.meta && !rd.meta.pinned && !rd.meta.frozen && rd.meta.source === 'both'", 10,
                          "a result with the writes on again")
            await w.run(1.5, "resumed")
            # -- focus one reference, save, close
            await p.js("document.querySelector('#rdcards .card div').click()")
            await w.run(1.5, "focus")
            await p.shot("ui_07_focus")
            await p.js("document.querySelector('#rdsave').click()")
            await w.run(2.0, "save")
            s = await p.js(STATE)
            check("reference snapshot q" in s["log"] and "saved" in s["log"], "the saved message is shown")
            # -- the rate set elsewhere (another page; --ref-hz): the Hz buttons follow the server
            hz0 = await p.js("rd.meta.stats.target_hz")
            for v in (2, 3, hz0):
                await p.js(f"ws.send(JSON.stringify({{t: 'ref', op: 'hz', v: {json.dumps(v)}}}))")
                has = v in (2, 4, 6, 10)
                want = {"on": [v] if has else [], "label": "Hz" if has else f"Hz {v}"}
                got = await poll(p, HZ, lambda x: x == want, 5)
                check(got == want, f"the Hz buttons follow the server's rate {v} ({got})")
            t = await p.js("document.querySelector('#rdtime').textContent")
            check(bool(re.search(r"main-loop jpeg wait (-|[\d.]+ / [\d.]+)\n", t)) and
                  bool(re.search(r"main-loop jpegs \d+ \(\d+ waited for a worker's\)", t)),
                  f"the timing line shows how often and how long the main loop waited for the JPEG encoder "
                  f"({t[t.find('main-loop jpeg wait'):][:40]!r} {t[t.find('main-loop jpegs'):][:50]!r})")
            # -- results the server does not send now, fed to the page's own handler
            await p.js(FAKE)
            r = await p.js(LATE)
            check(r["same"] and r["acks"] == [r["q0"] - 1, r["q0"] + 1],
                  f"late results dropped: an older query's or another rollout's result does not replace the shown "
                  f"q{r['q0']} (shown q{r['q']}, ACKs {r['acks']})")
            check(r["late"] and not r["other"],
                  "the thumbnail in a late result of this rollout is kept (sent only once), another rollout's is not")
            r = await p.js(TEXTS)
            check(f"hit the guard of {r['guard']} references" in r["a"] and "too small to judge (< 61 px): oven 7 px"
                  in r["a"], f"the reference guard and the too-small threshold come from the meta ({r['a'][-150:]!r})")
            check("hit the guard on the number of references" in r["b"] and "too small to judge: oven 7 px" in r["b"],
                  f"... and are left out when the meta has none ({r['b'][-150:]!r})")
            check("bead 0 px (4 visible)" in r["a"] and r["colour"] == {"crate": "no", "shelf": "yes"},
                  f"an object seen only on surface edges shows its visible px, and objects are coloured by the "
                  f"server's gaps, not by the rounded number ({r['colour']}, {r['a'][-80:]!r})")
            check("null" not in r["pool"] and "(updating)" in r["pool"],
                  f"pool statistics not published yet show '-' and 'updating', never 'null' ({r['pool'][:160]!r})")
            check("refused" not in r["pool"] and "3000 frames in the pool (full: 7 new frames refused)" in r["full"]
                  and r["fullCls"] == ["no"], f"a full pool refusing frames is shown, in red ({r['full'][:200]!r}, "
                                              f"{r['fullCls']})")
            r = await p.js(TOTAL)
            want = {"missed": ["94.9%", "big no"], "missed2": ["94.9%", "big no"], "low": ["50.0%", "big no"],
                    "met": ["95.1%", "big yes"], "absent": ["95.0%", "big"]}
            check(r == want, f"the view total is red when the server says it missed its target (never shown as the "
                             f"target), green when met, as before without total_met ({r})")
            r = await p.js(LRU)
            check(r["recent"] and r["n"] > 0, f"the shown references' thumbnails are the most recently used ({r['n']})")
            check(r["size"] == 350 and r["forget"] == [r["want"]] and r["revoked"],
                  f"thumbnails past 400: the 70 least recently used go in one forget_thumbs message, revoked "
                  f"(kept {r['size']}, messages {[len(k) for k in r['forget']]}, revoked {r['revoked']})")
            # -- the drawer closed while the world changed (fed): reopened, it shows nothing of the old one
            r = await p.js(CLOSED)
            check(r["same"], "a status of the shown result's world and rollout (a paused user) keeps the result")
            check(r["q"] == 0 and r["epoch"] == [r["epoch0"][0] + 1, 1] and not r["meta"] and r["thumbs"] == 0 and
                  r["cards"] == 0 and not r["imgs"] and not r["age"] and {k: r[k] for k in blank} == blank and
                  r["rdq"] == "memory reset (new world or rollout)",
                  f"drawer closed, a status of a new world / rollout, reopened: the old result is gone ({r})")
            ep0 = ",".join(map(str, r["epoch0"]))
            ok = await poll(p, f"!!rd.meta && rd.meta.epoch.join() === '{ep0}' && "
                               f"document.querySelectorAll('#rdcards .card').length > 0", bool, 15)
            check(ok, "... and the server's own results are shown again")
            # -- a reconnect: the drawer starts again (a restarted app counts its query ids from 1, its keys repeat)
            q0 = await p.js(RECONNECT)
            h = await poll(p, "window.__hello", bool, 15)
            check(bool(h) and h["q"] == 0 and h["epoch"] is None and not h["meta"] and h["thumbs"] == 0 and
                  h["cards"] == 0 and not h["imgs"] and not h["age"] and h["frame"] == -1 and
                  {k: h[k] for k in blank} == blank, f"a reconnect forgets query ids, epoch, thumbnails, pictures, "
                                                     f"numbers and frame numbers ({h})")
            check(bool(h) and h["shown1"] and h["acks"] == [1], "after a reconnect a result with query id 1 is shown")
            ok = await poll(p, f"rd.q > {q0} && document.querySelectorAll('#rdcards .card').length > 0 && "
                               f"[...document.querySelectorAll('#rdcards .card .pair img:first-child')]"
                               f".every(i => i.getAttribute('src'))", bool, 15)
            check(ok, "after the reconnect new results are shown, every card with its original")
            # -- a new rollout (restart): the drawer forgets the old one at once
            ep = await p.js(RESET)
            await p.js("document.querySelector('#restart').click()")
            r = await poll(p, "window.__reset", bool, 20)
            check(bool(r) and r["q"] == 0 and r["epoch"] != ep and not r["meta"] and r["thumbs"] == 0 and
                  r["cards"] == 0 and not r["imgs"] and not r["age"] and {k: r[k] for k in blank} == blank,
                  f"a new rollout: the drawer shows nothing of the old one ({r})")
            ok = await poll(p, f"!!rd.meta && rd.meta.epoch.join() !== {json.dumps(','.join(map(str, ep or [])))}",
                            bool, 20)
            check(ok, "results of the new rollout are shown")
            # -- a restart with the drawer closed (no ref_reset reaches this page), then reopened
            await p.until("!!rd.meta && document.querySelectorAll('#rdcards .card').length > 0", 15, "a result")
            await p.js("window.__lives = 0; window.__on1 = onJson; "
                       "onJson = m => { window.__on1(m); if (m.t === 'live') window.__lives++; }")
            await p.js("document.querySelector('#rdbtn').click()")
            await p.js("document.querySelector('#restart').click()")
            await p.until("window.__lives > 0 && phase === 'live'", 30, "the restarted world goes live")
            await p.js("onJson = window.__on1")
            await asyncio.sleep(1.0)                 # (its first live ticks: the new memory starts filling)
            ep = await p.js(REOPEN)
            r = await poll(p, "window.__reopen", bool, 10)
            check(bool(r) and r["epoch"] == r["status_epoch"] and r["status_epoch"] != ep and r["q"] == 0 and
                  not r["meta"] and r["cards"] == 0 and not r["imgs"] and not r["age"] and
                  {k: r[k] for k in blank if k != "pcov"} == {k: v for k, v in blank.items() if k != "pcov"},
                  f"a restart while the drawer was closed: reopened, it shows nothing of the old rollout "
                  f"(shown before {ep}; {r})")
            ok = await poll(p, f"!!rd.meta && rd.meta.epoch.join() !== {json.dumps(','.join(map(str, ep or [])))}",
                            bool, 20)
            check(ok, "... then results of the new rollout")
            await p.js("document.querySelector('#rdbtn').click()")
            await asyncio.sleep(0.5)
            check(not (await p.js(STATE))["open"], "panel closes")
            await move(p)
            await p.js("clearInterval(window.__turn)")

            # ---- checks over what the panel showed
            sm = [s for s in w.samples if s["meta"]]
            qs = [s["q"] for s in sm]
            check(all(b >= a for a, b in zip(qs, qs[1:])), "the shown query id never goes back")
            lag = [s["frame"] - s["meta"]["tick"] for s in sm if s["label"] not in ("empty",)]
            check(max(lag) <= 30, f"the shown target is at most 1 s behind the live frame (max {max(lag)} ticks, "
                                  f"median {sorted(lag)[len(lag) // 2]})")
            moving = [s for s in sm if s["label"] in ("explore", "turn_back", "pool_only", "pinned")]
            check(len({s["q"] for s in moving}) >= 40, f"{len({s['q'] for s in moving})} distinct queries shown "
                                                         f"while moving")
            check(not any(s["stale"] for s in moving), "never shown as stale (> 2 s) while moving")
            for lab in ("pool_only", "pinned"):
                vers = {s["meta"]["pool_ver"] for s in w.of(lab)}
                check(len(vers) == 1, f"{lab}: one pool version while writes are frozen ({sorted(vers)})")
            po = [s for s in w.of("pool_only") if not s["meta"]["pinned"]]
            check(po and all(s["meta"]["source"] == "pool" and all(r[1] == "pool" for r in s["meta"]["refs"])
                             for s in po), "pool only: only pool frames are used")
            pins = w.of("pinned")
            check(pins and all(s["meta"]["pinned"] for s in pins) and
                  len({tuple(r[0] for r in s["meta"]["refs"]) for s in pins}) == 1, "pinned: the same references")
            got = sorted({r[0] for s in pins for r in s["meta"]["refs"]})
            check(got == sorted(at_pin["keys"]), f"pin keeps the references the page showed when it was clicked "
                                                 f"(q{at_pin['q']}: {sorted(at_pin['keys'])}; pinned: {got})")
            yaws = {round(s["meta"]["cam"][3]) for s in pins}
            check(len(yaws) > 3, f"pinned: the target camera keeps turning ({len(yaws)} different yaws)")
            fs = [s for s in w.of("focus") if s["focus"] and all(s["focusImgs"])]
            check(bool(fs), "a click on a card shows its focus pictures")
            f = (fs or w.of("focus"))[-1]
            check("used in the composite" in f["fsrc"], f"the focus source is captioned as the region used ({f['fsrc']!r})")
            seq = []                                           # standing still: each query's selection, in order
            for s in sm:
                if s["label"] in ("focus", "save") and (not seq or seq[-1][0] != s["q"]):
                    seq.append((s["q"], tuple(sorted(r[0] for r in s["meta"]["refs"]))))
            flips = sum(a[1] == c[1] != b[1] for a, b, c in zip(seq, seq[1:], seq[2:]))
            check(len(seq) >= 4 and flips <= 1, f"standing still, the selection does not flip back and forth "
                                                f"({flips} flips in {len(seq)} queries)")
            ex = w.of("explore")
            check(ex and max(s["meta"]["n"] for s in ex) >= 1 and all(s["cards"] == s["meta"]["n"] for s in ex),
                  "explore: references shown as cards")
            check(not p.errors, f"no page errors ({p.errors[:3]})")
            (OUT / "samples.json").write_text(json.dumps(w.samples, indent=0))
            ts = p.t_shots
            fps = (len(ts) - 1) / max(1e-3, ts[-1] - ts[0]) if len(ts) > 1 else 4.0
            rd_task.cancel()
    finally:
        chrome.send_signal(signal.SIGTERM)
        try:
            chrome.wait(5)
        except subprocess.TimeoutExpired:
            chrome.kill()
    if A.ffmpeg and not FAIL:                        # (real time: the screenshots' own rate)
        subprocess.run([A.ffmpeg, "-y", "-loglevel", "error", "-framerate", f"{fps:.2f}",
                        "-i", str(OUT / "shots" / "%05d.jpg"), "-vf", "scale=1600:-2", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "23", str(OUT / "refdebug_demo.mp4")], check=False)
    log("FAILED:" if FAIL else "all checks passed", FAIL if FAIL else "")
    os._exit(1 if FAIL else 0)


asyncio.run(main())
