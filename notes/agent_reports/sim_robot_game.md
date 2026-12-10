# sim_robot_game：仿真 / 游戏 / 机器人数据调研（2026-12-08）

范围：世界状态已知、或相机可以重新渲染、且含持久状态变化的环境和数据集。下面 18 张卡按推荐度排序，16 个数据集附了 raw demo，共 23 个文件、127 MB，全部用 ffprobe 核验过（≤30 MB、≤60 s）。路径都相对 `/sfs/gpfs/tardis/project/sds-rise/ethan/live_world/`。

### OverSeer Minecraft (arXiv 2026)
- 链接: https://runjiali-rl.github.io/OverSeer/ ｜ https://arxiv.org/abs/2610.28554 （数据: https://huggingface.co/datasets/liguang0115/overseer-minecraft ）
- 状态变化: 两个 bot 在地形世界里立柱子、砌墙、放水和岩浆、挖矿、打怪。方块放下或挖掉后一直保留。`revisit` 模式会专门回到之前去过的地方，另外还有 2 万集只走路看风景的探索数据。
- 规模: 38,780 集。每集 8 路同步视频，每集 166 到约 1,000 帧（8–50 s），每路约 16.1M 帧（约 224 h/路），1280×720，20 fps，H.264。交互集共 18,780 集，分 11 种模式（build 1,789 / revisit 1,758 / mine 1,307 / fight 1,790 …），其余 20,000 集是探索。
- 相机: 2 个玩家第一人称 + 6 个固定辅助相机，多视角同步。每台辅助相机都记录了 pose 和 100° 垂直 FOV，每帧带 GT 动作和玩家位姿。
- 获取: HF 直接下载（1,387 个约 1 GB 的 tar 分片），共 1,365 GB，Apache-2.0。
- 怎么用: 玩家视角里自然会有转头离开、再回看。看不见的那段时间，由 6 个固定辅助相机加另一名玩家的视角提供 **out-of-view GT**。结合逐帧 pose 和 FOV，可以直接筛出"看着 A → 转走 → A 被改动 → 回看 A"的片段。build/mine 模式提供持久变化。这是我这一范围里最贴合"活的世界"的现成数据。
- 缺点: 单集短（交互集多为约 13 s）；bot 行为是脚本化的，地形较单一；Minecraft 画风离真实视频远；辅助相机是随机放的，不一定拍到改动点，需要用 pose/FOV 过滤。
- Demo: `demos/OverSeer_Minecraft/demo1_build_ep43_static_aux1_cam.mp4` — build 模式第 43 集，固定 Aux1 相机拍到两个 bot 立起石柱、放木板/水/岩浆，结构逐渐成形并一直保留，13.2 s，1280×720@20fps；`demos/OverSeer_Minecraft/demo2_build_ep43_player_Alpha_pov.mp4` — 同一集玩家 Alpha 的第一人称（视角频繁转动），13.2 s，1280×720@20fps。
- 推荐度: ★★★★★

### DROID (RSS 2024)
- 链接: https://droid-dataset.github.io/ ｜ https://arxiv.org/abs/2403.12945
- 状态变化: 真实家庭和办公室里开关抽屉、柜门、微波炉，把东西放进抽屉或柜子，倒东西、叠衣服等。改动之后一直保持。
- 规模: 约 76k 条成功轨迹、约 350 h，564 个场景，86 种任务（raw 1.0.1 还含 failure 集，LeRobot 版共 95,658 集）。raw MP4 为 1280×720，采集频率 15 Hz。
- 相机: 2 个外部固定 ZED 2（每集位置不同，metadata 给外参）+ 1 个腕部 ZED Mini（跟着手臂动），三路同步，另有双目。
- 获取: 公共 GCS 直接下载。raw 每集在 `gs://gresearch/robotics/droid_raw/1.0.1/<lab>/success/<date>/<ep>/recordings/MP4/<serial>.mp4`，单文件几 MB 到几十 MB，用 https://storage.googleapis.com/gresearch/... 就能拿。RLDS 版 1.87 TB（320×180），raw 非双目 HD 约 5.6 TB，含双目 8.7 TB。license CC-BY 4.0。
- 怎么用: 腕部相机本身就会离开桌面再回来，天然构成 look-away / look-back；同一时段两台外部固定相机提供 **out-of-view GT**。也可以在外部相机画面上裁虚拟窗口来做平移。用 `aggregated-annotations-030724.json` 里的语言标注（"open the drawer then put …"），可以快速筛出有持久变化的集。
- 缺点: 单集只有几十秒；外部相机经常被机械臂挡住；raw 版约 20% 的集还没上传（官方 known issue）；mp4 容器标的是 60 fps，实际 15 Hz，需要重设时间戳。
- Demo: `demos/DROID/demo1_ext2_static_open_drawer_place_straw.mp4` — IRIS 实验室一集（"Open the second drawer from the right then put the left straw in the drawer"），外部固定相机 ext2：机械臂拉开抽屉，把吸管放进去，抽屉保持打开，31.2 s，1280×720@15fps（已按 15 Hz 重设时间戳）；`demos/DROID/demo2_wrist_same_episode.mp4` — 同一集的腕部相机，31.2 s，1280×720@15fps。
- 推荐度: ★★★★★

