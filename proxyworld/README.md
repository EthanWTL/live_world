# proxyworld：文字 → 可交互的 proxy 世界 → 实时第一视角（跑在 H200 上）

两轮：
1. **框架**（`server.py`）：实时输入输出 + GPU proxy 渲染 + 录制/export + 两个插槽（LLM 写场景、video model 做 refiner）。
2. **e2e 小软件**（`app.py`，现在的主入口）：server 启动时什么都没有，在网页里输入一句话，LLM 按我们写的 harness
   **同时写出场景和这个世界的全部 logic**（怎么走、怎么看、按键/点击后发生什么变化、什么东西自己在动），
   server 把场景和代码 load 进来跑，渲染，推回浏览器。世界相关的东西全部由 LLM 写；我们写的只是通用的部分。
3. **实时 refiner**（`run.sh eden`）：EdenLive 5B 把 proxy 画面实时变成真实感视频，作为第二路画面：
   LLM 看第一帧写 caption 和视频 prompt → FLUX c2f 生成第一帧 → Wan2.2-5B 按 chunk 自回归，每 0.5 s 出 12 帧。

```
浏览器输入 prompt ──► worldgen（OpenAI，流式）──场景行──► Mirror ──► GPU 渲染 ──► JPEG ──► 浏览器（房间一行一行"长出来"）
                              └──logic 代码──► dry_run（无头试跑）──出错──► 把错误发回给模型修 ──► ...
键盘/鼠标 ──► LogicProcess：模型写的 update(w, inp, dt)，在独立子进程里跑（30 Hz）
          ──► 物体/相机的变化 ──► Mirror ──► 渲染 ──► 浏览器   （+ refiner 插槽、录制 → export）
```

## 怎么跑

```bash
cd /sfs/gpfs/tardis/project/sds-rise/ethan/live_world
proxyworld/run.sh app                                   # 空的，等你输入 prompt
proxyworld/run.sh app --world proxyworld/worlds/<目录>   # 直接打开一个存好的世界（不调 LLM）
proxyworld/run.sh app --model gpt-6.1-terra             # 换模型（见下面的对比）
```

打开打印出来的 `http://127.0.0.1:8770/?token=...`（VSCode 会自动转发端口；不在 VSCode 里就 `ssh -L 8770:localhost:8770 <节点>`）。

- 在下面的输入框写一句话回车（中文英文都行；模型写的提示语会跟 prompt 同一种语言）。
- 场景边写边出现（从外面俯看的"娃娃屋"视角），右边 SCENE / LOGIC 面板实时显示模型写的代码。
- logic 写完先在后台无头试跑；没问题就进入第一视角，开始玩。
- 点一下画面锁定鼠标（Esc 释放）。**所有按键都交给模型写的 logic**：默认是 WASD 走、Shift 跑、鼠标/方向键看、E 或点击交互，
  但具体做什么由模型决定（左上角状态栏、屏幕上的提示语也是 logic 写的）。画面中心的准星就是 `looking_at` 判断的方向。
- 右边：restart world（logic 从头再跑）、record（录制，之后 export 给 video model）、rgb/depth/seg/normal、小地图、存过的世界列表（点一下就打开，不花钱）。
- 运行中 logic 抛异常：画面停住，错误自动发给模型修（默认最多 2 次），修好后从原位置接着玩。

不开网页也能跑同一条流水线：`proxyworld/run.sh worldgen "a garage with a car" -o proxyworld/worlds/garage`。
每个世界存成 `proxyworld/worlds/<时间>-<slug>/`：`prompt.txt scene.dsl logic.py raw.txt gen.json`（时间、token、花费、试跑结果、修复记录）。

## LLM 写什么：一次调用，两段输出

