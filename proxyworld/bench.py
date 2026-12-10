"""Compare the text->proxy harness across prompts x models: timing, tokens, cost, and pictures.

  python -m proxyworld.bench --models gpt-5.4-mini gpt-6-luna --prompts "a modern living room" "a busy street"

writes <out>/<model>/<i>.dsl (+ .gen.json), <out>/results.md and <out>/sheet.png
(per row: spawn view + overview with the ceiling removed).
"""
from __future__ import annotations

import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .camera import Pose
from .gen import generate
from .player import Player
from .render import Renderer

DEFAULT_PROMPTS = ["walk in a normal modern room",
                   "a small cafe with a barista and a customer walking around",
                   "a city street intersection with cars driving and people on the sidewalk"]


def overview_pose(sc):
    h = 0.9 * max(sc.W, sc.D) + 2.0
    back = 0.3 * sc.D
    return Pose(sc.W / 2, -back, 0.0, -math.degrees(math.atan2(h, sc.D / 2 + back)), h)


def views(sc, renderer, W=416, H=240):
    spawn = Player(sc).pose
    a = renderer.render(spawn, 1.0, W, H, 75.0)["rgb"].cpu().numpy()
    b = renderer.render(overview_pose(sc), 1.0, W, H, 70.0, hide_ceiling=True)["rgb"].cpu().numpy()
    return np.concatenate([a, b], 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", default=["gpt-5.4-mini", "gpt-6-luna", "gpt-5.4-nano", "gpt-4.1-mini"])
    ap.add_argument("--prompts", nargs="+", default=DEFAULT_PROMPTS)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "runs" / "bench"))
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    out = Path(a.out)
    jobs = [(m, i, p) for m in a.models for i, p in enumerate(a.prompts)]

    def run(job):
        m, i, p = job
        try:
            return job, generate(p, out / m / f"{i}.dsl", m, fallback=None)   # bench: measure each model as-is
        except Exception as e:
            return job, (None, {"error": f"{type(e).__name__}: {e}"})

    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(run, jobs))

    renderer = Renderer()
    rows, lines = [], ["| model | prompt | first prim s | total s | out tok | tok/s | cost $ | prims | moving | warnings |",
                       "|---|---|---|---|---|---|---|---|---|---|"]
    for (m, i, p), (sc, st) in results:
        if sc is None:
            lines.append(f"| {m} | {i} | error: {st['error'][:80]} |||||||")
            continue
        lines.append(f"| {m} | {i} | {st['t_first_prim']} | {st['t_total']} | {st.get('output_tokens')} | {st.get('tok_per_s')} "
                     f"| {st.get('cost_usd')} | {st['prims']} | {len(st['moving'])} | {len(st['warnings'])} |")
        renderer.set_scene(sc)
        img = Image.fromarray(views(sc, renderer))
        ImageDraw.Draw(img).text((4, 2), f"{m} | {i}: {p[:48]} | {st['t_total']}s ${st.get('cost_usd')}", fill=(255, 255, 0))
        rows.append(np.array(img))
    if rows:
        Image.fromarray(np.concatenate(rows, 0)).save(out / "sheet.png")
    md = "\n".join(["prompts:"] + [f"{i}. {p}" for i, p in enumerate(a.prompts)] + [""] + lines)
    (out / "results.md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
