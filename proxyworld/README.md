# proxyworld：文字 → 可交互的 proxy 世界 → 实时第一视角（跑在 H200 上）

[快速开始](../README.zh-CN.md) · [EdenLive 安装](../docs/edenlive.md) · [演示视频](../docs/media/live-world.mp4?raw=1)

## 三个模块

1. **框架**（`server.py`）：实时输入输出 + GPU proxy 渲染 + 录制/export + 两个插槽（LLM 写场景、video model 做 refiner）。
2. **e2e 小软件**（`app.py`，现在的主入口）：server 启动时什么都没有，在网页里输入一句话，**先让 astra 出一张图**
   （站在入口看进去的样子），LLM 再看着这张图、按我们写的 harness **同时写出场景和这个世界的全部 logic**（怎么走、怎么看、按键/点击后发生什么变化、什么东西自己在动），
   server 把场景和代码 load 进来跑，渲染，推回浏览器。世界相关的东西全部由 LLM 写；我们写的只是通用的部分。
3. **实时 refiner**（`run.sh eden`）：EdenLive 5B 把 proxy 画面实时变成真实感视频，作为第二路画面：
   LLM 看第一帧写 caption 和视频 prompt → 第一帧（新世界直接用 astra 那张图；没有图时 FLUX c2f 生成）→
   Wan2.2-5B 按 chunk 自回归，目标每 0.5 s 出 12 帧。

```
浏览器输入 prompt ──► astra 出图（concept.png：入口处看进去的样子；页面上显示；也是 EdenLive 的第一帧）
                 ──► worldgen（OpenAI，流式，看着这张图写）──场景行──► Mirror ──► GPU 渲染 ──► JPEG ──► 浏览器（房间一行一行"长出来"）
                              └──logic 代码──► dry_run（无头试跑）──出错──► 把错误发回给模型修 ──► ...
键盘/鼠标 ──► LogicProcess：模型写的 update(w, inp, dt)，在独立子进程里跑（30 Hz）
          ──► 物体/相机的变化 ──► Mirror ──► 渲染 ──► 浏览器   （+ refiner 插槽、录制 → export）
```

## 怎么跑

在自己的电脑上单卡跑（比如 3090 Ti，纯 proxy + Reference Debug，不用 Eden）：见 [`LOCAL_SETUP.md`](LOCAL_SETUP.md)。

```bash
proxyworld/run.sh demo                                  # 内置面包店，打开时无需 API Key
proxyworld/run.sh app                                   # 空的，等你输入 prompt；新世界先出图再建（见下面"先出图"）
proxyworld/run.sh app --concept-model none              # 不出图，直接从文字写（以前的做法）
proxyworld/run.sh app --world proxyworld/worlds/<目录>   # 直接打开一个存好的世界（不调 LLM）
proxyworld/run.sh app --model gpt-6.1-terra --effort none   # 更快更便宜、质量差一档（见下面"选模型"）
proxyworld/run.sh app --effort high                     # 要最好效果时：同一个模型想得更久（约 2 分钟、约 $0.08 一个世界）
proxyworld/run.sh app --example                         # system prompt 里带上测过的示例世界（默认不带：模型只拿到格式、API 和规则）
proxyworld/run.sh app --world proxyworld/worlds/<目录> --reference-debug   # 加 Reference Debug 面板（见下面 "Reference Debug"）
```

打开打印出来的 `http://127.0.0.1:8770/?token=...`（VSCode 会自动转发端口；不在 VSCode 里就 `ssh -L 8770:localhost:8770 <节点>`）。

- 在下面的输入框写一句话回车（中文英文都行；模型写的提示语会跟 prompt 同一种语言）。
- 先是 **imagining**：astra 画这个世界（约 15–25 s），图出来以后显示在 proxy 画面旁边和右边面板（点一下看大图和 astra 改写过的 prompt）。
- 场景边写边出现（从外面俯看的"娃娃屋"视角），右边 SCENE / LOGIC 面板实时显示模型写的代码。
- logic 写完先在后台无头试跑；没问题就进入第一视角，开始玩。
- 点一下画面锁定鼠标（Esc 释放）。**所有按键都交给模型写的 logic**：默认是 WASD 走、Shift 跑、鼠标/方向键看、E 或点击交互，
  但具体做什么由模型决定（左上角状态栏、屏幕上的提示语也是 logic 写的）。画面中心的准星就是 `looking_at` 判断的方向。
- 右边：restart world（logic 从头再跑）、record（录制，之后 export 给 video model）、rgb/depth/seg/normal、小地图、存过的世界列表（点一下就打开，不花钱）。
- 运行中 logic 抛异常：画面停住，错误自动发给模型修（默认最多 2 次），修好后从原位置接着玩。
- **边玩边改**：世界跑起来以后，输入框变成 **Change**：直接写要改什么（"在我面前这面墙上开一扇门，门后面是一个储物间"、
  "在这里加一只会走来走去的猫"），回车。玩的时候按 `/` 直接跳到输入框（鼠标会释放），回车发出去后回到游戏，Esc 不发直接回去。
  改的时候世界不停，新东西边写边出现在画面里；右上角是进度（写 / 试跑 / 修 / 应用，可以 cancel），右边 CHANGE 面板是模型正在写的改动。
  可以连着发几条（最多排 5 条，一条一条做）。想换一个全新的世界用旁边的 **New world**。详见下面"边玩边改"。

