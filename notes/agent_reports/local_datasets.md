# local：本地已有数据集（`/sfs/gpfs/tardis/project/sds-rise/ethan/Dataset/`）

调研日期 2026-12-08。demo 路径相对于 `/sfs/gpfs/tardis/project/sds-rise/ethan/live_world/`。

### HD-EPIC (CVPR 2025) ★★★★★
- 链接: https://hd-epic.github.io ｜ https://arxiv.org/abs/2502.04144 ｜ 数据 https://data.bris.ac.uk/data/dataset/3cqb5b81wk2dc2379fx1mrxh47
- 状态变化: 厨房里的一切。物体被拿起、放到别处（标注了"从哪拿起、放到哪个柜子/台面"），做菜（榨汁、切、煮）。
- 规模: 41 小时，9 个厨房，156 段视频；Project Aria 眼镜拍摄，1408×1408 鱼眼，30 fps。
- 相机: 第一人称（头会自然地转开再转回来）+ 每个厨房有 digital twin（413 个 fixture）。
- 获取: 直接下载，CC BY 4.0，全量 2.3 TiB；**单个视频可直接下**（例：P01-20240202-110250.mp4 是 358 MB，服务器支持 range，可以只截一段）。本地只有 annotations（`assoc_info.json`、`mask_info.json`）。
- 怎么用: `assoc_info.json` 给每个物体的轨迹：拿起和放下的时间段、起止 3D 位置、落在哪个 fixture。这就是 out-of-view 期间"东西去哪了"的 GT。第一人称视频天然有大量 look-away / look-back。
- 缺点: 鱼眼畸变，第一人称晃动大；全量很大。
- Demo:
  - [demos/HD-EPIC/demo1_P01_juicing_oranges_275s.mp4](../../demos/HD-EPIC/demo1_P01_juicing_oranges_275s.mp4) — 榨橙汁：橙子被切半、压汁，橙皮被挪走；60 s，960×960
  - [demos/HD-EPIC/demo2_P01_glass_juicer_bowl_336s.mp4](../../demos/HD-EPIC/demo2_P01_glass_juicer_bowl_336s.mp4) — 杯子、榨汁碗被拿起换位置，视线反复离开再回来；60 s，960×960

### IKEA ASM (WACV 2021) ★★★★☆
- 链接: https://ikeaasm.github.io ｜ https://arxiv.org/abs/2007.00394
- 状态变化: 家具组装（零件 → 桌子/柜子），人在房间里走动。
- 规模: 371 段组装（4 种家具），每段 3 个同步视角；1920×1080，25 fps。本地有 16 个 AVI（dev1、dev3 两个视角）。
- 相机: 多视角固定机位，画面很广，背景多。
- 获取: 公开下载；本地是 HF 上的 RGB 镜像。
- 怎么用: 在固定机位上裁一个窗口移开桌子，回来时桌子已经装了一半；另一个机位提供全程 GT。
- 缺点: 场景单一（实验室房间），只有组装一种变化。
- Demo:
  - [demos/IKEA_ASM/demo1_lack_side_table_dev1_2x.mp4](../../demos/IKEA_ASM/demo1_lack_side_table_dev1_2x.mp4) — 整个 Lack 边桌的组装过程（dev1 视角，2 倍速）；49 s，960×540
  - [demos/IKEA_ASM/demo2_lack_side_table_dev3_2x.mp4](../../demos/IKEA_ASM/demo2_lack_side_table_dev3_2x.mp4) — 同一次组装，dev3 视角（同步）；49 s

### KIT Bimanual Actions (RA-L 2020) ★★★☆☆
- 链接: https://bimanual-actions.humanoids.kit.edu ｜ Dreher et al., RA-L 2020
- 状态变化: 厨房和工作台任务。切香蕉放进碗、倒、搅拌、擦桌子、拆硬盘、锯木头、锤钉子。
- 规模: 540 段（6 人 × 9 任务 × 10 次），共 2 小时 18 分钟；RGB-D 640×480，大多 30 fps（83 段是 15 fps）。本地有 subject_2 的 zip（13 GB）。
- 相机: 固定机位（机器人头部高度），正对桌面。
- 获取: 公开下载。
- 怎么用: 固定机位，桌面物体的 before/after 很清楚，适合裁剪平移。
- 缺点: 规模小，场景单一，每段只有 10–20 s。
- Demo:
  - [demos/KIT_Bimanual/demo1_cereals_take0.mp4](../../demos/KIT_Bimanual/demo1_cereals_take0.mp4) — 切香蕉放进碗，砧板上的香蕉没了；15 s，640×480
  - [demos/KIT_Bimanual/demo2_cooking_with_bowls_take0.mp4](../../demos/KIT_Bimanual/demo2_cooking_with_bowls_take0.mp4) — 往碗里倒东西、搅拌；10 s

