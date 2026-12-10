# indoor_daily：室内/家庭日常活动数据集调研（live world / out-of-sight dynamics）

说明：按推荐度排序。共 15 张卡片，其中 12 个数据集已下载 demo（共 23 个文件，114 MB）。所有 demo 都是 raw 画面：无框、无 mask、无骨架、无字幕，也不是 side-by-side；例外在对应卡片里注明（EgoLife 有烧录时间戳）。demo 路径相对于 `/sfs/gpfs/tardis/project/sds-rise/ethan/live_world/`。

### CASTLE 2024 (ACM MM 2025)
- 链接: https://castle-dataset.github.io/ ｜ https://arxiv.org/abs/2503.17116
- 状态变化: 10 人在同一栋房子里共同生活 4 天的日常，包括做饭、吃饭（厨房岛台上的食物和餐具被摆上、吃掉、收走）、收拾、进出房间、坐下/起身、开会、阅读。房间状态会跨天累积变化（物品摆放、餐桌状态等）。
- 规模: 4 天，10 名参与者，15 路视频流（10 路第一人称 + 5 路固定机位，固定机位为 Kitchen / Living1 / Living2 / Meeting / Reading），600+ 小时 UHD 视频（固定机位实测 3840×2160 @50fps），总计 8.22 TB；另有 IMU、GPS、心率等传感器数据。
- 相机: 固定机位（5 台 4K 广角）+ 第一人称（10 人头戴 4K），多视角时间对齐
- 获取: HF 直接下载（CASTLE-Dataset/CASTLE2024，非 gated）。视频按小时切分，单文件约 10–12 GB，需用 ffmpeg 远程 seek 按段截取，不要整文件下载。总量 8.22 TB，许可 CC BY-NC-SA 4.0；README 另附条款：仅限研究、不得再分发。
- 怎么用: 4K 广角固定机位非常适合裁虚拟相机窗：先把窗口从岛台/餐桌移开，Δt（几分钟到几小时）后再移回，真实的后续帧就是 GT。look-away 期间的演化由同一固定机位完整记录，相当于完整的 out-of-view GT；另外 4 路固定机位和 10 路 ego 可以交叉验证。同一机位跨天对比还能做长时 look-back。
- 缺点: 数据量极大，单文件超过 3 GB，只能流式截取；是否有相机标定/位姿未确认；多人同时活动、画面拥挤，状态变化事件要自己挖掘（可借助 transcript/metadata）；广角畸变明显。
- Demo: `demos/CASTLE_2024/demo1_kitchen_static4k_day1_19h_dinner_prep_t1170s.mp4` — 第 1 天 19 点厨房固定机位：多人在灶台前做晚饭，岛台上的餐盘和食材不断被摆放、移动；60 s，1920×1080（由 3840×2160 缩放），50 fps。`demos/CASTLE_2024/demo2_same_kitchen_cam_38min_later_t3480s_table_state_changed.mp4` — 同一机位 38 分钟后：岛台上已摆满晚餐，人员聚集；60 s，1920×1080，50 fps。两段对比即一次长时 look-back。
- 推荐度: ★★★★★

### EPFL-Smart-Kitchen-30 (NeurIPS 2025 D&B)
- 链接: https://github.com/amathislab/EPFL-Smart-Kitchen （数据：https://zenodo.org/records/15535461 ） ｜ https://arxiv.org/abs/2506.01608
- 状态变化: 完整的做菜 session（4 种菜谱）：开关冰箱和柜门，食材从冰箱/柜子拿到台面，切配，锅具上灶，洗碗后放回沥水架，收拾台面。
- 规模: 29.7 h，16 名被试，49 个完整 session（每个约 30 min）。9 路固定 RGB-D（实测 RGB 1280×720 @30fps）+ HoloLens 2 第一人称。另有 3D 手部/身体姿态、眼动、IMU；动作标注密度 33.78 段/分钟。
- 相机: 多视角同步固定机位（9 台，已标定，提供 world2cam 和内参）+ 第一人称（HoloLens 2，带位姿）
- 获取: 直接下载（Zenodo，开放）。视频是一个 192.75 GB 的 zip，但支持 HTTP range，可以只抽取单个 mp4（单路 exo 约 0.2–0.4 GB，hololens.mp4 约 1.6 GB）；姿态和标注另有 12.65 GB。许可：README 写 CC BY-NC 4.0，Zenodo 元数据写 CC BY 4.0，以 README 为准。
- 怎么用: 在任一固定机位上裁虚拟窗口，从台面或冰箱移开再移回。9 路已标定相机可以生成几何一致的虚拟视角，其他机位可直接作为 out-of-view GT。HoloLens 位姿加 exo 机位可以构造配对：ego 视线离开时，由 exo 记录真实演化。
- 缺点: 只有一个实验室厨房；人脸已打码；仅 16 人；状态变化以烹饪为主（与 cooking 范围有重叠）；大 zip 需要用 range 抽取。
- Demo: `demos/EPFL_Smart_Kitchen_30/demo1_session_start_fridge_open_counter_setup_cam_B0.mp4` — session 开始：被试蹲在打开的冰箱前取食材，然后走到前台面；60 s，1280×720，30 fps。`demos/EPFL_Smart_Kitchen_30/demo2_same_cam_29min_later_session_end_dishes_washed.mp4` — 同一机位约 29 分钟后：冰箱已关，沥水架上是洗好的锅，台面多了一个绿色餐盒；60 s，1280×720，30 fps。
- 推荐度: ★★★★★

