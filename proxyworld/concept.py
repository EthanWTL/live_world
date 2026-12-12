"""The concept picture of a new world: an image model draws the world first, then the world LLM builds the proxy from it.

  prompt ──► astra (Responses API + image_generation tool) ──► concept.png, the view from the start
         ──► worldgen: the world LLM sees prompt + picture and writes SCENE + LOGIC to match it
         ──► EdenLive: the same picture is the first frame of the world's first rollout (instead of the FLUX cover)

The picture is drawn at the refiner's frame size (1280x704) with the proxy camera's lens (75 deg horizontal, eyes at
1.6 m), so the proxy view from the start and the picture show about the same thing.  Instruction: prompts/concept.txt.
"""
from __future__ import annotations

import base64
import io
import time
from pathlib import Path

from .gen import PRICES

HERE = Path(__file__).resolve().parent
DEFAULT_CONCEPT_MODEL = "gpt-6.3-astra"
DEFAULT_QUALITY = "medium"         # low ~14 s, medium ~16 s (measured 2026-12-12 with effort low)
SIZE = (1280, 704)                 # EdenLive's frame; the image tool takes it directly (multiples of 16)
IMAGE_OUT_PER_M = 30.0             # USD per 1M image output tokens (all gpt-image-2.x, pricing page 2026-12-12)
# image output tokens at 1536x1024 (image generation guide), scaled by pixel count for other sizes
IMAGE_TOKENS_1536 = {"low": 400, "medium": 1568, "high": 6208}


def instruction(prompt: str) -> str:
    return (HERE / "prompts" / "concept.txt").read_text().replace("{prompt}", prompt.strip())


def to_jpeg(png: bytes, size=None, quality=90) -> bytes:
    """PNG bytes -> JPEG bytes (optionally resized to size=(w, h))."""
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    if size and im.size != tuple(size):
        im = im.resize(tuple(size), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality)
    return out.getvalue()


def load_rgb(path: Path, size=SIZE):
    """concept.png -> uint8 [h, w, 3] at size (w, h), for the refiner's first frame."""
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if im.size != tuple(size):
        im = im.resize(tuple(size), Image.LANCZOS)
    return np.asarray(im, dtype=np.uint8).copy()


async def draw(client, prompt: str, model: str = DEFAULT_CONCEPT_MODEL, quality: str = DEFAULT_QUALITY,
               image_model: str | None = None, effort: str = "low", size=SIZE) -> dict:
    """-> {png, revised_prompt, model, image_model, size, quality, t, cost_usd, input_tokens, output_tokens}.
    Raises on errors (refusal, no image); the caller goes on without a picture."""
    tool = {"type": "image_generation", "size": f"{size[0]}x{size[1]}", "quality": quality}
    if image_model:
        tool["model"] = image_model
    t0 = time.time()
    r = await client.responses.create(model=model, input=instruction(prompt), tools=[tool],
                                      tool_choice={"type": "image_generation"}, reasoning={"effort": effort})
    calls = [o for o in r.output if o.type == "image_generation_call" and getattr(o, "result", None)]
    if not calls:
        raise RuntimeError(f"{model} drew no picture: {(r.output_text or '')[:200]}")
    call = calls[0]
    png = base64.b64decode(call.result)
    u = r.usage
    pin, pcached, pout = PRICES.get(model, (0.0, 0.0, 0.0))
    cached = getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
    text_cost = ((u.input_tokens - cached) * pin + cached * pcached + u.output_tokens * pout) / 1e6 if u else 0.0
    # the image tool's tokens are not in r.usage: estimate them from quality and size
    img_tokens = IMAGE_TOKENS_1536.get(quality, IMAGE_TOKENS_1536["medium"]) * size[0] * size[1] / (1536 * 1024)
    return {"png": png, "revised_prompt": getattr(call, "revised_prompt", "") or "", "model": model,
            "image_model": image_model or "(tool default)", "size": getattr(call, "size", None) or tool["size"],
            "quality": quality, "t": round(time.time() - t0, 2),
            "cost_usd": round(text_cost + img_tokens * IMAGE_OUT_PER_M / 1e6, 5),
            "input_tokens": getattr(u, "input_tokens", None), "output_tokens": getattr(u, "output_tokens", None),
            "image_tokens_estimated": round(img_tokens)}