### Solaris multiplayer Minecraft (NeurIPS 2026)
- 链接: https://solaris-wm.github.io ｜ https://arxiv.org/abs/2602.22208 （训练集: https://huggingface.co/datasets/nyu-visionx/solaris-training-dataset ；评测集: https://huggingface.co/datasets/nyu-visionx/solaris-eval-datasets ）
- 状态变化: 两个 bot 盖房子/墙/塔/桥、挖矿、放方块、PvP/PvE。评测集 `structureEval` 是一人搭结构、另一人在旁边看。
- 规模: 训练集 9,240 集，每个玩家 6.32M 帧（合计 12.64M），每集 128–512 帧（6.4–25.6 s），1280×720，20 fps。评测集 5.84 GB，分 7 类：bothLookAway、oneLooksAway、rotation、structure、translation、turnToLook、turnToLookOpposite。
- 相机: 两个玩家的第一人称视角同步，每帧带 pose 和 VPT 兼容的动作。
- 获取: HF 直接下载。训练集是 318 个约 1 GB 的 tar 分片，共 332 GB；评测集直接是 mp4。Apache-2.0。采集引擎 SolarisEngine 也开源了，可以自己再采。
- 怎么用: `oneLooksAwayEval` / `bothLookAwayEval` 就是官方现成的"看走再看回"测试；这段时间里另一名玩家的视角提供 **out-of-view GT**。`structureEval` 提供"看着别人盖东西"的持久变化。需要更多场景时可以用 SolarisEngine 定制采集。
- 缺点: 只有两路玩家视角，没有固定相机（OverSeer 在它基础上加了 6 路）；单集短；地形简单；论文自己也承认合成数据和真实分布有差距。
- Demo: `demos/Solaris_Minecraft/demo1_structureEval_observer_Alpha_watches_pillar_built.mp4` — Alpha 看着 Bravo 在草地上立起一根石柱，Bravo 走开后柱子还在，18.35 s，1280×720@20fps；`demos/Solaris_Minecraft/demo2_structureEval_builder_Bravo_same_episode.mp4` — 同一集搭建者 Bravo 的视角，18.35 s，1280×720@20fps。
- 推荐度: ★★★★☆

### BEHAVIOR-1K / BEHAVIOR Challenge 2025 demos (CoRL 2022；2025 Challenge)
- 链接: https://behavior.stanford.edu/ ｜ https://arxiv.org/abs/2403.09227 （数据: https://huggingface.co/datasets/behavior-1k/2025-challenge-demos ；另有 2026-challenge-demos 和 2025-challenge-rawdata 仓库）
- 状态变化: 50 个家务任务，物体位置、柜门、电器开关的状态都会持久改变。例如把客厅的汽水罐扔进垃圾桶；把南瓜和蜡烛收进柜子并关上柜门；把披萨放进冰箱；打开收音机；装罐头。
- 规模: 10,000 集（每个任务 200 集），1,103 h（119M 帧 @30 fps），单集中位约 6.2 min。机器人是 R1Pro 双臂移动平台。HF 版 1.95 TB（含 depth/seg 视频；头部 RGB 视频每集约 4–13 MB）。
- 相机: 头部相机（跟着机器人移动和转头，720×720）+ 左右腕部相机（480×480），RGB、深度、实例分割同步。仿真器是 OmniGibson，可以回放重渲染。
- 获取: HF 直接下载（逐集 mp4，HEVC 编码），HF 标注 MIT。
- 怎么用: 机器人在房间之间来回，头部相机自然会离开一个区域再回来。完整仿真状态是已知的（rawdata 仓库每集有一个 HDF5，可在 OmniGibson 回放，我没亲测），所以离开的那段时间可以从同一位姿重渲染出 **GT**。skill 标注（move to / pick up …）带帧区间，方便定位 look-away 段。
- 缺点: 重渲染需要 Isaac Sim/OmniGibson，很重而且要 GPU；视频是 HEVC；头部运动大；场景有限（BEHAVIOR-1K 共 50 个可交互场景）。
- Demo: `demos/BEHAVIOR-1K/demo1_head_cam_soda_cans_into_trash.mp4` — task-0001 picking_up_trash 第 10020 集的 44–104 s，头部相机：机器人拎着垃圾桶把客厅里的汽水罐一个个放进去，最后放下桶、转身离开时还能回看到桶，60 s，720×720@30fps（HEVC 转成 H.264）。
- 推荐度: ★★★★☆

