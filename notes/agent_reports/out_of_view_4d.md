# out_of_view_4d：离开视野 / 遮挡 / 重现 / 物体恒存，以及 360°、多视角、4D 数据形态

调研日期 2026-12-08。共 17 张卡片，按推荐度排序。12 个数据集下载了 demo，共 24 个文件、约 159 MB，均已用 ffprobe 核验：每个文件 ≤30 MB、≤60 s，已去掉音轨，没有叠加框/mask/字幕。另外 5 个数据集只给链接：3 个是 YouTube 源（360-1M、Stereo4D）或素材属于其他 agent 的范围（EgoPoints），2 个是 gated 或下载受限（ADT、LVOS）。
Demo 根目录：`/sfs/gpfs/tardis/project/sds-rise/ethan/live_world/demos/`。

### CMU Panoptic Studio (ICCV 2015 / TPAMI 2017)
- 链接: http://domedb.perception.cs.cmu.edu/ （toolbox: https://github.com/CMU-Perceptual-Computing-Lab/panoptic-toolbox） ｜ https://arxiv.org/abs/1612.03153
- 状态变化: 多人社交和操作场景，包括 pizza 聚餐、haggling 交换物品、ultimatum、乐器、toddler 玩耍等。以 160906_pizza1 为例，5 分钟里披萨被吃掉，杯盘被挪动，有人走出某个机位的视野又回来。任何单个机位"看不到"的时段，其余 30 个 HD 机位都同步录下来了。
- 规模: 65 个序列，约 5.5 小时。每个序列有 480 路 VGA（640×480，25fps）、31 路 HD（1920×1080，29.97fps）和 10 台 Kinect v2，附 3D body/hand/face 关键点和标定。pizza1 单路 HD 长 306 s。
- 相机: 多视角同步（穹顶内 500 多个机位，硬件同步，含俯视机位）
- 获取: 直接下载。官方脚本 getData.sh 给的是 HTTP 直链，支持 Range，可以只取单个机位或片段。总量是 TB 级（未确认），pizza1 单路 HD 约 0.86 GB。免费，仅限非商业研究。
- 怎么用: 取一个 HD 机位（或在它上面裁虚拟窗口）当 agent 相机，设计"转开→转回"的轨迹，转回时刻的真实帧就是 GT。转开期间发生了什么，由其余同步机位和 3D 骨架提供，也就是完整的 out-of-view GT。序列长达数分钟，可以构造 30 s 到数分钟的 look-away 间隔。
- 缺点: 背景是单一的室内穹顶。持久状态变化以吃、搬、交换物品为主，幅度中等。只有人体 3D 标注，没有物体级标注。数据量巨大，需要挑机位。
- Demo:
  - `demos/CMU_Panoptic/demo1_pizza1_topcam_start_people_leave_reenter.mp4`：pizza1 俯视机位 hd_00_06 的第 0–45 s，5 人围桌拿披萨、倒饮料，有人走出画面又回来；1920×1080，29.97fps，45 s。
  - `demos/CMU_Panoptic/demo2_pizza1_topcam_4min_later_pizza_eaten.mp4`：同一机位第 255–300 s，约 4 分钟后桌上披萨明显变少，杯盘位置也变了，与 demo1 对比即是持久状态变化；45 s。
- 推荐度: ★★★★★

### 360-1M (NeurIPS 2024)
- 链接: https://mattwallingford.github.io/ODIN/ （元数据: https://huggingface.co/datasets/mwallingford/360-1M） ｜ https://arxiv.org/abs/2412.07770
- 状态变化: 未经筛选的 YouTube 360° 视频，有施工延时、街景、厨房、直播、活动现场等。360° 相机全向都在录，所以虚拟相机"转头不看"的区域其实都有记录。
- 规模: 元数据 1,101,188 条。时长均值 375 s、中位 137 s，按元数据估算合计约 11.5 万小时。分辨率中位数 3840×1920，fps 中位数 30。另有 Filtered_24k 子集。
- 相机: 360°（多为 equirectangular，固定机位和移动机位混杂）
- 获取: HF 只提供元数据 parquet（84 MB，MIT），视频要自己从 YouTube 下载，版权归上传者。HF 上有第三方镜像（chengzhag/360-1M-720P 等），非官方，未使用。
- 怎么用: 先筛出 ego-motion 低（固定 360° 机位）、时长长、有人或物活动的视频。然后渲染透视虚拟相机，转开再转回：转回时刻的 equirect 帧就是 GT，转开期间那片区域的真实画面也在 equirect 里，等于完整的 out-of-view GT。这是规模潜力最大的来源。
- 缺点: 没有任何标注。必须从 YouTube 获取，有 ToS 和版权风险，本次按规定未下载。大量视频是移动机位的 walking tour 或静态展示，过滤成本高。equirect 两极畸变大。
- Demo: 只给链接（YouTube 源，按规定不下载；按元数据标题挑选，内容未逐一观看）：
  - https://www.youtube.com/watch?v=SUChS-Ovk10&t=0s ："2017 CBE Sukkah Construction Timelapse 360"，49 s，3840×1920，固定 360° 机位拍施工延时（持久变化）。
  - https://www.youtube.com/watch?v=w-lZnPfoB2k&t=1800s ："Mobile Kitchen Jan 14"，7069 s（约 2 小时），2560×1440，长时间连续 360° 录制。