```
=== SCENE ===
room 5 6 2.7 floor=#8b6f4e wall=#dcd6ca ceil=#f3f1ec
start 2.5 0.7 0
box wardrobe_door.panel 4.38 0.02 3.5 0.04 1.94 1.16 #7a5a3e
...
=== LOGIC ===
HELP = "WASD walk, Shift run, mouse or arrows look. E or click: wardrobe, lamp, book, dog"
def setup(w): ...
def update(w, inp, dt):          # 每 tick 调一次：走路、看、交互、自己动的东西，全在这里
    ...
```

完整的 prompt 在 `prompts/world.txt`（约 3.3k token，可以直接改），里面的示例世界 `prompts/example_study/`
是测过能跑的（衣柜门绕合页打开、台灯开关、拿书进背包、狗绕圈走、摸它会停下来看你）。

**logic 能用的 API**（runtime.py，故意很小、很通用，不针对任何具体场景）：

| | |
|---|---|
| `w.cam` | 玩家眼睛：`.x .y .z .yaw .pitch .fov`，logic 自己写移动 |
| `w.obj(id)` / `w.objs(name)` | 部件：`.x .y .z .w .h .d .yaw .color .solid .visible` 都可写；`.base` = 场景里的原始位姿 |
| `w.add(...)` / `w.remove(name)` | 新增 / 删除物体 |
| `w.place(name, x, z, yaw, dy)` / `w.offset(...)` / `w.swing(name, hx, hz, deg)` | 整个物体刚体移动 / 平移 / 绕竖直合页转（门） |
| `w.near / w.dist / w.looking_at` | 距离、准星指着谁（射线求交） |
| `w.collide(x, z)` | 把一个点推出实心物体、留在场景内（碰撞） |
| `w.say(text)` / `w.hud = text` | 屏幕提示 / 常驻状态栏 |
| `w.t`, `w.state`, `w.W w.D w.H` | 时间、自己的变量、场景大小 |
| `inp.held / inp.pressed / inp.mouse_dx / inp.mouse_dy / inp.click` | 这个 tick 的输入（按着的键、刚按下的键、鼠标、点击） |

## harness：让模型只做必须做的事

- **一次调用写两段，场景在前**：场景流式进画面，模型写 logic 的时候能看到自己刚写的 id，前后对得上。
- **固定 system prompt + 一个测过的示例**：能吃 prompt cache；不要 JSON、不要解释、不要 reasoning（`effort=none`）。
- **代码做的事不让模型做**：地板/墙/天花板、碰撞求解、射线求交、出生点（模型经常把出生点放进家具里：自动挪到最近的空地，
  挪过就朝向物体最多的方向；面前 1 m 内有齐眼高的东西也会转开）。
- **先试跑再上线**（`runtime.dry_run`，约 0.1 s）：在独立进程里 setup，然后脚本化输入（走、跑、转、各种按键、点击），
  再站到 logic 里提到的每个物体前面按 E / 点击 / 按 F，然后空跑 1 s。任何异常都会带着"当时在干什么 + logic 第几行 + 那一行代码"
  发回给模型（比如 `while pressing e next to 'lamp': logic line 24 ... KeyError: no object 'lamp.bulb' (ids like: lamp.base, lamp.pole, lamp.shade)`），
  模型只回一段修好的 LOGIC（最多 2 次）。
- **护栏**：模型从头重写场景 → 只保留第一份；logic 超过 300 行 → 断流不再计费；模型拒绝（gpt-6-luna 偶尔会把无害的 prompt 判违规）
  → 自动换 `--fallback` 模型重来，网页上的半截场景会清掉。
- **沙箱**：logic 跑在单独的子进程（`python -m proxyworld.runtime`，JSON 行协议），只有 `math`、`random` 和一小组 builtins；
  执行前做 AST 检查（不许 import、不许 dunder 属性、不许 eval/exec/open/getattr…），环境变量里去掉所有 KEY/TOKEN/SECRET，
  内存上限 2 GB，单 tick 超过 0.5 s 直接 kill。这能挡住模型写错的代码（死循环、崩溃），但不是对付恶意代码的强沙箱。