### CALVIN (RA-L 2022)
- 链接: http://calvin.cs.uni-freiburg.de/ ｜ https://arxiv.org/abs/2112.03227
- 状态变化: 滑门左右推、抽屉开合、按钮控制绿色 LED、开关控制灯泡、3 个方块被推/抓/放进抽屉。每个状态都保持到下次被操作为止。
- 规模: 4 个环境（A/B/C/D）的连续遥操作 play 数据，总时长未确认。各 split 大小：D→D 166 GB、ABC→D 517 GB、ABCD→D 656 GB、debug 1.3 GB（debug 训练段是连续的 2,771 帧）。30 Hz。静态相机 RGB-D 200×200，夹爪相机 RGB-D 84×84，另有触觉。
- 相机: 一个固定机位（静态相机）+ 一个夹爪腕部相机。PyBullet 仿真，可以任意渲染。
- 获取: 直接下载（Freiburg 服务器，http 可用、https 被拒，zip 支持 Range），MIT。
- 怎么用: 每帧的 `scene_obs`（24 维：滑门/抽屉/按钮/开关/灯泡/LED 状态 + 3 个方块的 6DoF）就是完整的世界状态 **GT**。可以在静态相机上裁虚拟窗口，也可以利用夹爪相机自然转开的时刻，还可以在 PyBullet 里按状态重渲染任意 look-away 轨迹。真实世界的同类数据是 TACO-play。
- 缺点: 分辨率很低（200×200 / 84×84）；只有一张桌子的场景；需要自己把 npz 帧拼成视频；服务器较慢。
- Demo: `demos/CALVIN/demo1_static_cam_drawer_slider_light_blocks.mp4` — debug 集里连续 1,800 帧 play（由 npz 帧直接编码）：开灯/关灯、推滑门、拉开抽屉把粉色方块放进去、按按钮点亮绿灯，60 s，200×200@30fps；`demos/CALVIN/demo2_gripper_cam_same_window.mp4` — 同一时间窗的夹爪相机，60 s，84×84@30fps。
- 推荐度: ★★★★☆

### WorldMem Minecraft data (NeurIPS 2025)
- 链接: https://xizaoqu.github.io/worldmem/ ｜ https://arxiv.org/abs/2504.12369 （数据: https://huggingface.co/datasets/zeqixiao/worldmem_minecraft_dataset ）
- 状态变化: `place_item` 子集里 agent 放下南瓜灯、干草块、花等方块，转身走开再回来时方块还在；`sunflower_rain` 子集有雨天。
- 规模: 12,307 段 mp4（各配一个 npz），共 451.5 GB。样例为 640×360、10 fps、每段 1,502 帧（150 s）。训练集按 biome（desert/plains/savanna/ice_plains/sunflower）、是否带上下看（w_updown）、是否 place_item 分成 60 个文件夹，另有 validation 和 test。
- 相机: 第一人称；npz 每帧给 pose（x, y, z, pitch, yaw）和 8 维动作。
- 获取: HF 直接下载（每个 mp4 约 20–55 MB），共 451.5 GB。HF 页没有标 license；GitHub 仓库的 license 显示为 Other（自定义）。
- 怎么用: 用 pose 找"同一位置、同一朝向的重访"（WorldMem 论文就是靠 pose 和时间戳检索记忆的），构造 look-away / look-back 对；`place_item` 提供持久变化。官方开源了基于 MineDojo 的 data_generator，可以再生成，也能按需渲染 GT 视角（要自己跑）。
- 缺点: 动作是随机/脚本的，画面重复度高；变化只有放方块一种；没有外部相机，看不见的那段时间没有现成 GT 视频，只能靠重新生成。
- Demo: `demos/WorldMem_Minecraft/demo1_place_blocks_revisit.mp4` — `training/place_item_0/000000` 的 90–150 s：雪原上已经放好的南瓜灯、干草块和花，在 agent 转身走开再回看时都还在原位，59.5 s，640×360@10fps。
- 推荐度: ★★★★☆