- 推荐度: ★★★★☆

### Leader360V (NeurIPS 2025)
- 链接: https://leader360v.github.io/Leader360V_HomePage （HF: https://huggingface.co/datasets/Leader360V/Leader360V） ｜ https://arxiv.org/abs/2506.14271
- 状态变化: 真实 360° 视频，覆盖室内、城市、自然和动态户外，带实例分割和 tracking ID。在固定 360° 机位的场景里，人和物从不同方位进出、互相交互，例如餐厅里服务员送完餐离开，桌上食物随之变化。
- 规模: 论文称 10,180 段（10K+），每段约 10–20 s（均值约 15 s），2048×1024 equirect，198 类。来源包括 360VOTS、PanoVOS、WEB360、360+x、YouTube360 和自采视频（自采为 30fps）。HF 上目前只放了 4 个样例包，共 13 段，约 9.0 GB。
- 相机: 360°（固定 + 移动）
- 获取: HF 直接下载，无 gate，标注为 apache-2.0；但素材含 YouTube 和其他数据集的内容，版权需要留意。完整数据集写的是"后续上传"，时间未确认。
- 怎么用: 从 equirect 渲染透视窗口，选一个有 track ID 的实体，让虚拟相机离开它 N 秒再转回来。GT 就是同一时刻的 equirect 渲染，mask 和 ID 还能自动判断"离开期间这个实体有没有移动或变化"。
- 缺点: 目前只有样例。单段较短（约 15 s）。样例帧率没有公布：帧号连续，但从画面运动看是降采样过的。YouTube 素材的授权不清楚。
- Demo:
  - `demos/Leader360V/demo1_equirect_restaurant_waiter_serves_leaves.mp4`：Sample2/4oOsXvds6bg_clip_0_000，固定 360° 相机放在餐桌边，服务员走来送餐、倒饮料，离开后又回来，桌面状态在变；原 2048×1024 缩到 1920×960，245 帧按 6fps 组装（原帧率未公布），40.8 s。
  - `demos/Leader360V/demo2_equirect_raft_crosses_360_seam.mp4`：4JvgCydp5Sc_clip_1_000，急流中的橡皮艇从相机前漂走，越过 equirect 的左右接缝，从另一侧出现；148 帧，24.7 s。
- 推荐度: ★★★★☆

### IntPhys 2 (arXiv 2025, Meta FAIR)
- 链接: https://github.com/facebookresearch/IntPhys2 （HF: https://huggingface.co/datasets/facebook/IntPhys2） ｜ https://arxiv.org/abs/2506.09849
- 状态变化: UE5 合成，考察四类直觉物理：Permanence、Immutability、Spatio-Temporal Continuity、Solidity。很多场景本身就是"相机移开或被遮挡 → 期间发生事件 → 相机回来"的结构。每个场景有 2 段 possible 和 2 段 impossible，impossible 版本里物体会在看不见时消失或变形。
- 规模: Main 集 253 个场景、1,012 段，分 Easy/Medium/Hard，其中 416 段固定相机、596 段移动相机。另有 Debug 60 段、Held-out 344 段（无标签）。HF 版本单段为 512×512、60fps、约 10.6 s（以下载的样本为准）。
- 相机: 仿真（固定或移动相机）。只提供视频，无法自己重新渲染。
- 获取: HF 直接下载（无 gate），或下载 https://dl.fbaipublicfiles.com/IntPhys2/IntPhys2.zip（1.8 GB）。许可证是 CC BY-NC 4.0，**而且只允许用于评测，明确禁止用于生成式 AI**。
- 怎么用: 不需要自己构造：metadata.csv 中 condition=permanence 且 Camera=Moving 的场景就是现成的 look-away/look-back，possible 和 impossible 成对。可以直接当世界模型的判别式 eval，检验"回看时世界是否被正确保持或演化"，比较模型对 possible 与 impossible 续写的似然或生成结果。
- 缺点: 许可证禁止训练生成模型，只能做 eval。画面是合成的。单段只有约 10 s。Held-out 集没有标签。
- Demo:
  - `demos/IntPhys2/demo1_permanence_box_moving_cam_possible.mp4`：Main 集场景 157 "Box"（permanence，Hard，移动相机）。相机先俯视一个空箱，移到侧面后看不到箱内，此时一个物体落进箱子，相机回到俯视，箱里有物体；512×512，60fps，10.6 s。
  - `demos/IntPhys2/demo2_permanence_box_moving_cam_impossible.mp4`：同一场景的 impossible 版本，回到俯视时箱子是空的。
- 推荐度: ★★★★☆（作为 eval 是 ★★★★★）

