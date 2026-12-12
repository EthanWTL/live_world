"""Picture-first worlds (concept.py): the picture reaches the world LLM, a failed picture falls back to text, and the
EdenLive refiner / worker start the world's first rollout from the picture instead of the FLUX cover.
No network and no GPU: the LLM calls and the video model are stand-ins.

    python -m pytest proxyworld/tests/test_concept.py -q
"""
from __future__ import annotations

import asyncio
import io
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from proxyworld import concept as concepts          # noqa: E402
from proxyworld import worldgen                      # noqa: E402
from proxyworld.runtime import _Random                # noqa: E402

EX = Path(__file__).resolve().parents[1] / "prompts" / "example_study"


def png(w=1280, h=704, color=(200, 120, 60)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), color).save(out, "PNG")
    return out.getvalue()


class FakeGen(worldgen.WorldGen):
    """WorldGen whose two LLM calls are stand-ins: the picture (or an error) and the tested example world."""

    def __init__(self, picture=None, error=None):
        super().__init__(client=object(), concept_model="gpt-6.3-astra")
        self.picture, self.error, self.got_image = picture, error, "not called"

    async def concept(self, prompt):
        if self.error:
            raise self.error
        return {"png": self.picture, "revised_prompt": "a study", "model": "gpt-6.3-astra", "image_model": "x",
                "size": "1280x704", "quality": "medium", "t": 1.0, "cost_usd": 0.05, "input_tokens": 1,
                "output_tokens": 1, "image_tokens_estimated": 900}

    async def generate(self, prompt, cb=None, image=None):
        self.got_image = image
        return {"scene": (EX / "scene.dsl").read_text(), "code": (EX / "logic.py").read_text(), "raw": "",
                "stats": {}}


class CB(worldgen.Callbacks):
    def __init__(self):
        self.phases, self.pictures = [], []

    def phase(self, name, detail=""):
        self.phases.append(name)

    def concept(self, jpeg, info):
        self.pictures.append((jpeg, info))


def test_picture_goes_to_the_world_call(tmp_path):
    gen, cb = FakeGen(picture=png(1536, 1024)), CB()
    r = asyncio.run(worldgen.make_world("a study", tmp_path, gen, cb, repairs=0))
    assert r["ok"], r["error"]
    assert cb.phases[0] == "imagining"
    assert (tmp_path / "concept.png").exists() and (tmp_path / "concept.json").exists()
    jpeg, info = cb.pictures[0]
    assert gen.got_image == jpeg and jpeg[:2] == b"\xff\xd8"
    assert Image.open(io.BytesIO(jpeg)).size == concepts.SIZE          # resized to the refiner's frame
    assert "png" not in info and info["model"] == "gpt-6.3-astra"
    assert r["stats"]["concept"] is True and r["stats"]["concept_error"] is None


def test_no_picture_falls_back_to_text(tmp_path):
    gen, cb = FakeGen(error=RuntimeError("refused")), CB()
    r = asyncio.run(worldgen.make_world("a study", tmp_path, gen, cb, repairs=0))
    assert r["ok"], r["error"]
    assert gen.got_image is None and not cb.pictures
    assert r["stats"]["concept"] is False and "refused" in r["stats"]["concept_error"]
    assert not (tmp_path / "concept.png").exists()


def test_concept_off_skips_the_picture(tmp_path):
    gen, cb = FakeGen(picture=png()), CB()
    gen.concept_model = None
    asyncio.run(worldgen.make_world("a study", tmp_path, gen, cb, repairs=0))
    assert "imagining" not in cb.phases and gen.got_image is None


def test_sandbox_random_works_like_the_module():
    r = _Random(0)
    a, b = r.Random(19).random(), r.Random(19).random()
    assert a == b and 0 <= r.random() < 1


# ---------------------------------------------------------------------- EdenLive: the picture is frame 0
class FakeApp:
    def __init__(self, cover):
        self.a = SimpleNamespace(port=1, device=None, look_model=None, model="m", fallback=None, effort="low",
                                 runs="/tmp")
        self.cover, self.clients, self.idx, self.prompt, self.scene_text, self.dir = cover, [], 5, "p", "", None
        self.sent = []

    def frame_rgb(self):
        return np.zeros((704, 1280, 3), np.uint8)

    def jpeg(self, rgb, quality=90):
        return b"jpg" + bytes([int(rgb[0, 0, 0])])

    def concept_cover(self):
        return self.cover

    def openai(self):
        return None

    def add_cost(self, usd):
        pass

    def broadcast(self, obj):
        pass