## 模型对比（`proxyworld/run.sh worldbench`，结果在 `bench_worlds/`）

两组各 6 个 prompt（含 2 个中文）× 3 个模型，每格是完整流水线（生成 → 试跑 → 修复），不带 fallback：

| 模型 | 能用 | 一次就过 | 中位总时间（输入 prompt → 能玩） | 每个世界 | 看拼图的感觉 |
|---|---|---|---|---|---|
| **gpt-6-luna**（默认） | 11/12 | 10/12 | 约 10 s | $0.0008–0.0017 | 和 mini 差不多；1 次拒绝（app 里会自动转 fallback），1 次靠修复过 |
| gpt-5.4-mini（fallback） | 12/12 | 12/12 | 约 13 s | $0.010–0.015 | 可以，布局偏乱 |
| gpt-6.1-terra | 12/12 | 12/12 | 约 22 s | $0.009–0.013 | 最好：布局干净、出生视角好、交互物体最多 |

`sheet.png` 里每格上面是俯看、下面是出生时的第一视角。第一个场景行通常 1–4 s 内出现。

## 实测（这台 udc-an25-1，8× H200 NVL，其中几张常被别人的任务占满；renderer 默认用 cuda:0，占用很小）

| 环节 | 数字 |
|---|---|
| 模型 logic 每 tick（含进程间通信） | 0.35–0.5 ms |
| proxy 渲染 832×480 / JPEG | 3.3–4.2 ms / 0.2–0.3 ms |
| tick / 推流 | 30 Hz / 30–31 fps |
| 输入 → 画面（本机 headless Chrome） | 中位 12–15 ms（经 VSCode/ssh 转发要加网络 RTT） |
| restart world / 打开存好的世界 | 约 0.05 s |
| 无头试跑一个世界（约 165 tick，含起子进程） | 0.08–0.12 s |
| 录制 7.8 s → export（16 fps，125 帧，含启动） | 6.5 s；回放 logic 的每 tick 物体变化，交互（开门）在导出视频里和玩的时候一致 |

录制格式：`runs/<世界>/<时间>/traj.jsonl` 每 tick 一行（相机、fov、按着的键、刚按下的键、点击、这 tick 变了的物体），
第一行带全部物体；`export.py` 照这个回放。`actions.jsonl` 里额外有 `pressed` / `click`（两帧之间按下的键），给 action-conditioned 的 video model 用。

## 实时 refiner：EdenLive 5B（`run.sh eden`，GPU 1）

```bash
proxyworld/run.sh eden --world proxyworld/worlds/<目录>   # app + EdenLive worker（GPU $EDEN_GPU，默认 1）
proxyworld/run.sh hold                                    # 不跑的时候把 GPU 1 占住（只占显存）
```

- `run.sh eden` 启动时会释放 GPU 1，退出时自动重新占住；占卡进程的 pid 文件是 `/scratch/$USER/gpu1_hold.pid`。
  页面上 proxy 旁边多一路 refined 画面；右边的 refiner 面板显示状态、每个 chunk 的耗时和延迟，以及 LLM 写的 caption 和视频 prompt。
- 进程结构：
  - app 跑在 behavior env 里，渲染用 cuda:0；
  - worker 是 `eden_worker.py`，跑在 edenlive env 里，独占 GPU 1，模型常驻；
  - 两者之间是私有 Unix socket（0600）。
- `--refiner eden@SOCK` 可以连一个已经在跑的 worker，这样重启 app 不用重新加载模型。
- 文件位置：
  - 权重：`/scratch/$USER/models/EdenLive`（project 盘满了）；
  - compile 缓存：`/scratch/$USER/.cache/flashdreams`；
  - worker 日志：`runs/eden_worker.log`。
- 授权：FLUX c2f 权重是 FLUX Non-Commercial license，只能做研究用途。

