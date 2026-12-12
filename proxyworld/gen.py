"""Text -> proxy scene with an OpenAI model (v0 harness, untuned).

  python -m proxyworld.gen "a modern living room with a cat" -o proxyworld/scenes/gen.dsl [--model gpt-5.4-mini]

The model writes the scene format of scene.py directly, one line per primitive, and the
lines are appended to the output file as they stream in.  If the server watches that file
(python -m proxyworld.server --scene <file> --watch) the scene builds up live in the viewer.

Harness choices (fast and cheap, nothing the model doesn't need to do):
  - no reasoning tokens (effort "none" where the model has it), no JSON, no prose;
  - the floor/walls/ceiling, collision, and placement fixes are done by code, not by the model;
  - a fixed system prompt (format + rules + one example) so prompt caching kicks in;
  - streaming, so the first objects exist after the first second.
A <file>.gen.json next to the output records prompt, model, timing, tokens and cost.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from .scene import Scene

# USD per 1M tokens (input, cached input, output), developers.openai.com/api/docs/pricing, read 2026-12-09
PRICES = {
    "gpt-6-luna": (0.10, 0.01, 0.50), "gpt-5.6-luna": (0.20, 0.02, 1.20), "gpt-5.4-nano": (0.20, 0.02, 1.25),
    "gpt-5.4-mini": (0.75, 0.075, 4.50), "gpt-4.1-mini": (0.40, 0.10, 1.60), "gpt-4.1": (2.00, 0.50, 8.00),
    "gpt-5-mini": (0.25, 0.025, 2.00), "gpt-5-nano": (0.05, 0.005, 0.40), "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6.2-sol": (2.00, 0.10, 10.00), "gpt-5.4": (2.50, 0.25, 15.00),
    "gpt-6.3-astra": (8.00, 0.40, 40.00), "gpt-6.2-astra": (8.00, 0.40, 40.00),   # read 2026-12-12
}
NO_REASONING_PARAM = ("gpt-4", "gpt-4o")

SYSTEM = """You write proxy 3D scenes for a first-person walker, using only boxes, spheres and cylinders. Output scene lines and nothing else.

FORMAT (one command per line, space separated, meters)
room W D H floor=#hex wall=#hex ceil=#hex    any indoor place, also large or open-plan; floor, walls, ceiling are automatic
area W D ground=#hex sky=#hex                outdoors only; the ground is automatic
start x z yaw                                where the viewer stands; yaw 0 looks toward +z (into the scene), 90 toward +x
box id x y z w h d #hex [yaw=deg]
sphere id x y z r #hex
cyl id x y z r h #hex                         upright cylinder
move group speed x1 z1 x2 z2 ...              group travels a closed loop through floor points (m/s)
spin group deg_per_s                          group turns in place (fans, wheels)

FRAME
x to the right, z forward (away from the entrance wall z=0), y up. Inside a room 0<=x<=W and 0<=z<=D.
(x, z) is the footprint CENTER and y is the BOTTOM: on the floor y=0; on a 0.75 m table y=0.75.
Wall-mounted things touch their wall (a picture on the x=0 wall: x=0.03, w=0.06).
w = size along x, d = size along z, h = height. yaw turns clockwise seen from above; prefer yaw 0 and swap w/d.
id = object.part (sofa.seat, sofa.back); all parts of one object share the object name.

RULES
- First room or area, then start, then large items, then small items, then move/spin lines.
- 25-45 lines; 1-4 primitives per object; real-world sizes and colors.
- Everything inside the room; nothing floats unless wall- or ceiling-mounted; furniture does not overlap.
- Keep a 1 m wide walkable path from start through the scene; nothing within 0.6 m of start.
- Add move/spin only if the description implies motion (people, pets, cars, fans), at most 3. Write a moving group
  facing +z at its first waypoint and keep its loop on free floor.
- No comments, no blank lines, no markdown, no explanations.

