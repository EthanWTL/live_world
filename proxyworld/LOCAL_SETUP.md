# 在自己的电脑上跑 proxyworld（单卡 3090 Ti，纯 proxy，带 Reference Debug）

这份文档覆盖：proxy 世界（渲染 + 世界逻辑）、Reference Debug 面板（历史参考帧的记忆、选图、warp），全部在一张卡上跑。
不覆盖：Eden / refiner（`run.sh eden`、`--refiner eden`），它们的路径写死在集群上，也需要 5B 模型权重，本地不用。
LLM 只在"用文字生成 / 修改世界"时需要（第 7 节）；打开保存好的世界不调用 LLM。

所有命令都在仓库根目录 `live_world/` 下运行。

## 0. 需要什么

- NVIDIA 驱动支持 CUDA 12.4：Linux ≥ 550.54，Windows ≥ 551.61。torch 的 wheel 自带 CUDA runtime，不用另装 CUDA toolkit。
- Linux，或 Windows + WSL2（推荐：`run.sh` 是 bash）。原生 Windows 可以直接 `python -m proxyworld.app ...`，没测过。
- Python 3.10（集群上用的版本），一个浏览器。
- 显存约 3 GB；没有模型要加载。

## 1. 代码

```bash
git clone git@github.com:EthanWTL/live_world.git    # 或 https://github.com/EthanWTL/live_world.git
cd live_world
```

## 2. Python 环境

版本和集群上的 `behavior` 环境一致（torch 2.6.0+cu124、torchvision 0.21.0、numpy 1.26.4、websockets 16.0、openai 2.44.0）：

```bash
conda create -n proxyworld python=3.10 -y
conda activate proxyworld
pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
pip install numpy==1.26.4 websockets==16.0 pytest
pip install openai==2.44.0                 # 只有第 7 节（LLM 生成 / 修改世界）要
```

torchvision 尽量就用 0.21：面板和推流的 JPEG 用它的 CUDA 编码器，`refdebug._jpegs` 是按 0.21 的行为写的（它在自己的 stream 上读图、
在默认 stream 上拷结果，所以进程里所有 JPEG 都排队一次一张）。别的版本大概也能用，但没测过。

检查 GPU 和 CUDA JPEG：

```bash
python -c "import torch; from torchvision.io import encode_jpeg; print(torch.cuda.get_device_name(0)); \
x = torch.zeros(3, 64, 64, dtype=torch.uint8, device='cuda'); print(encode_jpeg(x).cpu().numel(), 'bytes: CUDA JPEG ok')"
```

## 3. 先跑测试

```bash
python -m pytest proxyworld/tests -q
```

- 93 个（pytest 的计数），H200 上约 15 s，3090 Ti 估计一分钟以内。应该全部通过、没有 skip（有 5 个只在有 CUDA 时跑）。
- 集群上最后一次完整跑是在没有空卡时只用 CPU 跑的：93 个里跑到第 79 个就停了，除 2 个只能在 CUDA 上跑的预热测试外全部通过，后面 14 个没跑到。
  这几轮新加的 6 个测试单独在 CPU 上跑过，全部通过。所以在 3090 Ti 上的这一遍才是最终确认，有失败就从这里看。

## 4. 起 app（纯 proxy + Reference Debug）

```bash
export PROXYWORLD_PY=$(which python)      # run.sh 默认用集群上的 python，本地要改成这个环境的
proxyworld/run.sh app --world proxyworld/worlds/20261209-204726-a-small-bakery-where-you-can-tak --reference-debug
# 不用 run.sh 也一样：python -m proxyworld.app --world proxyworld/worlds/... --reference-debug
```

- 启动后打印 `[proxyworld app] open http://127.0.0.1:8770/?token=...`，在本机浏览器打开这个地址（只监听 127.0.0.1，带随机 token）。
- 点画面开始玩：WASD 走、鼠标转头，Esc 放开鼠标。refiner 默认关（`--refiner none`）。
- 其他存好的世界在 `proxyworld/worlds/` 下，换 `--world` 就行。端口冲突用 `--port`。

## 5. 面板怎么看

右边点 **reference debug**，画面下面出来面板：

- 四张图：**target proxy**（这次 query 冻结下来的相机画面）· **composite**（选中的历史帧 warp 过来拼成的；棋盘格 = 没有历史）·
  **valid mask**（白 = 有参考；黑 = 没有）· **source map**（每个像素来自哪张，颜色对应下面的卡片）。
- 左下：选中的参考对当前画面的覆盖（目标：计数像素 95%、每个物体 90%）。右下：长期 pool 对整个场景表面的覆盖（目标每个物体 / 区域 90%）。
- 卡片：每张参考一张（window / pool、多少秒前、贡献多少）；点卡片看它被用的区域。
- 控制：refs from（window + pool / 只用 pool / 只用 window）· freeze writes · pin selection · clear memory · save snapshot · pool 模式 · Hz。

选图的逻辑（每次 query）：候选 = window（最近 4 秒）+ pool 里比当前时刻早的帧 → 按和当前视角的表面重叠粗筛（≤ 48 张）→
按深度、表面 id、朝向精确 warp 到当前相机 → 贪心挑每次新增像素最多的（上次选过的加 5% 防跳），到 95% / 每个物体 90% 或 8 张为止，
再去掉多余的 → 每个像素取一个来源拼图。pool：帧离开 window 时，能增加场景表面覆盖才进；能完全顶替旧帧就替换。细节见 `README.md` 的 Reference Debug 一节。

