"""Frame numbering of the app around Reference Debug (the panel itself is checked live by ui_refdebug.py).

    cd live_world && /sfs/gpfs/tardis/project/sds-rise/ethan/miniforge3/envs/behavior/bin/python -m pytest proxyworld/tests -q

The real App tick loop (run / step) and go_live, with a stand-in for the logic process (answers after a short delay,
like the subprocess) and a recorder in place of RefDebug.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from proxyworld import app as A           # noqa: E402

SCENE = "room 4 4 3\nbox crate.body 2 0 3 1 1 1 #c03030\n"
CAM = [2.0, 1.6, 1.0, 0.0, -5.0, 75.0]


class _Logic:
    """runtime.LogicProcess as the app sees it."""

    @classmethod
    async def start(cls, log_path=None):
        await asyncio.sleep(0.02)
        return cls()

    async def load(self, scene, code, seed=0, timeout=5.0):
        await asyncio.sleep(0.15)                     # several ticks pass while the world loads
        return {"ok": True, "objs": [], "cam": list(CAM), "help": "", "hud": "", "say": []}

    async def tick(self, inp, dt, timeout=0.5, setcam=None):
        await asyncio.sleep(0.001)
        return {"ok": True, "upd": [], "del": [], "cam": list(CAM), "say": []}

    async def close(self):
        pass


class _Hook:
    """Records what the main loop hands to RefDebug: one list of (app tick, video frame) per rollout."""

    def __init__(self):
        self.rollouts = []

    def reset(self, why):
        self.rollouts.append([])

    def on_tick(self, out, pose, hfov, t_live, tick, vf):
        self.rollouts[-1].append((tick, vf))

    def status(self):
        return {"t": "ref_status"}


def _args():
    return argparse.Namespace(refiner="none", res="320x184", fps=30.0, token="t", device=None, hfov=75.0,
                              reference_debug=False, jpeg=80, tick_timeout=0.5, live_repairs=0, repairs=0,
                              export_on_stop=False, runs="/nonexistent", model="m", effort="low", fallback="m",
                              example=False)


async def _until(cond, secs=5.0):
    t0 = time.time()
    while not cond():
        assert time.time() - t0 < secs, "timed out"
        await asyncio.sleep(0.01)


def test_the_first_rendered_live_tick_of_a_rollout_is_video_frame_0(monkeypatch):
    monkeypatch.setattr(A, "LogicProcess", _Logic)

    async def main():
        app = A.App(_args())
        hook = app.refdbg = _Hook()
        page = A.Client(None)
        app.clients.add(page)                         # with a page open every tick is rendered
        app.scene_text, app.code = SCENE, "# logic"
        app.set_phase("starting")
        loop = asyncio.create_task(app.run())
        try:
            for n in (1, 2):                          # a world goes live, then a restart (a new rollout)
                await asyncio.sleep(0.1)
                await app.go_live()
                await _until(lambda: len(hook.rollouts) == n and len(hook.rollouts[-1]) >= 6)
            app.clients.discard(page)                 # a rollout that starts with no page open: nothing is
            await app.go_live()                       # rendered until one opens
            await asyncio.sleep(0.2)
            assert hook.rollouts[-1] == []
            app.clients.add(page)
            await _until(lambda: len(hook.rollouts[-1]) >= 6)
        finally:
            loop.cancel()
        return hook.rollouts

    rollouts = asyncio.run(main())
    assert len(rollouts) == 3
    for ticks in rollouts:
        t0 = ticks[0][0]
        assert ticks[0][1] == 0, ticks[:3]           # the rollout's first rendered live tick is video frame 0
        assert [vf for _, vf in ticks] == [t - t0 for t, _ in ticks]    # then one frame per app tick