**一个新世界开始时**，世界先暂停，依次做三件事：
1. `look.py`：LLM 看当前第一帧，写三样东西：
   - SCENE caption，按 EdenLive c2f 的规则写；
   - STYLE；
   - 整段的 VIDEO prompt。
   gpt-6-luna 约 4–5.5 s，花费约 $0.0003。
2. FLUX.2 klein + c2f LoRA 把 proxy 第一帧变成真实感的第一帧（1024×576，28 步，12.2 s）。
3. 重置 Wan 的 rollout：UMT5 编码 prompt，约 1.4 s。

合计约 16–19 s。同一个世界 restart 时 look 和第一帧都走缓存，几乎立刻开始。

**每个 chunk** 是 12 帧，也就是 0.5 s 视频。下表是 H200 NVL 的稳态数字：

| 步骤 | ms |
|---|---|
| 3 张 proxy 帧（v%4==0）→ DINOv3 + projection → control [3,1024,44,80] | 14 |
| Wan2.2-TI2V-5B DiT 4 步（t = 1000, 937.5, 833.3, 625；KV 窗口 12 + sink 6 个 latent 帧） | 385–394 |
| TAEHV 解码 → 12 帧 1280×704 | 4.4 |
| GPU JPEG（q88，每帧约 117 KB）→ 马上发回 app | 3 |
| KV cache 更新：t=0 再跑一遍 DiT。帧此时已经发出，只有下一个 chunk 需要它 | 97–100 |
| 合计 | 冷卡 496–505，热了以后 505–516 |

实时要求每个 chunk ≤ 500 ms。这张卡的功耗上限是 600 W，没有 root 改不了；满载时功耗约 560 W，被 SW power cap 降频：
- SM 频率从 1710 MHz 降到 1650 MHz，温度从 48 °C 升到 77 °C；
- 结果是冷卡 24.2 f/s，热了以后 23.3–23.8 f/s。

app 让世界跟着模型的速度走，世界慢 1–3%，不丢帧。

**帧节奏**（v 是视频帧号；app 每个 tick 渲染一帧，24 Hz）：
- 帧的划分：
  - chunk 0 是 v 0–8，chunk k 是 v 12k−3 到 12k+8；
  - 条件帧是 v%4==0 的帧，即每个 latent 帧的最后一帧。
- 渲染到 v = 8, 20, 32 …（一个 chunk 的最后一个条件帧）时，把这个 chunk 的 3 张帧发给 worker（raw RGB，8.1 MB）。
- worker 约 0.41 s 后发回 12 张 JPEG（app 侧算上传输约 0.42 s），然后再花约 0.1 s 更新 KV cache。
- 节拍闸门（gate）：
  - 到了发 chunk k 的那个 tick，如果模型还在算 chunk k−1，这个 tick 先等，等到模型快空闲（worker 预测的空闲时刻减 20 ms）再发。
  - 效果：模型不空转，chunk 也不在队列里排队；世界的 tick 被拉长几 ms，和模型同速。
  - 如果模型落后整整一个 chunk（偶发卡顿），世界按整 tick 等，refined 画面照常播放。
- 播放：
  - 每张 refined 帧在它的 proxy 帧之后固定 `delay` 个 tick 显示：
    `delay` = 11（一个 chunk 跨 12 帧）+ ⌈(0.41 s + 40 ms) / tick⌉ + 1 = 23 tick ≈ 0.96 s。
  - 有 chunk 迟到时 delay 变长，不赶帧；之后如果 chunk 连续提前到，每个 chunk 跳一帧，把 delay 缩回来。
- 没有页面连着时世界暂停；重新连上后接着播，播放时钟跳过暂停的那些 tick。
- 延迟：按键到 proxy 画面是 1 tick，按键到 refined 画面约 1 s。

**实测**（面包店世界；测试客户端走路、转身、按 E，共约 7 分钟，中间 restart 一次）：