### Perception Test (NeurIPS 2023 D&B)
- 链接: https://github.com/google-deepmind/perception_test ｜ https://arxiv.org/abs/2305.13786
- 状态变化: 真人按脚本拍摄，专门考察记忆和物体恒存。典型场景有 cup-games（物体扣在杯下洗牌，最后问藏在哪）、把物体放进或拿出容器、遮挡、计数、用动作改变物体状态等。另有 is_camera_moving 标记。
- 规模: 11.6K 段真实视频，平均约 23 s（论文数字），常见 1920×1080 或 1280×720，约 30fps。共 189,940 个 object track 框（约 1fps 关键帧）。我统计了 valid 集：共 5,900 段，其中 cup-game 292 段、移动相机 858 段。
- 相机: 以固定机位为主，部分为手持移动
- 获取: 直接下载，GCS 上的公开 zip 支持 Range，可以单独抽取某个视频。视频部分 train 26.5 GB、valid 70.2 GB、test 41.8 GB。数据 CC BY 4.0，代码 Apache 2.0。
- 怎么用: cup-game 的 object track 带 is_masked 字段，标出被杯子盖住的关键帧；train/valid 还给了结尾的答案帧，可以直接得到"藏起来的物体后来在哪"的 GT。也可以在静态机位上裁虚拟窗口，移开再移回桌面，回来时刻的真实帧就是 GT。
- 缺点: 单段较短（约 23–35 s），以桌面小场景为主。框只有约 1fps。test 集故意截掉了结尾，以免泄露答案。
- Demo:
  - `demos/PerceptionTest/demo1_cup_game_static_cam_toy_hidden_under_cup.mp4`：valid 集 video_4324，固定相机，玩具被扣进三个杯子之一后洗牌，标注中玩具有 7 个关键帧处于 masked 状态；1920×1080，30fps，35.1 s。
  - `demos/PerceptionTest/demo2_cup_game_moving_cam_toy_hidden.mp4`：valid 集 video_5424，移动相机下的杯子游戏，玩具有 13 个关键帧被遮住；1920×1080，35.0 s。
- 推荐度: ★★★★☆

### Aria Digital Twin (ICCV 2023)
- 链接: https://www.projectaria.com/datasets/adt/ ｜ https://arxiv.org/abs/2306.06362
- 状态变化: 两个真实室内场景里的日常活动，物体被拿起、搬动、放下。每个物体都有逐帧 6DoF 位姿 GT，不管它在不在相机视野里都知道位置。
- 规模: 200 个序列，约 400 分钟。398 个物体，其中 324 个静止、74 个动态。GT 包括物体 6DoF、深度、实例分割、眼动、全身 mocap（部分序列）、设备轨迹和合成渲染。fps 和分辨率官网未写（未确认）。
- 相机: 第一人称（Project Aria 眼镜）加数字孪生，可以合成渲染。同一场景最多两人同时佩戴，各自的录制分别存成子序列，GT 对齐到各自设备的时钟（据官方文档）。
- 获取: gated，需要在官网填邮箱并同意 license 才能下载，本次未申请。总大小未确认。
- 怎么用: 人一转头，物体就离开 ego 视野，但它的 6DoF 轨迹仍然是 GT，可以直接监督"离开期间物体被谁搬到了哪里"。多人序列中另一人的眼镜还能提供真实画面 GT。数字孪生可以渲染任意新视角。
- 缺点: 需要申请。只有两个场景。ego 视频运动剧烈。物体状态变化基本只有位置变化，几乎没有形变或开合。
- Demo: 只给链接 https://www.projectaria.com/datasets/adt/ （gated，需填邮箱并同意协议，按规定未下载）
- 推荐度: ★★★★☆

### PointOdyssey (ICCV 2023)
- 链接: https://pointodyssey.com/ ｜ https://arxiv.org/abs/2307.15055
- 状态变化: Blender 合成的长视频。mocap 驱动的人、动物、机器人在室内外场景中运动并与物体交互，相机轨迹取自真实视频的 SfM。大量点会被遮挡或出画，之后再回来。
- 规模: 104 段，平均约 2,000 帧（摘要数字），960×540。模态包括 RGB、深度、法线、实例 mask、相机内外参，以及带可见性的 2D/3D 点轨迹。
- 相机: 仿真移动相机 + 位姿。数据生成代码公开，可以重新渲染。
- 获取: HF 直接下载（aharley/pointodyssey，MIT）。train 约 134 GB、val 20 GB、test 26.5 GB、sample 3.3 GB，合计 184.6 GB。
- 怎么用: 用相机位姿和深度判断某个实体何时出画、何时回画，据此切出 look-away 段。出画期间的真实位置由 3D 轨迹给出，等于完整的 out-of-view GT。也可以用开源生成器按需渲染"转开再转回"的相机轨迹。
- 缺点: 画风是合成的。持久状态变化少，以运动为主，物体本身不改变状态。单个文件很大。
- Demo:
  - `demos/PointOdyssey/demo1_r4_new_f_robot_leaves_view_moving_cam.mp4`：官方 sample 包里的 r4_new_f.mp4。机器人角色在漂浮的杂物中运动，相机移动，角色多次离开视野又回来；960×540，24fps，35.4 s，为官方渲染、无叠加。
  - `demos/PointOdyssey/demo2_scene_d78_indoor_humans_orbit_cam_first1400f.mp4`：sample/scene_d78_0318_3rd 的前 1400 帧。教室里两个人形角色走动、坐下，有烟雾，相机绕行，人物进出画面；960×540，按 24fps 组装（原渲染帧率未确认），58.3 s。
