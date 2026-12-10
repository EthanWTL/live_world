# worldmodel_recent：2025–2026 动态场景 world-model memory / out-of-view 工作 + 大规模挖掘来源

> 检查日期：2026-12-08。HF、GitHub、ModelScope 和项目页链接都在当天用 API 或 curl 访问过（HTTP 200），例外处会注明。规模、分辨率和 license 均取自 README、论文 HTML、HF/ModelScope API 或我自己的 ffprobe，拿不准的写「未确认」。
> Demo 都放在 `demos/` 下，全部用 ffprobe 核验过。本报告列出的 demo 共约 83 MB，其中约 30 MB 由我派出的 seeds 子任务制作（MIND、FloWM、WorldMem、Context-as-Memory）。

## 结论速览

- **LiveBench 仍未公开。** LiveWorld 的 README TODO 里「LiveBench」没有勾选；World-P³（2612.08479）也写明 LiveBench 的 "scenes and metric code are not public"。LiveWorld 的代码和权重已开源（Apache-2.0）。
- **已开源、且带 out-of-view GT 的动态数据，按对 live world 的价值排序：**
  1. **MemoBench**：164 段真实拍摄的「固定机位 pan 走再 pan 回」视频，内容是燃烧、溶解、扩散、滴落等物理/化学状态变化；另有 196 段 UE5 片段，动物、人或车出画后再入画。1080p，带出画/回画帧号，MIT。最贴合 live world，可直接当 eval GT。
  2. **HM-World**：59K 段 UE5 clip，相机轨迹与主体轨迹解耦，`check.json` 逐帧记录出画/入画，369 GB，Apache-2.0。规模最大，但动态只有「人/动物走动」。
  3. **Sekai2 Panoramic**：173 段 8K 360° 自拍长视频（20 h），有 loop/revisit 路线、位姿和 15 s 分段 caption，非 YouTube，可直接下载。真实 360° 视频就是任意 look-away 的「全知」GT。
  4. **ReMind1M**：1.42M 条，含 Kubric 仿真 look_return（真 GT）、InSpatio 生成的 camera loop（伪 GT）和 Helios 生成动态。这是唯一一个为 out-of-sight 训练而建、且已发布的大规模数据。
  5. **补充**：Nostos 的 CARLA 离开-返回 loop、WROP（Blender 遮挡物恒存）、FloWM（玩具场景，仿真全状态），可作为可控的补充数据。
- **2026 年 GT 的两条路线：**
  - 真 GT：
    - 真实 360° 视频重投影：PersistBench、OmniPersist、PanoEvo、World Observer、AlayaVista/MUGEN、Sekai2。
    - 真实固定机位 pan-away：MemoBench。
    - 仿真：UE5、CARLA、Kubric、Blender、Minecraft。
  - 无 GT，靠 VLM judge：STEVO-Bench、WRBench、WorldMemBench、PlayWorld、R2M-Bench、MIST、LiveBench。
  - EvoWorld 用视频生成模型按「移开→事件→移回」的脚本直接生成训练对，属于伪 GT。
- **我们最可行的造数路线：**
  1. 真实 360° 视频重投影，来源有 Sekai2 Panoramic、MUGEN、360-1M。
  2. 静态机位真实视频做 2D crop-pan 虚拟 look-away，方法见 Part 3。
  3. 用 UE5、CARLA 或 Minecraft 补「持久状态变化」的可控数据（参考 HM-World、Nostos、PAWA 的做法）。
  4. 评测：MemoBench 做有 GT 的定量评测，STEVO-Bench / PlayWorld-outsight / WRBench 做无 GT 的补充评测。

---

## Part 1：相关论文表（2025–2026）

### 1a. 直接针对 out-of-view / out-of-sight 动态（带数据或 GT 设计）