### OpenAI VPT contractor data + BASALT 2022 (NeurIPS 2022)
- 链接: https://github.com/openai/Video-Pre-Training ｜ https://arxiv.org/abs/2206.11795
- 状态变化: 真人玩生存模式：砍树、挖矿、从零盖房子。8.x 任务要求"10–15 分钟盖一座房子，大约一个游戏日加一点夜晚"。BASALT 有造瀑布、建动物围栏、盖村庄房屋。过程中有昼夜交替。
- 规模: 索引里各版本的段数：6.x 71,868 / 7.x 17,886 / 8.x 5,096 / 9.x 8,698 / 10.x 5,661。每段 ≤5 min，同一 session 的多段是连续的。BASALT 4 个任务共 13,928 段（每个任务约 150 GB）。640×360，20 fps。论文和博客称 contractor 数据约 2,000 h。
- 相机: 第一人称；jsonl 每 tick 有 xpos/ypos/zpos/yaw/pitch、键鼠动作和物品栏。
- 获取: 直接下载（Azure blob 公开 URL `<basedir>/<relpath>.mp4` / `.jsonl`）。总大小未确认（每段 5 min 约 170 MB）。代码仓库是 MIT，数据 license 没有单独说明。
- 怎么用: 把同一 session 的连续段拼起来，就是 20 分钟级的长视频：房子从无到有、天渐渐黑。用 jsonl 位姿可以找"看着房子 → 转开 → 回看"的片段。没有 out-of-view GT（不能重渲染），适合当真人分布的训练数据或做定性评测。
- 缺点: 不能重渲染（README 说每段附带 checkpoint save，但公开索引只列了 mp4/jsonl/options，save 能不能下载未确认）；画面里有 GUI 和合成台；部分段缺失；镜头抖动大。
- Demo: `demos/VPT_Minecraft/demo1_house_walls_built_day.mp4` — 8.1 版本某个 session 第 2 段的 100–159 s：白天砍完树后在空地上铺木板、立墙，房子雏形出现，59 s，640×360@20fps；`demos/VPT_Minecraft/demo2_house_roof_done_night.mp4` — 同一 session 第 3 段的 130–189 s：天黑后补完屋檐，退后看到完整的房子，59 s，640×360@20fps。
- 推荐度: ★★★★☆

### RH20T (ICRA 2024)
- 链接: https://rh20t.github.io/ ｜ https://arxiv.org/abs/2307.00595
- 状态变化: 147 个任务的真实接触式操作（48 个来自 RLBench、29 个来自 MetaWorld、70 个自定义），比如按按钮、抽纸巾、开抽屉、倒水，结果都留在桌面上。
- 规模: 110k+ 条机器人序列，每条配一段人类示范视频；7 种机器人配置。原始 RGB 和深度都是 1280×720@10Hz，原始数据约 40 TB；另有 640×360 和 320×180 的压缩版（320×180 RGB 约 93 GB）。
- 相机: 每个平台 8–10 个已标定的固定全局 RGB-D 相机（多视角同步）+ 1–2 个腕部相机。
- 获取: 官网给出按 cfg 和模态分包的 Google Drive / 百度云链接。HF 上有作者上传的 320×180 版（tonyfanggalaxies/RH20T，tar.gz），还有社区 LeRobot 版。license：scene 1–5 为 CC BY-SA 4.0，scene 6–10 为 CC BY-NC 4.0。
- 怎么用: 8–10 台固定相机同步拍摄。任选一台当"当前视角"，切到别的机位或裁虚拟窗口就是 look-away，其余机位提供 **out-of-view GT**。外参都已标定。
- 缺点: 单集短（约 30–60 s）；都是桌面场景，背景重复；原始分辨率版本体量巨大；部分集缺少某些相机（社区版里有整段黑帧）；官网要求不要传播含人脸或声音的内容。
- Demo: `demos/RH20T/demo1_static_cam_A_pull_tissue_out.mp4` — 固定相机 A（俯视）：机械臂从纸巾盒里抽出纸巾放到桌上，59.7 s，640×360@10fps（来自 Voxel51 社区 LeRobot 子集 cfg1，原始为 1280×720）；`demos/RH20T/demo2_static_cam_B_same_episode.mp4` — 同一集另一台固定相机 B（侧视），时间同步，59.7 s，640×360@10fps。
- 推荐度: ★★★★☆