- 推荐度: ★★★★☆

### LaSOT (CVPR 2019 / IJCV 2021)
- 链接: https://huggingface.co/datasets/l-lt/LaSOT （主页 http://vision.cs.stonybrook.edu/~lasot/） ｜ https://arxiv.org/abs/1809.07845
- 状态变化: 单目标长时跟踪，不涉及状态变化。每帧都有 out_of_view.txt 和 full_occlusion.txt 标签，可以精确知道目标何时出画、何时被完全遮挡、何时回来。
- 规模: 1,400 段（70 类 × 20），超过 350 万帧，平均约 2,500 帧（约 83 s），30fps，常见分辨率 1280×720。扩展集 LaSOT-ext 另有 150 段。我扫描了 7 个类别，140 段中有 23 段（约 16%）含"出画后又重现"，例如 kangaroo-16 共有 345 帧出画。
- 相机: 以手持移动相机为主（YouTube 素材），也有固定机位
- 获取: HF 直接下载，按类别打包成 zip，每个 1–7 GB，可以用 Range 只抽一个序列。共 248 GB。license 未确认（学术用途）。
- 怎么用: 把 out_of_view 段当作天然的"相机转开"区间：输入出画前的片段，评测模型在目标回画时刻的预测，此时有框作 GT。也可以在 1280×720 画面上再裁一层虚拟窗口，把出画区间拉长。
- 缺点: 出画期间没有 GT（不知道目标去了哪里）。只有框，没有 mask、深度或位姿。没有持久状态变化，只适合评测重现与恒存。
- Demo:
  - `demos/LaSOT/demo1_kangaroo16_leaves_frame_twice_returns.mp4`：kangaroo-16 全序列 1548 帧。手持相机跟拍院子里的袋鼠，相机转向门廊时袋鼠出画（官方 OOV 标签为 14.4–20.1 s 和 32.5–36.9 s），之后又重新入画；1280×720，30fps，51.6 s。
  - `demos/LaSOT/demo2_dog3_out_of_view_and_full_occlusion.mp4`：dog-3，狗被大象追赶，10.8–12.0 s 被完全遮挡，31.0–32.4 s 出画；1280×720，30fps，50.4 s。
- 推荐度: ★★★★☆

### MOSEv2 (arXiv 2025；MOSEv1: ICCV 2023)
- 链接: https://mose.video/ （HF: https://huggingface.co/datasets/FudanCVL/MOSEv2） ｜ https://arxiv.org/abs/2508.05630
- 状态变化: 复杂场景下的 VOS。目标频繁消失和重现（disappearance 61.8%，reappearance 50.3%），还有严重遮挡与拥挤、小目标、恶劣天气和夜间、multi-shot 镜头切换。
- 规模: 5,024 段，共 1,570.63 分钟，平均每段 93.2 帧（约 18.8 s）；10,074 个物体、701,976 个 mask、200 类。标注帧率不低于 5fps，部分子集为全帧率。样本帧多为 1920×1080，也有竖屏和 2520×1080。
- 相机: 真实视频，手持和固定混合
- 获取: HF 直接下载，无 gate。train 约 58 GB（3 个分卷 tar.gz），valid 26.7 GB，共 84.8 GB。卡片正文写的是 CC BY-NC-SA 4.0（HF 标签写 cc-by-sa-4.0），仅限非商业使用。
- 怎么用: train 集有全时段 mask，可以自动找出"目标消失至少 k 帧后又重现"的片段，用来构造 look-away/look-back 和 reappearance eval，回来时的 mask 就是 GT。也可以在 1080p 帧上裁虚拟窗口。
- 缺点: 片段短（约 19 s），帧率低（约 5–6fps）。valid/test 只给首帧 mask。没有深度和位姿。素材多为 YouTube 类视频。
- Demo:
  - `demos/MOSEv2/demo1_wolves_feeding_occlusion.mp4`：valid/u8hyweuu，狼群抢食肉块，狼不断从镜头前经过、挡住画面，个体出画又回来，肉块逐渐被吃掉；1920×1080，225 帧按 6fps 组装，37.5 s。
  - `demos/MOSEv2/demo2_zoo_monkeys_leave_reappear.mp4`：valid/kbrcriv6，在动物园手持竖屏拍猴群，一度被路人身体挡住整个镜头，猴子离开又回到画面；1080×1920 缩到 720×1280，208 帧按 6fps 组装，34.7 s。
- 推荐度: ★★★★☆