### EgoLife (CVPR 2025)
- 链接: https://egolife-ai.github.io/ ｜ https://arxiv.org/abs/2503.03803
- 状态变化: 6 人在同一栋房子里共同生活 7 天：购物回来把食材放进冰箱、布置房间、做饭吃饭、收拾垃圾和餐桌、搬东西、进出房间。一周的时间跨度带来很多持久状态（装饰、物品位置）。
- 规模: 6 人 × 7 天，Aria 第一人称约 266 h。HF 上为 31,826 个 30 s 片段，约 510 GB，1408×1408 @20fps。论文中另有 15 台固定 exo 相机和 2 台 mmWave，但 HF 上没有 exo 视频（是否已发布未确认）。附中文 dense caption（.srt）和 EgoLifeQA。
- 相机: 第一人称 × 6 人同时录制（多视角同步）；exo 固定机位（未公开）
- 获取: HF 直接下载（lmms-lab/EgoLife，非 gated），约 510 GB；HF card 标 MIT（原始 Aria 数据的条款未确认）
- 怎么用: 同一时刻的 6 路第一人称互为 GT：A 的视线离开冰箱或餐桌时，B/C 可能正对着它，能看到真实的 out-of-view 演化。也可以取同一个人隔几分钟或几天回到同一房间的片段做 look-back。caption 可用来检索"放进冰箱""收拾桌子"这类事件。
- 缺点: HF 版画面烧录了时间戳和人名文字，并做了人脸模糊，不是完全 raw；鱼眼圆形画面；HF 版没有相机位姿；exo 视频暂时拿不到；caption 是中文。
- Demo: `demos/EgoLife/demo1_A1_JAKE_groceries_unpacked_table_fridge_DAY1_1912.mp4` — DAY1 19:12，JAKE 从冰箱取菜，餐桌上铺满刚买的食材，其他人在整理；60 s，1080×1080（由 1408² 缩放），20 fps；含烧录的时间戳/人名叠字。`demos/EgoLife/demo2_A2_ALICE_same_minute_meat_into_fridge_DAY1_1912.mp4` — 同一分钟的 ALICE 视角：把肉类放进冰箱，冰箱内容改变；60 s，1080×1080，20 fps。
- 推荐度: ★★★★☆

### MultiSensor-Home (FG 2025)
- 链接: https://www.cs.is.i.nagoya-u.ac.jp/opensource/multisensor-home/ ｜ https://arxiv.org/abs/2504.02287
- 状态变化: 开/关台灯（TurnOn/OffLamp）；拉开/拉上窗帘（Open/CloseCurtain，全屋光照随之改变）；进门/出门（Enter/Exit）；坐下/起身；吃喝（Eat/Drink）；打扫/吸尘（Clean/CleanVacuum）；调空调（AdjustAC）。
- 规模: 2 个真实住宅，5 路同步视角。Home1 有 511 组、Home2 有 541 组多视角样本，每组约 1 min（按标注估算每个视角约 20 h），共 16 类动作。公开版为 320×240 @29.97fps，4000×3000 原片需邮件申请。
- 相机: 多视角同步固定机位（5 台，高位俯拍客厅/餐厅）
- 获取: HF 直接下载（thanhhff/MultiSensor-Home1、thanhhff/MultiSensor-Home2，非 gated），分别为 3.69 GB 和 4.20 GB，CC BY 4.0；4K 原片需邮件申请。
- 怎么用: 这些动作本身就是持久状态（灯、窗帘、人在不在）。在一个视角上裁窗口避开灯或窗帘，再移回来，真实的后续帧就是 GT；5 个同步视角互为 out-of-view GT。如果申请到 4000×3000 原片，可裁虚拟相机的空间非常大。
- 缺点: 公开版分辨率很低（320×240）；每段只有约 1 分钟，动作是剧本化的（各段动作序列相似）；只有两个住宅，演员人数未确认。
- Demo: `demos/MultiSensor_Home/demo1_close_curtain_lamp_off_exit_view3.mp4` — 人在躺椅上玩手机，起身拉上窗帘（屋内变暗），关台灯，离开房间；53 s，320×240，29.97 fps。`demos/MultiSensor_Home/demo2_same_moment_view1_lamp_off_room_darkens.mp4` — 同一时刻的 View1：台灯由亮到灭，地板上的阳光消失；53 s，320×240，29.97 fps。
- 推荐度: ★★★★☆