不开网页也能跑同一条流水线：`proxyworld/run.sh worldgen "a garage with a car" -o proxyworld/worlds/garage`。
每个世界存成 `proxyworld/worlds/<时间>-<slug>/`：`prompt.txt scene.dsl logic.py raw.txt gen.json`（时间、token、花费、试跑结果、修复记录），
出了图的还有 `concept.png concept.json`（模型、astra 改写后的 prompt、耗时、花费）。

## 先出图，再建场景（concept picture，`concept.py`，默认开）

新世界从头建的时候（启动时默认没有场景），一句话先交给 **gpt-6.3-astra + 它的 image_generation 工具** 画一张图，
再让写世界的模型（默认 gpt-6.2-sol）看着这张图写 SCENE + LOGIC：

- 出图的指令在 `prompts/concept.txt`：从入口（户外：从边上）往里看、眼睛 1.6 m、平视、24 mm 镜头（水平 75°，就是 proxy 相机的默认 fov）、
  描述里提到的东西都看得见、写实。尺寸直接是 EdenLive 的帧大小 1280×704（工具接受任意 16 的倍数）。
- 写世界那一轮：user 消息变成 `prompts/from_concept.txt` + 这张图（system prompt 不变，缓存照样命中）：
  照着图建同样大小的空间、东西放在图里的位置、用图里的颜色，start 放在相机站的地方；图里看不到的照描述来。
- 出图失败（拒绝、超时）就照旧只用文字写，`gen.json` 里记 `concept_error`，不会让整个世界失败。
- 修 logic（repair）和边玩边改（edit）不带图：那时候场景已经有了。
- 参数：`--concept-model`（默认 `gpt-6.3-astra`；`none` 关掉）、`--concept-quality low|medium|high`（默认 medium）、
  `--concept-image-model`（工具背后用哪个 gpt-image，默认让 API 自己选）。`run.sh worldgen` 也有这三个参数。
- 实测（2026-12-12，两个世界）：出图 17.8 / 25.8 s，写 SCENE + LOGIC 31 / 33 s；出图约 $0.05（astra 文字 token +
  估算的图片 token：图片 token 不在 usage 里，按 quality 和尺寸估），整个世界 $0.12 左右。
  这两次都多花了一轮 repair（约 25 s），因为模型写了 `random.Random(19)`；沙箱里的 `random` 现在也支持这个写法（`runtime._Random`）。
- **EdenLive 的第一帧**：这个世界从 start 开始的 rollout（刚建好、restart、打开存档）直接用这张图当 cover，不跑 FLUX；
  look.py 写视频 prompt 时也会看到这张图，让 prompt 和第一帧的材质、光线一致。
  logic 出错修好后从原位置接着玩的 rollout（相机不在 start）还是用 FLUX c2f。条件帧（DINO）一直是 proxy 画面。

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

完整的 prompt 在 `prompts/world.txt`（可以直接改）：格式、API、规则，默认就这些（5.7k 字符），模型从 prompt 自己写整个世界。
`--example` 时末尾再加上一个测过能跑的示例世界 `prompts/example_study/`（衣柜门绕合页打开、台灯开关、拿书进背包、
狗绕圈走、摸它会停下来看你；共 9.7k 字符）。

**logic 能用的 API**（runtime.py，故意很小、很通用，不针对任何具体场景）：

| | |
|---|---|
| `w.cam` | 玩家眼睛：`.x .y .z .yaw .pitch .fov`，logic 自己写移动；朝 yaw 看时前方是 `(sin yaw, cos yaw)`（x, z） |
| `w.obj(id)` / `w.objs(name)` | 部件：`.x .y .z .w .h .d .yaw .color .solid .visible` 都可写；`.base` = 场景里的原始位姿 |
| `w.add(...)` / `w.remove(name)` | 新增 / 删除物体 |
| `w.place(name, x, z, yaw, dy)` / `w.offset(...)` / `w.swing(name, hx, hz, deg)` | 整个物体刚体移动 / 平移 / 绕竖直合页转（门） |
| `w.near / w.dist / w.looking_at` | 距离、准星指着谁（射线求交） |
| `w.collide(x, z)` | 把一个点推出实心物体、留在场景内（碰撞） |
| `w.say(text)` / `w.hud = text` | 屏幕提示 / 常驻状态栏 |
| `w.t`, `w.state`, `w.W w.D w.H` | 时间、自己的变量、场景大小 |
| `inp.held / inp.pressed / inp.mouse_dx / inp.mouse_dy / inp.click` | 这个 tick 的输入（按着的键、刚按下的键、鼠标、点击） |

## 边玩边改（live changes）

世界一直在跑，LLM 在旁边待命：玩家说一句，就在玩家指的地方接着生成。

1. **说清楚玩家在哪**（`app.describe_view`，不用模型猜）：位置、在哪个房间、朝向、低头抬头；准星射线打到什么
   （哪面墙/哪个物体、命中点坐标）；前后左右各是哪面墙、多远；周围 4 m 内的物体和距离、方位（前后左右）。
   模型就能理解"这面墙""这里""我身后"（之前只给朝向角，"我身后"被放到了面前）。
