"""The look of a world for the realistic-video refiner, written by the LLM from the first proxy frame.

One call per new rollout (cached by the frame): the model sees the exact first frame the player will see, the
world's prompt and scene, and writes
  SCENE  a neutral caption of that frame (what is where; no colors, materials, shapes or lighting)
  STYLE  one sentence about how it should look
  VIDEO  the static prompt for the video model (appearance, lighting, what moves) for the whole session
FLUX c2f gets  "<SCENE> Visual style: <STYLE>"  (the EdenLive workbench format); EdenLive gets VIDEO.
"""
from __future__ import annotations

import base64
import re
import time

from .gen import NO_REASONING_PARAM, PRICES

# EdenLive workbench caption rules (eden/apps/workbench/flux_c2f_rules.py, Apache-2.0), shortened
CAPTION_RULES = """SCENE: one concise English caption of the attached frame for coarse-to-fine image editing, 45 to 90 words.
The frame is authoritative for camera, composition, visible object count, placement, relative scale, orientation, depth order, occlusion, boundaries and functional regions. The world description is only a semantic hint: never add an entity, prop, person, text or background element that is not visible, and never mention what is absent.
Describe only scene function, neutral camera framing and viewing direction, semantic identities and visible counts, foreground/midground/background layout, relative scale, spacing, depth order and occlusion. If an identity is uncertain, use a neutral noun (fixture, structure, platform, marker).
Never mention colors, basic shapes or geometry, proxy construction, materials, texture, lighting, shadows, image quality, rendering or artistic style. Never call the view first-person, POV, gameplay or player, and never infer hands or a camera holder."""

SYSTEM = f"""You write the look of a 3D world for a video model that turns coarse proxy renders (flat colored boxes, spheres and cylinders) into realistic video. You get the world's description, its scene file, and the exact first frame the camera sees.

Reply with exactly three lines, English, no markdown:
SCENE: ...
STYLE: ...
VIDEO: ...

{CAPTION_RULES}

STYLE: one sentence on how the visible scene should look (realistic photographic detail, believable materials, natural lighting that fits the place and time of day). Colors and materials are allowed here.

VIDEO: the static prompt for the video model for the whole session, not just this frame, 60 to 120 words. Start with the visual style (e.g. "Cinematic photorealism."), then describe the place as a real one: its materials and lighting, the identity of its main objects (also those outside this first view, from the scene file), and everything that moves or changes (animals, doors, lamps, machines, as the world description and scene suggest). Write it as a camera moving through a real place; never mention boxes, proxies, rendering, games or players. End with constraints: keep the layout and the identities of objects; no text, and no people or creatures that are not part of this world."""

# ---- caption sanitizer (same source, Apache-2.0)
TERM_REPLACEMENTS = {
    "away from the viewer": "away from the camera", "toward the viewer": "toward the camera",
    "facing the viewer": "facing the camera", "first-person view": "forward-facing camera view",
    "first person view": "forward-facing camera view", "point-of-view": "camera view", "point of view": "camera view",
    "ground plane": "ground", "boxes": "containers", "box": "container", "spheres": "markers", "sphere": "marker",
    "cylinders": "fixtures", "cylinder": "fixture", "cubes": "objects", "cube": "object", "cuboids": "objects",
    "cuboid": "object", "slabs": "platforms", "slab": "platform", "primitives": "objects", "primitive": "object",
}
FORBIDDEN_TERMS = (
    "minimalist", "plain", "simple", "basic", "render", "rendered", "simplified", "stylized", "cartoon",
    "low-poly", "geometric", "blocky", "boxy", "abstract", "flat-shaded", "primitive", "proxy", "placeholder",
    "spherical", "cylindrical", "cubic", "rectangular", "circular", "square", "triangular", "round", "rounded",
    "wood", "wooden", "metal", "metallic", "steel", "concrete", "brick", "glass", "plastic", "fabric", "ceramic",
    "stone", "3d", "matte", "glossy", "textured", "texture", "lighting", "shadow", "shadows", "first-person",
    "first person", "pov", "gameplay", "viewer", "player", "red", "orange", "yellow", "green", "blue", "purple",
    "pink", "brown", "tan", "beige", "white", "black", "gray", "grey", "cyan", "teal", "gold", "golden", "silver",
    "bright", "vivid", "colorful", "colourful",
)