### Toyota Smarthome Untrimmed (TSU) / Toyota Smarthome Trimmed (TPAMI 2022 / ICCV 2019)
- 链接: https://project.inria.fr/toyotasmarthome/ （本次网络无法访问；代码 https://github.com/dairui01/Toyota_Smarthome ） ｜ https://arxiv.org/abs/2010.14982 ；https://openaccess.thecvf.com/content_ICCV_2019/html/Das_Toyota_Smarthome_Real-World_Activities_of_Daily_Living_ICCV_2019_paper.html
- 状态变化: 18 位 60–80 岁的老人在同一套公寓里各录一整天（9:00–17:00，8 小时），内容是不加剧本的真实日常：做饭、吃饭、喝水/泡咖啡、洗碗、看电视、看书、用电脑/手机、吃药、进出房间、坐下/起身。
- 规模: TSU 有 536 段 untrimmed 视频（平均 21 min，按平均时长估算约 188 h），51 类动作，640×480 @20fps，含 RGB、depth 和 3D skeleton。Trimmed 版约 16K 段（每段约 12.5 s），31 类动作。
- 相机: 多视角固定机位（7 台 Kinect，覆盖餐厅/客厅/厨房，每个区域至少 2 个视角）
- 获取: 需申请（INRIA 表单，仅限学术用途，符合 GDPR），总大小未确认
- 怎么用: 长时固定机位，而且同一区域有多个视角，非常适合做"虚拟镜头离开厨房 X 分钟后再回来"。镜头离开期间的真实演化由另一台 Kinect 或同一机位记录，GT 完整。每人连续 8 小时，能找到时间间隔很长的 look-back。
- 缺点: 需申请，且官网本次不可访问；分辨率低（VGA），取景常偏低、人不在画面中央；老人动作慢；标注面向动作检测而不是"状态"，有持久变化的片段要自己挖。
- Demo: 未下载。链接 https://project.inria.fr/toyotasmarthome/ ，需申请（gated），也没有找到公开的样例视频。
- 推荐度: ★★★★☆

### EPIC-KITCHENS-100 (+ EPIC Fields / VISOR) (IJCV 2022)
- 链接: https://epic-kitchens.github.io/ ｜ https://arxiv.org/abs/2006.13256 （EPIC Fields：https://epic-kitchens.github.io/epic-fields/ ；VISOR：https://epic-kitchens.github.io/VISOR/ ）
- 状态变化: 厨房里的各种日常：开关冰箱/柜门/抽屉/水龙头，物品取出又放回（位置改变），洗碗后放到沥水架，收拾台面，做饭吃饭。
- 规模: 700 段视频，100 h，45 个厨房，37 人；以 1920×1080 为主，50/60 fps；约 90K 个动作段（narration）。
- 相机: 第一人称（头戴 GoPro）。EPIC Fields 为其中 671 段视频提供了相机位姿（18.7M 帧完成注册），可以当作带位姿的移动相机使用。
- 获取: 直接下载（data.bris，单个文件可以直接 GET）。EPIC-100 扩展部分在 data.bris 显示 741.2 GiB（含帧），原有的 55 h 部分另计。许可 CC BY-NC 4.0。
- 怎么用: 头部自然转动就是 look-away/look-back。可以用 EPIC Fields 的位姿找出"同一区域隔 Δt 后再次进入视野"的帧对，期间的 narration（如 "put X in cupboard"）可作弱 GT。VISOR 的 mask 和 "Where Did This Come From" 关系，以及 OSNOM（3DV 2025）的出视野 3D 物体跟踪基准，可以直接用来评估"看不见的时候物体去了哪"。
- 缺点: 单相机，出视野期间没有像素级 GT；头动剧烈、运动模糊；视频文件大（单个可达 5–11 GB，需整文件下载或用 range 读取）。HD-EPIC 已在本地，可与之互补。
- Demo: `demos/EPIC_KITCHENS_100/demo1_putting_away_dish_rack_items.mp4` — P01_108 0:20–1:18：把沥水架上的刀、锅铲、滤篮、炒锅逐件收进抽屉和吊柜；镜头离开沥水架再回来时，架子已经空了不少。58 s，1280×720（由 1080p 缩放），50 fps。
- 推荐度: ★★★★☆

