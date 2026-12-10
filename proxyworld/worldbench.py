"""Benchmark the world harness (prompts/world.txt): prompts x models -> pass rate, repairs, time, cost, pictures.

  python -m proxyworld.worldbench --models gpt-5.4-mini gpt-6-luna [--prompts "..." ...] [-o DIR] [--jobs 6]

Each (prompt, model) runs the app's own pipeline, worldgen.make_world (generate -> headless test -> repairs), with
no fallback model, so every model is measured on its own.  Then the overview and the player's first view are rendered.
Writes DIR/results.md, DIR/results.json, DIR/sheet.png (rows = prompts, columns = models) and every world in DIR/worlds/.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
import traceback
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .camera import Pose, overview
from .render import Renderer
from .runtime import Mirror, World
from .scene import Scene
from .worldgen import HERE, WorldGen, make_world, slug

PROMPTS = [
    "a cozy bedroom at night with a sleeping cat, a record player and a ceiling fan",
    "a small bakery where you can take bread from the shelves",
    "a park with a pond, ducks swimming around and a bench",
    "a garage with a car whose doors open and a roll-up garage door",
    "a kitchen where you can open the fridge, turn on the stove and the kettle starts to steam",
    "一个有自动售货机和闸机的地铁站",
]


async def one(prompt, model, out: Path, sem, effort, example=False):
    async with sem:
        t0 = time.time()
        try:
            gen = WorldGen(model, effort, fallback=None, example=example)
            r = await make_world(prompt, out, gen, repairs=2)
            s = r["stats"]
            c0 = s["calls"][0]
            tests = s["tests"]
            last = tests[-1] if tests else {}
            sc = Scene.parse(r["scene"])
            return {"prompt": prompt, "model": model, "dir": str(out), "ok": s["ok"],
                    "first_try": bool(tests and tests[0]["ok"]), "repairs": s["repairs"],
                    "t_first_token": c0.get("t_first_token"), "t_scene": c0.get("t_scene"),
                    "t_generate": s["t_generate"], "t_total": s["t_total"], "cost": s["cost_usd"],
                    "scene_lines": c0.get("scene_lines"), "logic_lines": c0.get("logic_lines"),
                    "prims": len(sc.prims), "warnings": len(sc.warnings), "moved": last.get("moved"),
                    "probed": len(last.get("probed", [])), "says": len(set(last.get("says", []))),
                    "error": (s["error"] or "")[-300:], "first_error": (tests[0].get("error") or "")[-300:] if tests else ""}
        except Exception as e:
            traceback.print_exc()
            return {"prompt": prompt, "model": model, "dir": str(out), "ok": False, "first_try": False,
                    "error": f"{type(e).__name__}: {e}"[:300], "t_total": round(time.time() - t0, 2)}


def pictures(rows, out: Path, models, prompts, device=None):
    R, TW, TH = Renderer(None, device), 384, 222
    def render(sc_text):
        m = Mirror()
        for ln in sc_text.splitlines():
            m.scene_line(ln)
        R.set_scene(m)
        h = m.header
        pose, hide = overview(h.kind, h.W, h.D, h.H, 0.0)
        a = R.render(pose, 0.0, 832, 480, 75.0, hide=hide)["rgb"].cpu().numpy()
        cam = World(Scene.parse(sc_text)).cam
        b = R.render(Pose(cam.x, cam.z, cam.yaw, cam.pitch, cam.y), 0.0, 832, 480, 75.0)["rgb"].cpu().numpy()
        return [Image.fromarray(x).resize((TW, TH)) for x in (a, b)]
    pad, head = 6, 26
    sheet = Image.new("RGB", (len(models) * (TW + pad) + pad, head + len(prompts) * (2 * TH + pad + 16)), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    for j, mname in enumerate(models):
        d.text((pad + j * (TW + pad), 6), mname, fill=(230, 230, 230))
    for i, p in enumerate(prompts):
        y = head + i * (2 * TH + pad + 16)
        for j, mname in enumerate(models):
            r = next((r for r in rows if r["prompt"] == p and r["model"] == mname), None)
            x = pad + j * (TW + pad)
            label = f"{i + 1}. " + ("ok" if r and r["ok"] else "FAILED") + (f"  {r['repairs']} fix" if r and r.get("repairs") else "")
            d.text((x, y), label, fill=(150, 220, 150) if r and r["ok"] else (230, 130, 120))
            sc = Path(r["dir"]) / "scene.dsl" if r else None
            if sc and sc.exists() and sc.read_text().strip():
                try:
                    a, b = render(sc.read_text())
                    sheet.paste(a, (x, y + 14))
                    sheet.paste(b, (x, y + 14 + TH))
                except Exception as e:
                    d.text((x, y + 40), f"render failed: {e}"[:60], fill=(230, 130, 120))
    sheet.save(out / "sheet.png")


async def amain(a):
    out = Path(a.out or HERE / "bench_worlds" / time.strftime("%Y%m%d-%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(a.jobs)
    jobs = [one(p, m, out / "worlds" / f"{i + 1}-{slug(p, 20)}-{m}", sem, a.effort, a.example)
            for i, p in enumerate(a.prompts) for m in a.models]
    rows = await asyncio.gather(*jobs)
    (out / "results.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    lines = ["| # | model | ok | 1st try | fixes | 1st token s | scene s | total s | $ | scene/logic lines | moved m | probed | replies | error |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        i = a.prompts.index(r["prompt"]) + 1
        f = lambda k, d=2: "-" if r.get(k) is None else (f"{r[k]:.{d}f}" if isinstance(r[k], float) else str(r[k]))
        lines.append(f"| {i} | {r['model']} | {'yes' if r['ok'] else 'NO'} | {'yes' if r.get('first_try') else 'no'} | {f('repairs')} "
                     f"| {f('t_first_token', 1)} | {f('t_scene', 1)} | {f('t_total', 1)} | {f('cost', 4)} "
                     f"| {f('scene_lines')}/{f('logic_lines')} | {f('moved')} | {f('probed')} | {f('says')} "
                     f"| {(r.get('first_error') or r.get('error') or '').splitlines()[-1][:80] if (r.get('first_error') or r.get('error')) else ''} |")
    summ = []
    for m in a.models:
        rs = [r for r in rows if r["model"] == m]
        done = [r for r in rs if r.get("cost") is not None]
        summ.append(f"- **{m}**: {sum(r['ok'] for r in rs)}/{len(rs)} work, {sum(r['first_try'] for r in rs)}/{len(rs)} on the first try; "
                    f"median total {np.median([r['t_total'] for r in done]) if done else float('nan'):.1f} s; "
                    f"mean ${np.mean([r['cost'] for r in done]) if done else float('nan'):.4f} per world")
    prompts = "\n".join(f"{i + 1}. {p}" for i, p in enumerate(a.prompts))
    (out / "results.md").write_text(f"# world harness bench {time.strftime('%F %T')}\n\n{prompts}\n\n" + "\n".join(summ)
                                    + "\n\n" + "\n".join(lines) + "\n")
    pictures(rows, out, a.models, a.prompts, a.device)
    print((out / "results.md").read_text())
    print(f"-> {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", default=["gpt-5.4-mini"])
    ap.add_argument("--prompts", nargs="+", default=PROMPTS)
    ap.add_argument("--effort", default="none")
    ap.add_argument("--example", action="store_true", help="show the model the example world (prompts/example_study)")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--device", default=None)
    ap.add_argument("-o", "--out", default=None)
    asyncio.run(amain(ap.parse_args()))


if __name__ == "__main__":
    main()