### TCOW: Tracking through Containers and Occluders (CVPR 2023)
- 链接: https://tcow.cs.columbia.edu/ ｜ https://arxiv.org/abs/2305.03052
- 状态变化: 物体被容器罩住或装入后随容器一起移动（containment），或被遮挡物挡住（occlusion）。标注同时给出目标、遮挡物、容器三种 mask。
- 规模:
  - Kubric Random：合成训练集 3,600 段，另有 val 和 test 各 200 段（按下载文件编号推断）。
  - Kubric Containers：脚本化测试集 27 段，dense 标注。
  - 真实 Rubric 测试集，稀疏关键帧标注：Office 32 段（官网数字，v2 压缩包内实际有 37 个 mp4）、Cup Games 14 段（来自 Perception Test）、DAV/YTB 33 段。Rubric Office 视频为 640×480、30fps，约 8–10 s。
- 相机: 仿真（Kubric，可任意渲染）+ 真实固定/手持
- 获取: 直接下载。Kubric 数据放在 TRI 的公开 S3 上，Rubric 放在 tcow.cs.columbia.edu。体积：Kubric Random 2.45 TB（单个 test zip 就有 153 GB），Containers 7.36 GB，Rubric 合计约 0.5 GB。代码 MIT，数据 license 未写。
- 怎么用: Kubric 生成器是开源的，可以直接写脚本：在相机转开期间把物体放进容器并移动容器，再转回，所有物体位姿都是 GT。真实的 Rubric 可作为小规模 eval，例如问"鸭子还在杯子下面吗"。
- 缺点: 真实测试集很小，标注稀疏。合成训练集体积巨大，画风简单。单段很短。
- Demo:
  - `demos/TCOW/demo1_rubric_duck_under_mug_container_moved.mp4`：Rubric Office 3_mugduck/mugduck4_mugmove，橡皮鸭被倒扣的杯子罩住，杯子连同鸭子一起被推动；640×480，30fps，9.3 s。
  - `demos/TCOW/demo2_rubric_handheld_pan_away_and_back_oof.mp4`：4_home/chips1_oof，手持相机从零食桌转向垃圾桶再转回来（oof 即 out-of-frame，是天然的 look-away/look-back）；640×480，30fps，10.9 s。
- 推荐度: ★★★★☆

### LVOS v2 (arXiv 2024；LVOS v1: ICCV 2023)
- 链接: https://lingyihongfd.github.io/lvos.github.io/ ｜ https://arxiv.org/abs/2404.19326
- 状态变化: 长时 VOS。目标会长时间消失后重现，存在跨时段的相似干扰物，以及真实场景中的外观变化。
- 规模: 720 段，296,401 帧，407,945 个标注，平均 1.14 分钟（约为同类数据集的 5 倍）。图像和标注都是 6fps，分辨率未确认。
- 相机: 真实视频，手持和固定混合
- 获取: Google Drive 或百度网盘（v1 还可以从 Kaggle 下载，需要账号）。valid.zip 11.8 GB，test.zip 11.1 GB，train 大小未确认。标注 CC BY 4.0。
- 怎么用: 用法和 MOSEv2 类似，但片段长得多（约 1 分钟），更适合构造 ≥10 s 的长间隔 look-away/look-back。train 集有全时段 mask，可以自动定位"消失→重现"的区间。
- 缺点: 下载渠道不稳定，本次 Google Drive 对 valid.zip 返回 "Quota exceeded"。帧率只有 6fps。v2 的 test 集 GT 不公开，也没有评测服务器。
- Demo: 只给链接 https://github.com/LingyiHongfd/LVOS （Google Drive 配额超限，没能抽取样片；百度网盘需要账号）
- 推荐度: ★★★☆☆

### Physics-IQ (arXiv 2025, Google DeepMind)
- 链接: https://physics-iq.github.io/ （GitHub: https://github.com/google-deepmind/physics-IQ-benchmark） ｜ https://arxiv.org/abs/2501.09038
- 状态变化: 真实拍摄的物理过程，如倒液体装满杯子、液体溢出、在玻璃上涂颜料、点蜡烛、多米诺骨牌、磁铁等。也有遮挡类场景，比如球滚到盒子后面、球在转动的纸后面。
- 规模: 共 198 个"场景×视角"组合（按文件命名约为 66 个场景 × 3 个视角），每个组合录 2 个 take，共 396 段。原始为 3840×2160、30fps，另有 24/16/8fps 版本。完整视频 8 s，其中 3 s 为条件、5 s 为待预测部分。
- 相机: 3 个同步固定机位（left / center / right）
- 获取: 直接下载，公开 GCS 桶 gs://physics-iq-benchmark，约 25.2 GB，含所有 fps 版本和 mask。数据 CC BY 4.0，代码 Apache 2.0。README 要求不要用测试数据刷榜。
- 怎么用: 用一个视角，或在 4K 画面上裁虚拟窗口，"看别处"一段时间后再转回来，另外两个同步视角提供 out-of-view GT。液位、颜料、倒下的骨牌这类状态变化都是持久的。
- 缺点: 规模小，单段只有 8 s，全是桌面场景。它是公开 benchmark，拿来训练会污染评测。
- Demo:
  - `demos/Physics-IQ/demo1_roll_behind_box_left_view.mp4`：0145 roll-behind-box 左视角 take-1，小球滚到白盒后面被完全挡住；4K 缩到 1920×1080，30fps，8 s。
  - `demos/Physics-IQ/demo2_fill_glass_red_drink_left_view.mp4`：0064 fill-glass-red-drink，红色饮料倒入玻璃杯，液位持续上升；8 s。