### Ego-Exo4D (CVPR 2024)
- 链接: https://ego-exo4d-data.org/ ｜ https://arxiv.org/abs/2311.18259
- 状态变化: 最相关的是 Cooking 场景：食材切配、上灶、装盘、收拾台面。其余场景（如 bike repair、health/COVID test）也有持久的状态变化。
- 规模: 共 5035 个 take，1286.3 h（ego+exo），740 人，123 个地点；其中 Cooking 为 678 个 take、564.13 h。
- 相机: 第一人称（Aria）+ 4–5 台固定 GoPro，多视角同步；Aria 和 GoPro 都有 6DoF 定位（移动相机+位姿）
- 获取: gated（需签 Ego4D/Ego-Exo4D 数据协议，官网称访问入口已迁至 Lab22），总量 TB 级（具体未确认）
- 怎么用: 在固定 exo GoPro 上裁虚拟窗口，配合标定参数做几何一致的 look-away。ego 视线离开台面时，exo 机位记录真实演化，即完整的 out-of-view GT。Cooking 的单个 take 通常较长，可以做分钟级的间隔。
- 缺点: gated；以"技能活动"为主，不少在专业厨房或实验场所，不完全是家庭日常；数据量很大。
- Demo: `demos/Ego_Exo4D/demo1_cooking_exo_static_gopro_cam01_website_sample.mp4` — 官网公开样例：专业厨房里的固定 GoPro，厨师切菜后转去灶台；30 s，640×360（官网缩略版），30 fps。`demos/Ego_Exo4D/demo2_cooking_ego_aria_same_moment_website_sample.mp4` — 同一时刻的 Aria 第一人称（圆形鱼眼）；30 s，360×360，30 fps。完整数据为 gated。
- 推荐度: ★★★★☆

### MPII Cooking 2 (IJCV 2016)
- 链接: https://www.mpi-inf.mpg.de/departments/computer-vision-and-machine-learning/research/human-activity-recognition/mpii-cooking-2-dataset ｜ https://arxiv.org/abs/1502.06648
- 状态变化: 人走进厨房，从冰箱/柜子取食材放到台面，切配、烹饪，锅放上灶；台面上物品的数量和位置不断变化，人也会进出画面。
- 规模: 273 段视频，30 人，超过 27 h（2,881,616 帧），1624×1224 @29.4fps；59 道菜/组合活动，87 类细粒度动作标注。
- 相机: 固定机位（吊顶安装、正对台面，单视角，高分辨率）
- 获取: 直接下载。单个 avi 可直接 GET（…/MPII-Cooking-2/videos/sSS-dDD-cam-002.avi），整包 tar.gz 为 30.2 GB。仅限科研使用，不得再发布。
- 怎么用: 1624×1224 的宽视野固定镜头适合裁虚拟窗口，例如先只看左侧灶台，移到冰箱，再回到灶台。整段视频都在，look-away 期间的真实演化完整可得；人进出画面本身也可以当作一次"离开—回来"。
- 缺点: 单一实验室厨房、单视角；视频编码老旧（msmpeg4v2）；状态变化多与烹饪相关；人脸未处理，发布条款严格。
- Demo: `demos/MPII_Cooking_2/demo1_enters_takes_items_from_fridge_to_counter.mp4` — s07-d72：台面原本是空的，人进来打开冰箱，逐件取物放到台面并开始处理；60 s，1432×1080（由 1624×1224 缩放），29.4 fps。`demos/MPII_Cooking_2/demo2_cooking_counter_objects_rearranged.mp4` — s08-d14 第 20–80 s：锅在灶上，人在灶台、下柜和后方冰箱之间往返取物，台面物品逐渐变化；60 s，1432×1080，29.4 fps。
- 推荐度: ★★★★☆