| 项目 | 数字 |
|---|---|
| worker 启动 | 加载 44–83 s + warm-up 70 s。warm-up 含一次"彩排" rollout；compile 缓存已在 scratch，冷缓存第一次是 185 s |
| 新世界准备 | look 3.3–5.5 s + FLUX 第一帧 12.2 s + reset 0.04–1.4 s；切换世界时 refined 画面空约 17 s |
| 世界 tick | 23.2–23.8 Hz（跟着模型） |
| app 每 tick | logic 0.36 ms；渲染 1280×704 5.5 ms（cuda:0）；JPEG 0.26 ms |
| refined 画面 | 23.3–23.6 fps；稳态没有超过 80 ms 的间隔 |
| 流量 | 浏览器约 3.5 MB/s（proxy 31 KB×24 + refined 117 KB×24）；app→worker 16 MB/s |
| 显存 | worker 约 69 GiB（DiT + DINO + FLUX 常驻，峰值 71 GiB） |

已修掉的一个坑：worker 起来后的第一个真实 rollout，原来会在 chunk 3–4 卡一次 0.1–0.26 s：
- 表现：世界等 6–10 个 tick，delay 先变长。
- 不是 gc：加了慢 gc 日志，一次都没出现。
- 只在第一个真实 rollout 出现。之后跑过 FLUX 的新世界、restart 同一个世界都没有。
- 修法：warm-up 里照真实流程"彩排"一次，即完整 28 步 FLUX 加长 prompt 加 8 个 chunk。
- 修完以后第一个世界从头就是稳的：delay 一直 23 tick，没有超过 80 ms 的间隔。

剩下的小问题：每个新世界第一个 chunk 的 DINO 多 30 ms 左右，那个 chunk 本来就快，没有影响。

## 已知问题 / 下一步

- 图元只能绕竖直轴转（yaw）：盖子、翻板这类只能平移/抬起/隐藏来表现。要倾斜得给 renderer 加完整旋转。
- 试跑只抓"会不会崩"，不判断"交互对不对"（比如按 E 门有没有真的开）；现在靠探针时收集到的提示语和拼图肉眼看。
- 场景布局的老问题还在：偶尔穿插、悬空、东西太挤。
- 还没做：在已有世界上继续改（"加一只跟着我的猫"）、走近门时后台生成门后的区域（第一轮说的 live 扩展）；
  这两件都可以沿用现在的 worldgen（把当前 SCENE/LOGIC 发回去，让模型只输出增量）。
- 第一轮的 `server.py` / `client.html` / `player.py`（键位写死、只读场景文件）还留着，walk.py 和 bench.py 用它们。

---

以下是第一轮的内容，仍然有效（场景格式就是 SCENE 段的格式；`move`/`spin` 只在 server.py 里生效，app 里动态都由 logic 负责）。

### 第一轮：server.py（固定走路、读场景文件）

```bash
proxyworld/run.sh server --watch                                   # 默认场景 scenes/living_room.dsl，端口 8765
proxyworld/run.sh gen "a cozy modern living room" -o proxyworld/scenes/live.dsl   # LLM 只写场景（v0 harness）
proxyworld/run.sh walk proxyworld/scenes/living_room.dsl "P0.5 W1.5 L50 P0.6 R100" --export   # 不开浏览器，脚本走
```

### 场景格式（SCENE 段就是这个）

一行一个命令，坐标单位米。`x` 向右，`z` 向前（远离入口墙 z=0），`y` 向上。
`(x, z)` 是底面中心，`y` 是**底面高度**（放地上就是 0），这样 LLM 不用算 h/2。`yaw` 从上往下看顺时针。