2. **一次调用**：把当前世界当成模型自己上一轮的回答（`World: <prompt>` + 当前 SCENE/LOGIC），再发 `prompts/edit.txt`
   （玩家位置 + 之前的改动 + 这次的话）。模型只回**变了的 SCENE 行**（同 id 替换，`remove NAME` 删除）和**完整的新 LOGIC**
   （行为不变就不写 LOGIC）。
3. **边写边出现**：SCENE 行一流进来就叠加在正在跑的世界上（`Mirror` 的 preview：新房间、墙上开洞、新物体、删掉的东西），
   这时 logic 还不知道它们。
4. **先试跑**：旧世界先跑 20 tick，再像线上那样切换过去（`dry_run(before=...)`），然后照常的脚本输入 + 探针；
   出错就让模型修（同上，最多 2 次）。没通过：世界原样继续，改动作废。
5. **两个 tick 之间换上**：新 logic 的 `setup` 在一份新世界上跑，再合并进正在跑的世界：玩家、时间、`w.state` 保留
   （新 key 补进来）；物体保留当前状态，除非这次改了它的 SCENE 行；新物体加进来；这次删掉的删掉；运行中被 logic 删掉的不会复活。

新的场景命令（`prompts/world.txt` 里也有，开局就能用）：

```
annex   id x0 z0 W D [H] floor=#hex wall=#hex ceil=#hex   和主房间相连的另一个房间（自动地板/墙/天花板）；
                                                         墙 0.2 m 厚：在 z=D 那面墙后面就从 z0 = D + 0.2 开始，差一点会自动吸附
opening id x z w h [y]                                   墙上开洞：w 宽 h 高，离地 y（0 = 门洞，能走过去；>0 = 窗）
remove  NAME                                             删掉一个物体（或一个部件、annex、opening）
```

门是模型自己放在洞前面的一个实心物体，开门是 logic 写的（`w.swing`）。共用的墙只生成一份；碰撞 = 所有房间的内部 + 门洞的通道；
墙会挡住 `looking_at`。小地图会画出所有房间和门洞。

队列：最多排 5 条，一条一条做（每条都在上一条的结果上改）；cancel 只取消正在做的这条和排队的。
改动会停止正在进行的录制（录制格式假设场景不变）。之后的修复、重写都会带上"Changes made while playing: (1) … (2) …"。

记录：`worlds/<目录>/edits/NN/`（`request.txt where.txt raw.txt scene.dsl logic.py`，应用后还有 `scene_before.dsl logic_before.py`），
`edits.jsonl`（每条的时间、花费、修复次数、是否应用）；世界目录里的 `scene.dsl logic.py` 永远是最新版本，存档列表显示"+N changes"。

**实测**（2026-12-10，gpt-6-luna，默认不带示例；测试脚本只通过 websocket 发 prompt、按键、鼠标，和网页一样）：
"一间自助洗衣房：靠墙一排三台洗衣机……" 12.7 s 上线；站在墙前说"在我面前这面墙上开一扇门，门后面是一个小储物间，
里面有货架和几个纸箱，纸箱可以打开"：

| | |
|---|---|
| 第一行 SCENE | 请求后 0.6–0.7 s |
| 新房间出现在画面里 | 2.5 s（还在写的时候） |
| 写完 + 试跑 + 应用 | 7.3–8.0 s，0 次修复，约 $0.001 |
| 世界在这期间 | 照常跑：tick 中位数 30/s（最低 ~19），鼠标转向 12/12 跟上 |
| 门的位置 | 准星打在 x=4.50，模型把门开在 x=4.48 |
| 第二条（写第一条时就发了）"在这里加一只会在洗衣房里慢慢走来走去的猫" | 排队，第一条应用后开始，7.2 s 应用 |
| 之后 | 按 E 门打开，走进储物间（货架、纸箱），回头能看到猫在洗衣房里走 |

网页本身也在 headless Chromium 里真按键测过：英文世界 "a small music room…" 上线后按 `/` 跳到输入框，打
"behind me, put a door in the wall; behind it a small balcony…" 回车 → 进度条、CHANGE 面板、小地图（阳台在玩家身后）、
"changed while playing" 列表都正常，6.7 s 应用；第二条发出去后点 cancel 能取消；页面没有报错。

## harness：让模型只做必须做的事

- **一次调用写两段，场景在前**：场景流式进画面，模型写 logic 的时候能看到自己刚写的 id，前后对得上。
- **固定 system prompt**（默认不带示例世界，`--example` 才带）：能吃 prompt cache；不要 JSON、不要解释；reasoning 用 `--effort`（默认 low）。
- **代码做的事不让模型做**：地板/墙/天花板、碰撞求解、射线求交、出生点（模型经常把出生点放进家具里：自动挪到最近的空地，
  挪过就朝向物体最多的方向；面前 1 m 内有齐眼高的东西也会转开）。