### Ego4D (CVPR 2022)
- 链接: https://ego4d-data.org/ ｜ https://arxiv.org/abs/2110.07058
- 状态变化: 大量家庭日常，如洗碗、洗衣叠衣、打扫、做饭、整理物品。Episodic Memory（NLQ/VQ/MQ）专门问"我把 X 放哪了"；Hands & Objects 的 State-change 基准（PNR/OSCC）标注了物体状态变化的时刻。
- 规模: 3,670 h，74 个地点，9 个国家，931 名佩戴者。
- 相机: 第一人称（部分子集带 IMU/多人同步，未详查）
- 获取: gated（需签 license，官网称已迁至 Lab22），TB 级，Ego4D license
- 怎么用: 可以直接用 VQ/NLQ 中"最后一次看到 X"的标注构造 look-back：查到物体上一次出现的帧，再取之后某帧的状态作为 GT。头部转动本身形成自然的 look-away。
- 缺点: gated；单相机，没有出视野期间的像素 GT；相机抖动大。下面的 demo 来自第三方 EgoSchema 托管的片段，不是官方样例。
- Demo: `demos/Ego4D/demo1_washing_dishes_rack_fills_egoschema_2487a677.mp4` — 俯视水槽洗碗，洗好的碗盘被移到沥水架和右侧台面；60 s，480×360，30 fps。`demos/Ego4D/demo2_bedroom_laundry_clothes_collected_egoschema_2ef57a94.mp4` — 在卧室捡起地上和床上的衣物，镜头在房间里来回转（自然的 look-away/look-back）；60 s，640×360，30 fps。两段都取自 lmms-eval/egoschema 公开托管的 Ego4D 3 分钟片段。
- 推荐度: ★★★☆☆

### Charades / Charades-Ego (ECCV 2016 / CVPR 2018)
- 链接: https://prior.allenai.org/projects/charades ；https://prior.allenai.org/projects/charades-ego ｜ https://arxiv.org/abs/1604.01753 ；https://arxiv.org/abs/1804.09627
- 状态变化: 157 类家庭动作里很多是持久变化：开/关门、开/关灯、把东西放到桌上或架子上、整理桌面/衣服/毯子、吃三明治、把食品放进冰箱、离开房间。
- 规模: Charades 有 9,848 段（平均约 30 s，合计约 81 h），由 267 人在自己家里拍摄。Charades-Ego 有 7,860 段，即 3,930 对第一人称+第三人称（按 CSV 合计约 64 h，论文称 68.8 h）。480p 版本分辨率为 480×270 或 480×360，帧率多为 ~30 fps。
- 相机: 第三人称，手机放置或手持（多数接近固定，部分是手持跟拍）；Charades-Ego 是第一人称与第三人称配对，但两者不同步
- 获取: 直接下载（AI2 S3）：Charades_v1_480.zip 16.3 GB，原分辨率 Charades_v1.zip 58.8 GB，CharadesEgo_v1_480.tar 11.4 GB；zip/tar 都可以按成员用 range 抽取。AI2 非商业 license（不得修改后公开发布或再分发）。
- 怎么用: 挑"放下物体后离开""关灯离开""冰箱门开着"这类片段，在 30 s 内裁窗口离开再回来。有些手持视频本身就包含"镜头转开再转回"。
- 缺点: 片段短（约 30 s），时间跨度小；剧本表演、画质低；手持抖动；Charades-Ego 两个视角不同步，不能直接互为 GT。
- Demo: `demos/Charades/demo1_groceries_unpacked_then_leaves.mp4` — IQA16，固定机位：女士把菠萝、香蕉等从购物袋拿出放到餐桌上，关灯离开，食物留在桌上；31 s，480×270，29.86 fps。`demos/Charades/demo2_fridge_left_open_camera_pans_back.mp4` — Z8HPQ，手持跟拍：男士打开冰箱后没关就去了灶台，镜头跟过去再转回来时冰箱门仍开着，最后他回来关上（天然的 look-away/look-back）；36 s，480×360，29.97 fps。
- 推荐度: ★★★☆☆

### Project Aria 系列：Aria Digital Twin / Aria Everyday Activities / Nymeria / Aria Gen 2 Pilot (ICCV 2023 / arXiv 2024 / ECCV 2024 / arXiv 2025)
- 链接: https://www.projectaria.com/datasets/adt/ ；https://www.projectaria.com/datasets/aea/ ；https://www.projectaria.com/datasets/nymeria/ ；https://www.projectaria.com/datasets/gen2pilot/ ｜ https://arxiv.org/abs/2306.06362 ；https://arxiv.org/abs/2402.13349 ；https://arxiv.org/abs/2406.09905 ；https://arxiv.org/abs/2510.16134
- 状态变化:
  - ADT：在 2 个真实室内场景中搬动物体，74 个动态物体都有逐帧 6DoF 位姿（具体活动类型未确认）。
  - AEA：做饭、吃饭、打扫、玩游戏等日常。
  - Nymeria：47 栋独立住宅加 3 个园区共 50 个地点，20 种日常场景。
  - Gen2 Pilot：打扫、做饭、吃饭、玩耍、户外散步。