### NVIDIA PhysicalAI-SmartSpaces (AI City Challenge 2024–2026)
- 链接: https://huggingface.co/datasets/nvidia/PhysicalAI-SmartSpaces ｜ https://www.aicitychallenge.org/ （没有单独论文）
- 状态变化: 仓库、医院、零售店、实验室里的人、叉车、托盘车、AMR 一直在走动，NPC 离开一台相机的视野后会进入另一台。物体级的持久变化很少。
- 规模: 280+ h 视频，近 1,800 台相机，1080p@30fps，分 2024/2025/2026 三个版本，每台相机 5 min。
- 相机: 多台固定监控机位，时间同步，带内外参标定；有 3D GT（3D 框、世界坐标、跨相机一致的 ID）和深度图。
- 获取: HF 直接下载（每台相机一个 mp4，约 150–260 MB）。总大小未确认（深度图 HDF5 非常大）。CC-BY 4.0。
- 怎么用: 在一台相机上裁虚拟窗口，或者在相机之间切换。人和车离开视野后的真实轨迹，由其它相机画面和 3D GT 给出，正好用来评测"看不见时 NPC 是否继续运动"。
- 缺点: 是合成数据（Omniverse + Cosmos Transfer），场景偏工业；主要是人车移动，物体状态变化少；文件大。
- Demo: `demos/PhysicalAI-SmartSpaces/demo1_static_cam09_workers_AMR_warehouse.mp4` — 2025 val Warehouse_015 的 Camera_09，220–279 s：工人走进走出画面，AMR 从旁驶过，59 s，1920×1080@30fps。
- 推荐度: ★★★☆☆

### RoboCasa / RoboCasa365 (RSS 2024 / ICLR 2026)
- 链接: https://robocasa.ai/ ｜ https://arxiv.org/abs/2406.02523 （HF LeRobot 镜像示例: https://huggingface.co/datasets/ember-lab-berkeley/robocasa365-target-atomic ）
- 状态变化: 厨房里开关柜门、抽屉、微波炉，开水龙头和灶台，把东西放进锅/柜子/水槽，盖盖子等。
- 规模: RoboCasa365 有 2,500 个厨房场景、365 个任务（65 atomic + 300 composite）、600+ h 人类示范和 1,600+ h 自动生成的示范。HF LeRobot v3 镜像里 target-atomic 为 9,126 集 / 31 h，pretrain-mg 为 536,030 集 / 1,615 h，都是 3 路 256×256@20fps。
- 相机: agentview_left / agentview_right（相对机器人底座固定的第三人称）+ eye_in_hand。MuJoCo/robosuite 仿真，可以任意渲染。
- 获取: 官方脚本下载（见 robocasa 文档）。HF 上 ember-lab-berkeley 的 LeRobot v3 镜像标注 MIT，同一相机的多集拼成一个大 mp4。总量是 TB 级（具体未确认）。
- 怎么用: 在 robosuite 里回放保存的仿真状态，加任意固定相机或转头轨迹，就能直接得到 look-away 期间的 **GT**。现成视频里三路相机同步，可以互相补充。
- 缺点: 现成视频分辨率低（256×256），单集短（约 20 s）；自己渲染需要搭 robosuite/MuJoCo 环境；HF 镜像要靠场景切换检测来切分集。
- Demo: `demos/RoboCasa/demo1_agentview_left_place_lid_on_blender_256px.mp4` — target-atomic（人类遥操作）中的一集：Panda 机械臂抓起红色盖子盖到搅拌机上，18 s，256×256@20fps（从 HF 镜像的拼接视频按场景切换切出）。
- 推荐度: ★★★☆☆

### AI2-THOR / ALFRED（含 ProcTHOR）(CVPR 2020)
- 链接: https://askforalfred.com/ ｜ https://arxiv.org/abs/1912.01734 （模拟器: https://ai2thor.allenai.org/ ；https://procthor.allenai.org/ ）
- 状态变化: 物体被拿起移走，放进冰箱或微波炉，被切片、加热、清洗，开关灯等（AI2-THOR 支持 open / toggle / slice / cook / clean 等状态）。
- 规模: ALFRED 有 8k+ 条专家示范，每条至少 3 条语言标注。Full 包约 109 GB（7z，含原始图像、PDDL 状态、视频和 ResNet 特征）；Lite 只有 35 MB（只有 JSON，图像要用脚本重新渲染）。
- 相机: 现成数据只有第一人称；AI2-THOR 可以加第三人称或任意相机重新渲染。
- 获取: 公共 S3 直接下载（7z 格式，没法单独抽取某个文件）。ALFRED 代码 MIT，AI2-THOR 为 Apache-2.0。
- 怎么用: 用 `traj_data.json` 在 AI2-THOR 里回放动作序列，额外放一台固定相机或改写相机朝向，就能得到 look-away 期间的 **GT**；PDDL 状态给出完整世界状态。ProcTHOR-10K 房屋可以把场景扩到上万个。
- 缺点: 现成视频只有第一人称，渲染风格偏卡通；要自己跑 Unity 渲染。
- Demo: 无。官方只有 7z 大包和一个 YouTube 概览视频（有讲解叠加，不算 raw），所以没下载。
- 推荐度: ★★★☆☆

