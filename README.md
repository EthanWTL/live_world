# Live World

**Describe a place, walk into it, and change it while you explore.** Bring your own OpenAI API key. Astra draws the opening view, a model builds an interactive 3D scene from it, and optional [EdenLive](https://github.com/VAST-AI-Research/EdenLive) turns your movement into video.

[简体中文](README.zh-CN.md) · [Watch all three worlds in one minute](docs/media/live-world.mp4?raw=1) · [EdenLive setup](docs/edenlive.md)

[![An Astra image emerges from noise as the bakery prompt appears. A 3D bakery takes shape beside the still image. The reference slides out and the live render slides in for a side-by-side walk.](docs/media/preview.webp)](docs/media/live-world.mp4?raw=1)

*Watch the shelves fill with bread beside Astra’s still image. The reference slides away as the camera descends into the bakery. Once the walk begins, compare the 3D **PROXY** on the left with **LIVE RENDER** on the right. Click the preview to see the farm and pond too. [How we made the demo](docs/edenlive.md#demo-footage)*

## Milestones

1. **Live edits.** Look at a spot, press `/`, and type “Add a rainforest pond by the gate.” Keep walking while the app previews and tests the change.
2. **Astra references.** One image guides the scene layout, colors and starting camera. EdenLive also uses it as the first frame.
3. **Content consistency.** The 3D simulation tracks objects, time and interactions. Pick up a loaf and it stays off the shelf during that session.
4. **Visual consistency on revisits** (TBD). Textures and small details can still change when you turn back.
5. **Active scene expansion while exploring** (planned). Generate new areas ahead of you as you approach the edge of the scene.

## Quick start

Use Linux, Python 3.10 and an NVIDIA GPU for interactive rendering. The included bakery opens **without an API key or video weights**.

```bash
git clone https://github.com/EthanWTL/live_world.git
cd live_world
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./proxyworld/run.sh demo
```

Open the full `http://127.0.0.1:8770/?token=…` URL printed in the terminal. Click the view, walk with **WASD**, look with the **mouse**, then aim at a nearby loaf and press **E**. **Esc** releases the mouse.

## Build your own world

1. Stop the demo with **Ctrl+C**. Copy [.env.example](.env.example) to `.env` if needed and set `OPENAI_API_KEY` there, or export it in your shell. New worlds and edits use your API account.
2. Run `./proxyworld/run.sh app`. Enter “A park with a pond, ducks swimming around and a bench” and click **Build**. Watch the reference appear and the scene assemble.
3. Once you can move, press `/`, type a change and press **Enter**. The app saves the world in `proxyworld/worlds/`. Use **New world** to start over.

The app defaults to `gpt-6.3-astra` with the image generation tool and `gpt-6.2-sol` for the scene and logic. Access depends on your account. Use `--concept-model` and `--model` to select available models. If drawing fails, the build continues from text. Use `--concept-model none` to skip drawing.

For the generated video stream, follow the [5B setup](docs/edenlive.md), then run `./proxyworld/run.sh eden --no-flux --res 640x352`. The interactive proxy remains visible alongside the video.

## Single H200 NVL

The bakery streamed at **30 fps** in proxy-only mode. With EdenLive enabled, the same GPU renders both views.

| Measurement | Bakery | Farm | Pond |
| --- | ---: | ---: | ---: |
| Astra reference | 17.7 s | 15.9 s | 25.6 s |
| Scene + logic, first pass | 31.0 s | 32.9 s | 33.5 s |
| Generated stream delivered by the app | 14.3 fps | 15.0 fps | 13.0 fps |

The first two rows are saved API timings, excluding validation and retries. The last row counts 192 frames per world after the first frame arrives. The 640×352 proxy and 1280×704 EdenLive 5B output shared one GPU. The worker alone targeted 24 fps and took about 0.50 s per 12 frames during warm-up. [Test details and limits](docs/edenlive.md#measurements) · [Engine guide in Chinese](proxyworld/README.md)