- 推荐度: ★★★☆☆

### Neural 3D Video / N3DV (CVPR 2022)
- 链接: https://github.com/facebookresearch/Neural_3D_Video ｜ https://arxiv.org/abs/2103.02597
- 状态变化: 厨房里的持久变化，包括切烤牛肉（整块变成片）、调马天尼（空杯被倒满）、煎牛排、炒菠菜、用喷枪烤三文鱼。
- 规模: 6 个场景：coffee_martini、cook_spinach、cut_roasted_beef、flame_salmon、flame_steak、sear_steak。每个场景有 18–20 路可用视频（原始为 21 台 GoPro），2704×2028，30fps，时长 10 s（flame_salmon 为 40 s），附 poses_bounds.npy。
- 相机: 多视角同步（前向弧形阵列，固定）
- 获取: 直接从 GitHub Release 下载。每个场景一个 zip，约 1.1–1.6 GB，合计约 10.9 GB，支持 Range，可以单独抽某个机位。CC BY-NC 4.0。
- 怎么用: 用一个机位当 agent，其他机位当"转开期间"的 GT。不过阵列是前向的，视角差有限，更适合在单个机位上裁虚拟窗口移开再移回。
- 缺点: 只有 6 个场景、每个 10 s，基本只够做 sanity-check eval。各机位朝向几乎相同。
- Demo:
  - `demos/N3DV/demo1_cut_roasted_beef_cam00.mp4`：cut_roasted_beef cam00，厨师把烤牛肉切成片，旁边有一只小狗；缩到 1440×1080，30fps，10 s。
  - `demos/N3DV/demo2_coffee_martini_pour_cam00.mp4`：coffee_martini cam00，调酒师摇酒后倒入马天尼杯，杯子从空到满；10 s。
- 推荐度: ★★★☆☆

### MultiCamVideo (ReCamMaster, ICCV 2025)
- 链接: https://jianhongbai.github.io/ReCamMaster/ （HF: https://huggingface.co/datasets/KlingTeam/MultiCamVideo-Dataset） ｜ https://arxiv.org/abs/2503.11647
- 状态变化: UE5 渲染，用了 37 个 3D 环境、66 个人物、93 种动画（挥手、跳舞、欢呼等）。10 台同步相机各走不同的轨迹（pan/tilt、平移、弧线、随机、静止），人物经常被相机"转出"画面。但人物动作不会给场景留下持久改变。
- 规模: 13.6K 个动态场景 × 10 台相机，共 136K 段。每段 1280×1280、81 帧、15fps（5.4 s），附逐帧相机外参。焦距有 18/24/35/50 mm 四档。
- 相机: 仿真，多视角同步 + 移动相机 + 位姿
- 获取: HF 直接下载（无 gate，Apache-2.0）。共 16 个分卷，合计 333 GB，是 tar.gz 格式，可以流式只解开前几个场景。
- 怎么用: 同一时刻有 10 条轨迹：选一条"转离人物"的轨迹当输入，另一条一直对着人物的轨迹当 out-of-view GT，外参都已知。也可以把多条轨迹拼成"转开→转回"。
- 缺点: 每段只有 5.4 s。场景里没有持久状态变化，只有人物动画。画风是合成的，画幅为 1:1。
- Demo:
  - `demos/MultiCamVideo/demo1_scene473_cam01_pans_away_subject_exits.mp4`：f35_aperture2.4/scene473 的 cam01，工地场景，人物在做动作，相机平移后人物出画；缩到 1080×1080，15fps，5.4 s。
  - `demos/MultiCamVideo/demo2_scene473_cam05_same_moment_other_traj.mp4`：同一场景同一时刻的 cam05，走另一条轨迹，持续拍到人物。
- 推荐度: ★★★☆☆

### Stereo4D (CVPR 2025)
- 链接: https://stereo4d.github.io/ （代码与数据说明: https://github.com/Stereo4D/stereo4d-code） ｜ https://arxiv.org/abs/2412.09621
- 状态变化: 来自互联网 VR180 立体视频的日常动态，包括人、动物、车辆等。每段都有逐帧相机位姿、由立体视差得到的伪 metric 深度，以及长时 3D 点轨迹。
- 规模: 官网称超过 100K 个 4D 片段。test 划分有 8,162 段，注释共 3.6 TB。每只眼的透视裁剪为 512×512、60° FOV。原始视频的分辨率和 fps 未确认。
- 相机: 移动相机（多为手持 VR180 双目鱼眼）+ 位姿 + 深度
- 获取: 注释放在公开 GCS 桶 gs://stereo4d，是 npz 格式，含 YouTube video_id、时间戳、位姿和轨迹，CC BY 4.0。视频需要自己从 YouTube 获取。
- 怎么用: VR180 有约 180° 的视场，可以在里面裁 60° 的透视窗口转开再转回，180° 以内都有真实记录。物体移出窗口后，3D 轨迹给出它的真实 3D 位置。
- 缺点: 必须从 YouTube 下载，本次按规定未下载。180° 以外没有记录。持久状态变化不多。片段长度未确认。
- Demo: 只给链接（clip 名取自 gs://stereo4d/test，内容未观看）：
  - https://www.youtube.com/watch?v=-3tILwe-KJ0&t=134s （clip -3tILwe-KJ0_134968302）
  - https://www.youtube.com/watch?v=-0OgBspHPQE&t=15s （clip -0OgBspHPQE_15080429）