### Bench2Drive (NeurIPS 2024 D&B)
- 链接: https://github.com/Thinklab-SJTU/Bench2Drive ｜ https://arxiv.org/abs/2406.03877
- 状态变化: CARLA 里的事故现场、施工区、行人横穿、车辆切入等交互场景；NPC 车辆和行人持续运动；天气按 clip 固定。
- 规模: 共 13,638 个 clip、2M 帧，覆盖 44 种场景、23 种天气、12 个 Town。Mini 10 个 clip（4 GB），Base 1,000 个（400 GB），Full 13,638 个（4 TB）。每个 clip 约 20 s，10 Hz。传感器包括 6 路环视 RGB（1600×900）、俯视 BEV 相机、depth/语义/实例、LiDAR/雷达和 3D 标注。
- 相机: 车载 6 路环视同步 + 俯视相机；仿真数据。
- 获取: HF 直接下载（每个 clip 一个 tar.gz，约 150–490 MB）。README 写的是 CC-BY-NC-ND，而 HF 页面标的是 apache-2.0，以 README 为准。
- 怎么用: 前视看到事故或行人 → 切到侧/后视（相当于转头）→ 再切回；其它相机和 BEV 就是 **out-of-view GT**。clip 由 Think2Drive 专家采集，NPC 交通是"活的"。
- 缺点: 自车一直在前进，很难真正"回到同一地点"；物体级持久变化有限；license 限制较多。
- Demo: `demos/Bench2Drive_CARLA/demo1_front_cam_pass_accident_fog.mp4` — AccidentTwoWays_Town12_Route1105_Weather13 的前视相机：雾天街道上自车驶过停着警车的事故点，20.5 s，1600×900@10fps（由 jpg 帧编码）；`demos/Bench2Drive_CARLA/demo2_back_cam_same_clip.mp4` — 同一 clip 的后视相机，20.5 s，1600×900@10fps。
- 推荐度: ★★★☆☆

### MOTSynth (ICCV 2021)
- 链接: https://aimagelab.ing.unimore.it/imagelab/page.asp?IdPage=42 ｜ https://arxiv.org/abs/2108.09518 （下载页: https://motchallenge.net/data/MOTSynth-MOT-CVPR22/ ）
- 状态变化: GTA V 城市里的大量行人走动、聚集、离开；不同序列之间的天气和光照不同（未逐一核对）。
- 规模: 764 段 1080p 视频，每段 1,800 帧（90 s）@20 fps。MOTChallenge 的表格里逐段标了 static 还是 moving。附 3D pose、实例分割和深度标注。
- 相机: 大多是固定机位，部分序列是移动相机；单视角。
- 获取: MOTChallenge 直接下载 MOTSynth_1/2/3.zip（我只查了 MOTSynth_1，66.08 GB）。zip 支持 Range，可以单独抽取某个 mp4。license 未确认（GTA V 衍生数据，建议按非商用处理）。
- 怎么用: 选 static 序列，在 1080p 画面上裁一个虚拟相机窗口做 pan-away / pan-back，窗口外的画面就是 **out-of-view GT**；3D 轨迹 GT 可以用来评估"离开视野的行人是否按正确轨迹继续走"。
- 缺点: 只有行人运动，几乎没有持久的物体状态变化；单视角；GTA 画风；90 s 较短。
- Demo: `demos/MOTSynth_GTA/demo1_static_cam_plaza_pedestrians_1080p.mp4` — MOTSynth-007（static）：广场上行人来回穿行，59 s，1920×1080@20fps（从 MOTSynth_1.zip 远程抽取单个成员）。
- 推荐度: ★★★☆☆

### Language-Table (RA-L 2023)
- 链接: https://interactive-language.github.io/ ｜ https://arxiv.org/abs/2210.06407 （数据说明: https://github.com/google-research/language-table ）
- 状态变化: 机械臂在木板桌面上推彩色积木（排成线、三角形、分组），积木位置持久改变。
- 规模: 真实数据 442,226 集（RLDS 429 GB）；仿真 language_table_sim 181,020 集（116 GB），另有多个 oracle 仿真子集（每个 20 万集）。640×360，LeRobot 镜像为 10 fps。单集很短：中位 12 帧（约 1.2 s），最长 63 帧。
- 相机: 单个固定机位，斜俯视整张桌面。
- 获取: 公共 GCS（`gs://gresearch/robotics/language_table*`）；HF 有社区 LeRobot 镜像（IPEC-COMMUNITY/language_table_lerobot，逐集 AV1 mp4）。代码 Apache-2.0，数据 license 未确认。
- 怎么用: 在固定画面上裁虚拟窗口，离开积木区再回来，窗口外就是 **GT**。仿真版（PyBullet）可以重渲染任意视角，并带积木位姿 GT。
- 缺点: 集太短（RLDS 里是 hindsight 重标注后的切片，不是连续长视频）；场景单一；动作只有推。
- Demo: `demos/Language-Table/demo1_real_static_cam_blocks_rearranged.mp4` — 真实数据第 192428 集（"make a triangle out of red blocks and the blue triangle"）：机械臂把积木推成三角形，5.8 s，640×360@10fps。
- 推荐度: ★★★☆☆