| 名称 | arXiv/会议 | 动态场景? | out-of-view GT 怎么来的 | 数据/benchmark 是否开源 | 链接 |
|---|---|---|---|---|---|
| LiveWorld / LiveBench | 2603.07145（会议未确认） | 是：生成场景里的实体在视野外继续事件 | 无 GT：100 张 T2I 图 + 程序化多轮 A→B→A 相机轨迹 + VLM QA；训练数据由 MiraData / RealEstate10K / SpatialVID-HQ 视频经 Qwen3-VL、SAM3、Stream3R 处理（README 示例） | 代码+权重开源（Apache-2.0）；**LiveBench 未公开** | [page](https://zichengduan.github.io/pages/LiveWorld/index.html) · [code](https://github.com/ZichengDuan/LiveWorld) |
| STEVO-Bench | 2603.13215（Caltech） | 是：225 个 task，6 类演化 | 无 GT 视频：用遮挡板、帘子、关灯或相机 lookaway 指令，由 Gemini 3.1 Pro specialist verifiers 判分；22 个 task 附 gt_final_frame 图 | ✅ HF（MIT，0.40 GB，只有初始帧+YAML）+ 评测代码 | [HF](https://huggingface.co/datasets/JhanLiufu/StEvo-Bench) · [code](https://github.com/jhanliufu-personal/STEVO-Bench) |
| ReMind（Teaching Video Generators to Remember） | 2605.25333，NeurIPS 2026 | 是：100+ 种动态事件 taxonomy | Kubric 仿真 look_return / dolly_return / closed_curve 相机（真 GT）；InSpatio/NeoVerse 生成的 camera loop（非真 GT）；真实片段加关灯、遮挡物、相机 loop 增广 | ✅ ReMind1M（HF，1,419,331 条，约 557 GB，非商用 `other`）；Pexels 真实片段未打包 | [page](https://remind-applied.github.io/) · [HF](https://huggingface.co/datasets/AppliedIntuitionResearch/ReMind1M) |
| HyDRA / HM-World | 2603.25716 | 是：49 种人/动物出画再入画 | UE5 渲染，相机与主体轨迹解耦；check.json 逐帧记录出/入画 | ✅ HF（Apache-2.0，369 GB，59K clips） | [HF](https://huggingface.co/datasets/KlingTeam/HM-World) · [code](https://github.com/H-EmbodVis/HyDRA) |
| MemoBench | 2606.27537 | 是：物理/化学过程 + 移动主体 | 真实：固定位置相机 pan/tilt 离开再回来（164 clips，30 种过程）；合成：UE5（196 clips，14 个场景）；带出画/回画帧号、深度和位姿 | ✅ HF（MIT，61.6 GB）+ eval 代码 + leaderboard | [HF](https://huggingface.co/datasets/tonyc54/MemoBench) · [code](https://github.com/MemoBench-Team/MemoBench) |
| PersistBench（Can 4D Foundation Models Remember?） | 2609.20819，NeurIPS 2026 E&D Spotlight | 是：1,000 dynamic + 1,000 static | 真实 360° 视频（来自 360-1M / YouTube）作全知 GT；输入是透视裁剪，物体离开视野后用 360° 投影出的目标视角评测 | ✅ HF 元数据/recipe（CC-BY-NC-4.0，3.4 GB）；RGB 需从 YouTube 重建 | [HF](https://huggingface.co/datasets/therealguangzhaohe/PersistBenchDataset) · [code](https://github.com/guangzhaohe/PersistBench) |
| EvoWorld | 2611.06748 | 是：事件发生在视野外，回看时揭示结果 | 生成数据：视频生成模型（论文引 Seedance 等）按 5 段脚本生成单镜头（初始→移开→事件→移回→揭示），属伪 GT | ⚠️ gated：EvoWorld-Data（约 12k 条，621 GB）+ Bench（120 例），research-only | [page](https://tommy-bie.github.io/projects/evoworld/) · [HF](https://huggingface.co/datasets/Tommy-Bie/EvoWorld-Data) |
| WROP（Training Object Permanence in World Models） | 2609.28654 | 是：物体在遮挡物后继续运动或保持 | Blender 程序化生成：input 片段 + GT 续写 target | ✅ HF：训练集 1.5M 样本（214 GB）+ 300 题 exam（4.6 GB），CC-BY-NC-4.0 | [page](https://object-permanence.world) · [HF](https://huggingface.co/datasets/Hokin/object-permanence) |
| Nostos | 2612.04759 | 部分：CARLA 交通在动，核心测 place permanence | CARLA 0.9.16 渲染的离开-返回 loop（chase cam），带位姿、深度、moving-actor mask | ✅ HF bench 10.8 GB + data 36.8 GB，CC-BY-4.0；代码 coming soon | [bench](https://huggingface.co/datasets/laputazz/nostos-bench) · [data](https://huggingface.co/datasets/laputazz/nostos-data) |
| PAWA | 2610.20240 | 是：多人 Minecraft（建房、建塔等） | ReplayMod 离线渲染：每个玩家的 POV、同原点 360° 全景、自由 observer 相机，可重渲染 | ⚠️ gated，CC-BY-NC-4.0，≥1.47 TB；数据生成 pipeline 开源 | [page](https://pawa.siki.moe) · [HF](https://huggingface.co/datasets/YOUSIKI/pawa-dataset) |
| PanoEvo（Evolve in Panorama, Render in View） | 2611.22733 | 是 | PanoEvo-Data：来自真实 360° 视频、以事件为中心（Completion 阶段约 20K clips + Evolution 阶段 1.4K 条验证过的事件 clips） | ❌ 未找到发布 | [arXiv](https://arxiv.org/abs/2611.22733) |
| OmniPersist | 2611.32473 | 是：移动主体离开透视视野 | 在 360-1M 全景视频上模拟透视相机轨迹，125K train + 300 eval clips | ❌ GitHub 只有 README | [page](https://omnipersist.github.io/) · [code](https://github.com/cszhilu1998/OmniPersist) |
| World Observer | 2610.02162 | 是 | 真实全景视频（actor 与 observer 来自同一全景投影）+ CARLA 合成（多 observer）；评测 100 real + 100 CARLA | ❌ README release plan（数据集、权重、训练代码）全部未勾 | [page](https://cvlab-kaist.github.io/world-observer) · [code](https://github.com/cvlab-kaist/world-observer) |
| AlayaVista | 2609.14462 | 是 | 训练于 MUGEN（1,318 h、≥4K 全景视频）+ Sekai2 全景子集 | ⚠️ MUGEN 只发布 caption 和位姿标注（CC-BY-4.0），视频未托管；模型未发布 | [page](https://alaya-lab.github.io/AlayaVista) · [MUGEN](https://huggingface.co/datasets/AlayaLab/MUGEN) |
| Momentum | 2610.23423 | 是 | CARLA：同步的 8 相机 rig + 移动的 target camera | ❌ 摘要只说模型和代码 "will be made publicly available"，没提数据 | [arXiv](https://arxiv.org/abs/2610.23423) |
| Synchro | 2612.04228 | 是（包括 out-of-sight dynamics 应用） | SyncOpenVid：把 OpenVid 视频做 4D 重建后生成式重渲染成同步多视角，约 60K 组，5–20 s | ❌ 未找到 | [page](https://synchro-world-model.github.io/) |
| Stateful VWM（Can Video World Models Track Unobserved World States?） | 2608.30692 | 是：Visual Shell Game、Memory Maze、Block World | 程序化/仿真生成，全状态已知 | ❌ 代码 "soon" | [page](https://joonghyuk.com/stateful-vwm-web/) |

### 1b. 无 GT（VLM / 指标判分）的动态记忆 benchmark

| 名称 | arXiv/会议 | 动态场景? | out-of-view GT 怎么来的 | 数据/benchmark 是否开源 | 链接 |
|---|---|---|---|---|---|
| WRBench | 2606.20545，AAAI 2027 | 是：25 个场景族 × 4 级事件（位移 vs 状态变化） | 无 GT：生成首帧 + 相机路径，用 D1–D6 诊断，人工标注校准；23 个模型共 9,600 条生成视频 | ✅ HF（Apache-2.0）：输入 35 MB、生成视频 26.8 GB、人工标注 | [code](https://github.com/JinPLu/WRBench) · [HF](https://huggingface.co/datasets/WRBench/wrbench-natural25) |
| WorldMemBench | 2610.19063 | 部分：260 例，其中 60 例 dynamic（7 类 off-screen 状态转移） | 无 GT：以初始观测为固定参考 + Qwen3.8-27B checklist | ✅ HF（MIT，185 GB，主要是 9 个模型的生成结果） | [HF](https://huggingface.co/datasets/rescuerz/WorldMemBench) · [code](https://github.com/ZJU-REAL/WorldMemBench) |
| R2M-Bench | 2608.27328 | 部分（含 persistent state 一项） | 无 GT：在同一 rollout 内，用 revisit 对 vs gap-matched 对做相对校准 | ✅ HF 100 张参考图（MIT，0.18 GB） | [code](https://github.com/AMAP-ML/R2MBench) · [HF](https://huggingface.co/datasets/GD-ML/R2MBench) |
| PlayWorld | 2608.13552 | 是：有 Out-of-sight Evolution 维度 | 无 GT：Agent Player 执行 + 每例 VQA rubric | ✅ HF 171 例（图片+json，0.26 GB） | [page](https://kxding.github.io/project/PlayWorld/) · [HF](https://huggingface.co/datasets/WorldModelBenchmark/playworld-bench-anonymous) |
| MBench | 2606.00793 | 部分：实体/环境/因果一致性，含视野外过程 | 源视频是真实长视频（DL3DV、Tanks and Temples、OpenHumanVid、SpatialVID、Physics-aware-videos）；rule-based + VLM，按触发条件判分；能否当 out-of-view GT 未确认 | ✅ HF MBench-Data（107 GB）+ code | [page](https://peanutup.github.io/MBench-project/) · [HF](https://huggingface.co/datasets/studyOverflow/MBench-Data) |
| MIST（Execution Before Memory） | 2610.23542 | 是：先隐藏操作，之后再揭示 | 无 GT（VLM judge） | ✅ HF 43 个 case card（CC-BY-4.0） | [code](https://github.com/HKU-MMLab/MIST) · [HF](https://huggingface.co/datasets/Wayne-King/MIST) |
| OPIS | 2609.35052 | 部分：按物体运动分 static / dynamic track | 无 GT 视频：以输入帧中 12,672 个物体实例为锚 | ✅ HF（6.3 GB，500 例）+ code | [HF](https://huggingface.co/datasets/Kirito-Lab/OPIS-dataset) · [code](https://github.com/SSStarain/OPIS) |
| WanderBench | 2611.12557 | 是：从真实或生成视频出发探索动态世界（745 段源视频） | 以源视频同一时刻的帧为参考（细节未确认） | 未确认 | [arXiv](https://arxiv.org/abs/2611.12557) |
| SceneMemBench | 2611.31803 | 否：33 个 UE 场景的场景记忆 | UE 渲染的 GT 观测历史（Continued Rollout） | ✅ HF（841 GB） | [page](https://yuheng-si.github.io/SceneMemBench/) |

### 1c. 方法论文（自建数据未发布，或只用别人的数据）

| 名称 | arXiv/会议 | 动态场景? | out-of-view GT 怎么来的 | 数据/benchmark 是否开源 | 链接 |
|---|---|---|---|---|---|
| World-P³ | 2612.08479 | 是 | 无 GT（training-free）；在 LiveBench 100 个场景上自行复现评测 | 无新数据 | [arXiv](https://arxiv.org/abs/2612.08479) |
| MotionCast | 2612.03795 | 是 | 训练数据：4K Mixamo 角色动画 + 25K HM-World + 20K EgoCS-400K | 未确认 | [page](https://bestzzhang.github.io/MotionCast/) |
| History Forcing | 2611.02782 | 是 | fixed-view teacher rollout：学生 look away 时，老师保持场景可见；评测用 PlayWorld 和 MemoBench | 代码开源，无新数据 | [code](https://github.com/ziplab/History-Forcing) |
| A Mesh to Remember (M2R) | 2611.32445 | 是：多智能体 | UE（Isekai3D）合成的多智能体 episode | ❌ | [page](https://research.nvidia.com/labs/sil/projects/m2r/) |
| CodecMem（Fast and Adaptive Visual Memory） | 2612.04174 | 部分：Cup Shell Game 跟踪 | 自建 long-context benchmark（Needle Watermark / Cup Shell Game / Revisit-NVS） | ❌ | [page](https://research.nvidia.com/labs/amri/projects/codecmem/) |
| Grid or Nodes? | 2610.18637 | 是 | 直接用 FloWM BlockWorld 的仿真全状态 | 用 FloWM 数据；本文代码未确认 | [arXiv](https://arxiv.org/abs/2610.18637) |
| WorldDirector | 2607.02517 | 是（persistent dynamic memory） | 未确认（基于 LingBot-World） | 未确认 | [page](https://worlddirector.github.io/) |
| Echo-Memory | 2606.09803 | 否 | 训练和评测都用 Context-as-Memory | 代码开源 | [code](https://github.com/Echo-Team-Joy-Future-Academy-JD/Echo-Memory) |
| GROME、Onto（Being Before Seeing）、Kepler4D、4LC、UniState、StateCraft、Old Is Not False、PanoPact、Honeycomb、DynaTokens、ReWorld、WorldCrafter | 依次为 2610.39812、2612.07009、2610.04152、2610.17625、2610.25414、2610.19795、2611.00758、2612.08809、2609.37690、2609.35704、2608.23565、2609.24984 | 多数涉及动态或状态 | 都是方法论文，未见可下载的新 GT 数据（只读了摘要，数据细节未确认） | 未确认 | 见左侧 arXiv 号 |

### 1d. Seeds 核查（种子列表里的条目，arXiv 号都对）

| 名称 | arXiv/会议 | 动态场景? | out-of-view GT 怎么来的 | 数据/benchmark 是否开源 | 链接 |
|---|---|---|---|---|---|
| MIND | 2602.08025 | 否：静态 UE5，只有玩家和相机在动 | 沿人工路径渲染 UE5，revisit 视角有 GT，但场景不变 | ✅ HF（MIT，37 GB，250 clips，1080p） | [HF](https://huggingface.co/datasets/CSU-JPG/MIND) |
| FloWM | 2601.01075，ICML 2026 | 是：方块或数字在视野外持续运动 | 仿真全状态：top-down map 视频，或 .pt 里的位置序列 | ✅ HF BlockWorld（1.13 TB）、MNIST World（35.8 GB）；代码 MIT | [blockworld](https://huggingface.co/datasets/flowm123/blockworld) · [mnist](https://huggingface.co/datasets/flowm123/mnist-world) |
| WorldMem | 2504.12369，NeurIPS 2025 | 部分：放置方块、雪融化、下雨、昼夜交替 | MineDojo 引擎渲染，随机路径中自然出现 revisit | ✅ HF（452 GB，约 12.3K 视频） | [HF](https://huggingface.co/datasets/zeqixiao/worldmem_minecraft_dataset) |
| Context-as-Memory | 2506.03141，SIGGRAPH Asia 2025 | 否（论文自述只做静态场景） | UE5 渲染 + overlap_labels（现成的 look-back 对） | ✅ HF（340 GB）；代码 repo 已 404 | [HF](https://huggingface.co/datasets/KlingTeam/Context-as-Memory-Dataset) |
| VMem | 2506.18903，ICCV 2025 | 否 | RealEstate10K cycle 轨迹 | 无新数据（代码 MIT） | [code](https://github.com/runjiali-rl/vmem) |
| RELIC | 2512.04040 | 基本静态 | UE + palindrome 增广 | ❌ | [arXiv](https://arxiv.org/abs/2512.04040) |
| Spatia | 2512.15716，CVPR 2026 | 否（动态物体被从记忆中 mask 掉） | closed-loop 首尾帧对比，无 GT | 只有代码+权重 | [code](https://github.com/ZhaoJingjing713/Spatia) |
| AnchorWeave | 2602.14941，ECCV 2026 | 否 | RealEstate10K/DL3DV 的 partial revisit | 训练数据仍是 TODO | [code](https://github.com/wz0919/AnchorWeave) |
| SpatialMem | 2601.14895 | 否 | QA 任务，不是生成模型 | 未找到 | [arXiv](https://arxiv.org/abs/2601.14895) |
| Memory Forcing | 2510.03198 | 未涉及 | 复用 WorldMem 的 MineDojo GT | ❌（repo 只有 README） | [code](https://github.com/Junchao-cs/Memory-Forcing) |
| Genie 3 | DeepMind blog，2025-08-05，无论文 | 声称有 promptable world events、约 1 分钟视觉记忆 | 无 | ❌ 无数据/权重 | [blog](https://deepmind.google/discover/blog/genie-3-a-new-frontier-for-world-models/) |
| WorldScore | 2504.00983，ICCV 2025 | 有 dynamic 子集（固定相机），无 revisit | 无 GT 视频 | ✅ HF（MIT） | [HF](https://huggingface.co/datasets/Howieeeee/WorldScore) |
| WorldModelBench | 2502.20694，NeurIPS 2025 D&B | 有运动，但无 look-away | VLM judge | ✅ | [code](https://github.com/WorldModelBench-Team/WorldModelBench) |
| EPiC | 2505.21876，ICML 2026 | 野外片段 | 无（anchor video 只是首帧可见像素的 mask） | ✅ HF（源自 Panda-70M / YouTube） | [HF](https://huggingface.co/datasets/ZunWang/EPiC_Data) |
| Sekai / Yume | Sekai：2506.15675 | 有行人等动态，但相机一直在走或飞 | 无 out-of-view GT | ✅ HF（真实部分只有 YouTube ID+帧范围）；Yume 是同组基于 Sekai 训练的模型（未单独核实） | [HF](https://huggingface.co/datasets/Lixsp11/Sekai) |
| Sekai2 | 2608.09449 | 是（caption 描述环境动态）；有 982 段全景 loop/revisit，公开 173 段 / 20 h | 真实 360° 视频即全景全知 GT | ✅ HF（透视 clip 元数据+位姿）+ ModelScope（全景视频） | [code](https://github.com/kangverse/Sekai2-Dataset) |
| SpatialVID | 2509.09676，CVPR 2026 | 有 dynamic mask，但以相机运动为主 | 无 | ⚠️ gated（需同意条款+填表） | [HF](https://huggingface.co/datasets/SpatialVID/SpatialVID) |
| MiraData | 2407.06358 | 长片段 | 无 | ✅ HF | [HF](https://huggingface.co/datasets/TencentARC/MiraData) |

---

## Part 2：已发布数据/benchmark 卡片（按对 live world 的价值排序）

### MemoBench (arXiv 2026)
- 链接: https://memobench-team.github.io/ ｜ https://arxiv.org/abs/2606.27537 （HF: https://huggingface.co/datasets/tonyc54/MemoBench ；code: https://github.com/MemoBench-Team/MemoBench）
- 状态变化:
  - 真实子集：30 种物理/化学过程（7 类），例如泡腾片溶解、咖啡粉/奶粉/高锰酸钾扩散、纸巾燃烧、蜡烛融化、酱汁滴落、slime 流出、压扁的减压球回弹。目标在相机移开期间继续变化，回来时已是新状态。
  - 合成子集：UE5 中人、动物或车辆跑出视野，相机转向后再看到它继续运动。
- 规模:
  - 360 clips：164 real + 196 synthetic，全部 1920×1080。
  - real 是 30 fps mp4：抽查的片段 5.5–9.8 s，单文件 3.3–19 MB。
  - synthetic 是 60 fps 帧序列：抽查 Havana_006 为 300 帧，即 5 s；共 14 个场景子域（Miami、NYstreet、OldFactory、Havana、WinterTown……）。
  - 总时长未确认。
- 相机:
  - 真实：固定位置的相机 pan/tilt 离开再返回。内参用出厂标定，外参由 MapAnything 从 RGB 估计并平滑。
  - 合成：UE5 第一人称移动相机，导出 metric depth、内参和 c2w 位姿。
- 获取: HF 直接下载（ungated），61.6 GB（synthetic frames.tar 48.0 GB + real 13.6 GB），MIT。
- 怎么用: 每段都是 visible→disappear→reappear 三段式。`Real_ExitReenter.xlsx` / `Synthetic_ExitReenter.xlsx` 给出出画帧和回画帧，取 [0, exit) 作条件、[reenter, end] 作 look-back GT 即可，GT 是真实拍摄的回看帧。规模小，适合做 eval 和少量 finetune。
- 缺点:
  - 真实部分只有 164 段，单段只有几秒；抽查样本的离开时长仅约 1.6–2.7 s。
  - 场景单一，都是桌面实验。
  - 合成部分只有位置运动，没有持久状态变化。
- Demo:
  - `demos/MemoBench/demo1_real_tissue_burning_panaway_return.mp4`：铁盘上的纸巾被点燃，相机摇开（约 1.7 s 出画）再摇回（约 4.4 s 回画）。回来时纸巾已明显烧焦缩小，火还在烧。9.8 s，1920×1080，30 fps。
  - `demos/MemoBench/demo2_real_permanganate_diffusion_panaway_return.mp4`：高锰酸钾晶体投入一烧杯清水，相机摇向旁边的桌面再回来，紫色已向下扩散成羽状。5.5 s，1920×1080，30 fps。
  - `demos/MemoBench/demo3_synthetic_UE5_pig_exits_turn_reappears.mp4`：UE5 哈瓦那街道，一头猪从右往左跑出视野，观察者转头后再次看到它在继续跑。5.0 s，1280×720（由 1080p 缩放），60 fps。
- 推荐度: ★★★★★

### HM-World (arXiv 2026)
- 链接: https://kj-chen666.github.io/Hybrid-Memory-in-Video-World-Models/ ｜ https://arxiv.org/abs/2603.25716 （HF: https://huggingface.co/datasets/KlingTeam/HM-World ；code: https://github.com/H-EmbodVis/HyDRA）
- 状态变化:
  - 49 种动态主体（各种外观的人，以及牛、熊、骆驼等动物）沿 10 种路径移动。
  - 28 种相机轨迹（样本名里能看到 LeftRotation、BackwardRightRotation、ForwardLeftReturn 这类 rotation / return 轨迹）与主体轨迹解耦，主体在相机转开期间继续走，之后重新入画。
  - 只有位置变化，没有持久的物体状态变化。
- 规模:
  - 59K clips，17 个场景（City / Rural / Park 等）。
  - 抽查样本 cond 和 tgt 各 77 帧，832×480，15 fps，各约 5.1 s。
  - 总时长未确认。
- 相机: 仿真移动相机 + 位姿（camera.json，逐帧 4×4），另有 character.json（主体逐帧位姿）和前景 mask 视频。
- 获取: HF 直接下载（ungated），369.2 GB，Apache-2.0。数据是 9 个分卷的 tar.gz，官方用法是 `cat HM-World_* | tar -xzvf -`；我用 HTTP range + 流式 tar 解出了第一个分卷开头的样本。
- 怎么用: 每个样本由 cond.mp4（上下文）和 tgt.mp4（续写 GT）组成，check.json 给出每个主体在 cond/tgt 中的出画和入画帧号。选「cond 中可见、tgt 中先出画再入画」的样本，就是 look-away/look-back 对，GT 是渲染帧。还可以用 character.json 的视野外轨迹做额外监督。
- 缺点:
  - 游戏引擎画质，832×480 分辨率低。
  - 只有人/动物走动，没有融化、建造这类持久变化。
  - 分卷 tar.gz 不能随机取样，只能顺序流式读取。
- Demo:
  - `demos/HM-World/demo1_UE5_city_cow_exits_view_camera_rotates_reenters.mp4`：样本 24116_City_loc2_Hemi8_RightRotation_03，cond 和 tgt 拼接。UE5 城市街道，相机向右旋转；被标注的主体 BP_Cow 约 6.6 s 出画、8.5 s 重新入画，期间还有一名行人走过。10.27 s，832×480，15 fps。
  - `demos/HM-World/demo2_UE5_city_two_characters_exit_and_reenter.mp4`：样本 03953_City_loc10_Hemi8_BackwardRightRotation_01。屋顶广场上有一个 Knight 角色和一个女性角色在走动，相机后退右转；两人分别在约 5.9 s 和 6.5 s 出画，约 9.5 s 和 8.9 s 回到画面。10.27 s，832×480，15 fps。
- 推荐度: ★★★★☆

### Sekai2 Panoramic (arXiv 2026)
- 链接: https://kangverse.github.io/sekai2-project ｜ https://arxiv.org/abs/2608.09449 （全景视频: https://www.modelscope.ai/datasets/kangverse/Sekai2_Panoramics/files ；说明: https://github.com/kangverse/Sekai2-Dataset）
- 状态变化:
  - 真实城市、公园、商场、校园里的步行 360° 长镜头：行人、车辆、骑车人在动，光影在变。每 15 s 一段的 caption 有 `environment_motion` 字段。
  - 路线是非线性的（motion_type 包括 obstacle / serpentine / sharp-turn / stairs），带 loop 和 revisit，同一地点隔一两分钟会再次经过。
  - 持久状态变化少，主要是人和车的出现与离开。
- 规模:
  - 论文共 982 段全景序列；公开子集是 173 段完整视频，共 20.105 h。
  - 抽查文件为 7680×3840（8K ERP）、HEVC、29.97 fps；抽查时长 138–470 s。
  - 单文件 2.1–15.9 GB；ModelScope 合计约 1,497 GB。
- 相机: 360° 第一人称，拍摄者手持随步行移动，ERP 底部能看到拍摄者。带位姿（pose npz），使用 `PANORAMA` 球面相机模型，可重投影出任意透视视角。
- 获取: ModelScope 直接下载，无需登录（302 跳转到 CDN，支持 HTTP range），约 1.5 TB / 173 个文件。license 标为 `other`，README 没写具体条款（未确认）；HF 上的透视部分是非商用。
- 怎么用:
  - 360° 视频本身就是全知 GT。在 ERP 上放一个透视相机：先看 A，转向 B（look-away，Δt 任意），再转回 A；GT 就是同一时刻 ERP 在 A 方向的投影。PersistBench 和 OmniPersist 都是这个做法。
  - 也可以利用路线里的 loop/revisit，做「人走开、一两分钟后回来」的长间隔 look-back，GT 同样是真实帧。
- 缺点:
  - 8K 文件巨大：单文件超过本任务 3 GB 的上限，我只能远程流式截取 12 s。
  - 动态以行人和车辆为主，持久状态变化少。
  - 拍摄者入镜。
  - 只覆盖中国几个城市（上海、杭州、济南等）。
- Demo:
  - `demos/Sekai2_Panoramic/demo1_360ERP_garden_pergola_first_visit_t0-12s.mp4`：pano_0190_hangzhou_garden_obstacle 第 0–12 s。阳光下的花园，黄色廊架下有两人坐在长椅上，拍摄者沿彩色步道行走。12.0 s，1920×960（由 7680×3840 缩放），29.97 fps。
  - `demos/Sekai2_Panoramic/demo2_360ERP_street_corner_returning_to_garden_t120-132s.mp4`：同一视频第 120–132 s。拍摄者绕过街角斑马线回到同一花园；caption 写到廊架和坐着的人重新出现，背后有绿色汽车驶过。11.98 s，1920×960。
  - 两段合起来是一个间隔约 2 分钟的真实 revisit。
- 推荐度: ★★★★☆

### ReMind1M (NeurIPS 2026)
- 链接: https://remind-applied.github.io/ ｜ https://arxiv.org/abs/2605.25333 （HF: https://huggingface.co/datasets/AppliedIntuitionResearch/ReMind1M ；code: https://github.com/Applied-Intuition-Open-Source/ReMind）
- 状态变化: 由三部分组成。
  - Helios 生成的物理动态视频，1,027,329 条：渐进过程，例如倒油入锅、杯子注水溢出、切菜、拉窗帘、打包行李箱（取自 manifest 里的 taxonomy 名）。README 写明已去掉 physics plausibility 低、静态或「机械循环」运动的样本。
  - InSpatio 相机增广，265,945 条：给源视频生成新轨迹，其中 pan 132,581 条、loop 93,658 条、walk 39,706 条。
  - Kubric 物理仿真，126,057 条：方块、球、楔子的碰撞和滚动。相机策略有 look_return（原地摇开再回）、dolly_return、closed_curve、random_camera。
- 规模:
  - 共 1,419,331 条。
  - 抽查 Kubric 为 81 帧、16 fps（5.06 s），854×480；InSpatio 为 832×480、16 fps、5.06 s。
  - Helios 的时长和分辨率未确认。
- 相机: 生成或仿真相机 + 位姿：带相机条件的样本都有 `.camera.npz`；InSpatio 的轨迹由 DA3 估计。
- 获取: HF 直接下载（ungated），约 557 GB，license `other`（非商用研究）。
  - 格式是 WebDataset tar：Helios 206 个约 1.1 GB 的 shard，InSpatio 54 个约 5.2 GB，Kubric 13 个约 4.2 GB。
  - InSpatio 必须用 `train_manifest_inspatio_pairfix.jsonl.gz`：旧 manifest 有 8×32 shard 转置错位。
- 怎么用:
  - Kubric 中 `camera_policy` 为 look_return / dolly_return / closed_curve 的子集，就是带仿真 GT 的 look-away→look-back 片段：相机离开期间物体继续滚动碰撞，回看帧是真实渲染。
  - InSpatio 的 loop 子集可当写实风格的 camera-loop 训练数据，但回看帧是生成模型合成的，不是真 GT。
  - Helios 子集只有渐进动态、没有相机 look-away，可以自己加 2D crop-pan 增广。
- 缺点:
  - 唯一的真 GT 部分（Kubric）是玩具几何体场景，只有刚体位置变化。
  - InSpatio 和 Helios 是生成视频，可能有物理错误。
  - 论文用到的 Pexels 真实片段没有打包发布。
  - 单个 shard 4–5 GB，超过本任务 3 GB 上限，我只用 range 读取。
- Demo:
  - `demos/ReMind1M/demo1_kubric_sim_look_return_objects_keep_rolling.mp4`：Kubric 室内场景（scene_000_indoor/cam01_look_return），有青色方块、棕色楔形石块和浅蓝球。相机原地摇向墙边再回来，回来时物体已经被碰撞移位。5.06 s，854×480，16 fps。
  - `demos/ReMind1M/demo2_generated_inspatio_camera_loop_oil_pouring.mp4`：InSpatio 生成的 camera loop（taxonomy 为 oil_pour_pan）。油倒进平底锅，相机下移离开再回到锅上，油仍在倒。5.06 s，832×480，16 fps。这是生成视频，不是真 GT。
- 推荐度: ★★★★☆

### Nostos CARLA (arXiv 2026)
- 链接: https://bincver.github.io/nostos ｜ https://arxiv.org/abs/2612.04759 （HF: https://huggingface.co/datasets/laputazz/nostos-bench ；https://huggingface.co/datasets/laputazz/nostos-data）
- 状态变化: CARLA 城镇里，chase camera 跟着汽车、摩托车、自行车或行人绕一圈回到起点；期间周围车辆和行人在动，天气和时段多样。没有专门设计的持久状态变化，核心是 place permanence。`static_mask` 标出了所有移动 actor。
- 规模:
  - nostos-data：802 个 CARLA episodes，train 761 个（Town01/03/04/05/10HD）、val 41 个（Town02）。每个 288 帧、24 fps（12 s），1280×704。
  - nostos-bench：43 个 Town07 测试 loop 的渲染 GT，外加各方法的生成视频和评分。
  - 另有 Sekai-Game 和 WorldRover 共 1,216 个 episode，只给 ID 和相机路径。
- 相机: 仿真移动相机（第三人称 chase cam）+ 位姿（c2w、K），另有渲染深度（160×88）和移动物体 mask。
- 获取: HF 直接下载（ungated），bench 10.8 GB + data 36.8 GB，CC-BY-4.0；代码 coming soon。
- 怎么用:
  - 每个 episode 本身就是一个「离开再回来」的 loop。`coverage.json` 给出每段对早先视角的 revisit 覆盖率，bench 的 `trials.jsonl` 给出 peak revisit segment 和 scored frames。
  - 取出发段作条件、回访段作 GT，GT 是真实渲染。
  - 有了 moving-actor mask，可以分开检查「静态背景应保持不变」和「动态物体应已移动」。
- 缺点:
  - CARLA 画质；动态只有交通流，没有持久状态变化。
  - 是跟车视角，不是转头 look-away。
  - Town07 GT 文件元数据不一致：文件是 384 帧 / 32 fps，`trials.jsonl` 写的是 336 帧 / 24 fps，原因未确认。
- Demo: `demos/Nostos_CARLA/demo1_carla_town07_car_chasecam_loop_revisit_GT.mp4`：town07_car_0006 的渲染 GT。晴天乡村道路上跟拍一辆蓝色轿车，经过红色谷仓旁的路口左转绕一圈，最后回到起始的林荫路段。12.0 s，1280×704，容器帧率 32 fps。
- 推荐度: ★★★☆☆

### PAWA (arXiv 2026)
- 链接: https://pawa.siki.moe ｜ https://arxiv.org/abs/2610.20240 （HF: https://huggingface.co/datasets/YOUSIKI/pawa-dataset ；pipeline: https://github.com/yousiki/pawa-pipeline）
- 状态变化: 脚本化的多人 Minecraft 会话，已录过 64 人和 128 人的会话。场景有建房、建塔、修理、接力砌墙等：README 写有 191 个采集场景、3 个评测场景和 1 个多人展示场景。其他玩家在你视野外持续行动并永久改变世界，比如建筑会建成。
- 规模: HF API 列出 100,000 个文件（43,294 个 mp4），约 1.47 TB；这个整数可能是列表上限，实际可能更多。默认输出 POV 640×360、全景 1024×512，20 Hz。episode 数和总时长未确认。
- 相机: 多视角同步：每个玩家的第一人称 POV、同原点的 360° ERP 全景、可沿自定义轨迹移动的 observer 相机。仿真可以重渲染：ReplayMod 录像能离线换观测配置。
- 获取: gated（HF auto，需登录并同意条款），按规则没有访问数据文件；约 1.47 TB，CC-BY-NC-4.0。数据生成 pipeline（Docker）开源。
- 怎么用: 全景流就是任意 look-away 的 GT。多个玩家的 POV 是同步的，可以直接构造「A 看别处时 B 在建房，A 回看时房子已在」这样的对。也可以用开源 pipeline 渲染我们自己定制的 look-away 轨迹。
- 缺点: Minecraft 画风；gated；体量巨大；全景只有 1024×512。
- Demo: `demos/PAWA/demo1_minecraft_64players_free_observer_camera.mp4`：取自公开项目页的数据样例（不是方法对比），是一个 64 人会话录制后用自由 observer 相机离线渲染的画面：丘陵草地上大量玩家在跑动。20.0 s，960×448，20 fps。HF 上的数据文件 gated，没有下载。
- 推荐度: ★★★☆☆

### WROP Object Permanence (arXiv 2026)
- 链接: https://object-permanence.world ｜ https://arxiv.org/abs/2609.28654 （训练集: https://huggingface.co/datasets/Hokin/object-permanence ；exam: https://huggingface.co/datasets/Hokin/object-permanence-benchmark ；generator: https://github.com/hokindeng/object-permanence）
- 状态变化: 150 个受认知科学启发的 task，分 6 类。例如小球滚到屏风后继续运动并从另一侧出现、滑动屏风遮住物体后物体不变、球撞摆锤或推倒方块、穿过隧道、卡片被抽走等；遮挡期间物体继续运动或保持原状。
- 规模:
  - 训练集 1.5M 样本：150 个 tar，每个 task 10,000+ 样本。
  - exam 300 题。
  - 抽查样本 input 和 target 各 60 帧、24 fps（各 2.5 s），1280×720。
- 相机: 以固定机位为主，生成器会随机化相机角度、光照和速度。仿真可以任意重渲染，Blender 生成器开源。
- 获取: HF 直接下载（ungated），CC-BY-NC-4.0。训练集 214.1 GB（单个 tar 0.69–2.1 GB），exam 4.6 GB（含 14 个模型的答案视频）。
- 怎么用: input_video 是遮挡前和遮挡中，target_video 是 GT 续写（物体从遮挡后重新出现的渲染），metadata.json 和 trajectory.npz 给出物体轨迹，可以直接组成「被遮挡→重新出现」的 GT 对。不过遮挡来自场景内的遮挡物，不是相机移开；要做相机 look-away 需要改生成器。
- 缺点: 玩具几何体；片段极短（2.5 s + 2.5 s）；遮挡方式不对口；以物体恒存为主，持久状态变化少。
- Demo:
  - `demos/WROP_ObjectPermanence/demo1_blender_ball_rolls_behind_screen_reappears_input+GT.mp4`：小绿球沿灰色轨道从左往右滚，在宽屏风后被完全遮住，随后从右侧出现。前 2.5 s 是 input，后 2.5 s 是 GT target，两段原始视频直接首尾拼接。5.0 s，1280×720，24 fps。
  - `demos/WROP_ObjectPermanence/demo2_blender_sliding_screen_hides_objects_input+GT.mp4`：一个深蓝球和一个黄方块；底轨上的不透明屏风滑到中间把它们完全挡住，再滑回右侧，两个物体应原样重现。5.0 s，1280×720。
- 推荐度: ★★★☆☆

### FloWM BlockWorld / MNIST World (ICML 2026)
- 链接: https://github.com/hlillemark/flowm ｜ https://arxiv.org/abs/2601.01075 （HF: https://huggingface.co/datasets/flowm123/blockworld ；https://huggingface.co/datasets/flowm123/mnist-world ；生成器: https://github.com/hlillemark/Miniworld/tree/flowm_release）
- 状态变化:
  - BlockWorld：16×16 的房间里有 6–10 个彩色方块匀速运动、撞墙反弹；智能体转头离开后方块继续运动。
  - MNIST World：数字以 −2 到 +2 的整数速度漂移并在边界环绕，一个 32×32 的窗口在 50×50 的世界上移动。
- 规模:
  - BlockWorld 每个变体（dynamic / static / textured）10,000 train + 1,000 val episodes，每个 500 帧，128×128，15 fps。
  - MNIST World 180K train / 8K val；标准 val 为 70 帧，另有 200 帧版本。
- 相机: 仿真可任意渲染。第一人称离散动作（转 ±90°、前进、不动），完整状态以 top-down map 或位置序列给出。
- 获取: HF 直接下载（ungated）。BlockWorld 1,126.9 GB，大头是 depth；RGB+map 约 1 MB/episode，tar 支持 range 读取单个 episode。MNIST World 35.8 GB。数据没写 license，代码 MIT。
- 怎么用: 用 top-down map 找出在 t1 离开视野的方块和在 t2 转回来的时刻，第一人称 t2 帧就是 GT，任意时刻的全状态都已知。也可以用生成器按脚本化的 look-away 策略重新渲染，最高支持 256 px。
- 缺点: 极度玩具化（128 px，物理简单）；运动近似周期；和真实视频分布差距大。
- Demo:
  - `demos/FloWM_BlockWorld/demo1_dynamic_blocks_egocentric_rgb.mp4`：第一人称在灰色房间里转向，方块从视野中滑过。
  - `demos/FloWM_BlockWorld/demo2_same_episode_topdown_fullstate_map.mp4`：同一 episode 的俯视全状态图，红三角是智能体，能看到视野外的方块仍在动。
  - `demos/FloWM_BlockWorld/demo3_textured_dynamic_egocentric_rgb.mp4` 和 `demos/FloWM_BlockWorld/demo4_textured_same_episode_topdown_map.mp4`：textured 变体的同一组画面。
  - 以上四个均 33.3 s，512×512（128 px 最近邻放大 4 倍），15 fps。
  - `demos/FloWM_MNISTWorld/demo1_dynamic_po_4episodes_32px_window.mp4`：4 个 val episode 连播，32 px 窗口在漂移的数字上移动。35 s，256×256（放大 8 倍），8 fps。
- 推荐度: ★★★☆☆

### PersistBench (NeurIPS 2026)
- 链接: https://guangzhaohe.com/persistbench ｜ https://arxiv.org/abs/2609.20819 （HF: https://huggingface.co/datasets/therealguangzhaohe/PersistBenchDataset ；code: https://github.com/guangzhaohe/PersistBench ；datagen: https://github.com/guangzhaohe/PersistBenchDataGen）
- 状态变化: 1,000 个 dynamic case：行人、车辆、骑车、滑雪、游泳等，目标离开输入视野后继续运动。另有 1,000 个 static case：物体应保持不动。
- 规模:
  - 2,000 个评测 case，从 360-1M 的 24K 段原始 360° clip 中筛出。
  - 每个 case 的源 clip 10 s，源分辨率在 1920×960 到 3840×2160 之间，约 24–30 fps；按 step 4 抽帧，抽查为 76 帧。
  - 透视裁剪 1024×768，FOV 约 50.7°。
- 相机: 360° 视频（YouTube），在上面采样受约束的透视相机轨迹，让物体先可见再离开视野。带逐帧相机内外参、可见性和 SAM3 mask。
- 获取: HF 直接下载（ungated），3.37 GB，CC-BY-NC-4.0。内容是元数据、recipe 和 annotation parquet；另有 15 个 supplementary zip，是部分 YouTube 源视频的转存。RGB 需要用 `download_persistbench.py` 从 YouTube 下载后重建。
- 怎么用: 每个 case 已给出 input 视角轨迹和 target 视角（360° 上看得到目标物体的方向），就是一组 look-away→look-back 的真实 GT。也可以把它的 recipe 原样套到非 YouTube 的 360° 视频上（Sekai2 Panoramic、MUGEN），批量造对。
- 缺点: 源视频是 YouTube，按规则不能下载，而且有失效风险；clip 只有 10 s，离开时间短；动态以行人和车辆为主，缺持久状态变化。
- Demo: 未下载，因为数据源是 YouTube（规则禁止），supplementary zip 也是 YouTube 视频的转存。示例链接：
  - https://www.youtube.com/watch?v=mohNp-W-Ac4&t=40s ：case Autos_Vehicles_mohNp-W-Ac4_0000004_obj_0009，元数据标注为 person / walking，源 3840×2048（视频是乌得勒支铁路博物馆的 360° 调车视频）。
  - https://www.youtube.com/watch?v=s14H0wow6WU&t=70s ：case Autos_Vehicles_s14H0wow6WU_0000007_obj_0008，元数据标注为 car / driving，源 3840×1920（视频是 2019 年华盛顿进口车展的 4K 360 VR）。
- 推荐度: ★★★☆☆

### WorldMem Minecraft (NeurIPS 2025)
- 链接: https://github.com/xizaoqu/WorldMem ｜ https://arxiv.org/abs/2504.12369 （HF: https://huggingface.co/datasets/zeqixiao/worldmem_minecraft_dataset）
- 状态变化:
  - `place_item_*` 子集：智能体挖掘、放置干草块和南瓜灯；从画面看，放置的光源附近雪会变成冰或水。
  - `sunflower_rain_*` 子集：下雨。
  - 另有昼夜太阳移动；作物生长只有定性展示。
  - 没有显式的状态变化日志。
- 规模:
  - 12,307 个 mp4 + npz；train 11,818 / test 约 474 / val 16。
  - 抽查片段 1,501 帧，640×360，10 fps（150 s）。如果全部都是这个长度，约 513 h（估算，未确认）。
- 相机: 第一人称游戏相机，随机路径。npz 里有位姿（T×5：x, y, z, pitch, yaw）和动作（T×8）。
- 获取: HF 直接下载（ungated），451.6 GB，单文件 17–76 MB。HF 没有 license 标签，GitHub 标为 Other。
- 怎么用: 按位姿找 revisit，即同位置、同朝向、中间转开过的帧对。place_item 子集里 revisit 前后场景已被改变，GT 是引擎渲染。也可以用 MineDojo 的 `data_generator.py` 脚本化定时 look-away（作物生长、熔炉、怪物等）。
- 缺点: 变化稀疏、不受控；HUD 可见；mpeg4 编码，10 fps，640×360。
- Demo: `demos/WorldMem_Minecraft/demo2_iceplains_place_item_snowmelt.mp4`：place_item_1/000045 第 20–79.5 s。智能体在冰原上挖掘并放置干草块和南瓜灯，转开后再看回来，放置物附近的雪变成了冰或水。59.5 s，640×360，10 fps。同文件夹的 demo1 由另一个 agent 制作（place_item_0/000000，走开再回看时方块原样保留），两条互补。
- 推荐度: ★★★☆☆

### STEVO-Bench (arXiv 2026)
- 链接: https://glab-caltech.github.io/STEVOBench/ ｜ https://arxiv.org/abs/2603.13215 （HF: https://huggingface.co/datasets/JhanLiufu/StEvo-Bench ；code: https://github.com/jhanliufu-personal/STEVO-Bench）
- 状态变化: 225 个 task，6 类自然演化，每个演化都在遮挡板、帘子、关灯或相机 lookaway 下进行：
  - 连续过程：黄油融化、泡腾片冒泡、沙漏。
  - 运动学：滚球、斜面上的方块。
  - 关系变化。
  - 因果变化：开灶加热、开阀洒水。
  - 状态变换：纸燃烧、黏土干燥、煮虾。
  - 人/动物的预期行为。
- 规模: 467 个文件，0.40 GB，内容是初始帧图片和 YAML（prompt、相机控制、评测说明）；没有视频；22 个 task 附 gt_final_frame 图。
- 相机: 没有视频。YAML 为部分模型写了相机 lookaway 控制（例如 HY-WorldPlay / lingbot 为 `s-3, right-30, left-30`）；其余情况是固定机位 + 场景内遮挡。
- 获取: HF 直接下载（ungated），0.40 GB，MIT。
- 怎么用: 只能当 eval。用初始帧 + prompt 让我们的模型生成「被遮挡或看别处时继续演化」的视频，再用它的 Gemini VLM verifier 打分。没有 out-of-view GT 视频，只有少数终态 GT 图。它的 225 类事件 taxonomy 可以用来指导挖掘关键词。
- 缺点: 无 GT 视频；初始帧带 `image_gen_prompt` 字段，推测多为生成图（未确认）；评测依赖闭源 VLM。
- Demo: 链接 https://huggingface.co/datasets/JhanLiufu/StEvo-Bench 。没有下载，因为数据只有静态初始帧和 YAML，没有视频。
- 推荐度: ★★★☆☆

### EvoWorld-Data / EvoWorld-Bench (arXiv 2026)
- 链接: https://tommy-bie.github.io/projects/evoworld/ ｜ https://arxiv.org/abs/2611.06748 （HF: https://huggingface.co/datasets/Tommy-Bie/EvoWorld-Data ；https://huggingface.co/datasets/Tommy-Bie/EvoWorld-Bench ；code: https://github.com/Tommy-Bie/EvoWorld/）
- 状态变化: 「视野外因果演化」，5 段式单镜头脚本：主体在画面中→相机移开→视野外发生事件→相机移回→揭示结果状态和主体反应。写实和游戏/虚拟风格都有；论文说 Bench 去重后覆盖 50 多种细分场景和子事件类型。
- 规模:
  - EvoWorld-Data：论文写约 12k 条长视频（≥10 s）；元数据里是名义时长 10 或 15 s、24 fps；分辨率没写。
  - EvoWorld-Bench：120 例，69 例写实 + 51 例游戏/虚拟。初始帧中 66 张取自留出视频，54 张由 GPT-Image-2 生成。
- 相机: 生成视频里的移动相机，按脚本移开再移回；有没有位姿标注未确认。
- 获取: gated（HF auto，需登录并同意条款），按规则没有访问文件。Data 621 GB，Bench 0.11 GB。license 是 EvoWorld Research-Only License v1.0，禁止训练商用模型。
- 怎么用: 每条视频天然是 look-away→事件→look-back 结构，带分段 prompt 和时间标注，可以直接当训练对。但回看画面是生成模型画的（伪 GT），物理和因果正确性没有保证。
- 缺点: 全是生成视频（论文引用 Seedance 等视频生成模型）；gated；license 严格。
- Demo: 链接 https://huggingface.co/datasets/Tommy-Bie/EvoWorld-Data 。没有下载，因为数据 gated，需要同意条款（规则禁止）。
- 推荐度: ★★★☆☆

### MIND (arXiv 2026)
- 链接: https://csu-jpg.github.io/MIND.github.io/ ｜ https://arxiv.org/abs/2602.08025 （HF: https://huggingface.co/datasets/CSU-JPG/MIND ；code: https://github.com/CSU-JPG/MIND）
- 状态变化: 基本没有。UE5 里玩家行走、转身、环顾；250 个场景描述中有 23 个提到环境元素（流动的岩浆、鸟等）。
- 规模:
  - 250 个 mp4，1920×1080，24 fps，8 类场景。
  - 第一人称和第三人称各有 50 train + 50 memory test + 25 varied-action test。
  - 抽查片段 10–38 s；总时长未确认。
- 相机: 移动相机 + 位姿：第一人称和第三人称都有，action.json 里是逐帧动作和 actor/camera 位姿。
- 获取: HF 直接下载（ungated），36.96 GB，MIT。
- 怎么用: memory-test 的续写段已经包含 revisit，GT 是渲染帧；但场景不变，只能当「静态记忆」对照组，用来检查模型不会凭空改变世界。
- 缺点: 没有视野外动态；游戏资产画风；第三人称角色一直在画面里。
- Demo:
  - `demos/MIND/demo1_3rdperson_gallery_memtest_revisit.mp4`：第三人称角色在白色美术馆里走动，转开后又转回同一批画作和长椅；前 9.2 s 是记忆上下文，后面是 GT。27.6 s，1280×720（由 1080p 缩放），24 fps。
  - `demos/MIND/demo2_1stperson_studio_lookaround.mp4`：第一人称在 UE 演播室里环顾，道具离开画面后又回来。37.8 s，1280×720，24 fps。
- 推荐度: ★★☆☆☆

### Context-as-Memory Dataset (SIGGRAPH Asia 2025)
- 链接: https://huggingface.co/datasets/KlingTeam/Context-as-Memory-Dataset ｜ https://arxiv.org/abs/2506.03141
- 状态变化: 无，论文自述只做静态场景。
- 规模: 100 条长视频，每条 7,601 帧 PNG，640×360（共 760,100 帧），来自 12 个 UE5 场景；fps 没写。
- 相机: 仿真移动相机 + 位姿（x, y, z, yaw, pitch）。相机只在平面上移动、只有 yaw 旋转，FOV 52.67°。
- 获取: HF 直接下载（ungated），339.7 GB（8 个 40 GiB 分卷 zip），没有 license 标注；代码 repo 已 404。
- 怎么用: `overlap_labels` 直接给出「看到同一区域」的帧对，是现成的 look-back 对；但场景静态，GT 没有信息量，只能作静态对照或预训练。
- 缺点: 无动态；zip 内每个场景的帧顺序是打乱的，要取连续片段就得下整个场景（约 3.2 GB），实际上需要全量 340 GB。
- Demo: `demos/ContextAsMemory/demo1_AncientTowns1_sparse_timelapse_593of7601frames.mp4`：从 7,601 帧中稀疏抽了 593 帧（不连续，中位间隔 9 帧），以 10 fps 播放，画面是相机在阳光下的石头古镇里漫游。59.3 s，640×360。
- 推荐度: ★★☆☆☆

### WRBench (AAAI 2027)
- 链接: https://jinplu.github.io/WRBench/ ｜ https://arxiv.org/abs/2606.20545 （HF collection: https://huggingface.co/collections/WRBench/wrbench-current-world-models-lack-a-persistent-state-core ；code: https://github.com/JinPLu/WRBench）
- 状态变化: Natural-25 包含 25 个日常场景族（人坐上沙发、叠毯子、狗打翻水碗、猫跳上床……），每个配 4 级事件设计（空间位移 vs 状态变化）；相机 leave-return 期间事件应继续推进。
- 规模:
  - 输入：25 张首帧 + 400 个 variants，35 MB。
  - 生成视频：23 个模型共 9,600 条（wrbench-videos 目录下 11,100 个视频文件），26.8 GB。
  - 人工标注：0.79 GB。
- 相机: 没有真实视频，只有受控的相机路径（左右 yaw leave-return，如 30°）。
- 获取: HF 直接下载（ungated），共约 27.6 GB，Apache-2.0。
- 怎么用: 只能当 eval：首帧 + prompt + 相机路径输入我们的模型，再用 D1–D6 打分。人工偏好标注可以用来校准我们自己的 VLM judge。没有 out-of-view GT。
- 缺点: 首帧是生成图；没有 GT 视频；发布的视频都是模型生成结果，不是原始素材。
- Demo: 链接 https://huggingface.co/datasets/WRBench/wrbench-natural25 。没有下载，因为只有首帧图片和模型生成视频，不是 raw 数据。
- 推荐度: ★★☆☆☆

### WorldMemBench (arXiv 2026)
- 链接: https://zju-real.github.io/WorldMemBench/ ｜ https://arxiv.org/abs/2610.19063 （HF: https://huggingface.co/datasets/rescuerz/WorldMemBench ；code: https://github.com/ZJU-REAL/WorldMemBench）
- 状态变化: 260 例。200 例测 static memory（人、物体、环境的外观和几何保持）；60 例测 dynamic memory，覆盖 7 类 off-screen 状态转移，每例给出 initial state → action → next state。
- 规模: HF 上 56,882 个文件，184.9 GB，主要是 9 个世界模型（matrix-game-3 / 3.5、dreamx-world、hy-worldplay、lingbot、yume 等）的生成视频、DA3 深度和评测结果。
- 相机: 没有真实视频；相机轨迹是受控的离开-返回，有同轴和跨轴返回，可多次 revisit。
- 获取: HF 直接下载（ungated），184.9 GB，MIT。
- 怎么用: 当 eval 用。协议是以初始观测为固定参考、多次 revisit，再由 Qwen3.8-27B 生成 8 个二元问题，分别问 return progress、persistence vs reset、final state 和因果物理。没有 out-of-view GT；60 个 dynamic 例的事件 checklist 可以借用。
- 缺点: 没有 GT 视频；数据主体是模型输出；初始图来源未确认。
- Demo: 链接 https://huggingface.co/datasets/rescuerz/WorldMemBench 。没有下载，因为发布内容是各模型的生成视频，不是原始素材。
- 推荐度: ★★☆☆☆

### PlayWorld (arXiv 2026)
- 链接: https://kxding.github.io/project/PlayWorld/ ｜ https://arxiv.org/abs/2608.13552 （HF: https://huggingface.co/datasets/WorldModelBenchmark/playworld-bench-anonymous ；code: https://github.com/kxding/PlayWorld）
- 状态变化: 4 个评测维度之一是 Out-of-sight Evolution：目标在视野外继续合理演化，回看时状态在因果上一致。另外三个维度是 Insight Evolution、Geometry Consistency 和 Interaction Fidelity。
- 规模: 171 个人工标注 case，按初始图分为 gc 48、if 50、insight 30、outsight 43；共 820 多个针对单例的 VQA 问题；0.26 GB。
- 相机: 没有视频；由 Agent Player 根据生成帧自适应地执行动作序列。
- 获取: HF 直接下载（ungated），0.26 GB，没有 license 标注。
- 怎么用: 当 eval 用。outsight 的 43 例可以直接测我们模型的视野外演化，History Forcing 就用它报告 Evolution Quality。没有 GT。
- 缺点: 只有图片和 rubric；评测依赖 VLM agent；规模小。
- Demo: 链接 https://huggingface.co/datasets/WorldModelBenchmark/playworld-bench-anonymous 。没有下载，因为只有初始图片和 json。
- 推荐度: ★★☆☆☆

**其他已发布、但对本项目价值低的 benchmark/数据（不单独做卡）：**
- **R2M-Bench**（https://huggingface.co/datasets/GD-ML/R2MBench）：100 张参考图 + 300 条 leave-and-return 轨迹规格，用相对校准指标，没有 GT。
- **MIST**（https://huggingface.co/datasets/Wayne-King/MIST）：43 个 case card（先隐藏操作，再查询揭示），没有视频。
- **OPIS**（https://huggingface.co/datasets/Kirito-Lab/OPIS-dataset）：6.3 GB，500 例，12,672 个物体实例标注；评测锚定输入帧，没有 GT 视频。
- **MBench**（https://huggingface.co/datasets/studyOverflow/MBench-Data）：107 GB，含 MBench-T / MBench-A 的样本和模型输出。源视频来自 DL3DV、Tanks and Temples、OpenHumanVid、SpatialVID、Physics-aware-videos；里面有没有可当 out-of-view GT 的原视频未确认。
- **SceneMemBench**（https://huggingface.co/datasets/scenemembench/SceneMemBench）：841 GB，33 个 UE 场景、600 条受控轨迹，场景是静态的。
- **MUGEN**（https://huggingface.co/datasets/AlayaLab/MUGEN）：1,318 h ≥4K 真实全景视频的 caption 和相机位姿，10.2 GB，CC-BY-4.0；视频本身没有托管，文件名形如「YouTube ID_起止帧」，推测要从 YouTube 重建。如果能拿到视频，它是比 Sekai2 更大的 360° GT 来源。
- **WorldScore / WorldModelBench / EPiC**：见 1d 表，要么没有视频 GT，要么是 YouTube 源。EPiC 示例：https://www.youtube.com/watch?v=--FvsBTEPuw&t=35s 。

---

## Part 3：挖掘来源 (mining sources)

### 挖掘来源 (mining sources)：大规模通用视频库 → 状态变化 clip
- 链接:
  - 原始需求中的 6 个：
    - Panda-70M：https://github.com/snap-research/Panda-70M
    - InternVid：https://github.com/OpenGVLab/InternVideo/tree/main/Data/InternVid
    - OpenVid-1M：https://huggingface.co/datasets/nkp37/OpenVid-1M
    - Koala-36M：https://huggingface.co/datasets/Koala-36M/Koala-36M-v1
    - HD-VILA-100M：https://huggingface.co/datasets/bei21/hd-vila-100m
    - HowTo100M：https://github.com/antoine77340/howto100m （官方下载已失效，用镜像 `TornadoLabs/howto100m`、`bpiyush/howto100m_captions_with_verb_nouns`）
  - 2025–2026 补充：
    - Action100M：https://huggingface.co/datasets/facebook/action100m-preview
    - ChronoMagic-Pro / ProH：https://huggingface.co/datasets/BestWishYsh/ChronoMagic-Pro
    - MiraData：https://huggingface.co/datasets/TencentARC/MiraData
    - Sekai2（含静态补充集）：https://huggingface.co/datasets/Kangverse/Sekai2_Real_World
    - UltraVideo：https://huggingface.co/datasets/APRIL-AIGC/UltraVideo
    - VideoUFO：https://huggingface.co/datasets/WenhaoWang/VideoUFO
    - FineVideo：https://huggingface.co/datasets/HuggingFaceFV/finevideo
- 状态变化: 通用库里的持久变化主要有四种：
  - 人为造成的：涂漆、组装、清洁、种植、烹饪。来源以 HowTo100M 为主。
  - 物理过程：融化、燃烧、溶解、注满。
  - 时间尺度上的变化：开花、建造、昼夜交替。来源以 ChronoMagic 为主。
  - 进出场：车辆停入或驶离、人离开。
  - 需要用关键词加静态机位过滤把它们挖出来。各库的覆盖情况见下表。

| 来源 | 规模 | 托管方式 / license | 可用过滤字段 | 静态/长片段情况（抽样） | 价值 |
|---|---|---|---|---|---|
| Koala-36M | 约 36M clips，172K h，720p | 只有 YouTube ID+时间戳（CSV 公开，48.9 GB），Kuaishou 非商用 | 结构化长 caption（含相机句）、motion_score、clarity、aesthetic | 79% 的 caption 含 "The camera is stationary"；7.6% 超过 30 s | 高 |
| Panda-70M | 70.7M clips / 3.78M 源视频，167K h；另有 10M、2M 子集 | YouTube ID+时间戳（Google Drive CSV），Snap 非商用 | caption、`desirable_filtering`（1_still / 2_tiny_camera_movement / 3_screen_in_screen / 4_screen_recording）、`shot_boundary_detection` | val 中 81% 为单镜头，10.5% 超过 30 s；2M 子集全文命中：time-lapse 2,719、melting 886、blooming 133、demolition 27、door 14,338 | 高 |
| HowTo100M + Action100M | 1.22M 视频，平均 6.5 min，134K h；Action100M 有 147M 个分层时间段 | YouTube ID；Action100M 预览版 120K 视频（FAIR 非商用） | task 名；Action100M 的 `nodes[{start, end, level, parent_id, gpt.summary / action}]` | task 计数：Build 32,324、Paint 16,501、Plant 16,308、Ice 10,124、Candle 3,614、Melt 1,621…… | 高（人为持久变化） |
| ChronoMagic-Pro / ProH | 460K clips（来自 66K 个源视频），30K h；ProH 144,654 条 | mp4 托管在 HF（2.06 TB / 0.72 TB），CC-BY-4.0 标签 | ShareGPT4Video 风格 caption，类别：biological / human creation / meteorological / physical | 论文：平均 234 s，27.1% 超过 60 s | 高（但时间被压缩） |
| OpenVid-1M | 1.02M clips，2,051 h，≥512²；OpenVidHD 433K 条 | mp4 托管在 HF（1M 集约 7.5 TB；连同 OpenVidHD 的 4.9 TB 副本，整个 repo 12.4 TB），CC-BY-4.0 | `camera motion`（static / pan / tilt / zoom）、motion score、temporal consistency | static 占 73.3%；超过 30 s 的仅 5.8%；近静止片段已被过滤 | 中高 |
| MiraData | v1 有 330K / 93K / 42K / 9K 几个规模的 CSV | Pexels mp4 直链（42%）+ YouTube 等；无 license（"informational purposes only"） | `camera_caption`、dense / main_object / background caption | 9K 子集平均 83.8 s；15.7% 为静态相机 | 中高（长片段） |
| Sekai2（透视部分） | 127,884 clips，平均 76 s；静态补充集 5,597 clips / 113.7 h | YouTube URL+帧范围，非商用 | 分段 caption：`environment_motion`、`static_scene`、`camera_stability` | 有静态补充集；中位 60 s | 中（变化以环境类为主） |
| InternVid | 234M clips，760K h | YouTube ID+时间戳，CC-BY-NC-SA-4.0（部分仓库 gated） | caption（噪声大）；Full 版的分数字段为空 | 85% 的 clip 在 0–10 s | 中（召回高，精度低） |
| HD-VILA-100M | 3.3M 视频，约 100M clips，371.5K h | YouTube URL+片段；R-UDA | ASR、类别、OFA caption | 是 Panda / Koala / VidGen 的上游 | 用于把 clip 延长到更长窗口 |
| UltraVideo / VideoUFO / FineVideo | 42K+17K / 1.09M / 43.7K（3,425 h） | 4K 短片托管；CC-BY YouTube 托管 / gated | 相机运动 caption、VBench 风格分数、场景 dynamismScore | UltraVideo 长片段未托管；FineVideo 剪辑多 | 中低 |
| SpatialVID / VidGen-1M / LVD-2M | — | gated / 已去掉静态片段 / 元数据 404 | — | 以运动相机为主 | 低 |

- 规模: 关键词命中量只给实测数（见上表 Panda 和 HowTo100M），其余库的命中量未统计。
- 相机: 绝大多数是普通移动相机，只能靠下面 recipe 的第 2 步筛出固定机位；360° 来源见 Part 2 的 Sekai2 Panoramic / MUGEN / 360-1M。
- 获取: 托管 mp4 的有 OpenVid、ChronoMagic、VideoUFO（CC-BY）、FineVideo（gated）、UltraVideo 短片；其余只给 YouTube ID（Panda / Koala / InternVid / HD-VILA / HowTo100M / Sekai2），下载受限且会失效。
- 怎么用（推荐的过滤 recipe）:
  1. **选池（按优先级）**：
     1. ChronoMagic-Pro（mp4 可直接拿）；
     2. Koala-36M（相机句 + motion_score）；
     3. Panda-70M 的 2M / 10M 子集；
     4. HowTo100M + Action100M；
     5. OpenVid-1M（static 字段）；
     6. MiraData 和 Sekai2 静态补充集，用来补长片段。
  2. **caption 关键词（正则，不分大小写）**：
     - 相变/热：`\b(melt(s|ing|ed)?|thaw\w*|freez(e|es|ing)|frost|ice|icy|snow\w*|boil(s|ing)?|evaporat\w*|condens\w*|dry(ing)?)\b`
     - 燃烧：`\b(burn(s|ing|t)?|candle|flame|fire|smok(e|ing)|ash(es)?|charr?ed)\b`
     - 流体/混合：`\b(pour(s|ing|ed)?|fill(s|ing|ed)?|overflow\w*|drain\w*|drip(s|ping)?|dissolv\w*|diffus\w*|stir(s|ring)?|spill\w*)\b`
     - 生长/腐败：`\b(bloom(s|ing)?|blossom\w*|sprout\w*|grow(s|ing|th)|wilt\w*|ripen\w*|rott?(ing|en)|decay\w*)\b`
     - 建造/改造/拆除：`\b(build(s|ing)?|construct\w*|assembl\w*|install\w*|paint(s|ing|ed)?|demoli\w*|dismantl\w*|stack(s|ing|ed)?|pile[sd]? up)\b`
     - 进出/位置变化：`\b(park(s|ing|ed)?|arriv\w*|leav(e|es|ing)|unpack\w*|tid(y|ies|ying)|clean(s|ing|ed)?|open(s|ed)?|clos(e|es|ed))\b`
     - 光照/天气：`\b(sunset|sunrise|dusk|dawn|nightfall|lights? (turn|switch)\w* (on|off))\b`
     - 加分词：`\b(gradually|slowly|progressively|over time|time-?lapse|by the end|eventually|completely|begins? to)\b`
     - 排除：`\b(slow motion|loop(ed|ing)?|screen ?recording|animat\w*|cartoon|slideshow|subtitles?|drone|aerial|fpv|walking tour|dash ?cam|gameplay)\b`
     - 也可以用 STEVO-Bench 的 6 类、ReMind 的 100+ 事件 taxonomy 扩充词表。
  3. **静态机位过滤**：
     - OpenVid：`camera motion == "static"`。
     - Koala：caption 含 "The camera is stationary"，并去掉 motion_score 最低的一档（画面几乎不动）。
     - Panda：保留 `desirable` 和 `2_tiny_camera_movement`，去掉 `1_still_foreground_image`、`3_screen_in_screen`、`4_computer_screen_recording`；用 `shot_boundary_detection` 只留单镜头。
     - MiraData：`camera_caption` 含 static / stationary / fixed。
     - Sekai2：用 `sekai2_static_clips.csv` 和 caption 里的 `camera_stability`。
     - 最后对所有来源统一复核：用 RAFT 或 CoTracker 跟踪背景点，或拟合帧间单应，要求背景几乎没有全局运动。阈值请先在约 200 条人工标注上标定，我没有给定值。
  4. **时长与窗口**：
     - 片段至少 10 s，最好 20–30 s 以上。
     - Panda / Koala / InternVid 的 clip 都切自长源视频：以命中的 clip 为锚，在源视频里前后扩展（比如 ±30–120 s，属建议值），再用 TransNetV2 或 PySceneDetect 重新切镜头。
     - HowTo100M：用 Action100M 的父节点时间段，比如 "paint the wall" 的上一层，父段起点帧作 before，终点帧作 after。
  5. **复核持久变化**：
     - 取 t0 和 t1（片段首尾，或间隔 ≥5 s 的两帧），问 VLM（如 Qwen3-VL）三个问题：哪个物体变了？变化是持久的，还是遮挡、光照或抖动造成的？机位和背景是否没变？
     - 再加自动指标：用 SAM 分割目标物体，要求目标区域的 DINOv2 特征差大、背景的 SSIM/LPIPS 稳定；剔除剪辑、转场、画中画和字幕。
     - 记下事件类别、变化起止时间和目标 bbox。
  6. **造 look-away / look-back 对**：
     - 静态机位的 1080p/4K 真视频：在原画面上做 2D crop-pan 虚拟相机，窗口取原画面宽的 1/2–1/3。t_a 看着目标，然后平移离开（look-away，持续 Δt），在 t_b 平移回来。look-back 的 GT 就是原视频 t_b 时刻同一窗口的真实像素。可以叠加 ReMind 式的关灯、遮挡物增广。注意纯 2D crop 没有视差，只能近似「原地转头」。
     - 360° 视频（Sekai2 Panoramic、MUGEN、360-1M）：在 ERP 上渲染任意 yaw/pitch 的透视相机，做 A→B→A，GT 永远存在。
- 缺点: YouTube 源只给 ID，下载受限、会失效、license 不一；托管 mp4 的库片段都偏短，OpenVid 还滤掉了近静止片段；time-lapse 是压缩时间，和真实时速不一致；2D crop-pan 没有视差。
- Demo: 无。都是 YouTube 源，按规则不下载。以下示例 URL 取自元数据（captions 为机器生成，视频未观看，oEmbed 显示仍公开）：
  - Panda-70M：https://www.youtube.com/watch?v=7rnozLNiBYw&t=314s （冰块放在厨房台面上慢慢融化）
  - Panda-70M：https://www.youtube.com/watch?v=P8-lTWBQmkU&t=106s （花开延时）
  - Panda-70M：https://www.youtube.com/watch?v=QMcFFfImIzc&t=100s （拆房）
  - InternVid：https://www.youtube.com/watch?v=9QjQOcHPqKo&t=121s （室内施工延时）
  - HowTo100M：https://www.youtube.com/watch?v=K4Z0LVZBBBM&t=634s （"The wax is fully melted"）
  - HowTo100M：https://www.youtube.com/watch?v=CUtGROtIMgg&t=312s （"The wall is now painted"）
  - Koala-36M：https://www.youtube.com/watch?v=pQ7hT7vmiYc&t=205s （雪堆融化露出金属结构）
  - 可复用的查询模式：`https://datasets-server.huggingface.co/search?dataset=multimodalart/panda-70m&config=default&split=train_2m&query=melting&offset=0&length=100`。同一端点也能查 Koala（索引不全）、InternVid-Full（索引不全）、ChronoMagic-Pro 和 bpiyush 的 HowTo100M captions。
  - 已下载的元数据子集在临时目录，可能会被清理：`/tmp/claude-15556642/s/459570759181/scratchpad/worldmodel_recent/mining/`（Panda val CSV、Sekai2 clips/static CSV、MiraData 9K CSV、HowTo100M task parquet）。
- 推荐度: ★★★★☆（作为补充 GT 的真实来源。纯 2D crop-pan 只能模拟旋转相机，所以 360° 来源和仿真仍然必要。）

---

## 跨范围线索（属于其他 agent 的范围，一行一个）
- **360-1M**（ODIN，NeurIPS 2024，arXiv 2412.07770）：约 100 万段 YouTube 360° 视频，是 PersistBench 和 OmniPersist 的源 — https://mattwallingford.github.io/ODIN （occlusion/360°）
- **MUGEN**（AlayaLab）：1,318 h、≥4K 全景视频的标注 — https://huggingface.co/datasets/AlayaLab/MUGEN （360°）
- **WorldRover**（AlayaLab 的 UE5 场景/全景，Nostos 用它的 revisit 轨迹）— https://huggingface.co/datasets/AlayaLab/WorldRover-preview （sim）
- **Kubric-4D / GCD**（动态多视角仿真，另一个 agent 已做 `demos/Kubric4D_GCD`）— https://gcd.cs.columbia.edu/ （4D/sim）
- **Physics-aware-videos**（BAAI，MBench 的源之一，CC-BY-NC-4.0）— https://huggingface.co/datasets/BAAI-DataCube/Physics-aware-videos （object-state）
- **EgoCS-400K**（CS:GO/CS2 第一人称回放 + 动作/状态/事件，数据 "Coming soon"）— https://EgoCS-400K.github.io （games）
- **Memory Maze**（stateful-vwm 用的 3D 记忆迷宫）— https://github.com/jurgisp/memory-maze （sim）
- **Long Time No See**（2609.34630，egocentric out-of-sight 时空推理 benchmark）— https://beyond3d-bench.github.io/website/ （indoor/egocentric）
- **Whareformer**（ECCV 2026，长 egocentric 视频中「什么在哪」）— https://jacobchalk.github.io/Whareformer/ （indoor daily）
- **OSNOM**（Out of Sight, Not Out of Mind，3DV 2025，2404.05072）— http://dimadamen.github.io/OSNOM/ （indoor daily）
- **WorldBench**（2601.21282，按单一物理概念隔离评测 world model 的 benchmark）— https://world-bench.github.io/ （object-state/physics）
- **ChronoMagic-Pro**（time-lapse，已列入挖掘卡）— https://huggingface.co/datasets/BestWishYsh/ChronoMagic-Pro （time-lapse）
- **SpatialVID**（带 dynamic mask 和位姿的野外视频，gated）— https://huggingface.co/datasets/SpatialVID/SpatialVID （locomotion/4D）
- **Sekai2 透视部分**（127,884 clips / 2,826 h，有位姿和分段 caption）— https://huggingface.co/datasets/Kangverse/Sekai2_Real_World （outdoor locomotion）
- **Solaris 多人 Minecraft 数据格式**：PAWA README 提到 PAWA 是它的超集，链接未确认（games）
- **WorldMem demo 已合并**：两个 agent 的片段来自不同样本，已一起放进 `demos/WorldMem_Minecraft/`（demo1 方块原样保留，demo2 雪化成冰或水）。

## 没找到 / 放弃
- **LiveBench**：未公开。LiveWorld README 的 TODO 未勾；World-P³ 写明 "scenes and metric code are not public"。
- **数据未发布**：
  - PanoEvo-Data：没找到任何链接。
  - OmniPersist 数据：GitHub 只有 README。
  - World Observer 数据：release plan 没勾。
  - Momentum 的 CARLA 数据：摘要只说模型和代码 "will be made publicly available"，没提数据。
  - SyncOpenVid（Synchro）、M2R 合成数据、CodecMem benchmark：没找到。
  - stateful-vwm：代码 "soon"。
- **WorldRuler 的 RuleVerse**：HF `AlayaLab/RuleVerse` 返回 401，私有或不存在。
- **EvoWorld-Data/Bench、PAWA**：HF gated，按规则没有访问数据文件。PAWA 的 demo 取自公开项目页。
- **SunSeaLucky/MEMOBench**：同名，但它是机器人操作记忆 benchmark（LIBERO），无关。
- **RELIC / VMem / Spatia / AnchorWeave / SpatialMem / Memory Forcing / Genie 3**：没有发布数据。
- **PersistBench 的 supplementary zip、EPiC 和各挖掘库的视频**：都是 YouTube 源，按规则没有下载，只给了带 `&t=` 的 URL。
- **WanderBench、World-P³、WorldDirector、MotionCast、GROME、Onto**：没找到数据发布（未确认）。
- **挖掘侧放弃**：
  - LVD-2M：元数据的 S3 链接 404，而且滤掉了静态片段。
  - WebVid-10M：已停止分发。
  - Vimeo25M：没有公开。
  - OpenHumanVid：需要 Google 表单。
  - HowTo100M 官方下载：链接失效，只能用镜像。
  - VidGen-1M：滤掉了静态片段，也没有时间戳。
  - SpatialVID：gated，需填表。
- **SceneMemBench、MBench-Data、OPIS**：已发布，但要么是静态场景，要么没有 GT，所以只在 Part 2 末尾一句话带过，没做 demo。