- 推荐度: ★★★☆☆

### EgoPoints (WACV 2025) + OSNOM (3DV 2025)
- 链接: https://ahmaddarkhalil.github.io/EgoPoints/ ， https://dimadamen.github.io/OSNOM/ ｜ https://arxiv.org/abs/2412.04592 ， https://arxiv.org/abs/2404.05072
- 状态变化: 两者都建立在 EPIC-KITCHENS 上。EgoPoints 标注第一人称视频里的点何时出画、被遮挡、回画（回画需要 ReID）。OSNOM（Out of Sight, Not Out of Mind）做主动物体的 3D 跟踪，要求物体离开视野后仍知道它在哪里，例如锅被放进了柜子。
- 规模:
  - EgoPoints：517 段、4,703 条轨迹，其中 875 条含出画点，593 条需要重识别；另附约 11K 段合成训练集 K-EPIC。
  - OSNOM：在 100 段 EPIC 长视频上评测，使用 EPIC Fields 的位姿和 VISOR 的 mask。物体离开视野 120 s 后，LMK 方法仍能正确定位 57% 的物体。
- 相机: 第一人称（头戴 GoPro）+ SfM 位姿（EPIC Fields）
- 获取: EgoPoints 放在公开 Dropbox 文件夹，整体打包约 89 GB，含 K-EPIC。OSNOM 依赖 EPIC-KITCHENS、EPIC Fields 和 VISOR，EPIC 为 CC BY-NC 4.0。
- 怎么用: 直接当 eval：给出物体出画前的 ego 片段，预测它回画时的位置（EgoPoints 有 out-of-view 和 ReID 指标），或者预测它在 3D 中的位置（OSNOM）。EPIC Fields 的位姿可以用来自动挑出"转头离开→转回"的片段。
- 缺点: 原始视频要从 EPIC-KITCHENS 获取，这部分其他 agent 已经覆盖。ego 运动剧烈。场景只有厨房。
- Demo: 只给链接 https://ahmaddarkhalil.github.io/EgoPoints/ （素材是 EPIC-KITCHENS，属于其他 agent 的范围，本地也有 HD-EPIC，所以没有重复下载）
- 推荐度: ★★★☆☆

### Kubric-4D (GCD: Generative Camera Dolly, ECCV 2024)
- 链接: https://gcd.cs.columbia.edu/ （生成器: https://github.com/google-research/kubric） ｜ https://arxiv.org/abs/2405.14868
- 状态变化: Kubric 场景里，一堆物体被抛下、相互碰撞，最后停在新的位置，即持久的位置变化。16 台同步相机从不同方位拍摄同一时刻。
- 规模: 3,000 个场景（train 2,800 / val 100 / test 100），另有 20 个场景的 tiny 子集。每个场景 16 个视角（4 高 + 12 低），60 帧，576×384，24fps。模态包括 RGB、深度、光流、object coordinates、法线和实例分割。同一页面还提供 ParallelDomain-4D（驾驶场景，19 个机位，50 帧，10fps）。
- 相机: 仿真，多视角同步（固定），生成器可任意渲染
- 获取: 从公开 S3 直接下载。完整数据 7.0 TB，其中 tiny 48 GB、val 239 GB、test 237 GB。license 未写明。
- 怎么用: 用一个视角当 agent，其余 15 个视角当 out-of-view GT。更推荐直接用 Kubric 生成器渲染更长的序列：相机转开再转回，期间物体被移动或装进容器。
- 缺点: 每段只有 2.5 s，画面简单。现成数据体积巨大，但时长很短。
- Demo:
  - `demos/Kubric4D_GCD/demo1_scn02700_view4_objects_thrown_settle.mp4`：tiny 子集 scn02700 的 view 4，物体被抛下、弹跳后静止；576×384，24fps，60 帧，2.5 s。
  - `demos/Kubric4D_GCD/demo2_scn02700_view10_same_moment_other_side.mp4`：同一场景同一时刻的 view 10，从另一侧拍摄。
- 推荐度: ★★★☆☆