### BridgeData V2 (CoRL 2023)
- 链接: https://rail-berkeley.github.io/bridgedata/ ｜ https://arxiv.org/abs/2308.12952
- 状态变化: 玩具厨房里开关微波炉、柜门、抽屉，把东西放进锅或水槽，叠布等。
- 规模: 60,096 条轨迹（50,365 条遥操作 + 9,731 条脚本），24 个环境，13 种技能。640×480@5Hz，平均 38 步（约 8 s）。
- 相机: 1 个固定 over-the-shoulder 主相机 + 2 个每 50 条轨迹换一次位置的相机 + 部分集有腕部相机，同步。
- 获取: 直接下载（rail.eecs.berkeley.edu：demos_8_17.zip 411 GB、scripted_6_18.zip 30 GB，另有 tfds/ RLDS）；HF 有社区 LeRobot 镜像（256×256）。CC BY 4.0。
- 怎么用: 在固定主相机上裁虚拟窗口；多相机的集可以用另一机位当 **out-of-view GT**。它也是 Open X-Embodiment 的核心子集。
- 缺点: 单集太短；玩具场景；分辨率中等；很多集只有一路相机。
- Demo: `demos/BridgeData_V2/demo1_fixed_cam_open_microwave_256px.mp4` — 第 10612 集 "open microwave"：机械臂拉开玩具微波炉门，门保持打开，12.4 s，256×256@5fps（来自 HF 社区 LeRobot 镜像，已降采样；原始为 640×480）。
- 推荐度: ★★★☆☆

### SHIFT (CVPR 2022)
- 链接: https://www.vis.xyz/shift （2026-12 无法访问）｜ https://arxiv.org/abs/2206.08367 （devkit: https://github.com/SysCV/shift-dev ）
- 状态变化: CARLA 驾驶中，天气（云量、雨、雾）和时间（白天到黄昏到夜晚）在同一序列内连续变化（continuous 子集分 1x/10x/100x），车流和人流密度也在变。
- 规模: discrete 和 continuous 两套；视角有 front / left_45 / left_90 / right_45 / right_90 / left_stereo，外加 LiDAR；图像有 1 fps 和 10 fps 视频两种帧率；总帧数未确认。
- 相机: 车载 5 个方向 + 双目，同步；仿真数据。
- 获取: 官方直链服务器 dl.cv.ethz.ch 现在 NXDOMAIN，项目页也打不开（devkit issue #79/#80，2026-11），暂时拿不到；也没找到 HF 镜像。license 未确认。
- 怎么用: front 视角看着路口 → 切到 left_90/right_90（look-away）→ 切回 front，其它视角就是 GT；continuous 序列提供真正的"世界随时间变化"（天黑、下雨）。
- 缺点: 目前无法下载；车一直往前开，"回看同一地点"只能靠多视角，不能靠转头。
- Demo: 无（下载服务器失效，没找到镜像）。
- 推荐度: ★★☆☆☆（如果恢复下载，可以升到 ★★★★）

### GF-Minecraft / GameFactory (ICCV 2025)
- 链接: https://yujiwen.github.io/gamefactory ｜ https://arxiv.org/abs/2501.08325 （数据: https://huggingface.co/datasets/KlingTeam/GameFactory-Dataset ）
- 状态变化: 动作只有移动、跳跃、冲刺、潜行和转视角，不挖也不放方块。变化只来自天气（雨/雷）、时间（以日出/日落/午夜开局，片内光照渐变）和动物走动。
- 规模: 70 h，2,000+ 段，每段 2,000 帧，640×360，样例为 16 fps。3 种 biome × 3 种天气 × 6 个时段。data_2003 含鼠标动作，data_269 只有键盘。共约 138 GB（分卷 zip）。
- 相机: 第一人称，每帧给 pos/yaw/pitch 和动作。
- 获取: HF 直接下载。大文件是分卷 zip；sample-10.zip（526 MB）可以远程单独抽取成员。HF 没有标 license。
- 怎么用: 随机的 yaw 旋转天然会产生转走再转回，适合训练相机控制，以及光照/天气随时间变化时的回看一致性。没有方块级持久变化，也没有 out-of-view GT。
- 缺点: 动作随机，画面抖；没有交互；除了 sample 之外，要拼好分卷再整包解压。
- Demo: `demos/GF-Minecraft/demo1_rain_sunrise_random_walk.mp4` — sample-10 里的 seed_187（plains，雨，日出），20–79 s：随机走动、转视角，天空逐渐变亮，59 s，640×360@16fps。
- 推荐度: ★★☆☆☆