EXAMPLE (input: small home office)
room 4 5 2.7 floor=#9a7b5a wall=#dfe3e6 ceil=#f4f4f4
start 2 0.6 0
box desk.top 2 0.73 4.4 1.4 0.04 0.7 #c8b08a
box desk.leg_l 1.35 0 4.4 0.05 0.73 0.65 #3a3a3a
box desk.leg_r 2.65 0 4.4 0.05 0.73 0.65 #3a3a3a
box monitor.stand 2 0.77 4.6 0.1 0.18 0.1 #2a2a2a
box monitor.screen 2 0.95 4.6 0.6 0.36 0.03 #111111
box lamp.base 2.5 0.77 4.55 0.15 0.02 0.15 #333333
cyl lamp.arm 2.5 0.79 4.55 0.015 0.35 #333333
sphere lamp.head 2.5 1.1 4.55 0.07 #f2e8c9
cyl chair.seat 2 0 3.7 0.28 0.45 #2b2b2b
box chair.back 2 0.45 3.45 0.45 0.5 0.06 #2b2b2b
box shelf 0.2 0 2.5 0.4 1.8 1.2 #7a5a3c
box shelf.books 0.43 1.1 2.5 0.06 0.25 0.9 #8c3b32
box rug 2 0 2.6 2 0.02 1.4 #6b7d8c
cyl plant.pot 3.6 0 0.6 0.2 0.35 #d9d4cc
sphere plant.leaves 3.6 0.3 0.6 0.35 #3d7a3a
box window 3.97 1 3 0.06 1.2 1.4 #bcd9f0
cyl fan.hub 2 2.5 2.5 0.08 0.15 #555555
box fan.blade1 2 2.52 2.5 1.1 0.02 0.12 #e0e0e0
box fan.blade2 2 2.52 2.5 0.12 0.02 1.1 #e0e0e0
spin fan 100"""


def load_env(path: Path):
    if path.exists() and "OPENAI_API_KEY" not in os.environ:
        for line in path.read_text().splitlines():
            k, _, v = line.strip().partition("=")
            if k and not k.startswith("#"):
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def cost(model, usage):
    pin, pcached, pout = PRICES.get(model, (float("nan"),) * 3)
    cached = getattr(usage.input_tokens_details, "cached_tokens", 0) or 0
    return ((usage.input_tokens - cached) * pin + cached * pcached + usage.output_tokens * pout) / 1e6


class _Stop(Exception):
    pass


def generate(prompt: str, out: Path, model="gpt-5.4-mini", effort="none", max_tokens=3000, max_lines=70,
             on_line=None, fallback="gpt-5.4-mini"):
    """Stream a scene into `out`. Returns (scene, stats). Stops the stream early (no more tokens billed)
    if the model starts the scene over or runs past max_lines. If the model refuses the prompt (gpt-6-luna
    sometimes flags harmless prompts at random), the same request goes to `fallback`."""
    import openai

    try:
        return _generate_once(prompt, out, model, effort, max_tokens, max_lines, on_line)
    except openai.APIError as e:
        if not fallback or fallback == model or "flagged" not in str(e):
            raise
        print(f"[gen] {model} refused the prompt ({str(e)[:60]}...); retrying with {fallback}")
        scene, stats = _generate_once(prompt, out, fallback, effort, max_tokens, max_lines, on_line)
        stats["fallback_from"] = model
        Path(str(out) + ".gen.json").write_text(json.dumps(stats, indent=1))
        return scene, stats


def _generate_once(prompt, out, model, effort, max_tokens, max_lines, on_line):
    from openai import OpenAI

    load_env(Path(__file__).resolve().parents[1] / ".env")
    client = OpenAI()
    kw = {} if model.startswith(NO_REASONING_PARAM) or not effort else {"reasoning": {"effort": effort}}
    out.parent.mkdir(parents=True, exist_ok=True)
    scene = Scene(out.stem)
    t0 = time.time()
    t_first = t_prim = None
    buf, usage, aborted, n_chars = "", None, None, 0
    with open(out, "w") as f:
        def emit(line):
            nonlocal t_prim
            toks = line.lower().split()
            if not toks:
                return
            header = toks[0] in ("room", "area") or (len(toks) > 1 and toks[1] in ("room", "area"))
            if header and scene.kind is not None:
                raise _Stop("model restarted the scene")
            if len(scene.lines) >= max_lines:
                raise _Stop(f"over {max_lines} lines")
            f.write(line.rstrip() + "\n")
            f.flush()
            if scene.add_line(line) and t_prim is None and scene.prims:
                t_prim = time.time() - t0
            if on_line:
                on_line(line)

        stream = client.responses.create(model=model, instructions=SYSTEM, input=f"Scene: {prompt}",
                                         max_output_tokens=max_tokens, stream=True, **kw)
        try:
            for ev in stream:
                if ev.type == "response.output_text.delta":
                    if t_first is None:
                        t_first = time.time() - t0
                    buf += ev.delta
                    n_chars += len(ev.delta)
                    while "\n" in buf:
                        line, buf = buf.split("\n", 1)
                        emit(line)
                elif ev.type in ("response.completed", "response.incomplete"):
                    usage = ev.response.usage
            emit(buf)
        except _Stop as e:
            aborted = str(e)
            stream.close()
    total = time.time() - t0
    stats = {"prompt": prompt, "model": model, "effort": kw.get("reasoning", {}).get("effort"),
             "t_first_token": round(t_first or -1, 2), "t_first_prim": round(t_prim or -1, 2), "t_total": round(total, 2),
             "lines": len(scene.lines), "prims": len(scene.prims), "moving": list(scene.motions),
             "warnings": scene.warnings, "aborted": aborted}
    if usage is None:   # stream was cut: no usage event, estimate (~3.2 chars/token for this format)
        pin, _, pout = PRICES.get(model, (float("nan"),) * 3)
        est = round(n_chars / 3.2)
        stats.update(output_tokens=est, tokens_estimated=True,
                     tok_per_s=round(est / max(1e-3, total - (t_first or 0)), 1),
                     cost_usd=round((len(SYSTEM) / 4 * pin + est * pout) / 1e6, 5))
    else:
        stats.update(input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                     cached_tokens=getattr(usage.input_tokens_details, "cached_tokens", 0),
                     reasoning_tokens=getattr(usage.output_tokens_details, "reasoning_tokens", 0),
                     tok_per_s=round(usage.output_tokens / max(1e-3, total - (t_first or 0)), 1),
                     cost_usd=round(cost(model, usage), 5))
    Path(str(out) + ".gen.json").write_text(json.dumps(stats, indent=1))
    return scene, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt")
    ap.add_argument("-o", "--out", default=str(Path(__file__).resolve().parent / "scenes" / "gen.dsl"))
    ap.add_argument("--model", default="gpt-5.4-mini", help="gpt-6-luna is ~8x cheaper but refuses some prompts at random")
    ap.add_argument("--fallback", default="gpt-5.4-mini", help="model used if --model refuses the prompt")
    ap.add_argument("--effort", default="none", help="reasoning effort (ignored for gpt-4.x)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    _, st = generate(a.prompt, Path(a.out), a.model, a.effort, on_line=None if a.quiet else print, fallback=a.fallback)
    print(json.dumps({k: v for k, v in st.items() if k != "warnings"} | {"warnings": len(st["warnings"])}, indent=1))


if __name__ == "__main__":
    main()