## 跨范围线索
- Ego-Exo4D：ego + 多台 exo 同步，带位姿，属于室内日常 agent 的范围。https://ego-exo4d-data.org/
- EgoTracks：基于 Ego4D 的长时第一人称跟踪，目标频繁消失和重现。https://arxiv.org/abs/2301.03213
- HOT3D：ego 手物交互，物体有逐帧 6DoF GT。HF 上的 bop-benchmark/hot3d 没有 gate，但附有 license agreement。https://huggingface.co/datasets/bop-benchmark/hot3d
- ARCTIC：8 个固定视角 + 1 个 ego 同步，关节物体的开合状态有 GT，属于物体状态变化 agent 的范围。https://arctic.is.tue.mpg.de/
- ParaHome：多相机同步拍摄的家居场景，有人体和关节物体的运动 GT。https://jlogkim.github.io/parahome/
- JRDB：机器人搭载的 360° 柱面全景 + 3D 行人跟踪，属于户外/监控 agent 的范围。https://jrdb.erc.monash.edu/
- OmniWorld（ICLR 2026）：多领域 4D 数据，带深度、位姿、光流、前景 mask，包含合成的 OmniWorld-Game，属于世界模型 agent 的范围。https://huggingface.co/datasets/InternRobotics/OmniWorld
- DynamicVerse：约 100K 个 4D 场景、13.6M 帧，带 metric 深度、位姿、mask 和 caption。https://huggingface.co/datasets/kairunwen/DynamicVerse
- Kling Scene-Decoupled Video dataset（CineScene）：合成数据，3,400 个场景，每个场景一张 2048×1024 全景，共 46,816 段视频。https://huggingface.co/datasets/KlingTeam/Scene-Decoupled-Video-dataset
- PanFlow：从 360-1M 筛出约 150k 段运动丰富的 3–10 s 全景片段，带位姿和光流，是否公开未确认。https://arxiv.org/abs/2512.00832

## 没找到/放弃
- SA-V（SAM 2，约 51K 段、643K masklets，CC BY 4.0）：下载前要在 Meta 页面同意条款，没有下载；它在遮挡/重现上的价值与 MOSEv2 重叠。https://ai.meta.com/datasets/segment-anything-video/
- TAO / BURST：motchallenge 上的 TAO 下载页已返回 410（https://taodataset.org/ 仍可访问）。改用 TAO-Amodal 和 LaSOT。
- TAO-Amodal（2,907 段、332k 个 amodal 框，含部分出画的物体）：HF 设了 gate（auto，需要同意条款），没有下载；venue 未确认。https://huggingface.co/datasets/chengyenhsieh/TAO-Amodal
- OVIS（IJCV 2022，25 类、296k mask，遮挡严重）：官方站点 404，数据放在 Google Drive/CodaLab；片段短，已被 MOSEv2 覆盖。https://arxiv.org/abs/2102.01558
- CATER / LA-CATER：合成的 snitch 被包含或遮挡，320×240，画面过于简单；TCOW 和 Kubric 是它的升级版。https://rohitgirdhar.github.io/CATER/ ，https://arxiv.org/abs/2003.10469
- Kubric MOVi-A~F：GCS 上存的是 TFDS/TFRecord 格式，每段只有 24 帧，太短；改用 Kubric-4D 和 TCOW。
- MOVi-MC-AC（2025）：Kubric 6 机位，带被遮挡物体的 amodal content GT，CC BY 4.0，HF 公开。但每个场景只有 24 帧，所以没有做 demo；如果需要"遮挡下的 x-ray GT"可以再回头看。https://huggingface.co/datasets/Amar-S/MOVi-MC-AC
- Dynamic Replica：要在项目页同意 license 才给 links.json（gated）；每段 300 帧，已被 PointOdyssey 覆盖。https://dynamic-stereo.github.io/
- TAPVid-3D：纯评测集，视频要用脚本从 ADT（gated）、DriveTrack、Panoptic 生成。https://tapvid3d.github.io/
- DynPose-100K：从 47,253 个 YouTube 视频切出 100,130 段，平均只有 5.64 s（最长 12 s），太短，不适合 look-away/look-back。元数据在 https://huggingface.co/datasets/nvidia/dynpose-100k
- 360+x（CVPR 2024，2,152 段，含 360°、第三人称和 ego 视频）：HF 设了 gate（需同意分享联系方式），没有下载；部分素材已并入 Leader360V。https://huggingface.co/datasets/quchenyuan/360x_dataset_LR
- PanoVOS（ECCV 2024，150 段，每段约 20 s，YouTube 来源）：规模小，已被 Leader360V 吸收。https://github.com/shilinyan99/PanoVOS
- 360VOTS（290 段全景跟踪/分割）：HF 设了 gate（auto），没有下载。https://huggingface.co/datasets/xuyzshaun/360VOTS
- PanoWan / WEB360：HF 上只有 metadata csv，视频要自己从 YouTube 获取。
- SelfCap（SIGGRAPH Asia 2024；据第三方论文为 3 段 2–10 分钟、22 台 iPhone 4K60 同步）：时长很理想，但需要填 Google 表单申请。https://zju3dv.github.io/longvolcap
- Technicolor 光场视频 / NVIDIA Dynamic Scenes / DyCheck iPhone：要么需要申请，要么序列只有几秒、状态变化少，价值低于 N3DV 和 Panoptic。
- Bonn RGB-D Dynamic：有放置/移走箱子这类持久变化，并带 GT 相机位姿，但官网连接被拒（ECONNREFUSED），无法核实。
- OxUvA / VOT-LT / VideoCube / VastTrack：同属带 absent 标签的长时跟踪，与 LaSOT 重复，没有展开。