### OakInk2 (CVPR 2024) ★★★☆☆
- 链接: https://oakink.net/v2 ｜ https://arxiv.org/abs/2403.19417
- 状态变化: 双手完成多步日常任务（夹菜换盘子、倒水、盖盖子等），物体位置改变并保持。
- 规模: 约 627 段，多视角（4 个固定第三视角 + 1 个第一视角，据论文）；本地 11 个序列的 tar（19 GB，每个相机约 1580 帧）。
- 相机: 多视角固定机位。
- 获取: HF，CC BY-SA 4.0。
- 怎么用: 多视角同步，可以拿一个视角当"离开期间"的 GT。
- 缺点: 绿幕桌面场景，变化范围小。
- Demo:
  - [demos/OakInk2/demo1_scene01_cam088_4x.mp4](../../demos/OakInk2/demo1_scene01_cam088_4x.mp4) — 把食物从一个盘子夹到另一个盘子，盘子位置也变了（约 4 倍速）；53 s，960×544
  - [demos/OakInk2/demo2_scene01_cam969_4x.mp4](../../demos/OakInk2/demo2_scene01_cam969_4x.mp4) — 同一序列的另一个固定视角

### Something-Something v2 (ICCV 2017) ★★☆☆☆
- 链接: https://www.qualcomm.com/developer/software/something-something-v-2-dataset ｜ https://arxiv.org/abs/1706.04261
- 状态变化: 174 个模板，"把 X 放到 Y 上""倒水直到溢出""把 X 撕成两半""折叠""打开/关上"……
- 规模: 220,847 个 clip，每个 2–6 s，高 240 px，12 fps（本地已全量）。
- 相机: 手机手持，近距离。
- 怎么用: 太短，不适合 look-away；但模板标签给出了干净的 before/after 状态变化，可以按模板筛选，当"状态变化先验"或用来测"回来后应该是什么样"。
- Demo:
  - [demos/SSv2/demo1_putting_3_lemons_onto_plate.mp4](../../demos/SSv2/demo1_putting_3_lemons_onto_plate.mp4) — 把 3 个柠檬放到盘子上；4 s
  - [demos/SSv2/demo2_pouring_water_until_overflow.mp4](../../demos/SSv2/demo2_pouring_water_until_overflow.mp4) — 倒水直到溢出；6 s

### HOI4D (CVPR 2022) ★★☆☆☆
- 链接: https://hoi4d.github.io ｜ https://arxiv.org/abs/2203.01577
- 状态变化: 第一人称手物交互，有开关抽屉、拿起放下等；很多序列最后又放回原处，持续性弱。
- 规模: 4000 段，约 2.4M 帧 RGB-D（据论文）；本地 16 个序列的 tar.gz。
- 相机: 头戴第一人称。
- Demo: [demos/HOI4D/demo1_storage_furniture_C4_ego.mp4](../../demos/HOI4D/demo1_storage_furniture_C4_ego.mp4) — 拉开抽屉再关上（最后回到原状）；20 s，960×540

### CLEVRER (ICLR 2020) / Physion (NeurIPS 2021 D&B) ★★☆☆☆
- 链接: http://clevrer.csail.mit.edu ｜ https://physion-benchmark.github.io
- 状态变化: 合成物理场景。CLEVRER 是物体进入、碰撞、离开画面；Physion 是多米诺倒下、物体落进碗里、布盖下来，结果都会保持。
- 规模: CLEVRER 2 万段，5 s，480×320；Physion 8 类场景。
- 怎么用: 偏玩具。Physion 基于 TDW，可以自己重新渲染"镜头转开"的版本（见仿真一节）。
- Demo:
  - [demos/CLEVRER/demo1_video_10000.mp4](../../demos/CLEVRER/demo1_video_10000.mp4) — 物体滑入、碰撞；5 s
  - [demos/Physion/demo1_dominoes.mp4](../../demos/Physion/demo1_dominoes.mp4) — 多米诺；5 s
  - [demos/Physion/demo2_containment_bowl.mp4](../../demos/Physion/demo2_containment_bowl.mp4) — 物体落进碗里；15 s

### MATRIX-11K (arXiv 2510.07310) ★☆☆☆☆
- 交互类视频生成数据（HOIGen + PEVideo），带 mask track；clip 只有 3–8 s，持续状态变化很少。
- Demo: [demos/MATRIX-11K/demo1_hoigen_Fsr7UbxuHTg.mp4](../../demos/MATRIX-11K/demo1_hoigen_Fsr7UbxuHTg.mp4) — 两个人修自行车；3 s

### 本地有、但这轮不推荐（没做 demo）
- DexYCB：8 个同步固定机位，抓起 YCB 物体；每段很短，物体抓起后一直拿在手里。
- DAVIS2017 / TAP-Vid：短 VOS 和 tracking clip，基本没有持续状态变化。
- CameraBench、VSI-Bench、SIMS-VSI、DL3DV、ScanNet1500：相机运动或静态场景（DL3DV 可以当 LiveWorld 式的静态背景源）。
- HSSD、Infinigen、partnet-mobility、Artiverse：静态场景和铰接物体资产，可以拿来自己渲染"抽屉开着、东西挪了"的场景（见仿真一节）。
- 组内自己的合成记忆数据：ShellGame*、RubikMemory、CubeMemory、NativeState。

---
