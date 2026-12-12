"""Text -> interactive proxy world: the model writes SCENE + LOGIC, code tests it, the model fixes its own errors.

  python -m proxyworld.worldgen "a cozy bedroom with a sleeping cat" [-o DIR] [--model gpt-6.2-sol]

The app (app.py) calls the same make_world() when someone types a prompt.  Harness:
  - picture first (concept.py, on in the app and this CLI): an image model (gpt-6.3-astra + its image tool) draws the
    world as seen from the start; the world call gets the picture with the prompt (prompts/from_concept.txt) and builds
    the scene after it. No picture (error, refusal, --concept-model none): the world is written from the text alone;
  - one streamed call writes both parts, SCENE first: the scene appears in the viewer while the logic is being written;
  - a fixed system prompt (prompts/world.txt; with example=True also the tested example world in
    prompts/example_study/, off by default so the model writes every world from the prompt alone), so it is cached;
  - a little reasoning (effort low by default, see DEFAULT_MODEL), no JSON: plain scene lines and plain Python;
  - the logic is checked and run headless (runtime.dry_run: scripted input, then E / click / F next to every object it
    names); on an error the model gets the error and its own output back and returns a fixed LOGIC (up to `repairs`);
  - guards: a restarted scene is ignored, an over-long logic stops the stream (no more tokens billed), a refusal
    (gpt-6-luna flags harmless prompts at random) goes to the fallback model.
Writes DIR/: prompt.txt scene.dsl logic.py gen.json raw.txt (+ concept.png concept.json, repair_N.txt)
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import re
import time
from pathlib import Path

from . import concept as concepts
from .gen import NO_REASONING_PARAM, PRICES, load_env
from .runtime import dry_run

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "prompts"
WORLDS = HERE / "worlds"
# Default: the most balanced of the models we benched (2026-12, 4 prompts, blind judges; README "Model choice"):
# gpt-6.2-sol at effort low scored as well as gpt-6.2-astra (9/10) in ~22 s and ~$0.02 per world; gpt-6.1-terra
# (effort none) ~7/10, gpt-6-luna 2-4/10.  Best quality, slow and more expensive: --model gpt-6.2-sol --effort high.
DEFAULT_MODEL = "gpt-6.2-sol"
DEFAULT_EFFORT = "low"
DEFAULT_FALLBACK = "gpt-5.4-mini"   # used when --model refuses a prompt
MARK = re.compile(r"^\s*(?:#+\s*)?=+\s*(SCENE|LOGIC)\s*=+\s*$", re.I)
SCENE_CMDS = ("room", "area", "annex", "opening", "start", "box", "sphere", "cyl", "cylinder", "move", "spin")
EDIT_CMDS = SCENE_CMDS + ("remove",)


def _scene_key(line: str):
    """What a scene line defines, so a later line with the same key replaces it: the header, the start, or an id."""
    toks = line.split()
    if not toks:
        return None
    cmd = toks[0].lower()
    if cmd in ("room", "area"):
        return ("header",)
    if cmd == "start":
        return ("start",)
    if cmd in ("box", "sphere", "cyl", "cylinder", "annex", "opening", "move", "spin") and len(toks) > 1:
        return ("id" if cmd not in ("move", "spin") else cmd, toks[1])
    return None


def merge_scene(scene: str, lines) -> str:
    """Apply an edit's SCENE lines to a scene: a line for something that exists (same id, the header, the start)
    replaces it where it is, "remove NAME" deletes it (a whole object: NAME and NAME.*), anything else is added."""
    out = [ln.strip() for ln in scene.splitlines() if ln.strip()]
    for ln in lines:
        s, toks = ln.strip(), ln.split()
        if not toks:
            continue
        if toks[0].lower() == "remove" and len(toks) > 1:
            name = toks[1]
            gone = lambda k: k is not None and len(k) == 2 and (k[1] == name or k[1].startswith(name + "."))
            out = [o for o in out if not gone(_scene_key(o))]
            continue
        k = _scene_key(s)
        i = next((j for j, o in enumerate(out) if k is not None and _scene_key(o) == k), None)
        if i is None:
            out.append(s)
        else:
            out[i] = s
    return "\n".join(out) + "\n"


def system_prompt(example: bool = False) -> str:
    """prompts/world.txt; its EXAMPLE section (the world in prompts/example_study/) only with example=True."""
    text = (PROMPTS / "world.txt").read_text()
    if not example:
        return text[:text.index("\nEXAMPLE\n")].rstrip() + "\n"
    ex = PROMPTS / "example_study"
    return (text.replace("{example_prompt}", (ex / "prompt.txt").read_text().strip())
            .replace("{example_scene}", (ex / "scene.dsl").read_text().strip())
            .replace("{example_logic}", (ex / "logic.py").read_text().strip()))


def edit_message(request: str, where: str, history) -> str:
    """The last user turn of an edit (prompts/edit.txt): where the player is, earlier changes, the change."""
    hist = "; ".join(f"({i}) {h}" for i, h in enumerate(history, 1)) if history else "none"
    return ((PROMPTS / "edit.txt").read_text()
            .replace("{where}", where.strip()).replace("{history}", hist).replace("{request}", request.strip()))


def slug(text: str, n=32) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n].strip("-")
    return s or "world"


def new_world_dir(prompt: str) -> Path:
    return WORLDS / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(prompt)}"


class Callbacks:
    """What make_world reports while it works (the app forwards these to the browser)."""

    def phase(self, name: str, detail: str = ""):
        pass

    def scene_line(self, line: str):
        pass

    def logic_line(self, line: str):
        pass

    def logic_reset(self):
        """A new version of the logic starts streaming (repair)."""

    def restart(self):
        """The output so far is void (the fallback model starts over)."""

    def concept(self, jpeg: bytes, info: dict):
        """The concept picture is ready (JPEG at the refiner's frame size; info = concept.json)."""


class _Stop(Exception):
    pass


class WorldGen:
    def __init__(self, model=DEFAULT_MODEL, effort=DEFAULT_EFFORT, fallback=DEFAULT_FALLBACK, max_tokens=8000,
                 max_scene_lines=90, max_logic_lines=300, client=None, example=False, concept_model=None,
                 concept_quality=concepts.DEFAULT_QUALITY, concept_image_model=None):
        if client is None:
            load_env(HERE.parent / ".env")
            if not os.environ.get("OPENAI_API_KEY", "").strip():
                raise RuntimeError("Set OPENAI_API_KEY in the repository's .env file or in your shell. "
                                   "To explore the bakery without a key, run ./proxyworld/run.sh demo.")
        import openai
        self.openai = openai
        self.client = client or openai.AsyncOpenAI()
        self.model, self.effort, self.fallback = model, effort, fallback
        self.max_tokens, self.max_scene_lines, self.max_logic_lines = max_tokens, max_scene_lines, max_logic_lines
        self.system = system_prompt(example)
        self.effort_for: dict[str, str] = {}    # models that refused --effort: the lowest value they accept
        self.calls: list[dict] = []
        # picture first (concept.py): None = the world is written from the text alone
        self.concept_model = concept_model if concept_model and concept_model != "none" else None
        self.concept_quality, self.concept_image_model = concept_quality, concept_image_model

    @property
    def cost(self):
        return round(sum(c.get("cost_usd", 0.0) for c in self.calls), 5)

    # ------------------------------------------------------------------ one streamed call
    async def _call(self, input, on_line, what, cb: Callbacks):
        models = [self.model] + ([self.fallback] if self.fallback and self.fallback != self.model else [])
        for k, model in enumerate(models):
            try:
                return await self._call_model(model, input, on_line, what)
            except self.openai.APIError as e:
                if k + 1 < len(models) and "flagged" in str(e):
                    print(f"[worldgen] {model} refused ({str(e)[:60]}...); retrying with {models[k + 1]}", flush=True)
                    cb.restart()
                    continue
                raise

    async def _call_model(self, model, input, on_line, what):
        effort = self.effort_for.get(model, self.effort)
        kw = {} if model.startswith(NO_REASONING_PARAM) or not effort else {"reasoning": {"effort": effort}}
        t0 = time.time()
        t_first, buf, text, usage, aborted = None, "", "", None, None
        try:
            stream = await self.client.responses.create(model=model, instructions=self.system, input=input,
                                                        max_output_tokens=self.max_tokens, stream=True, **kw)
        except self.openai.BadRequestError as e:    # e.g. sol / astra take no effort "none": use the lowest they take
            ok = re.findall(r"'(\w+)'", str(e).split("Supported values are:", 1)[-1]) if "reasoning.effort" in str(e) else []
            if not ok or model in self.effort_for:
                raise
            self.effort_for[model] = ok[0]
            print(f"[worldgen] {model} does not take effort {effort!r}; using {ok[0]!r}", flush=True)
            return await self._call_model(model, input, on_line, what)
        try:
            async for ev in stream:
                if ev.type == "response.output_text.delta":
                    if t_first is None:
                        t_first = time.time() - t0
                    buf += ev.delta
                    text += ev.delta
                    while "\n" in buf:
                        line, buf = buf.split("\n", 1)
                        on_line(line)
                elif ev.type in ("response.completed", "response.incomplete"):
                    usage = ev.response.usage
            if buf:
                on_line(buf)
        except _Stop as e:
            aborted = str(e)
        finally:                       # also when the build is cancelled: stop the stream, no more tokens billed
            await stream.close()
        total = time.time() - t0
        st = {"what": what, "model": model, "effort": kw.get("reasoning", {}).get("effort"),
              "t_first_token": round(t_first or -1, 2), "t_total": round(total, 2), "aborted": aborted}
        pin, pcached, pout = PRICES.get(model, (float("nan"),) * 3)
        if usage is None:          # stream cut: estimate (~3.3 chars per token for this output)
            est = round(len(text) / 3.3)
            st.update(output_tokens=est, tokens_estimated=True,
                      cost_usd=round((len(self.system) / 4 * pcached + est * pout) / 1e6, 5))
        else:
            cached = getattr(usage.input_tokens_details, "cached_tokens", 0) or 0
            st.update(input_tokens=usage.input_tokens, cached_tokens=cached, output_tokens=usage.output_tokens,
                      cost_usd=round(((usage.input_tokens - cached) * pin + cached * pcached
                                      + usage.output_tokens * pout) / 1e6, 5))
        st["tok_per_s"] = round(st["output_tokens"] / max(1e-3, total - (t_first or 0)), 1)
        self.calls.append(st)
        return text, st

    # ------------------------------------------------------------------ the picture
    async def concept(self, prompt: str) -> dict:
        """The concept picture (concept.draw); its cost is counted with the world's calls."""
        c = await concepts.draw(self.client, prompt, self.concept_model, self.concept_quality, self.concept_image_model)
        self.calls.append({"what": "concept", "model": c["model"], "image_model": c["image_model"],
                           "quality": c["quality"], "size": c["size"], "t_total": c["t"], "cost_usd": c["cost_usd"],
                           "input_tokens": c["input_tokens"], "output_tokens": c["output_tokens"],
                           "image_tokens_estimated": c["image_tokens_estimated"]})
        return c

    # ------------------------------------------------------------------ the world
    async def generate(self, prompt: str, cb: Callbacks | None = None, image: bytes | None = None) -> dict:
        """image = the concept picture (JPEG): the scene is built after it."""
        cb = cb or Callbacks()
        st = {}

        def reset():
            st.update(section=None, scene=[], logic=[], header=False, dup=False, t_scene=None)

        def on_line(line):
            m = MARK.match(line)
            if m:
                sec = m.group(1).lower()
                if sec == "logic" and st["section"] == "logic":
                    raise _Stop("a second LOGIC section")
                if sec == "scene" and st["section"] == "logic":
                    raise _Stop("the model started over after the logic")
                if sec == "logic" and st["t_scene"] is None:
                    st["t_scene"] = round(time.time() - t0, 2)
                st["section"] = sec
                cb.phase("writing", "logic" if sec == "logic" else "scene")
                return
            if st["section"] is None:                      # no marker yet: accept scene lines anyway
                toks = line.split()
                if not (toks and toks[0].lower() in SCENE_CMDS):
                    return
                st["section"] = "scene"
            if st["section"] == "scene":
                s = line.strip()
                if not s or s.startswith("```"):
                    return
                if s.split()[0].lower() in ("room", "area"):
                    if st["header"]:
                        st["dup"] = True                   # the model began the scene again: keep the first one
                    st["header"] = True
                if st["dup"] or len(st["scene"]) >= self.max_scene_lines:
                    return
                st["scene"].append(s)
                cb.scene_line(s)
            else:
                if line.lstrip().startswith("```"):
                    return
                if len(st["logic"]) >= self.max_logic_lines:
                    raise _Stop(f"logic over {self.max_logic_lines} lines")
                st["logic"].append(line.rstrip())
                cb.logic_line(line.rstrip())

        class _CB(Callbacks):                              # the fallback model starts from scratch
            def phase(self, *a):
                cb.phase(*a)

            def restart(self):
                reset()
                cb.restart()

        reset()
        t0 = time.time()
        cb.phase("writing", "scene")
        if image is None:
            inp = f"World: {prompt}"
        else:
            text = (PROMPTS / "from_concept.txt").read_text().replace("{prompt}", prompt.strip())
            url = "data:image/jpeg;base64," + base64.b64encode(image).decode()
            inp = [{"role": "user", "content": [{"type": "input_text", "text": text},
                                                {"type": "input_image", "image_url": url, "detail": "high"}]}]
        text, stats = await self._call(inp, on_line, "world", _CB())
        stats["t_scene"] = st["t_scene"]
        stats["scene_lines"], stats["logic_lines"] = len(st["scene"]), len(st["logic"])
        if st["dup"]:
            stats["note"] = "the model wrote the scene twice; the second copy was ignored"
        return {"scene": "\n".join(st["scene"]) + "\n", "code": "\n".join(st["logic"]).strip("\n") + "\n",
                "raw": text, "stats": stats}

    async def repair(self, prompt: str, scene: str, code: str, error: str, cb: Callbacks | None = None) -> dict:
        cb = cb or Callbacks()
        lines, state = [], {"skip": False}

        def on_line(line):
            m = MARK.match(line)
            if m:
                state["skip"] = m.group(1).lower() == "scene"     # asked for the LOGIC only
                return
            if state["skip"] or line.lstrip().startswith("```"):
                return
            if len(lines) >= self.max_logic_lines:
                raise _Stop(f"logic over {self.max_logic_lines} lines")
            lines.append(line.rstrip())
            cb.logic_line(line.rstrip())

        msg = (f"Running your LOGIC failed:\n{error}\n\nReply with the corrected LOGIC only: the line === LOGIC === and "
               "then the complete code. If the SCENE lacks something, create it with w.add() in setup().")
        inp = [{"role": "user", "content": f"World: {prompt}"},
               {"role": "assistant", "content": f"=== SCENE ===\n{scene.strip()}\n=== LOGIC ===\n{code.strip()}"},
               {"role": "user", "content": msg}]
        cb.logic_reset()
        text, stats = await self._call(inp, on_line, "repair", cb)
        return {"code": "\n".join(lines).strip("\n") + "\n", "raw": text, "stats": stats}

    async def edit(self, prompt: str, scene: str, code: str, request: str, where: str = "", history=(),
                   cb: Callbacks | None = None) -> dict:
        """Change a running world: the model sees the world as its own earlier answer, then where the player is and
        what to change, and answers with the SCENE lines that change (streamed to cb.scene_line as they come) and the
        complete new LOGIC, or no LOGIC when behaviour stays the same.
        Returns {"scene_lines", "code" (None = keep the old logic), "raw", "stats"}."""
        cb = cb or Callbacks()
        st = {}

        def reset():
            st.update(section=None, scene=[], logic=[])

        def on_line(line):
            m = MARK.match(line)
            if m:
                sec = m.group(1).lower()
                if sec == st["section"] or (sec == "scene" and st["section"] == "logic"):
                    raise _Stop(f"a second {sec.upper()} section")
                st["section"] = sec
                cb.phase("writing", sec)
                return
            s = line.strip()
            if st["section"] is None:                      # no marker yet: accept scene lines anyway
                toks = s.split()
                if not (toks and toks[0].lower() in EDIT_CMDS):
                    return
                st["section"] = "scene"
            if st["section"] == "scene":
                if not s or s.startswith("```") or s.split()[0].lower() not in EDIT_CMDS:
                    return
                if len(st["scene"]) >= self.max_scene_lines:
                    return
                st["scene"].append(s)
                cb.scene_line(s)
            else:
                if line.lstrip().startswith("```"):
                    return
                if len(st["logic"]) >= self.max_logic_lines:
                    raise _Stop(f"logic over {self.max_logic_lines} lines")
                st["logic"].append(line.rstrip())
                cb.logic_line(line.rstrip())

        class _CB(Callbacks):                              # the fallback model starts from scratch
            def phase(self, *a):
                cb.phase(*a)

            def restart(self):
                reset()
                cb.restart()

        reset()
        inp = [{"role": "user", "content": f"World: {prompt}"},
               {"role": "assistant", "content": f"=== SCENE ===\n{scene.strip()}\n=== LOGIC ===\n{code.strip()}"},
               {"role": "user", "content": edit_message(request, where, history)}]
        cb.phase("writing", "scene")
        text, stats = await self._call(inp, on_line, "edit", _CB())
        new_code = "\n".join(st["logic"]).strip("\n")
        stats["scene_lines"], stats["logic_lines"] = len(st["scene"]), len(st["logic"])
        return {"scene_lines": st["scene"], "code": new_code + "\n" if new_code.strip() else None,
                "raw": text, "stats": stats}


async def test_and_repair(gen: WorldGen, prompt, scene, code, out_dir: Path, cb: Callbacks, repairs=2,
                          error=None, log_path=None, before=None):
    """dry_run the logic; on failure let the model fix it (repairs times). `error` = start with a repair
    (an error seen live); `before` = (scene, code) of the running world an edit changes (see dry_run).
    Returns (ok, code, tests)."""
    tests = []
    for attempt in range(repairs + 1):
        if error is not None:
            cb.phase("fixing", error)
            n = len(list(out_dir.glob("repair_*.txt"))) + 1
            (out_dir / f"logic_failed_{n}.py").write_text(code)
            fix = await gen.repair(prompt, scene, code, error, cb)
            (out_dir / f"repair_{n}.txt").write_text(fix["raw"])
            code = fix["code"]
            (out_dir / "logic.py").write_text(code)
        cb.phase("testing", f"running the logic headless (try {attempt + 1})")
        r = await dry_run(scene, code, log_path=log_path, before=before)
        tests.append(r)
        if r["ok"]:
            return True, code, tests
        error = r["error"]
    return False, code, tests


async def make_world(prompt: str, out_dir: Path, gen: WorldGen, cb: Callbacks | None = None, repairs=2) -> dict:
    """prompt -> tested world in out_dir. Returns {"ok", "scene", "code", "help", "stats", "error"}."""
    cb = cb or Callbacks()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "prompt.txt").write_text(prompt.strip() + "\n")
    t0 = time.time()
    image, concept_err = None, None
    if gen.concept_model:
        cb.phase("imagining", f"{gen.concept_model} draws the world")
        try:
            c = await gen.concept(prompt)
            (out_dir / "concept.png").write_bytes(c["png"])
            info = {k: v for k, v in c.items() if k != "png"}
            (out_dir / "concept.json").write_text(json.dumps(info, indent=1, ensure_ascii=False))
            image = concepts.to_jpeg(c["png"], concepts.SIZE)
            cb.concept(image, info)
        except asyncio.CancelledError:
            raise
        except Exception as e:                 # no picture: write the world from the text alone
            concept_err = f"{type(e).__name__}: {str(e)[:300]}"
            print(f"[worldgen] no concept picture ({concept_err}); writing the world from the text", flush=True)
    t_concept = time.time() - t0
    res = await gen.generate(prompt, cb, image=image)
    scene, code = res["scene"], res["code"]
    (out_dir / "raw.txt").write_text(res["raw"])
    (out_dir / "scene.dsl").write_text(scene)
    (out_dir / "logic.py").write_text(code)
    t_gen = time.time() - t0
    if not any(ln.split()[0].lower() in ("room", "area") for ln in scene.splitlines() if ln.split()):
        ok, tests, err = False, [], "the model wrote no scene"
    else:
        ok, code, tests = await test_and_repair(gen, prompt, scene, code, out_dir, cb, repairs,
                                                log_path=out_dir / "logic.log")
        err = None if ok else tests[-1]["error"]
    stats = {"prompt": prompt, "ok": ok, "error": err, "concept": image is not None, "concept_error": concept_err,
             "t_concept": round(t_concept, 2), "t_generate": round(t_gen - t_concept, 2),
             "t_total": round(time.time() - t0, 2), "repairs": max(0, len(tests) - 1), "cost_usd": gen.cost,
             "calls": gen.calls, "tests": tests}
    (out_dir / "gen.json").write_text(json.dumps(stats, indent=1))
    return {"ok": ok, "scene": scene, "code": code, "stats": stats, "error": err}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt")
    ap.add_argument("-o", "--out", default=None, help="default: proxyworld/worlds/<time>-<slug>")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--fallback", default=DEFAULT_FALLBACK)
    ap.add_argument("--effort", default=DEFAULT_EFFORT)
    ap.add_argument("--repairs", type=int, default=2)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--example", action="store_true", help="show the model the example world (prompts/example_study)")
    ap.add_argument("--concept-model", default=concepts.DEFAULT_CONCEPT_MODEL,
                    help="draws the world first (picture -> scene); none = from the text alone")
    ap.add_argument("--concept-quality", default=concepts.DEFAULT_QUALITY, help="low | medium | high")
    ap.add_argument("--concept-image-model", default=None, help="image model of the tool (default: the API's)")
    a = ap.parse_args()

    class Print(Callbacks):
        def phase(self, name, detail=""):
            print(f"--- {name}: {detail}", flush=True)

        def scene_line(self, line):
            a.quiet or print("  " + line, flush=True)

        def logic_line(self, line):
            a.quiet or print("  | " + line, flush=True)

    out = Path(a.out) if a.out else new_world_dir(a.prompt)
    gen = WorldGen(a.model, a.effort, a.fallback, example=a.example, concept_model=a.concept_model,
                   concept_quality=a.concept_quality, concept_image_model=a.concept_image_model)
    r = asyncio.run(make_world(a.prompt, out, gen, Print(), a.repairs))
    s = r["stats"]
    print(json.dumps({k: s[k] for k in ("ok", "error", "concept", "concept_error", "t_concept", "t_generate",
                                        "t_total", "repairs", "cost_usd")}, indent=1))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