这轮修过、值得亲眼确认的三件事：

1. 站着不动时，卡片不在两组之间来回跳。
2. 点 **pin selection**，固定住的就是点的那一刻显示的那几张；之后转头它们继续被 warp 到新相机。
3. 点 **freeze writes**，顶上一行的 `pool vN` 不再变（只用 pool + 冻结时转头，warp 照样跟着相机）。

## 6. 量速度（3090 Ti 上还没测过）

```bash
# 终端 1：固定端口和 token，给测试脚本连
proxyworld/run.sh app --world proxyworld/worlds/20261209-204726-a-small-bakery-where-you-can-tak \
    --reference-debug --port 8793 --token reftest1
# 终端 2
python proxyworld/tests/live_refdebug.py 8793 reftest1 /tmp/refdbg_quick --quick   # 约 20 s：探索 / 回头 / 静止
python proxyworld/tests/live_refdebug.py 8793 reftest1 /tmp/refdbg_full            # 约 45 s：完整检查（冻结、只用 pool、pin、clear、save、重启）
python proxyworld/tests/live_refdebug.py 8793 reftest1 /tmp/refdbg_noref --noref   # 同一路线、面板关着（只看 FPS）
```

结束时打印 `main tick_hz: mean … min …`；`OUT_DIR/summary.json` 里有 tick_hz、render_ms、query_ms 等，`report.json` 是逐条检查的结果。
"reference debug 关"的基线：app 不加 `--reference-debug`，再跑 `--noref`。

对照（H200 空卡上量的，审查修复之前的代码）：主循环 30.0 Hz，推流渲染 3.7 ms，记录一帧 6.5 ms，query 平均 / p95 16.7 / 19.7 ms，面板 6.1 Hz。
3090 Ti 的估计：渲染约 8–20 ms，query 约 40–80 ms，主循环应该还能到 30 Hz、面板 4–6 Hz。主循环掉了就调低负载：

```bash
--ref-hz 4            # 面板刷新率（默认 6）
--ref-res 320x184     # 参考 / warp 分辨率（默认推流的一半 416x240）
--res 640x368         # 推流分辨率（默认 832x480）
--ref-max 6           # 每次最多几张参考（默认 8）
```

## 7. 用 LLM 生成 / 修改世界（可选）

- 在仓库根目录建 `.env`，写一行 `OPENAI_API_KEY=...`。**不要提交 `.env`**（仓库是公开的；`.gitignore` 已经忽略它）。
- `proxyworld/run.sh app`（不加 `--world`）：网页里输入一句话，模型写场景 + 世界逻辑。默认模型 `gpt-6.2-sol`、effort `low`（`--model`、`--effort` 可改）。
- 玩的时候按 `/` 在输入框里写改动（"behind this wall is a storeroom…"），点 Change。
- 生成的世界存到 `proxyworld/worlds/<时间>-<描述>/`，之后可以用 `--world` 直接打开（不再调用 LLM）。

## 8. UI 测试和录屏（可选）

需要 Chromium 和 ffmpeg。先按第 6 节终端 1 起 app，然后：

```bash
python proxyworld/tests/ui_refdebug.py 'http://127.0.0.1:8793/?token=reftest1' /tmp/refdbg_ui \
    --chromium "$(which chromium || which chromium-browser)" --ffmpeg "$(which ffmpeg)"
```

像用户一样开页面、开面板、走动转头、冻结 / 只用 pool / pin / 点卡片 / 保存，检查面板显示的内容，`OUT_DIR` 里有截图 `ui_0*.jpg` 和录屏 `refdebug_demo.mp4`。
最后一行是 `all checks passed`，或者 `FAILED: [...]` 列出没过的检查。

## 9. 常见问题

- `run.sh` 找不到 python：没设 `PROXYWORLD_PY`（第 4 节）。
- 页面显示 connected 但画面不动：看起 app 的终端有没有报错；世界逻辑出错时 app 会自动尝试修复（`--live-repairs`，要 LLM）。
- 面板里 query 用时很长、"shown X s ago" 变红：卡被别的程序占着，或者负载太高，用第 6 节的参数调低。
- `save snapshot` 存到 `proxyworld/runs/<世界>/refdebug/<时间>-q<号>/`（`runs/` 不进 git）。

## 10. 代码地图（给自己或本地的 Claude 看）

| 文件 | 内容 |
|---|---|
| `notes/live_world_reference_debug_agent_prompt.md` | Reference Debug 的需求说明（spec） |
| `proxyworld/README.md` | 整体说明；Reference Debug 一节有怎么算的、实测、已知限制 |
| `proxyworld/app.py` / `app.html` | websocket 服务 + 主循环 / 网页和面板 |
| `proxyworld/render.py` | proxy 渲染器（torch，GPU 上跑；CPU 上能跑但一帧要 1 s 以上） |
| `proxyworld/refdebug.py` | Reference Debug 服务：记录 / query 两个线程、面板控制、发图、保存 |
| `proxyworld/refgeo.py` | 表面台账（单元、面积、部件版本、排除规则）、G-buffer、覆盖签名、warp 检查 |
| `proxyworld/refmem.py` | 帧、rolling window、长期 pool（安全替换、prune、append_only） |
| `proxyworld/refquery.py` | 一次 query：召回、精确检查、选图、合成；GPU 缓存 |
| `proxyworld/tests/` | pytest 测试 + `live_refdebug.py`（websocket 实测）+ `ui_refdebug.py`（headless Chromium） |