- 规模:
  - ADT：200 段，约 400 min，398 个物体（324 静态 + 74 动态）。
  - AEA：143 段，约 7.3 h，5 个室内地点，其中有 2 人同时录制的序列。
  - Nymeria：1,200 段，300 h，264 人。
  - Gen2 Pilot：一位主用户 + 3 位朋友，时长未确认。
- 相机: 第一人称（Aria），带 6DoF 轨迹和半稠密点云（移动相机+位姿）。AEA 和 Nymeria 的多名佩戴者在同一坐标系中对齐、时间同步；ADT 另提供合成渲染，可任意渲染。
- 获取: gated（在官网提交邮箱并同意 license 后才发下载链接），总大小未确认。Nymeria 和 Gen2 Pilot 为 CC BY-NC 4.0，ADT 和 AEA 使用 Aria 数据集协议。
- 怎么用: ADT 是唯一提供"物体位置随时间变化"真值的室内活动视频。可以精确知道相机看不见时哪个物体被挪到了哪里，out-of-view GT 来自 6DoF 物体轨迹加 digital twin 渲染。AEA/Nymeria 的多人数据在同一坐标系中，可以用位姿找出回访同一区域的帧对，用另一名佩戴者的视角作 GT。
- 缺点: 全部 gated；ADT 只有 2 个场景（公寓和办公室布景，搭在 Meta 办公楼内）；AEA 规模小；RGB 是鱼眼。
- Demo: 未下载。官方 Dataset Explorer：https://explorer.projectaria.com/aea （需浏览器打开）。数据为 gated，且没有公开的 mp4 样例。
- 推荐度: ★★★☆☆

### Home Action Genome (HOMAGE) / InteractADL (CVPR 2021 / BMVC 2024)
- 链接: https://homeactiongenome.org/ ｜ https://arxiv.org/abs/2105.05226 ；https://arxiv.org/abs/2406.01662
- 状态变化: 家庭日常（70 类活动、453 类原子动作），如做饭、洗碗、打扫、整理、使用家电；InteractADL 侧重多人互动的日常活动。
- 规模: HOMAGE 约 30 h，共 1,752 段同步序列、5,700 段视频；InteractADL 为 242 h、50 类活动。
- 相机: 多视角同步（第一人称 + 若干第三人称，部分为吊顶固定机位）
- 获取: 需申请（网页表单，审核后邮件发送下载链接，适用挑战赛条款），总大小未确认
- 怎么用: 同一时刻的 ego 和第三人称机位互为 GT：ego 视线离开时，第三人称机位记录真实演化；也可以在第三人称机位上直接裁窗口。
- 缺点: 需申请；HOMAGE 单段较短（30 h 分成 5,700 段）；分辨率和帧率未确认。
- Demo: 未下载。链接 https://homeactiongenome.org/ ，需填表申请，也没有找到公开的原始样例。
- 推荐度: ★★★☆☆

### Breakfast Actions (CVPR 2014)
- 链接: https://serre.lab.brown.edu/breakfast-actions-dataset.html ｜ https://openaccess.thecvf.com/content_cvpr_2014/html/Kuehne_The_Language_of_2014_CVPR_paper.html
- 状态变化: 在 18 个真实家庭厨房里做 10 种早餐（咖啡、橙汁、煎蛋、松饼、沙拉、三明治等）：食材和器具被取出摆放，蛋下锅，碗被装满。
- 规模: 52 人，18 个厨房，约 77 h，320×240 @15fps；官方按类别统计约 1,989 段（是否按单个相机计数未确认）。
- 相机: 多视角固定机位（每个厨房 3–5 台未标定相机：cam01/cam02/webcam01/webcam02/stereo）
- 获取: 原始 AVI 可从 HF 直接下载：CVML-TueAI/Breakfast-Actions（Tübingen 维护的镜像，可逐文件下载）；官方 Serrelab/breakfast-actions 只有特征和标注。原始视频约 3.6 GB；官方许可 CC BY 4.0，镜像未标注许可。
- 怎么用: 同一次做饭有 3–5 个同步视角，可以在一路上裁窗口离开，用另一路作 GT。每段 1–5 分钟，能做几十秒到几分钟的 look-back。
- 缺点: 分辨率极低（320×240），画面偏暗；以烹饪为主；视角之间没有标定；官方 Google Drive 下载已超配额，只能依赖第三方 HF 镜像。
- Demo: `demos/Breakfast_Actions/demo1_fried_egg_items_placed_egg_in_pan_cam01.mp4` — P03 煎蛋，cam01 第 15–75 s：把平底锅、牛奶盒等放到台面和灶上，开始煎蛋；60 s，320×240，15 fps。`demos/Breakfast_Actions/demo2_fruit_salad_bowl_fills_webcam02.mp4` — P03 水果沙拉，webcam02 第 40–100 s：切水果并逐渐装进橙色的碗；60 s，320×240，15 fps。
- 推荐度: ★★★☆☆

