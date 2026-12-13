# EdenLive 5B video

The [browser app](../README.md#quick-start) runs the world and renders a simple 3D view. A second Python process runs EdenLive on the local GPU and streams a detailed view alongside it. The proxy responds first. The video follows in chunks.

## Install once

Run these commands from the repository root after installing the app. The two environments use different PyTorch versions. This recipe follows the [pinned EdenLive checkout](../third_party/EdenLive) on Linux with Python 3.10 and a CUDA 13 capable NVIDIA driver.

```bash
git submodule update --init --recursive third_party/EdenLive
python3.10 -m venv .venv-eden
.venv-eden/bin/python -m pip install torch==2.13.0 torchvision==0.28.0 \
  --index-url https://download.pytorch.org/whl/cu130
rt=third_party/EdenLive/realtime
.venv-eden/bin/python -m pip install --no-deps \
  -e "$rt/flashdreams" -e "$rt/apps/cam2v" -e "$rt/integrations_v2/eden"
.venv-eden/bin/python -m pip install -r "$rt/requirements.txt"
```

Download the streaming 5B components from [VAST-AI/EdenLive](https://huggingface.co/VAST-AI/EdenLive) or point `EDEN_MODEL_ROOT` at an existing copy. The five directories below used about 35 GiB on the test machine. Allow extra space for the Python environments and compilation cache.

```bash
export EDEN_MODEL_ROOT="$PWD/models/EdenLive"
.venv-eden/bin/hf download VAST-AI/EdenLive --local-dir "$EDEN_MODEL_ROOT" \
  --include 'dit-5b/*' 'vae-5b/*' 'umt5/*' 'vision-encoder/*' 'decoder-5b/*'
```

## Start the stream

```bash
# The bakery includes a reference and video prompt. Opening it needs no API key.
./proxyworld/run.sh eden --no-flux --res 640x352 --world examples/bakery

# Or start empty to build a new world using OPENAI_API_KEY.
./proxyworld/run.sh eden --no-flux --res 640x352
```

Run one command at a time. Open the tokenized URL printed by the app and wait for the refiner to show **running** after a world loads. The model warms up once per server start. The first compile may take several minutes. Check `proxyworld/runs/eden_worker.log` if it stalls. The video output stays at 1280×704 when you reduce the proxy with `--res`.

- **First frame.** Astra's image is used at the starting pose. Without one, `--no-flux` uses the 3D view itself. For the optional FLUX fallback, also download `flux-c2f/*` into the same directory and omit `--no-flux`. This takes additional GPU memory.
- **Existing environments.** Set `PROXYWORLD_PY` and `EDEN_PY` to absolute Python executable paths to override `.venv` and `.venv-eden`. Set these in your shell. Only the API key needs to go in the repo's `.env`.
- **GPU selection.** `CUDA_VISIBLE_DEVICES=0` selects physical GPU 0 for both processes. Add `EDEN_GPU=1` to put the worker on a second GPU.
- **Saved worlds.** A saved `concept.png` and `video_prompt.txt` can start video offline from the original pose. Other worlds normally use an API call for the video prompt. Edits update the running simulation, but the current video prompt is not regenerated mid-stream.
- **Remote access.** Forward port 8770 over SSH and open the full local URL. Keep the token private. The app executes generated Python in a restricted subprocess, so run it in a trusted environment.

## Measurements

The unrefined bakery streamed at 30 fps over a local WebSocket at 640×352. For the video test, one H200 NVL ran the app, 640×352 proxy, and 1280×704 EdenLive 5B worker together. FLUX was disabled. Model loading took 34.6 s and warm-up took 77.7 s in the recorded session. The isolated warm-up median was about 500 ms per 12-frame chunk. GPU contention and scene complexity affect playback.

| World | 3D parts | Median time per 12 frames¹ | Delivered fps² | Original build time³ |
| --- | ---: | ---: | ---: | ---: |
| Bakery | 247 | 627 ms | 14.3 | 75.6 s |
| Farm | 382 | 638 ms | 15.0 | 183.7 s |
| Pond | 130 | 608 ms | 13.0 | 91.7 s |

1. Worker wall time from chunk 6 onward, including the video history update. The first chunk has 9 frames.
2. Measured at the app's stream output over 192 delivered frames per world, including playback stalls, before network and browser overhead. The model targets 24 fps.
3. Saved generation logs include the Astra call, scene and logic generation, testing and any repairs. A separate test adding a pond to the farm took 54.8 s. The app remains interactive while preparing edits.

## Demo footage

The [one-minute demo](media/live-world.mp4?raw=1) shows the bakery, farm and pond. Each scene runs for 20 seconds.

1. **Astra · 4.5 s.** The typing and fading noise are video effects applied to a saved prompt and the finished Astra image.
2. **Build · 5 s.** A condensed CPU replay assembles the saved 3D scene on the left two-thirds of the screen. At 7 seconds into each scene, the divider starts to cover the still reference. The camera descends to eye level as the build finishes.
3. **Explore · 10.5 s.** The live render slides in from the right at 9.5 seconds. The two views move together in a five-second split screen before the render fills the frame. We recorded both streams on one H200 along a scripted path and paired matching frames at 15 fps.