```
room   W D H floor=#hex wall=#hex ceil=#hex   室内（地板/墙/天花板自动生成）
area   W D ground=#hex sky=#hex               室外（地面自动生成，边界不可穿过）
start  x z yaw
box    id x y z w h d #hex [yaw=deg] [solid=0|1]
sphere id x y z r #hex
cyl    id x y z r h #hex                       竖直圆柱
move   group speed x1 z1 x2 z2 ...             整组沿闭合路径走（人、宠物、车）
spin   group deg_per_s                         整组原地转（风扇、轮子）
```

`id` 写成 `物体.部件`（`sofa.seat`、`sofa.back`），同一物体的部件共用一个 seg id，`move`/`spin` 作用于整组。
所有动态都是**时间的闭式函数**，全世界共用一个时钟：没人看的时候东西也在动，回头看时状态已经往前走了（"世界是活的"），
而且 export 时可以在任意时刻精确重渲。解析器很宽松：坏行跳过并记进 warnings，越过墙的物体会被挪回房间内。

### 给 video model 的输出（`export/`）

| 文件 | 内容 |
|---|---|
| `proxy_rgb.mp4` / `proxy_depth.mp4` / `proxy_seg.mp4` | proxy 画面 / 深度可视化 / 分组上色 |
| `depth.npy` | float16 `[N,H,W]`，米，z-depth（0 = 没打到东西） |
| `seg.npy` | uint16 `[N,H,W]`，组 id（名字在 `scene.json` 的 `groups`） |
| `cams.json` | `fps W H K`，以及每帧的 `t`、`pose`、`c2w`（OpenCV 相机；世界系 x 东、y 下、z 北，右手系） |
| `actions.jsonl` | 每帧按着的键 + 相机位移/转角（做 action-conditioned 模型用） |

### 接 video model

两条路，接口都定好了：

1. **离线（现在就能用）**：录制 → `export.py` → video model 批量 refine。Wan2.x 的 832×480、16 fps、4n+1 帧是默认值。
2. **在线（插槽）**：`--refiner some.module:fn[:chunk[:stride]]`。server 每个 tick 把 proxy 渲染结果（GPU tensor，
   不经过 CPU）交给插槽，攒够 `chunk` 帧就在**独立线程**里调用 `fn(chunk, cams) -> uint8 [T,H,W,3]`，
   结果作为第二路画面推给浏览器，延迟固定，浏览器上显示 lag。模型慢的话整 chunk 丢弃并计数，不会卡住输入和 proxy 画面。
   `--refiner echo:16:0.5` 是一个假模型（每个 chunk 等 0.5 s），用来验证这条路：实测第二路稳定滞后 46 tick（约 1.5 s）。

GPU 分配：renderer 用 `--device cuda:0`（显存占用很小），video model 放另一张卡（先用 nvidia-smi 看哪张空着）。
如果模型的 Python 循环拖慢了 30 Hz 的 tick，就把模型挪到单独进程（CUDA IPC 或第二个服务），插槽接口不用改。

### 第一轮的场景 harness（gen.py，v0）

原则：只让模型做它必须做的事。
- 输出就是场景文件本身：没有 JSON、没有解释、没有 reasoning（`effort=none`）。一行约 20 个 token，比 JSON 省 3 倍左右，而且能流式逐行用。
- 地板、墙、天花板、碰撞、越界修正、出生点朝向全部由代码做，不让模型做。
- 固定的 system prompt（格式 + 规则 + 一个示例场景，约 1.1k token），可以吃到 prompt cache。
- 护栏：模型如果从头重写场景（gpt-6-luna 出现过）或者超过 70 行，就直接断流，后面的 token 不再计费；
  模型拒绝时（gpt-6-luna 会随机把无害的 prompt 判成违规）自动换 `--fallback` 模型重试。

两轮对比：第 1 轮 3 个 prompt × 4 个模型，第 2 轮 4 个新 prompt × 最好的 2 个模型（`proxyworld/run.sh bench` 可复现，输出表格 + 渲染拼图）：