- **先试跑再上线**（`runtime.dry_run`，约 0.1 s）：在独立进程里 setup，然后脚本化输入（走、跑、转、各种按键、点击），
  再检查 W 是不是往视线方向走（转 45° 斜着走一小段：不带示例时模型会把方向写成镜像的 `dx -= sin(yaw)`，
  这一条专门抓它），再站到 logic 里提到的每个物体前面按 E / 点击 / 按 F，然后空跑 1 s。任何异常都会带着"当时在干什么 + logic 第几行 + 那一行代码"
  发回给模型（比如 `while pressing e next to 'lamp': logic line 24 ... KeyError: no object 'lamp.bulb' (ids like: lamp.base, lamp.pole, lamp.shade)`），
  模型只回一段修好的 LOGIC（最多 2 次）。
- **护栏**：模型从头重写场景 → 只保留第一份；logic 超过 300 行 → 断流不再计费；模型拒绝（gpt-6-luna 偶尔会把无害的 prompt 判违规）
  → 自动换 `--fallback` 模型重来，网页上的半截场景会清掉。
- **沙箱**：logic 跑在单独的子进程（`python -m proxyworld.runtime`，JSON 行协议），只有 `math`、`random` 和一小组 builtins；
  执行前做 AST 检查（不许 import、不许 dunder 属性、不许 eval/exec/open/getattr…），环境变量里去掉所有 KEY/TOKEN/SECRET，
  内存上限 2 GB，单 tick 超过 0.5 s 直接 kill。这能挡住模型写错的代码（死循环、崩溃），但不是对付恶意代码的强沙箱。

## 选模型（默认 `gpt-6.2-sol`，effort `low`）

2026-12-10 实测，4 个 prompt（2 中 2 英：小厨房、博物馆、卧室、咖啡馆），每个配置走完整流水线：
建世界 → 无头试跑/修复 → 站在出生点说"在我身后的墙上开一扇门，门后是另一个房间，里面放……" → 按 E 开门 → 走进去。
prompt 里没有任何针对这个任务的提示，不带示例世界。质量分是 8 个盲评 agent 给的（每个 prompt 两个：一个只看画面和场景，
一个只看 logic 和交互；5 个配置打乱成 A–E，不知道是哪个模型），满分 10，取 4 个 prompt 的平均：

| 配置 | 质量分（logic / 画面） | 建世界中位时间 | 一次就过 | 每个世界 | 改动：门在身后、能开、能走进去 | 改动中位时间 | 每次改动 |
|---|---|---|---|---|---|---|---|
| **gpt-6.2-sol, low（默认）** | **9.0 / 8.75** | 22.5 s | 4/4 | $0.023 | 4/4 | 21 s | $0.026 |
| gpt-6.2-astra, low | 9.0 / 8.75 | 32.7 s | 4/4 | 价格表里没有 | 4/4 | 21 s | — |
| gpt-6.1-terra, none | 7.0 / 6.75 | 19.9 s | 4/4 | $0.009 | 4/4 | 19 s | $0.011 |
| gpt-6-luna, low | 4.25 / 4.5 | 14.7 s | 1/4 | $0.002 | 4/4 | 9 s | $0.001 |
| gpt-6-luna, none（之前的默认） | 2.0 / 2.5 | 17.8 s | 0/4 | $0.002 | — | — | — |

- 选 sol/low 当默认：和 astra 并列最好，比 astra 快约 10 s，价格已知（一个世界 + 一次改动约 5 美分）。
  terra 便宜一半多，但盲评里常见的问题是物体浮空、穿插、交互做得少；luna 是 y 当成中心（东西悬空）、门打不开、交互认错物体。
- 要最好效果：`--effort high`（sol/high 一个世界约 129 s、约 $0.08；astra/high 约 132 s）。high 只测了时间和花费，没做盲评。
- sol / astra 不接受 effort `none`，传了会自动换成它接受的最低一档（`worldgen._call_model`）。

### 更早的 harness 对比（`proxyworld/run.sh worldbench`，结果在 `bench_worlds/`）

两组各 6 个 prompt（含 2 个中文）× 3 个模型，每格是完整流水线（生成 → 试跑 → 修复），不带 fallback：

| 模型 | 能用 | 一次就过 | 中位总时间（输入 prompt → 能玩） | 每个世界 | 看拼图的感觉 |
|---|---|---|---|---|---|
| gpt-6-luna | 11/12 | 10/12 | 约 10 s | $0.0008–0.0017 | 和 mini 差不多；1 次拒绝（app 里会自动转 fallback），1 次靠修复过 |
| gpt-5.4-mini（fallback） | 12/12 | 12/12 | 约 13 s | $0.010–0.015 | 可以，布局偏乱 |
| gpt-6.1-terra | 12/12 | 12/12 | 约 22 s | $0.009–0.013 | 最好：布局干净、出生视角好、交互物体最多 |

`sheet.png` 里每格上面是俯看、下面是出生时的第一视角。第一个场景行通常 1–4 s 内出现。

## 早期单卡实测（H200 NVL，纯 proxy）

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

## 实时 refiner：EdenLive 5B（`run.sh eden`，默认和 app 同一张卡）

```bash
CUDA_VISIBLE_DEVICES=0 proxyworld/run.sh eden --no-flux --res 640x352 --world examples/bakery
# 模型放到另一张卡：再加 EDEN_GPU=5（物理卡号）
```