def sanitize(caption: str) -> str:
    for term, rep in TERM_REPLACEMENTS.items():
        caption = re.sub(rf"\b{re.escape(term)}\b", rep, caption, flags=re.IGNORECASE)
    for term in FORBIDDEN_TERMS:
        caption = re.sub(rf"\b{re.escape(term)}\b", "", caption, flags=re.IGNORECASE)
    caption = re.sub(r",\s*,+", ",", caption)
    caption = re.sub(r"\b(?:and|or)\s+([,.;:])", r"\1", caption, flags=re.IGNORECASE)
    caption = re.sub(r"\s+([,.;:])", r"\1", caption)
    return re.sub(r"\s{2,}", " ", caption).strip()


def parse(text: str) -> dict:
    out = {}
    for key in ("SCENE", "STYLE", "VIDEO"):
        m = re.search(rf"(?ims)^\s*{key}:\s*(.+?)(?=^\s*(?:SCENE|STYLE|VIDEO):|\Z)", text)
        out[key.lower()] = " ".join(m.group(1).split()) if m else ""
    return out


async def write_look(client, model: str, fallback: str | None, frame_jpeg: bytes, prompt: str, scene: str,
                     effort: str = "none", concept_jpeg: bytes | None = None) -> dict:
    """-> {caption, video_prompt, scene, style, model, cost_usd, t}
    concept_jpeg: the picture the video starts from (the world's concept picture, concept.py): STYLE and VIDEO
    describe the place as it looks there."""
    import openai
    img = "data:image/jpeg;base64," + base64.b64encode(frame_jpeg).decode()
    content = [{"type": "input_text", "text": f"World description: {prompt}\n\nScene file:\n{scene[:6000]}\n\n"
                                             "The attached image is the exact first frame."},
               {"type": "input_image", "image_url": img, "detail": "high"}]
    if concept_jpeg is not None:
        content += [{"type": "input_text", "text": "This second image is the photo the video starts from (its real "
                                                   "first frame, made from the same view): write STYLE and VIDEO for "
                                                   "the place as it looks in this photo: its materials, colors and "
                                                   "lighting."},
                    {"type": "input_image", "detail": "high",
                     "image_url": "data:image/jpeg;base64," + base64.b64encode(concept_jpeg).decode()}]
    models = [model] + ([fallback] if fallback and fallback != model else [])
    last = None
    for m in models:
        kw = {} if m.startswith(NO_REASONING_PARAM) or not effort else {"reasoning": {"effort": effort}}
        t0 = time.time()
        try:
            r = await client.responses.create(model=m, instructions=SYSTEM, max_output_tokens=900,
                                              input=[{"role": "user", "content": content}], **kw)
        except openai.APIError as e:                       # refusal / no image support: try the fallback
            last = e
            print(f"[look] {m} failed: {str(e)[:120]}", flush=True)
            continue
        parts = parse(r.output_text or "")
        if not (parts["scene"] and parts["video"]):
            last = RuntimeError(f"{m} replied without SCENE/VIDEO: {(r.output_text or '')[:200]}")
            continue
        pin, pcached, pout = PRICES.get(m, (0.0, 0.0, 0.0))
        u = r.usage
        cached = getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
        cost = ((u.input_tokens - cached) * pin + cached * pcached + u.output_tokens * pout) / 1e6 if u else 0.0
        caption = sanitize(parts["scene"]) + (f" Visual style: {parts['style']}" if parts["style"] else "")
        return {"caption": caption, "video_prompt": parts["video"], "scene": parts["scene"], "style": parts["style"],
                "model": m, "cost_usd": round(cost, 5), "t": round(time.time() - t0, 2)}
    raise RuntimeError(f"look: no usable reply ({last})")