### 1X World Model Challenge raw data (1X Challenge 2024–2025)
- 链接: https://github.com/1x-technologies/1xgpt ｜ https://huggingface.co/datasets/1x-technologies/world_model_raw_data （没有论文）
- 状态变化: EVE 人形机器人在办公室里把物品放进收纳盒、装箱、叠布、玩桌面棋类，另有少量走动导航。
- 规模: v2.0 raw 训练集 100 个分片，共 11,254,161 帧 @30Hz（约 104 h）；验证集 50,300 帧。512×512，附 25 维关节、手爪和速度状态。仓库共 24 GB。
- 相机: 头部第一人称鱼眼，跟着身体和颈部运动。
- 获取: HF 直接下载（每个分片 mp4 约 90 MB），CC BY-NC-SA 4.0。
- 怎么用: 低头、抬头、转身会自然形成短的 look-away；可以用 `segment_idx` 切出连续段。没有 out-of-view GT。
- 缺点: 每个分片是很多段 13–15 s 的独立片段拼起来的，segment 边界处会跳；视角大多盯着桌面；有鱼眼畸变。
- Demo: `demos/1X_WorldModel/demo1_ego_humanoid_put_items_in_bin.mp4` — val shard0 的第 412–853 帧（一个连续 segment）：机器人把桌上物品一个个放进灰色收纳盒，14.7 s，512×512@30fps。
- 推荐度: ★★☆☆☆

## 跨范围线索
- WorldMemBench（世界模型记忆评测）: https://huggingface.co/datasets/rescuerz/WorldMemBench
- WorldMemArena（世界模型记忆评测）: https://huggingface.co/datasets/LCZZZZ/WorldMemArena
- SWAM（把 Solaris 扩展到 4 名玩家的多智能体世界模型论文，是否带数据未核实）: https://arxiv.org/abs/2611.30042

## 没找到/放弃
- Matrix-Game-MC（Skywork）: 论文称有 2.7k h 无标注 + 1k h 带动作标注的 Minecraft 数据，但项目页写着 Dataset "Coming soon"，HF 上也没找到数据仓库。https://matrix-game-homepage.github.io
- MineRL: 帧只有 64×64，我试的 S3 路径（v4/…tar）返回 404，没再追；VPT 和 Solaris 已经覆盖了 Minecraft 真人和 bot 数据。
- MineDojo YouTube（约 73 万段视频）: 只有 YouTube 来源，没有状态 GT，按规则也不下载。
- Virtual KITTI 2: 5 个场景 × 10 种变体，其中 15°/30° 左右偏转相机与 clone 同步，理论上可以做 look-away GT；但 RGB 是单个 7.01 GB 的 tar，超过 3 GB 限制而且没法部分抽取，所以只给链接。CC BY-NC-SA 3.0。https://europe.naverlabs.com/research/computer-vision/proxy-virtual-worlds-vkitti-2/
- JTA（GTA V，512 段 30 s 1080p30）: 下载前要同意一段声明（含"购买 GTA V"），按规则不接受，所以没下。https://github.com/fabbrimatteo/JTA-Dataset
- AgiBot World: Alpha/Beta 在 HF 上是 gated。2026 版（CC BY-NC-SA 4.0）虽然公开，但都是每个约 30 GB 的 tar.gz，没法单集下载；头部相机也会动。https://huggingface.co/datasets/agibot-world/AgiBotWorld2026 ｜ https://arxiv.org/abs/2503.06669
- Open X-Embodiment: 是个大合集（RLDS 在 GCS 上），通过 DROID、Bridge、Language-Table 已经代表了，不单独做卡。https://robotics-transformer-x.github.io/
- TACO-play: 相当于真实世界里的 CALVIN（静态相机 + 夹爪相机，有抽屉、滑门、灯），但 HF 镜像只有 150×200 / 84×84、共 3,242 集，分辨率太低，没做 demo。https://huggingface.co/datasets/IPEC-COMMUNITY/taco_play_lerobot
- LIBERO: 128×128 的 agentview + 腕部相机，单集短，持久变化和 CALVIN/RoboCasa 重叠，放弃。https://huggingface.co/datasets/yifengzhu-hf/LIBERO-datasets
- Habitat 3.0 / VirtualHome / ThreeDWorld: 模拟器本身可以渲染 look-away，但没找到现成的、带持久变化的公开视频数据集，需要自己渲染（未深入核实）；ThreeDWorld 的 Physion 已在本地。
- RoboTwin 2.0 / ManiSkill-HAB / GR00T 仿真数据 / Multiverse（Gran Turismo 多人）/ CS:GO 行为克隆数据: 时间有限，没核实。