### CMU-MMAC (CMU tech report 2009)
- 链接: http://kitchen.cs.cmu.edu/ ｜ https://www.ri.cmu.edu/publications/guide-to-the-carnegie-mellon-university-multimodal-activity-cmu-mmac-database/
- 状态变化: 在实验室厨房做 5 道菜（brownie、pizza、sandwich、salad、scrambled eggs）：从冰箱/柜子取物，面包上盘，酱罐放上台面后又收走，成品留在台面。另有 Anomalous 子集，包含起火冒烟、打翻盘子、分心等情况。
- 规模: 主数据集的被试人数官网前后不一致：一处写 43 名，另一处写 18 名，页面列出约 39 个 subject ID（未确认）；每人做 5 道菜。每段约 3 min（sandwich 样例为 188 s）。视频包括 3 台 1024×768 @30Hz 和 2 台 640×480 @60Hz 固定相机，以及 1 台头戴相机（800×600 或 1024×768 @30Hz）。
- 相机: 多视角固定机位（5 台）+ 第一人称（头戴），附同步时间戳；另有 Vicon mocap 和 IMU
- 获取: 直接下载（每个 subject×recipe 一个 Video.zip，约 50–100 MB，HTTP 支持 range），总大小未确认。官网条款："free for use in research projects"，可以用在商业产品里，但不得直接转售数据。
- 怎么用: 正面、俯视、侧面几个固定机位互为 GT；可以在 1024×768 的正面机位上裁窗口离开台面再回来；头戴相机配固定机位可以构造 ego-exo 配对。
- 缺点: 2009 年的实验室环境，被试穿着 mocap 标记服；每段较短；部分视频首帧有同步闪光；画质一般。
- Demo: `demos/CMU_MMAC/demo1_sandwich_static_front_cam_objects_placed.mp4` — S07 Sandwich，正面固定机位第 10–70 s：从面包袋取面包放上盘，酱罐上台面，做好的三明治留在台面上（首帧有同步闪光）；60 s，1024×768，30 fps。`demos/CMU_MMAC/demo2_sandwich_wearable_ego_cam_same_session.mp4` — 同一 session 的头戴相机，同一时间段（按文件起点对齐，没有用同步文件精确对齐）；60 s，800×600，30 fps。
- 推荐度: ★★★☆☆

### EatSense (Image and Vision Computing 2023)
- 链接: https://groups.inf.ed.ac.uk/vision/DATASETS/EATSENSE/ ｜ https://homepages.inf.ed.ac.uk/rbf/PAPERS/AREatSense2023.pdf
- 状态变化: 吃饭（盘中食物逐渐变少），喝水（杯中水减少），餐具放下又拿起。
- 规模: 135 段 RGB-D 视频，平均约 11 min，15 fps，RGB 为 640×480（样例实测）；27 人（来自 12 或 13 个国家，来源不一）；逐帧标注 16 类原子动作。
- 相机: 固定机位（单台 RGB-D，正面）
- 获取: 直接下载（Edinburgh DataShare，开放）：RGB 约 10.9 GB，depth 约 14.7 GB，另有 409.8 MB 的合集和 140.6 MB 的测试集。DataShare 标注 CC-BY，项目页要求仅限学术使用并引用论文。
- 怎么用: 吃饭天然就是"离开—回来"的状态变化：把窗口从餐盘移开几分钟再移回，盘中剩余量就是 GT，look-away 期间全程都有真实帧。首尾对比可以用来评估对"食物变少"的建模。
- 缺点: 人脸被 deepfake 替换，逐帧闪烁；餐盘在画面里很小，分辨率低；单人，实验室/办公室环境；部分被试手腕戴着负重。
- Demo: `demos/EatSense/demo1_rice_meal_first60s_full_plate.mp4` — 样例 20211029_144948 的前 60 s：女士用勺子吃一大盘炒饭；60 s，640×480，15 fps。`demos/EatSense/demo2_rice_meal_last60s_food_reduced.mp4` — 同一视频的最后 60 s（约 6 分钟后），盘里的饭明显变少；60 s，640×480，15 fps。
- 推荐度: ★★★☆☆