| 模型 | 出第一个物体 | 整个场景 | 每个场景 | 质量 |
|---|---|---|---|---|
| **gpt-5.4-mini**（默认） | 1.5–2.0 s | 7.6–10.7 s | $0.005–0.009 | 7/7 成功；有 1 次把开放式办公室写成了室外（prompt 已修正） |
| gpt-6-luna | 1.4–1.7 s | 5.7–7.5 s（重写那次 13.6 s） | $0.0006–0.0014 | 场景不错，但 7 次里拒绝 2 次、从头重写 1 次 |
| gpt-5.4-nano | 1.5–1.8 s | 5.5–13.3 s | $0.001–0.003 | 3 个 prompt：场景稀疏，街道被放进了带墙的房间 |
| gpt-4.1-mini | 2.0–2.2 s | 11–18 s | $0.002 | 3 个 prompt：比例不对（咖啡馆里的人明显过大），输出慢（约 70 tok/s） |

已知的问题（还没处理）：家具之间偶尔互相穿插；椅子有时只有座面、没有腿，看起来是悬空的；`move` 的路径可能穿过家具；
质量目前还是靠肉眼看拼图，没有自动打分。

## 文件

| 文件 | 作用 |
|---|---|
| `app.py` / `app.html` | **主入口**：空启动、输入 prompt、流式搭建、试跑/修复、运行 logic、渲染推流、录制、存档列表 |
| `worldgen.py` | harness：一次调用写 SCENE + LOGIC（流式、护栏、fallback）、试跑 + 让模型修；也能命令行单独跑 |
| `prompts/world.txt`, `prompts/example_study/` | system prompt 和里面那个测过的示例世界 |
| `runtime.py` | logic 能用的 API（World/Obj/Cam/Input）、子进程沙箱、`dry_run` 试跑、给 renderer 的 `Mirror` |
| `worldbench.py` | harness 评测：prompt × 模型 → 成功率、修复次数、时间、花费、拼图 |
| `scene.py` | 场景格式解析（宽松、可流式）、自动外壳、出生点修正、碰撞足迹 |
| `render.py` | torch 光线求交渲染（box/sphere/cylinder），rgb/depth/seg/normal，GPU/CPU 都能跑 |
| `camera.py` | 位姿与相机约定，K，OpenCV c2w，搭建时的俯看相机 |
| `export.py` | 录制 → 固定 fps 的 proxy 视频 / 深度 / seg / 相机 / 动作（两种录制都支持） |
| `refiner.py` | video model 插槽（按 chunk 异步）+ `echo` 假模型；`--refiner eden` 走下面三个 |
| `eden_refiner.py` | EdenLive 的 app 侧：起 worker、帧节奏（条件帧、gate、播放 delay）、状态 |
| `eden_worker.py`, `eden_core.py` | EdenLive worker（edenlive env）：FLUX c2f 第一帧、DINO、Wan2.2-5B chunk AR、TAEHV、JPEG；`eden_core` 也能单独 bench |
| `look.py` | LLM 看第一帧写 caption / style / 视频 prompt（EdenLive 的写法） |
| `gpu_hold.py` | 占住一张卡的显存（`run.sh hold`） |
| `worlds/`, `bench_worlds/`, `runs/` | 生成的世界 / 评测结果 / 录制 |
| `server.py`, `client.html`, `player.py`, `walk.py`, `gen.py`, `bench.py`, `scenes/` | 第一轮：固定键位的 server、只写场景的 harness 和它的评测、例子场景 |

运行环境：project miniforge3 的 `behavior` env（torch 2.6+cu124、torchvision nvjpeg、websockets 16、openai 2.44），
不需要装任何新东西。这个 env 属于别的项目，被改了这里可能会坏；到时候建一个专用 env，装
`torch torchvision websockets openai numpy pillow imageio-ffmpeg` 就够了。OpenAI key 从 `live_world/.env` 读（logic 子进程拿不到）。