def run_prepare(cover, monkeypatch, app=None):
    from proxyworld import eden_refiner, look
    seen = {}

    async def fake_look(client, model, fallback, frame_jpeg, prompt, scene, effort="none", concept_jpeg=None):
        seen["concept_jpeg"] = concept_jpeg
        return {"caption": "c", "video_prompt": "v", "scene": "s", "style": "", "model": "m", "cost_usd": 0, "t": 0}

    monkeypatch.setattr(look, "write_look", fake_look)
    app = app or FakeApp(cover)
    ref = eden_refiner.EdenRefiner(app, "eden@/tmp/none.sock")
    ref._send = lambda hdr, data=b"": seen.update(hdr=hdr, data=data)

    async def go():
        task = asyncio.create_task(ref._prepare(ref.rid))
        while "hdr" not in seen and not task.done():
            await asyncio.sleep(0.01)
        assert "hdr" in seen, ref.detail
        ref.ready_fut.set_result({"cover_s": 0.0, "start_s": 0.1})
        await task
    asyncio.run(go())
    return ref, seen


def test_refiner_sends_the_picture_as_frame_0(monkeypatch):
    cover = np.full((704, 1280, 3), 77, np.uint8)
    ref, seen = run_prepare(cover, monkeypatch)
    assert seen["hdr"]["t"] == "start" and seen["hdr"]["given"] is True
    assert seen["data"] == cover.tobytes()
    assert seen["concept_jpeg"] == b"jpg" + bytes([77])               # the look sees the picture too
    assert ref.state == "running" and "concept picture" in ref.detail
    assert ref.cond[0].max() == 0                                     # conditioning stays the proxy frame


def test_refiner_without_picture_uses_flux(monkeypatch):
    ref, seen = run_prepare(None, monkeypatch)
    assert seen["hdr"]["given"] is False and seen["concept_jpeg"] is None
    assert seen["data"] == np.zeros((704, 1280, 3), np.uint8).tobytes()


def test_bakery_uses_saved_prompt_until_edited(monkeypatch):
    demo = Path(__file__).resolve().parents[2] / "examples" / "bakery"
    cover = concepts.load_rgb(demo / "concept.png")
    app = FakeApp(cover)
    app.dir, app.edits = demo, []
    app.openai = lambda: (_ for _ in ()).throw(AssertionError("unexpected API call"))
    _, seen = run_prepare(cover, monkeypatch, app)
    assert seen["hdr"]["prompt"] == (demo / "video_prompt.txt").read_text().strip()
    assert "concept_jpeg" not in seen
    app.edits.append("Add a window")
    app.openai = lambda: None
    _, seen = run_prepare(cover, monkeypatch, app)
    assert seen["hdr"]["prompt"] == "v"


def test_small_proxy_keeps_full_resolution_cover(monkeypatch):
    import torch
    cover = np.zeros((704, 1280, 3), np.uint8)
    app = FakeApp(cover)
    app.frame_rgb = lambda: np.zeros((352, 640, 3), np.uint8)
    app.renderer = SimpleNamespace(colorize=lambda frame, view: frame)
    ref, seen = run_prepare(cover, monkeypatch, app)
    assert (seen["hdr"]["w"], seen["hdr"]["h"]) == (1280, 704)
    frame = torch.from_numpy(app.frame_rgb())
    for i in range(1, 9):
        ref.push(i, frame, {})
    assert (seen["hdr"]["w"], seen["hdr"]["h"], seen["hdr"]["n"]) == (640, 352, 3)
    assert len(seen["data"]) == 3 * 352 * 640 * 3


def test_worker_takes_a_given_cover_without_flux():
    from proxyworld import eden_worker

    class Core:
        flux = object()

        def make_cover(self, *a, **k):
            raise AssertionError("FLUX must not run for a given cover")

        def fit(self, img):
            return img

        def start(self, prompt, cover):
            self.started = cover
            return 0.1

    w = eden_worker.Worker.__new__(eden_worker.Worker)
    w.core, w.covers, out = Core(), {}, []
    w.send = lambda hdr, data=b"": out.append((hdr, data))
    cover = np.full((704, 1280, 3), 9, np.uint8)
    w.do_start({"t": "start", "rid": 3, "prompt": "v", "caption": "c", "seed": 1, "h": 704, "w": 1280,
                "given": True}, cover.tobytes())
    assert (w.core.started == cover).all()
    assert out[0][0]["t"] == "ready" and out[0][1][:2] == b"\xff\xd8"