## 跨范围线索
- 3RScan / RIO：同一室内场景在不同时间重扫，物体被移动，提供实例对应关系和变换 GT（4D / rearrangement）。https://waldjohannau.github.io/RIO/
- ParaHome（CVPR 2025）：用 70 台相机做家居采集，但只发布物体 6D 位姿、柜门/抽屉等铰接关节状态和人体运动，没有 RGB，可重渲染（4D / sim）。https://github.com/canoneod/ParaHome
- OSNOM / Spatial Cognition from Egocentric Video（3DV 2025）：在 EPIC 上做出视野后的 3D 物体跟踪（occlusion / world model）。https://dimadamen.github.io/OSNOM/
- EgoTracks：Ego4D 上的长时跟踪，物体会消失再出现（occlusion）。https://arxiv.org/abs/2301.03213
- 360+x：全景 + 第一人称的日常场景（360°）。https://x360dataset.github.io/
- CaptainCook4D：第一人称做菜，含错误步骤（cooking transformation）。https://captaincook4d.github.io/captain-cook/
- Assembly101：多视角固定机位 + ego 的玩具拼装（assembly）。https://assembly-101.github.io/
- HoloAssist：HoloLens 第一人称、有人指导的操作任务（object state / assembly）。https://holoassist.github.io/
- HOT3D：第一人称手-物 3D 跟踪，带 mocap GT（manipulation / 4D）。https://facebookresearch.github.io/hot3d/
- EgoExoLearn：ego 跟着 exo 演示视频做日常/实验任务（procedural）。https://github.com/OpenGVLab/EgoExoLearn
- TRUMANS：室内场景中的人-场景交互 mocap，可渲染（sim）。https://jnnan.github.io/trumans/
- BEHAVIOR-1K：家务活动仿真（sim / robotics）。https://behavior.stanford.edu/
- VirtualHome：家务活动的程序化仿真（sim）。https://github.com/xavierpuigf/virtualhome
- OpenLORIS-Scene：机器人在家庭/办公室多次采集，场景随时间变化（robotics / 4D）。https://lifelong-robotic-vision.github.io/dataset/scene
- MEVA：室内外多摄像头监控（surveillance）。https://mevadata.org/

## 没找到/放弃
- 50 Salads（UbiComp 2013）：Dundee 官方站 cvip.computing.dundee.ac.uk 域名已无法解析；HF 镜像 dinggd/50salads 只有 I3D 特征，没有视频；内容是俯视做沙拉，与 cooking 范围重叠。https://discovery.dundee.ac.uk/en/datasets/50-salads/
- EGTEA Gaze+（ECCV 2018）：Georgia Tech 官方站无法解析；只找到非官方 HF 镜像 Zzitang/EGTEA（16 段 "merged" 视频，1.78 GB，疑似由片段拼接），未采用；内容与 EPIC 类似。https://arxiv.org/abs/2006.00626
- COM Kitchens（ECCV 2024）：145 段、40 h 家庭厨房俯视固定视角的未剪辑做菜视频，很对口。但数据放在 NII IDR（https://doi.org/10.32130/rdata.6.1 ），本次连接被拒，可能需要申请。建议人工申请。
- LEMMA（ECCV 2020）：需 Google Form 申请，目前只提供 FPV/TPV 的 RGB 帧。https://sites.google.com/view/lemma-activity
- DAHLIA（2017，FG，未完全确认）：需填写并签署申请表，邮件索取账号；官网 dahlia.cea.fr 本次不可达。3 台 Kinect v2，每人约 39 min 连续视频，可作为 Toyota 的备选。https://hal.archives-ouvertes.fr/cea-01841019
- OREBA（IEEE Access 2020）：吃饭数据，需签协议；360° 视频未公开，只有正面视频。https://arxiv.org/abs/2007.15831
- ETRI-Activity3D（ICRA 2020）：机器人视角的短 trimmed 片段（112,620 段），需签 EULA；nanum 站本次拒绝连接；持久状态变化少。https://arxiv.org/abs/2003.01920
- PKU-MMD（2017）：实验室里剧本化的短动作（3 视角 Kinect），持久状态变化少。https://github.com/ECHO960/PKU-MMD
- HOI-M3（CVPR 2024）：42 台 4K 相机拍摄的多人多物室内交互，但数据尚未公开。
- Watch-n-Patch（CVPR 2015，检测"遗漏动作"，如忘了把东西放回，很对口）、CAD-120、TUM Kitchen：康奈尔/TUM 的站点本次都无法访问，未能确认获取方式。
- Web 静态机位视频（mukbang/吃播、房间打扫 time-lapse、厨房直播）：只作线索，按要求没有从 YouTube 下载。可以用 "mukbang static camera full meal"、"room cleaning time-lapse"、"kitchen livestream" 等关键词人工筛选，再自己做虚拟裁剪。