本次[单卡实测](../docs/edenlive.md#measurements)使用 640×352 的代理画面和 1280×704 的视频输出，应用送出约 13–15 fps。下文保留早期 FLUX 和高分辨率测试作对照。显存同时受代理分辨率、物体数量和是否加载 FLUX 影响。

- 页面上 proxy 旁边多一路 refined 画面；右边的 refiner 面板显示状态、每个 chunk 的耗时和延迟，以及 LLM 写的 caption 和视频 prompt。
- 第一帧：有 concept 图的世界从 start 开始时就用这张图（面板上写 `cover: the concept picture`），没有参考图时默认走 FLUX c2f，指定 `--no-flux` 则直接用代理画面。
- 进程结构：
  - app 由 `PROXYWORLD_PY` 或项目的 `.venv` 启动，渲染用 `CUDA_VISIBLE_DEVICES` 的第一张（或 `--device cuda:N`）；
  - worker 是 `eden_worker.py`，用 `EDEN_PY` 或 `.venv-eden` 启动，默认和 app 同一张卡（`EDEN_GPU` 指定别的），模型常驻；
  - 两者之间是私有 Unix socket（0600）。
- `--refiner eden@SOCK` 可以连一个已经在跑的 worker，这样重启 app 不用重新加载模型。
- 文件位置：
  - 权重：`EDEN_MODEL_ROOT` 可指定权重目录，本地默认放在 `models/EdenLive/`；
  - 编译缓存可用 `FLASHDREAMS_CACHE_DIR` 和 `TRITON_CACHE_DIR` 设置；
  - worker 日志：`runs/eden_worker.log`。
- 授权：FLUX c2f 权重是 FLUX Non-Commercial license，只能做研究用途。

**早期配置的启动流程**（没有参考图且启用了 FLUX）。有参考图时可以跳过第二步。内置示例自带 `video_prompt.txt`，首次打开也跳过第一步。
1. `look.py`：LLM 看当前第一帧，写三样东西：
   - SCENE caption，按 EdenLive c2f 的规则写；
   - STYLE；
   - 整段的 VIDEO prompt。
   用 `--look-model`（默认跟 `--model` 一样，effort 也一样）；gpt-6-luna 约 4–5.5 s，花费约 $0.0003。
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

## Reference Debug（proxy-only：历史参考帧的记忆、选图和 warp）

**只用 proxy 帧算**：记忆里存的是推流的 proxy 画面，
检查的是几何、选图、覆盖和时序，不是真实外观；没接 Eden（`Memory.pair` 已经按 key 收延迟回来的 refined 图，但现在没人调用）。

```bash
proxyworld/run.sh demo --reference-debug
# 可调：--ref-hz 6  --ref-capture-hz 6  --ref-window 4  --ref-max 8  --ref-pool-mode optimize|append_only  --ref-res 416x240
```

打开网页，右边点 **reference debug**，画面下面出来面板：

- 顶上一行：query 号 · 目标帧号 / 模拟时间 / tick · world/rollout epoch · pool 版本 · 这次 query 用时 · "shown X s ago"（超过 2 s 变红）。
- 四张图（参考分辨率，默认推流的一半 416×240）：**target proxy**（这次 query 冻结下来的相机）· **composite**（选中的历史图 warp 过来合成；棋盘格 = 没有历史）·
  **valid mask**（白 = 有参考；黑 = 没有；灰 = 没有、但在表面 id 的边上，不计数；深灰 = 没有表面）· **source map**（每个像素用的是哪张，颜色对应下面的卡片）。
- 两组覆盖数字，分开算：**选中的参考 → 当前画面**（计数像素里的实际覆盖、全部可见像素的 raw 覆盖、按表面单元预测的覆盖、是否达标、每个物体、缺口、太小没法判断的物体）；
  **长期 pool → 整个场景的表面**（effective / raw / 好质量档、每个物体、地面/墙/天花板每 2 m 一块的区域、joined/replaced/pruned/rejected 计数）。
- 每张参考一张卡：key、window/pool、多少秒前、帧号、给了多少 / 实际用了多少 / 独有多少、主要物体、原图缩略图和它 warp 过来的样子。
  点卡片：下面显示这张图被用的区域（原图里黄色）和它在合成里的位置（黄色）；点缩略图看原图大图。
- 控制：refs from（window + pool / 只用 pool / 只用 window）· freeze writes（停止写入 window 和 pool，query 和 warp 照样跟着相机）·
  pin selection（固定这几张，继续往新相机 warp）· clear memory · save snapshot（存到 `runs/<世界>/refdebug/<时间>-q<号>/`：target、composite（带 alpha）、mask、source map、
  每张原图和 warp、`meta.json` 带图例）· pool 模式 · 刷新 Hz。没有可用参考时显示空状态和原因。

怎么算的：

1. **记录**：按模拟时间每秒 6 张（暂停时不记）。每张存：参考分辨率的 G-buffer（z-depth、表面 id（边上的像素去掉）、视角 cos）、那一刻每个部件的位置和朝向、
   覆盖签名（看到了哪些表面单元、质量档）、JPEG 原图一份（CPU）和缩略图。key = (世界, rollout, 视频帧号)，另外记 app tick 和模拟时间。
2. **表面台账**：场景里所有部件的表面都切成单元（物体 8 cm、地面墙天花板 25 cm），按面积算。部件版本 = id + 形状 + 颜色：
   移动/转动还是同一版本（按部件自己的坐标去旧图里找），改形状或颜色就是新版本（旧图不能用）。一个单元在一张图里有 ≥ 3 个不在边上的像素、
   cos ≥ 0.15 才算看到（质量档 1）；≥ 12 个且平均 cos ≥ 0.5 是质量档 2。分母是整个台账，排除规则在面板里列出来（看不见的外壳面、立在地上的底面、
   贴墙的侧面、压在墙下的地面/天花板单元、开放区域远处的地面），raw 数字一起给。
3. **window + pool**：window = 最近 4 秒模拟时间的全部帧；出 window 的帧跟 pool 比：新增覆盖 ≥ 0.005 m²（新单元，或质量档 1→2 算一半）就进；
   能替掉 pool 里一组帧 R 的条件是没有任何单元的最好质量档下降（`U(R) − U(P−R) ⊆ U(N)`，每档分开、整组一起查）；没有新增的只有能替掉 ≥ 2 张才进，
   一样的保留旧的；定期删掉完全冗余的（新的先删）。append_only 只进不换；optimize 跟不上（排队太多或每张 > 60 ms）时自己退成 append_only，面板上会写。
   一张候选最多跟 64 张 pool 帧比、最多 20 ms（判断时拿着记忆的锁）。
   覆盖只算"有价值"的部件版本：现在场景里有的，加上每个部件最近消失的 3 个版本和存在时间最长的那个（会回来的状态，比如灯的开/关）；
   一直在变的部件（换台的电视）不会把 pool 塞满。冻结写入是硬的：冻结之后，正在进行的判断或 prune 也不再提交（判断中的那张等解冻再判）。
4. **query**（异步、只算最新的、目标冻结在某个 tick）：按覆盖签名粗召回（先取粗重叠最多的 12 张，再一张张补能盖住还没盖住的单元的，到 24 张；
   加上每个可见物体 3 张，总共 ≤ 48）→ GPU 上精确 warp 检查
   （同一部件版本；用部件当时的位姿；在源相机前方、画面内；这个点的表面朝向源相机（法线 cos > 0.02）；源图最近像素是同一个表面 id 且不在边上；
   z-depth 在 2 cm + 1% + 斜面项以内）→
   贪心选互补的一组（每个 ≥ 60 px 的可见物体额外分到同样多的权重，小物体不会被墙和地板平均掉；计数像素 95%、每个物体 90% 就停，
   或者没有哪张再多给 0.3%（物体没达标时要多给它 3%），或者到 8 张的上限）→ 去掉没有必要独有部分的、能两张换一张就换（已经达标的目标不会因此掉下去），
   空出名额就接着选 → 平局沿用上一次的（5%）→
   合成：按表面、按单元、按像素选最好的来源，不混合；没有来源的地方留洞。永远不用目标那一刻本身或之后的帧，只用已配对的、同一世界同一 rollout 的帧（query 里自己再查一遍）。
5. **计数像素**：表面 id 的边上（约 3–5% 的像素）不计数——没有哪张图能给出单一表面的颜色，连同一位置早一点拍的图也一样（测过：raw 95.4%，不在边上的 99.6%）。
   面板同时给 raw。
6. **线程**：记录和 query 各一个线程、各自的 CUDA stream；主循环只拿引用（每 tick 约 0.03 ms）。记录线程把 G-buffer 直接放进 GPU 缓存
   （从 CPU 再拷上去在运行的 app 里一张要 ~30 ms），query 只做 gather。每次 query 一条二进制消息（JSON 头 + 所有 JPEG），缩略图每个页面只发一次，
   上一条结果交到网页、网页 ACK 之后才发起下一条 query（下一条的"平局沿用"就是网页上这一条的选择）。pin 固定的是网页正显示的那条 query 的选图。
   torchvision 0.21 的 CUDA JPEG 编码器在自己的 stream 上读图、在默认 stream 上拷出结果，所以整个进程（推流帧、refined 帧、面板）的 JPEG
   都经过一把锁、一次一张，主循环优先；面板上显示主循环等了多久。启动时两个线程各做一次假的记录和 query，把 CUDA kernel 和 JPEG 编解码的首次开销（~1 s）付在开始前。

实测（面包店世界，推流 832×480，参考 416×240，GPU 0，同一条相机路线；`tests/live_refdebug.py --quick` 驱动，每次约 20 s；
关 / 面板关各跑 1 次，optimize / append_only 各跑 4 次，共 965 条 query）。**这张表是两轮审查修复之前的代码量的**；修复之后只在空闲的 GPU 0 上抽查过
（第一轮修复后：完整 live 脚本 231 条目标全对、主循环 30.0 Hz；选图改动后：query 平均 / p95 16.6 / 21.4 ms、主循环 30.0 Hz），
完整的表要等有空卡再重量。GPU 被别人占满时（100% 利用率）：query 约 210 ms、面板约 4 Hz、主循环平均 16.8 Hz。

| 配置 | 主循环 tick：平均 / 最低的一秒 | render 中位数 | 面板刷新 | query 平均 / p95 / 最大 | 发起→交给网页 平均 / p95 | 记录一帧 平均 / p95 | pool 一步 平均 / p95 |
|---|---|---|---|---|---|---|---|
| reference debug 关 | 30.0 / 29.8 Hz | 3.7 ms | – | – | – | – | – |
| 开，面板关 | 30.0 / 29.9 Hz | 3.7 ms | – | – | – | 照样记录（没单独量） | 同左 |
| 开，面板开，optimize | 29.8 / 16.5 Hz（只有 1 秒，见下；另外 79 秒都 ≥ 29.8） | 3.7 ms | 6.1 Hz | 16.7 / 19.7 / 543 ms | 17.8 / 21.6 ms | 6.5 / 7.9 ms | 1.2 / 2.9 ms |
| 开，面板开，append_only | 30.0 / 29.8 Hz | 3.8 ms | 6.1 Hz | 17.0 / 21.2 / 246 ms | 18.5 / 23.2 ms | 7.0 / 9.1 ms | 0.12 / 0.27 ms |

- tick 是 app 自己每秒报的 tick 数（目标 30）。query 是 worker 里一次 query 的总时间（目标 G-buffer、召回、warp 检查、选图、合成、JPEG）。
  最后三列的 p95 取几次里最差那次的 p95。面板关着的时候记录线程照样每秒记 6 张，只是不发 query。
- 965 条里有 10 条超过 40 ms，主循环那一秒都没掉帧，下面第三种除外：
  - 4 条在每次跑的第 15 条前后（第一次选出 2 张的时候），选图慢一次（44–80 ms）。8 次跑里有 7 次在这个位置慢了 15 ms 以上。离线单线程同样的路线复现不出来，原因没查清。
  - 5 条的 warp 检查或合成慢，时间不固定（42–227 ms），其中 3 条在同一次跑里挨着出现。
  - 1 条是 app 刚开、面板打开后的第 1 条 query：目标 G-buffer 用了 527 ms，同一秒主循环掉到 16.5 Hz。另外 7 次跑和完整的 live / UI 测试里都没再出现，原因没查清。
- 完整脚本（`tests/live_refdebug.py`，不加 `--quick`，约 40 s，224 条 query）：主循环平均 30.0 Hz、最低 29.8 Hz，面板 6.2 Hz，
  224 条的目标相机都和同一 tick 推出去的帧一致。

测试：

```bash
python -m pip install pytest
python -m pytest proxyworld/tests -q
```

- `tests/test_refdebug.py`：受控的房间/箱子场景，对应说明文档第 10 节 1–6：投影往返、z-depth、y 轴翻转、像素中心、分辨率；按 key 配对、epoch 隔离、
  window 按模拟时间；遮挡（不偷遮挡物的颜色、谁都没看过的面留洞）；覆盖（看到地板一角不算整块、重复不重复算、分母固定、单元面积和真实面积一致）；
  pool 替换（AB/BC 反例、ABC 合并两张、质量档、整组检查、平局留旧、prune、append_only、退化）；选图（互补、去掉多余的 AB、一张全包就一张、平局沿用上次、
  小物体不被平均掉、不用目标本身和之后的帧）；刚体移动/转动后复用、改形状/颜色失效；GPU 缓存（两条 stream、两个线程）。
- 审查修复各自的测试（每个都先在修复前的代码上失败过）：`test_refdebug_geometry.py`（开放区域的地面、跟位姿走的排除规则、细圆柱的 warp、朝向检查）·
  `test_refdebug_versions.py`（一直变的部件不塞满 pool、开关/长时间的状态保留图）· `test_refdebug_pool.py`（不在场景里的版本、面板数字、锁的时长、clear）·
  `test_refdebug_select.py`（门槛、平局、物体检查、去多余、两换一、空出名额再选、面板上的缺口和上限）· `test_refdebug_recall.py`（召回、GPU 缓存）·
  `test_refdebug_server.py`（线程、clear / 重置挡住在途的结果、空状态的原因、缩略图、JPEG 在 stream 忙时也对、预热）·
  `test_refdebug_freeze.py`（冻结时正在进行的判断 / prune 不提交）· `test_refdebug_handover.py`（交付之后才发起下一条、pin 网页显示的那组、冻结标记和 pool 版本一致）·
  `test_refdebug_ui.py`（rollout 的第一帧是视频第 0 帧）。
- `tests/live_refdebug.py`（第 10 节 7，走 websocket）：对着跑着的 app（`--reference-debug --port 8793 --token reftest1`）走一圈：探索、回头、静止、
  冻结、只用 pool、pin、append_only、clear、save；检查每条 query：id 递增、目标就是同一 tick 推出去的那一帧的相机、参考都更早且同一 epoch、
  缩略图只发一次、冻结时 pool 版本不变、pool-only 只用 pool、pin 不变、clear 之后旧帧不回来。`--noref` 同一条路线不开面板（量 FPS）。
- `tests/ui_refdebug.py`（第 10 节 7，headless Chromium）：像用户一样开页面、开面板、用页面自己的输入走动转头，检查面板上显示的内容
  （query 号不倒退、显示的目标最多落后 1 s、不会显示过期、冻结/只用 pool/pin（pin 住的就是点的时候显示的那组）、站着不动时选图不来回跳、空状态、点卡片、
保存消息、没有页面错误），顺便录一段屏（`refdebug_demo.mp4`）。点了控制按钮之后等到结果反映出来再检查（不是固定等 0.5 s：GPU 忙时不够）。

录屏及界面测试步骤见 [LOCAL_SETUP.md](LOCAL_SETUP.md)。

已知限制：

- proxy-only：只验证几何、选图、覆盖和时序，不说明真实外观或生成质量；Eden 还没接。
- 边上的像素不计数（上面第 5 条）；压在墙下的地面单元不计，门洞下那一条地面也就不计了。
- 只支持刚体（平移 + 绕竖直轴转）；形状、颜色一变就是新版本，旧图对它全部失效。
- 记忆在 CPU 内存里（每帧一份 JPEG + 参考分辨率的 G-buffer），没有落盘；pool 上限 3000 张只是内存保护。所有页面共用一份记忆，面板上的控制对所有页面生效。
- 视角一直转向没去过的地方时，选图会加到上限（8 张）也达不到目标：面板显示实际覆盖和缺口，不会假装达标。
- 选图是贪心（集合覆盖），不保证最少张数。
- 一直变的部件只保留最近 3 个和最长的那个版本的图：模拟 10 分钟换台的电视，pool 255 → 103 张，但电视当前画面的 pool + window 覆盖平均 0.48 → 0.39。
- 偶尔有 30–440 ms 的 warp 检查 / 合成卡顿（GPU 被占时更多），原因没查清；主循环不等它，只是那一条 query 晚到。
- GPU 被别人占满时 query 慢十几倍、面板约 4 Hz，主循环也会掉（实测平均 16.8 Hz）；reference debug 本身不占多少（约 2.5 GB、没有模型）。

## 已知问题 / 下一步

- 图元只能绕竖直轴转（yaw）：盖子、翻板这类只能平移/抬起/隐藏来表现。要倾斜得给 renderer 加完整旋转。
- 试跑只抓"会不会崩"，不判断"交互对不对"（比如按 E 门有没有真的开）；现在靠探针时收集到的提示语和拼图肉眼看。
- 场景布局的老问题还在：偶尔穿插、悬空、东西太挤。
- 边玩边改还没做的：撤销（改动前的版本存在 `edits/NN/*_before.*`，但还没有按钮）；改动后 EdenLive 的 look（视频 prompt、
  第一帧）不会重写，新房间按旧的描述去 refine；走近门时自动生成门后区域（不等玩家开口）；语音输入。
- 文字指位置本来就不精确：门差个 1 m 这种是可以接受的，不去硬纠。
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
annex  id x0 z0 W D [H] floor= wall= ceil=    再接一个房间（见"边玩边改"）；opening 在墙上开洞，remove 删东西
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
| `app.py` / `app.html` | **主入口**：空启动、输入 prompt、流式搭建、试跑/修复、运行 logic、渲染推流、录制、存档列表、边玩边改（队列、预览、切换） |
| `worldgen.py` | harness：先出图（concept），一次调用写 SCENE + LOGIC（流式、护栏、fallback）、试跑 + 让模型修；也能命令行单独跑 |
| `concept.py`, `prompts/concept.txt`, `prompts/from_concept.txt` | 先出图：astra 画入口视角的图（1280×704）、给写世界的模型看图的那段话、EdenLive 用的第一帧 |
| `prompts/world.txt`, `prompts/example_study/` | system prompt；示例世界只在 `--example` 时放进去 |
| `prompts/edit.txt` | 边玩边改那一轮的 user 消息（玩家位置、之前的改动、这次的话、怎么回） |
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
| `refdebug.py` | Reference Debug：记录 / query 两个线程、面板控制、发图、保存快照（`--reference-debug`） |
| `refgeo.py` | 表面台账（单元、面积、版本、排除规则）、带表面 id 的 G-buffer、覆盖签名、warp 检查 |
| `refmem.py` | 帧、rolling window、长期 pool（安全替换、prune、append_only / 退化）、pool 覆盖统计 |
| `refquery.py` | 一次 query：召回、精确检查、互补选图、合成；GPU 缓存 |
| `tests/` | `test_concept.py`（先出图：图进写世界那一轮、出图失败退回文字、EdenLive 用图当第一帧；不联网不用 GPU）、`test_refdebug*.py`（pytest，93 个：基础 + 审查修复各自的测试）、`live_refdebug.py`（websocket 实测）、`ui_refdebug.py`（headless Chromium + 录屏） |
| `worlds/`, `bench_worlds/`, `runs/` | 生成的世界 / 评测结果 / 录制 |
| `server.py`, `client.html`, `player.py`, `walk.py`, `gen.py`, `bench.py`, `scenes/` | 第一轮：固定键位的 server、只写场景的 harness 和它的评测、例子场景 |

启动脚本的环境选择、OpenAI Key 和单卡设置见[快速开始](../README.zh-CN.md)及 [EdenLive 安装说明](../docs/edenlive.md)。
