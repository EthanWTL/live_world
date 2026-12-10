# Live World 数据单子（Claude 维护）

> **目标**：找"世界是活的"可用的视频数据。画面里要有**持续的状态变化**（车开走了、饭吃掉了、东西被收走了、花开了），镜头移开再回来时，世界已经变了。
> 每个数据集附 1–2 个**原始 demo**（不加 overlay），点表格里的链接就能看。详细卡片（规模、license、怎么用、缺点）在 `notes/agent_reports/` 下，每节开头有链接。
> 最后更新：2026-12-08（第 1 轮：广撒网。表里约 125 个数据集 / benchmark；{{STATS}}）
> 本文件由 `notes/DATA_LIST.template.md` 经 `tools/render_list.py` 渲染生成；改内容请改模板。

---

## 0. 原则：怎么从"一个视频"造出 look-away / look-back

只要视频里有持续的状态变化就能用。下表按"离开期间的 GT 有多真"排序：

| 数据形态 | 怎么造 look-away / look-back | 离开期间的 GT |
|---|---|---|
| **固定机位**（越广角、越高清越好） | 在原视频上开一个虚拟相机窗口，平移离开，过一会儿再移回 | 回来那一帧就是 GT，离开期间的画面其实也录下来了 |
| **360° 全景** | 渲染透视视角，转开再转回 | 完整：所有方向一直在录 |
| **多视角同步**（ego + exo / 多个固定机位） | 一个视角转开，其他视角一直看着 | 完整 |
| **PTZ 巡航 / 第一人称** | 相机自己就会转走再转回（真实的 look-away） | 需要另一个机位配合 |
| **移动相机 + depth/pose** | 用位姿判断何时出画、何时回画，再重投影 | 部分 |
| **仿真 / 游戏** | 任意渲染 | 完整，world state 直接可得 |

**LiveWorld（arXiv 2603.07145）是怎么做的**（原文：[notes/liveworld_2603.07145.txt](notes/liveworld_2603.07145.txt)）：
- 训练数据：从 MiraData、SpatialVID、RealEstate10K 挑约 4 万个 clip，用 SAM3 分出前景，静态背景投成点云。
- LiveBench：100 张 T2I 生成的图，配程序化的往返相机轨迹，用 VLM 打分。**至今没有公开**（README 的 TODO 未勾）；代码和权重已开源（Apache-2.0）。
- 论文原话："**lack of ground-truth videos for out-of-sight dynamics**"。所以真实的、带 GT 的数据正好是空白。

---

## 1. 一页总览：先看这些

| 数据集 | 为什么先看 | 形态 | 离开期间的 GT | Demo |
|---|---|---|---|---|
| **MemoBench** | 最贴题：真实拍摄，相机摇开再摇回，回来时纸巾已烧焦、高锰酸钾已扩散；标好了出画、回画帧号 | 真实固定位置摇开再摇回 + UE5 | 真实回看帧 | {{D:MemoBench|纸巾燃烧·摇开再摇回|高锰酸钾扩散|UE5·猪跑出画面再出现}} |
| **CMU Panoptic** | 5 人聚餐，几分钟后桌面和人的位置都变了 | 穹顶 31 路 HD 同步 | 其余 30 路 + 3D 骨架 | {{D:CMU_Panoptic|俯视·开局|同机位 4 分钟后}} |
| **CASTLE 2024** | 10 人同住 4 天，做饭、吃饭、收拾；同一机位隔几十分钟到几天再看 | 5 台 4K 广角固定 + 10 路 ego | 同机位全程 + 其他机位 | {{D:CASTLE_2024|厨房·备菜|同机位 38 分钟后}} |
| **EPFL-Smart-Kitchen-30** | 一次完整做菜约 30 分钟，冰箱、台面、碗架的状态全程在变 | 9 台标定固定 + HoloLens | 其他机位 | {{D:EPFL_Smart_Kitchen_30|开局·开冰箱|29 分钟后·收尾}} |
| **MEVA** | 停车场里车进来、停下、开走；PTZ 巡航就是真实的"转走再转回" | 固定多视角重叠 + PTZ | 视野重叠的固定机位 | {{D:MEVA|车进出车位|PTZ 巡航}} |
| **HD-EPIC**（本地） | 第一人称自然转头；每个物体都标了"何时拿起、放到哪"，带 3D 落点 | ego 鱼眼 + digital twin | 物体 3D 轨迹 | {{D:HD-EPIC|榨橙汁|杯子换位置}} |
| **Assembly101** | 拆装玩具车，零件摊满桌面再装回 | 8 固定 + 4 ego | 其他机位 | {{D:Assembly101|俯视·拆|正面·装回}} |
| **DROID** | 真实机器人开抽屉、放东西；腕部相机转走再转回 | 2 外部固定 + 腕部 | 外部机位 | {{D:DROID|外部机位|同集腕部}} |
| **OverSeer Minecraft** | 立柱、砌墙、挖矿，改动一直保留；有专门的 revisit 模式 | 2 玩家 ego + 6 固定辅助相机 | 辅助相机 + 另一玩家 | {{D:OverSeer_Minecraft|固定辅助相机|玩家视角}} |
| **HM-World** | 59K 段 UE5，人和动物走出画面再回来，逐帧标了出画、入画；规模最大，但只有走动 | UE5 移动相机 + 位姿 | 渲染帧 | {{D:HM-World|牛出画再入画|两人出画再回来}} |
| **PhenoCam** | 多年固定机位：四季、播种、收割、下雪，离开时长可以拉到几个月 | 长期固定 | 同机位全程 | {{D:PhenoCam|森林一年|玉米田一年}} |
| **Leader360V / 360-1M** | 360°：转开期间发生的一切都被录下来 | 360° | 完整 | {{D:Leader360V|餐厅送餐|橡皮艇越过接缝}} |
| **Sekai2 Panoramic** | 8K 360° 步行长镜头，路线会绕回同一地点；不是 YouTube 源，可以直接下载 | 360° 手持 + 位姿 | 完整 | {{D:Sekai2_Panoramic|花园·第一次经过|约 2 分钟后绕回}} |
| **EatSense** | 正好是"吃饭"：6 分钟后盘里的饭变少 | 固定 | 同机位全程 | {{D:EatSense|开头|6 分钟后}} |
| **IntPhys 2**（只能做 eval） | 相机移开期间物体掉进箱子，possible / impossible 成对 | UE5 合成 | 成对 | {{D:IntPhys2|possible|impossible}} |

---

## 2. 状态变化任务清单 → 数据集

（**加粗** = 推荐先看；† = 需要申请或 gated；◇ = 合成或仿真）

| 任务 | 数据集 |
|---|---|
| **位移·车辆**（开进来、停下、开走） | **MEVA**、Street Scene、CDnet2014、UA-DETRAC、VIRAT†、Boreas（同路线隔几个月重访）、Bench2Drive◇、PhysicalAI-SmartSpaces◇、Nostos◇（CARLA 跟车绕圈） |
| **位移·行人 / 人群** | **WILDTRACK**、**CMU Panoptic**、MOT17 / CroHD、ETH/UCY、PANDA†、Stanford Drone、TeamTrack / SoccerNet GSR（体育）、MOTSynth◇ |
| **位移·动物** | MammAlps、KABR、MOSEv2（狼群）、LaSOT（袋鼠出画）、HM-World◇（牛、熊、骆驼出画再入画） |
| **吃饭 / 喝** | **EatSense**、**CMU Panoptic**（披萨）、**CASTLE**（晚饭）、EgoLife、OREBA† |
| **收拾 / 搬东西**（物体位置改变并保持） | **HD-EPIC**、**CASTLE**、**EPFL-Kitchen**、EPIC-KITCHENS、Charades、OakInk2、Ego4D†、ADT†、BEHAVIOR-1K◇ |
| **开关状态**（门、抽屉、灯、窗帘、电器） | **MultiSensor-Home**、**DROID**、CALVIN◇、Charades（冰箱门没关）、RoboCasa◇、BridgeData V2、HOI4D |
| **做饭**（切、煎、倒、搅拌） | **CaptainCook4D**、**MPII Cooking 2**、**EPFL-Kitchen**、COM Kitchens†、Breakfast、CMU-MMAC、N3DV、VOST、HoloAssist（咖啡杯装满）、Physics-IQ、Sound of Water、KIT Bimanual、HowToChange / ChangeIt（YouTube） |
| **组装 / 搭建** | **Assembly101**、**IKEA ASM**、IndustReal、MECCANO、HA-ViD†、OverSeer / Solaris / VPT（Minecraft 盖房子）◇ |
| **叠衣 / 清洁** | VideoFolding、DROID、Ego4D† |
| **相变**（融化、凝固、燃烧、溶解） | **MemoBench**（燃烧、溶解、扩散，真实摇开再摇回）、ChronoMagic（冰融化）、M3-VOS、VOST（融化黄油）、FIgLib（野火烟柱） |
| **植物生长 / 物候** | **PhenoCam**、GrowFlow、Aberystwyth Leaf、ChronoMagic（开花） |
| **施工 / 城市变化** | **SkyFinder cam260**（楼从框架到完工）、ChronoMagic-ProH（工地）、SpaceNet7（卫星） |
| **光照 / 天气 / 昼夜 / 季节** | SkyFinder / AMOS、BigTime、ChronoMagic-ProH（下雪后入夜）、Sky Timelapse、Glacier、Nordland、Boreas、GF-Minecraft◇ |
| **遮挡 / 出画 / 重现**（偏 eval） | **IntPhys 2**◇、**Perception Test**、TCOW、LaSOT、MOSEv2、LVOS、EgoPoints / OSNOM、Physics-IQ（球滚到盒子后面）、WROP◇、FloWM◇ |
| **只是数据形态好**（360°、多视角、4D、仿真） | **Sekai2 Panoramic**（8K 360°，可直接下载）、360-1M、Leader360V、CMU Panoptic、N3DV、MultiCamVideo◇、Kubric-4D◇、PointOdyssey◇、Stereo4D |
| **专门为"离开期间世界在变"设计**（带出画 / 回画标注） | **MemoBench**、**HM-World**◇、ReMind1M（Kubric◇ + 生成视频）、Nostos◇、WROP◇、FloWM◇、PAWA†◇、PersistBench（360°，源是 YouTube）、EvoWorld†（生成，伪 GT） |
| **只能做评测**（无 GT 视频，VLM 打分） | STEVO-Bench、PlayWorld（outsight 43 例）、WRBench、WorldMemBench、R2M-Bench、MIST；LiveBench 未公开 |

---

## 3. 分类清单

### 3.1 本地已有（`/sfs/gpfs/tardis/project/sds-rise/ethan/Dataset/`）　→ 详细卡片：[notes/agent_reports/local_datasets.md](notes/agent_reports/local_datasets.md)

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | Demo |
|---|---|---|---|---|---|
| HD-EPIC | ★★★★★ | 厨房物体拿起放下（带 3D 落点）、做菜 | ego 鱼眼 + digital twin | 物体轨迹（`assoc_info.json`） | {{D:HD-EPIC|榨橙汁|杯子、榨汁碗换位置}} |
| IKEA ASM | ★★★★☆ | 家具组装进度 | 3 视角固定，广角 | 其他机位 | {{D:IKEA_ASM|dev1 全程 2 倍速|dev3 同步视角}} |
| KIT Bimanual | ★★★☆☆ | 切香蕉放进碗、倒、擦、锯 | 固定 | 同机位全程 | {{D:KIT_Bimanual|香蕉切好放进碗|往碗里倒、搅拌}} |
| OakInk2 | ★★★☆☆ | 夹菜换盘、盘子挪位 | 4 固定 + 1 ego | 其他机位 | {{D:OakInk2|cam088 约 4 倍速|cam969 同步}} |
| Something-Something v2 | ★★☆☆☆ | 174 类"把 X 放到 Y" | 手机近拍，2–6 s | — | {{D:SSv2|柠檬放到盘子上|倒水溢出}} |
| HOI4D | ★★☆☆☆ | 抽屉开了又关（回到原状） | 头戴 ego | — | {{D:HOI4D|抽屉开关}} |
| CLEVRER / Physion | ★★☆☆☆ | 合成碰撞、多米诺、落进碗里 | 固定（合成） | Physion 可在 TDW 重渲染 | {{D:CLEVRER|碰撞}} · {{D:Physion|多米诺|落进碗里}} |
| MATRIX-11K | ★☆☆☆☆ | 3–8 s 交互片段 | 网络视频 | — | {{D:MATRIX-11K|修自行车}} |

### 3.2 室内日常（吃饭、收拾、开关、人在屋里）　→ [notes/agent_reports/indoor_daily.md](notes/agent_reports/indoor_daily.md)

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | 获取 | Demo |
|---|---|---|---|---|---|---|
| CASTLE 2024 | ★★★★★ | 10 人同住 4 天：做饭、吃饭、收拾，跨天累积 | 5 台 4K 广角固定 + 10 路 ego | 同机位 + 其他机位 | HF 直接（8.2 TB，可按段远程截取）；禁止再分发 | {{D:CASTLE_2024|厨房·备菜|同机位 38 分钟后}} |
| EPFL-Smart-Kitchen-30 | ★★★★★ | 完整做菜：开冰箱、切配、洗碗、收拾 | 9 台标定固定 + HoloLens | 其他机位 | Zenodo（zip 可用 range 抽取） | {{D:EPFL_Smart_Kitchen_30|开局·开冰箱|29 分钟后}} |
| EgoLife | ★★★★☆ | 6 人同住 7 天：买菜放冰箱、做饭、收拾 | 6 路 ego 同步（exo 未公开） | 他人视角 | HF 直接；画面烧录了时间戳和人名 | {{D:EgoLife|JAKE·取菜|同一分钟 ALICE·放肉进冰箱}} |
| MultiSensor-Home | ★★★★☆ | 开关台灯、拉窗帘（屋里变暗）、进出门、吃喝 | 5 视角同步固定 | 其他机位 | HF 直接（320×240；4K 原片需邮件申请） | {{D:MultiSensor_Home|拉窗帘、关灯、离开|同一时刻 View1}} |
| Toyota Smarthome (TSU) | ★★★★☆ | 老人一整天的真实日常（每人 8 小时） | 7 台 Kinect 固定 | 其他机位 | 需申请† | — |
| EPIC-KITCHENS-100 | ★★★★☆ | 收拾碗架、开关柜门、做饭 | ego + EPIC Fields 位姿 | 弱（VISOR / OSNOM） | data.bris 直接 | {{D:EPIC_KITCHENS_100|收拾碗架}} |
| Ego-Exo4D | ★★★★☆ | 做饭、修车等技能活动 | Aria ego + 4–5 固定 GoPro | exo 机位 | gated† | {{D:Ego_Exo4D|官网样例·exo|同一时刻·ego}} |
| MPII Cooking 2 | ★★★★☆ | 从冰箱取东西、切配、下锅 | 吊顶固定，1624×1224 | 同机位全程 | 单个 AVI 可直接下；禁止再分发 | {{D:MPII_Cooking_2|进门取食材|切菠萝·人离开砧板}} |
| Ego4D | ★★★☆☆ | 洗碗、叠衣、整理；"我把 X 放哪了" | ego | — | gated†（demo 取自第三方 EgoSchema） | {{D:Ego4D|洗碗·碗架变满|卧室收衣服}} |
| Charades | ★★★☆☆ | 放东西、关灯、冰箱门没关 | 手机，近固定或手持 | — | AI2 直接 | {{D:Charades|买菜放桌上后关灯离开|冰箱门开着·镜头转回}} |
| Aria 系列（ADT / AEA / Nymeria） | ★★★☆☆（ADT ★★★★☆） | ADT：74 个动态物体逐帧 6DoF | ego + digital twin | ADT：物体位姿 | gated† | — |
| HOMAGE / InteractADL | ★★★☆☆ | 家庭日常 | ego + 多个第三人称 | 其他机位 | 需申请† | — |
| Breakfast | ★★★☆☆ | 做早餐 | 3–5 台固定，320×240 | 其他机位 | HF 第三方镜像 | {{D:Breakfast_Actions|煎蛋|水果沙拉装碗}} |
| CMU-MMAC | ★★★☆☆ | 炒蛋（蛋液→熟）、三明治 | 5 固定 + 头戴 | 其他机位 | 直接下载 | {{D:CMU_MMAC|灶台俯视·炒蛋|同场头戴·转开再转回}} |
| EatSense | ★★★☆☆ | 吃饭：盘里的饭变少 | 单台固定 RGB-D | 同机位全程 | 直接下载（人脸已替换） | {{D:EatSense|开头|6 分钟后}} |

### 3.3 物体状态变化（做饭、组装、叠衣、倒水、相变）　→ [notes/agent_reports/object_state.md](notes/agent_reports/object_state.md)

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | 获取 | Demo |
|---|---|---|---|---|---|---|
| Assembly101 | ★★★★★ | 拆装玩具车：零件摊满桌面，再装回 | 8 固定 + 4 ego，已标定 | 其他机位 | 官方 gated†；HF 上有非官方 720p 公开镜像 | {{D:Assembly101|俯视·拆|正面·装回}} |
| CaptainCook4D | ★★★★☆ | 24 个菜谱全过程：煎豆腐、摊饼 | 4K 头戴 ego | 仅 step 标签 | Box 直链公开 | {{D:CaptainCook4D|豆腐翻面已煎黄|摊饼·转身回来已成形}} |
| HoloAssist | ★★★★☆ | 咖啡杯装满、IKEA 组装、换墨盒 | HoloLens ego + 头部位姿 | — | Azure 公开（可用 range 抽取） | {{D:HoloAssist|咖啡杯装满}} |
| IndustReal | ★★★★☆ | 积木车组装（有装配状态的离散标注） | HoloLens ego | 装配状态标注 | 4TU 直接 | {{D:IndustReal|拼底盘|装轮子·成车}} |
| COM Kitchens | ★★★★☆ | 家庭厨房、未剪辑做菜（平均 16 分钟） | 超广角俯视固定 | 同机位全程 | 需申请†（须由常勤教职员代表研究室） | — |
| VOST | ★★★☆☆ | 切、剥、掰、融化（约 50 种动词） | ego 短片段 | mask | S3 公开 | {{D:VOST|融化黄油|切胡萝卜}} |
| VideoFolding | ★★★☆☆ | 叠衣服（每帧标了已折几次） | 3 台 Kinect 同步 | 其他机位 + 折叠次数 | Nextcloud 公开 | {{D:VideoFolding|俯视·叠 T 恤|左侧视角}} |
| MECCANO | ★★★☆☆ | 组装玩具摩托 | ego | — | 直接 | {{D:MECCANO|装轮子}} |
| HA-ViD / FineBio | ★★★☆☆ | 工业装配箱 / 生物实验 | 多固定（FineBio 为 4K） | 其他机位 | 需申请† | — |
| HowToChange / ChangeIt | ★★★☆☆ | 409 种 / 44 类状态转变（YouTube） | 网络教学视频 | 有初态、终态时间段 | 只给 YouTube ID | 链接见卡片 |
| M3-VOS | ★★☆☆☆ | 融化、凝固、燃烧等相变 | 网络视频为主 | mask | HF 直接 | {{D:M3-VOS|拼立体拼图|油炸（有水印）}} |
| Sound of Water | ★★☆☆☆ | 倒水，液位上升 | 固定手机 | — | HF 直接 | {{D:SoundOfWater|圆柱杯倒满|量杯倒满}} |

### 3.4 户外位移（车、人、动物）　→ [notes/agent_reports/locomotion_outdoor.md](notes/agent_reports/locomotion_outdoor.md)

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | 获取 | Demo |
|---|---|---|---|---|---|---|
| MEVA | ★★★★★ | 停车场：车进出、停放，人上下车，搬东西 | 固定多视角重叠 + PTZ 巡航 + 无人机 | 重叠的固定机位 | 公共 S3 直接，CC BY 4.0 | {{D:MEVA|车进出车位|PTZ 巡航}} |
| TeamTrack | ★★★★☆ | 足、篮、手球全场球员位置 | 鱼眼全景 + 俯视无人机 | 全景内每人都有框 | HF 第三方镜像 / Kaggle | {{D:TeamTrack|无人机俯视全场|鱼眼全景 3664×564}} |
| WILDTRACK | ★★★★☆ | 广场行人 | 7 台同步标定固定 | 其他机位 + 地面坐标 | 直接下载 | {{D:WILDTRACK|C1|同步 C5}} |
| Street Scene | ★★★★☆ | 路边停车、开走，行人和骑车人 | 高处固定 | 同机位全程 | Zenodo（49 GB，可用 range 抽取） | {{D:StreetScene|街景}} |
| CDnet2014（间歇运动类） | ★★★☆☆ | 清完车上的积雪后开走、车开进车位停下 | 固定监控 | 前景 mask | 直接 | {{D:CDnet2014|雪地车开走|车入位停下}} |
| SoccerNet GSR | ★★★☆☆ | 转播镜头摇移，球员出画、入画 | 移动转播相机 + 标定 | 只有画内 | HF 直接 | {{D:SoccerNet_GSR|转播跟拍}} |
| UA-DETRAC | ★★★☆☆ | 公交进站离站、路口走走停停 | 固定交通相机 | 轨迹 | HF 镜像 | {{D:UA-DETRAC|公交站|路口}} |
| MOT17 / CroHD | ★★★☆☆ | 行人、密集人群 | 多为固定 | 轨迹 | 直接（可用 range 抽取） | {{D:MOT17_MOT20|步行街}} · {{D:CroHD|密集人群}} |
| VisDrone | ★★★☆☆ | 无人机俯视路口车流 | 无人机 | 轨迹 | HF 镜像 | {{D:VisDrone|俯视路口|斜视路口}} |
| Boreas | ★★★☆☆ | 同一路线一年跑多次：停的车、施工、积雪都不一样 | 车载前视 + 精确位姿 | 另一次经过 | 公共 S3 | {{D:Boreas|夏季起点|冬季同一路线}} |
| MammAlps | ★★★☆☆ | 野生动物进出画面 | 相机陷阱，多视角 | 其他机位 | Zenodo | {{D:MammAlps|夜间红外·鹿|同一事件另一机位}} |
| KABR | ★★★☆☆ | 斑马、长颈鹿移动 | 无人机悬停，4K/5.4K | 全幅画面 | HF，CC0 | {{D:KABR|斑马走动}} |
| ETH/UCY | ★★☆☆☆ | 俯视行人、电车进站离站 | 固定 | 世界坐标轨迹 | 直接 | {{D:ETH_UCY|Hotel 电车站|ETH 入口}} |
| VIRAT / PANDA / Stanford Drone / PKLot | ★★☆–★★★ | 停车场 / 十亿像素人群 / 校园俯视 / 车位占用 | 固定 / 阵列 / 无人机 / 定时拍照 | 轨迹 / 标签 | 要点协议、注册，或单文件太大 | — |

### 3.5 延时、自然、长期变化　→ [notes/agent_reports/timelapse_nature.md](notes/agent_reports/timelapse_nature.md)

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | 获取 | Demo |
|---|---|---|---|---|---|---|
| PhenoCam | ★★★★★ | 四季物候、农田翻耕播种收割、积雪 | 长期固定（多年，每 30 分钟一张） | 同机位全程 | 直接，CC BY 4.0 | {{D:PhenoCam|哈佛森林一年|玉米田一年}} |
| SkyFinder / AMOS | ★★★★☆ | 楼从框架到完工、季节变化、小镇广场 | 固定 webcam（1–2 年） | 同机位 | Zenodo 直接 | {{D:SkyFinder_AMOS|校园楼施工+季节|小镇广场}} |
| ChronoMagic-Pro / ProH | ★★★★☆ | 施工、下雪后入夜、开花、融化 | 混合，大量固定机位延时 | 同机位 | HF 直接（分卷 zip 可用 range 抽取） | {{D:ChronoMagic-ProH|下雪的街景入夜|工地开挖到盖楼}} |
| FIgLib | ★★★★☆ | 野火：烟柱出现、变大 | 山顶固定广角，3072×2048 | 同机位 + 多个站点 | 直接，CC BY-NC | {{D:FIgLib_HPWREN|Whittier 2017|Palisades 2025}} |
| GrowFlow | ★★★★☆ | 植物生长 4.5 天 | 转台，每个时间步 50 视角 | 其他视角的真图 | HF 直接 | {{D:GrowFlow|固定视角 70 步|转台两圈对比}} |
| ChronoMagic (MagicTime) | ★★★☆☆ | 开花、冰融化、烘焙 | 多为固定棚拍 | 同机位 | HF 直接 | {{D:ChronoMagic|冰块融化|百合开花}} |
| Aberystwyth Leaf | ★★★☆☆ | 拟南芥 36 天生长，期间有收割 | 固定俯拍，每 15 分钟一张 | 同机位 | Zenodo | {{D:AberystwythLeaf|36 天生长和收割}} |
| SpaceNet 7 | ★★★☆☆ | 卫星月度图：新城区建起来 | 俯视卫星 | 建筑 ID | 公共 S3 | {{D:SpaceNet7|沙漠新城区|城市扩张}} |
| Glacier Schiaparelli | ★★★☆☆ | 冰川、冰湖、积雪两年 | 固定，5184×3456 | 同机位 | Zenodo | {{D:GlacierSchiaparelli|每周一帧}} |
| BigTime | ★★★☆☆ | 光照：下午到夜里、开灯 | 固定 | 同机位 | 直接 | {{D:BigTime|郊区入夜|室内开灯}} |
| Sky Timelapse / Nordland | ★★☆☆☆ | 云、晴转阴 / 同一铁路四季 | 固定 / 车头移动 | 同机位 / 另一季节 | HF | {{D:SkyTimelapse|晴转阴|海边黄昏到起雾}} · {{D:Nordland|秋|同一位置的冬}} |

### 3.6 出视野、遮挡、360°、4D　→ [notes/agent_reports/out_of_view_4d.md](notes/agent_reports/out_of_view_4d.md)

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | 获取 | Demo |
|---|---|---|---|---|---|---|
| CMU Panoptic | ★★★★★ | 聚餐：披萨被吃、杯盘挪动、人出画再回来 | 穹顶 31 路 HD + 480 路 VGA，同步 | 其余 30 路 HD + 3D 骨架 | 直接（可以只下单个机位） | {{D:CMU_Panoptic|俯视·开局|同机位 4 分钟后}} |
| 360-1M | ★★★★☆ | 110 万段 360° YouTube（施工延时、厨房直播……） | 360° | 完整 | 元数据在 HF；视频要自己从 YouTube 取 | 链接见卡片 |
| Leader360V | ★★★★☆ | 360°，带实例分割和 track | 360° | 完整 + mask / ID | HF（目前只有 13 段样例） | {{D:Leader360V|餐厅送餐|橡皮艇越过接缝}} |
| IntPhys 2 | ★★★★☆（eval ★★★★★） | 相机移开期间物体掉进箱子 | UE5 合成 | possible / impossible 成对 | HF；**只能用于评测，禁止训练生成模型** | {{D:IntPhys2|possible|impossible}} |
| Perception Test | ★★★★☆ | 杯子游戏、物体放进容器 | 多为固定，部分移动 | 遮挡标注 + 答案帧 | GCS 直接 | {{D:PerceptionTest|固定机位|移动机位}} |
| PointOdyssey | ★★★★☆ | 合成长视频，人、动物、机器人出画再回来 | 仿真移动相机 + 位姿 | 3D 轨迹 | HF 直接 | {{D:PointOdyssey|机器人出画又回来|教室里人物进出}} |
| LaSOT | ★★★★☆ | 目标出画、完全遮挡、回来（逐帧标签） | 手持为主 | 只有回来时的框 | HF 直接 | {{D:LaSOT|袋鼠两次出画|狗被遮挡}} |
| MOSEv2 | ★★★★☆ | 目标消失、重现 | 真实视频 | mask | HF 直接 | {{D:MOSEv2|狼群抢食|猴群离开又回来}} |
| TCOW | ★★★★☆ | 鸭子被杯子罩住、随杯子移动；手持转开再转回 | Kubric + 真实 | mask | 直接 | {{D:TCOW|杯子罩住鸭子|转开再转回}} |
| Aria Digital Twin | ★★★★☆ | 物体被搬动，逐帧 6DoF | ego + digital twin | 物体位姿 | gated† | — |
| Physics-IQ | ★★★☆☆ | 倒饮料、球滚到盒子后面 | 3 台同步固定 4K | 其他机位 | GCS；公开 benchmark，拿来训练会污染评测 | {{D:Physics-IQ|球滚到盒子后面|倒红色饮料}} |
| N3DV | ★★★☆☆ | 切牛肉、倒马天尼 | 18–20 机位前向阵列 | 其他机位 | GitHub Release | {{D:N3DV|切牛肉|倒马天尼}} |
| MultiCamVideo | ★★★☆☆ | UE5 人物动画，10 条相机轨迹同步 | 仿真多视角 + 位姿 | 其他轨迹 | HF 直接 | {{D:MultiCamVideo|相机转开·人物出画|同一时刻另一条轨迹}} |
| Kubric-4D (GCD) | ★★★☆☆ | 物体被抛下后静止，16 个视角 | 仿真多视角 | 另外 15 个视角 | S3 直接 | {{D:Kubric4D_GCD|view4|同一时刻 view10}} |
| LVOS / Stereo4D / EgoPoints + OSNOM | ★★★☆☆ | 长时消失重现 / VR180 + 3D 轨迹 / ego 出画重识别 | 真实 / 移动 + 位姿 / ego | mask / 轨迹 / 评测 GT | Drive 配额超限 / YouTube / Dropbox | 链接见卡片 |

### 3.7 仿真、游戏、机器人　→ [notes/agent_reports/sim_robot_game.md](notes/agent_reports/sim_robot_game.md)

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | 获取 | Demo |
|---|---|---|---|---|---|---|
| OverSeer Minecraft | ★★★★★ | 立柱、砌墙、放水、挖矿；有 revisit 模式 | 2 玩家 ego + 6 固定辅助相机，带 pose / FOV | 辅助相机 + 另一玩家 | HF（1.37 TB，Apache-2.0） | {{D:OverSeer_Minecraft|固定辅助相机拍建造|同一集玩家视角}} |
| DROID | ★★★★★ | 真实家庭里开抽屉放东西等 | 2 外部固定 + 腕部 | 外部机位 | 公共 GCS，CC BY | {{D:DROID|外部机位·开抽屉放吸管|同一集腕部}} |
| Solaris | ★★★★☆ | bot 盖房、挖矿；自带 oneLooksAway / bothLookAway 评测集 | 2 玩家 ego + pose | 另一玩家 | HF 直接 | {{D:Solaris_Minecraft|看别人立石柱|同一集搭建者}} |
| BEHAVIOR-1K | ★★★★☆ | 50 种家务：扔垃圾、收进柜子关门 | 头部 + 腕部，OmniGibson 可回放 | 可重渲染 | HF 直接 | {{D:BEHAVIOR-1K|汽水罐扔进垃圾桶}} |
| CALVIN | ★★★★☆ | 滑门、抽屉、灯、LED、方块，状态保持 | 固定 + 夹爪，PyBullet | 每帧 24 维完整状态 | 直接 | {{D:CALVIN|固定相机 60 s|同一窗口夹爪相机}} |
| WorldMem Minecraft | ★★★★☆ | 放下方块后走开再回看；光源旁的雪化成冰或水；下雨、昼夜 | ego + pose（有游戏 HUD） | 可再生成 | HF（451 GB） | {{D:WorldMem_Minecraft|走开再回看·方块还在|放南瓜灯·旁边的雪化了}} |
| VPT contractor + BASALT | ★★★★☆ | 真人从零盖房子、昼夜交替 | ego + pose | — | Azure 直接 | {{D:VPT_Minecraft|白天立墙|夜里完工}} |
| RH20T | ★★★★☆ | 147 种真实操作任务 | 8–10 固定 + 腕部 | 其他机位 | Google Drive / HF（320×180） | {{D:RH20T|俯视·抽纸巾|同一集侧视}} |
| PhysicalAI-SmartSpaces | ★★★☆☆ | 仓库里人、叉车、AMR 走动 | 多固定机位 + 3D GT（合成） | 其他相机 + 3D | HF 直接 | {{D:PhysicalAI-SmartSpaces|仓库}} |
| RoboCasa | ★★★☆☆ | 厨房开关柜门、盖盖子 | 2 第三人称 + 腕部，MuJoCo | 可重渲染 | 官方脚本 / HF | {{D:RoboCasa|盖盖子}} |
| Bench2Drive (CARLA) | ★★★☆☆ | 事故、施工、行人横穿 | 6 路环视 + BEV | 其他相机 | HF | {{D:Bench2Drive_CARLA|前视·经过事故|同一 clip 后视}} |
| MOTSynth (GTA) | ★★★☆☆ | 行人 | 多为固定 | 3D 轨迹 | MOTChallenge（可用 range 抽取） | {{D:MOTSynth_GTA|广场行人}} |
| Language-Table / BridgeData V2 | ★★★☆☆ | 推积木成形 / 开微波炉 | 固定 | 积木位姿 / 其他机位 | GCS / 直接 | {{D:Language-Table|推成三角形}} · {{D:BridgeData_V2|开微波炉}} |
| AI2-THOR / ALFRED、SHIFT | ★★–★★★ | 切片、加热 / 天气和时间连续变化 | 可重渲染 / 车载多视角 | 可重渲染 | 7z 大包 / 服务器已失效 | — |
| GF-Minecraft / 1X World Model | ★★☆☆☆ | 天气光照渐变 / 人形机器人把东西放进盒子 | ego | — | HF | {{D:GF-Minecraft|雨天日出}} · {{D:1X_WorldModel|放进收纳盒}} |

### 3.8 2025–26 年 world model 新工作：记忆、out-of-view 数据和 benchmark　→ [notes/agent_reports/worldmodel_recent.md](notes/agent_reports/worldmodel_recent.md)

- **LiveBench 至今没有公开**：LiveWorld README 的 TODO 没勾，World-P³（2612.08479）也写了 "scenes and metric code are not public"。
- 2026 年拿 GT 主要有三条路：真实 360° 视频重投影（PersistBench、OmniPersist、Sekai2）、真实固定机位摇开再摇回（MemoBench）、仿真（UE5、CARLA、Kubric、Blender、Minecraft）。其余 benchmark 没有 GT 视频，靠 VLM 打分。
- 卡片里另有 60 多篇相关论文的表（多数自建数据没有发布），以及从 Koala-36M、Panda-70M、HowTo100M 等大库里挖状态变化片段的过滤 recipe。

| 数据集 | 推荐 | 变了什么 | 相机 / 形态 | 离开期间的 GT | 获取 | Demo |
|---|---|---|---|---|---|---|
| MemoBench | ★★★★★ | 真实：燃烧、溶解、扩散、融化、滴落等 30 种过程；UE5：人、动物、车跑出画面 | 真实：固定位置摇开再摇回；UE5：第一人称 | 真实回看帧 + 出画 / 回画帧号 + 位姿 | HF 直接（61.6 GB，MIT）；真实部分只有 164 段，每段几秒 | {{D:MemoBench|纸巾燃烧·摇开再摇回|高锰酸钾扩散|UE5·猪跑出画面再出现}} |
| HM-World | ★★★★☆ | 49 种人和动物走出画面再回来（只有位移） | UE5，相机和主体轨迹解耦，带位姿 | 渲染帧 + 逐帧出画 / 入画标注 | HF 直接（369 GB，Apache-2.0；分卷 tar.gz 只能顺序读） | {{D:HM-World|城市·牛出画再入画|屋顶·两人出画再回来}} |
| Sekai2 Panoramic | ★★★★☆ | 城市、公园步行：行人、车、光影；路线会绕回同一地点 | 8K 360° 手持，带位姿；拍摄者入镜 | 完整（360°） | ModelScope 直接（约 1.5 TB / 173 个文件，单文件 2–16 GB） | {{D:Sekai2_Panoramic|花园·第一次经过|约 2 分钟后绕回同一花园}} |
| ReMind1M | ★★★★☆ | Kubric 刚体碰撞；生成视频里倒油、注水、切菜等 100 多种事件 | Kubric：原地摇开再回；生成的 camera loop | Kubric 是真 GT；生成部分是伪 GT | HF 直接（约 557 GB，非商用） | {{D:ReMind1M|Kubric·摇开再回·物体被撞开|生成·倒油 camera loop（伪 GT）}} |
| Nostos (CARLA) | ★★★☆☆ | 跟车绕一圈回到起点，周围交通在动 | CARLA 跟车视角，带位姿、深度、移动物体 mask | 渲染帧 | HF 直接（47.6 GB，CC BY 4.0） | {{D:Nostos_CARLA|跟车绕圈回到起点}} |
| PAWA | ★★★☆☆ | 多人 Minecraft 建房、建塔：你看别处时别人一直在改世界 | 每个玩家的 POV + 同原点 360° + 自由 observer 相机 | 完整（可重渲染） | gated†（≥1.47 TB，CC BY-NC）；demo 取自公开项目页 | {{D:PAWA|64 人会话·自由 observer 相机}} |
| WROP | ★★★☆☆ | 小球滚到屏风后再出来；屏风遮住物体再移开 | Blender，固定机位为主；生成器开源 | input + GT 续写 | HF 直接（214 GB，CC BY-NC） | {{D:WROP_ObjectPermanence|球滚过屏风|滑动屏风遮住再移开}} |
| FloWM BlockWorld / MNIST World | ★★★☆☆ | 方块在房间里匀速运动、撞墙反弹 / 数字漂移 | 第一人称离散转头（128 px）/ 32 px 窗口 | 完整状态（俯视图） | HF 直接 | {{D:FloWM_BlockWorld|第一人称|同一集俯视全状态|textured·第一人称|textured·俯视}} · {{D:FloWM_MNISTWorld|32 px 窗口}} |
| PersistBench | ★★★☆☆ | 行人、车离开透视视野后继续运动（1000 dynamic + 1000 static） | 在 360° 视频上采样透视轨迹 | 完整（360°） | HF 只有元数据（3.4 GB，CC BY-NC）；画面要从 YouTube 重建 | 链接见卡片 |
| EvoWorld | ★★★☆☆ | 移开 → 视野外发生事件 → 移回看结果 | 生成视频 | 伪 GT（生成） | gated†（621 GB，research-only） | — |
| MIND / Context-as-Memory | ★★☆☆☆ | 场景是静态的，只能当"世界不该变"的对照组 | UE5 移动相机，带位姿 | 渲染的 revisit 帧 | HF 直接（37 GB / 340 GB） | {{D:MIND|第三人称·美术馆 revisit|第一人称·演播室环顾}} · {{D:ContextAsMemory|古镇漫游（稀疏抽帧）}} |
| 只能做评测：STEVO-Bench、PlayWorld、WRBench、WorldMemBench、R2M-Bench、MIST | ★★–★★★ | 遮挡、关灯、相机转开期间的演化 | 只有首帧 + prompt + 相机路径 | 无（VLM 打分） | HF 直接 | 没有视频，链接见卡片 |

WorldMem（Minecraft）见 3.7。

---

## 4. 需要申请或 gated、但值得申请的

我没有替你签任何协议，也没有填表。按价值排序：

1. **COM Kitchens**：家庭厨房超广角固定机位，未剪辑，平均 16 分钟。须由常勤教职员代表研究室申请，每年交一次利用报告。https://www.nii.ac.jp/dsc/idr/rdata/COM_Kitchens/
2. **Toyota Smarthome Untrimmed**：老人一整天的真实日常，7 台固定 Kinect。INRIA 表单。https://project.inria.fr/toyotasmarthome/
3. **Ego-Exo4D / Ego4D**：在 lab22.ai 签 license，约 2 天审批。
4. **Aria Digital Twin / AEA / Nymeria**：官网填邮箱。ADT 有物体逐帧 6DoF，是唯一带"物体位置随时间变化"真值的室内视频。
5. **VIRAT**：data.kitware.com 上点同意协议即可（你自己点）。
6. **EvoWorld-Data / Bench**：约 1.2 万条生成的"移开 → 视野外事件 → 移回"视频（伪 GT），HF 上点同意即可；research-only，621 GB。
7. **PAWA**：多人 Minecraft，每个玩家的 POV + 同原点 360° + 自由 observer，可重渲染；HF 上点同意即可，CC BY-NC，≥1.47 TB。
8. **SpatialVID**（LiveWorld 训练数据来源之一）：HF 上同意条款并填表。
9. 其他：HOMAGE、HA-ViD、FineBio、PANDA、CityFlow、Tasty Videos V2、SelfCap、360+x、SA-V、TAO-Amodal、Animal Kingdom（各自卡片里有链接）。

---

## 5. 下一步建议

1. **先做一个小 pilot**：每种形态挑一个，用同一套 look-away / look-back 协议切出几十对样本，人工看一遍。
   - 固定机位裁剪：CASTLE、MEVA、EPFL-Kitchen、PhenoCam、EatSense
   - 多视角：CMU Panoptic、Assembly101
   - 360°：Sekai2 Panoramic（可直接下载）、Leader360V 样例
   - 仿真：OverSeer、CALVIN、HM-World
2. **评测**：
   - 有 GT：MemoBench（真实摇开再摇回，带出画、回画帧号）、IntPhys 2（只能 eval）、Perception Test、Solaris 的 oneLooksAway / bothLookAway、TCOW。
   - 没有 GT、靠 VLM 打分：STEVO-Bench、PlayWorld 的 outsight 子集、WRBench。LiveBench 没有公开，没法直接和 LiveWorld 论文里的数字对齐。
3. **规模化来源**：
   - 真实视频挖掘：[worldmodel_recent.md](notes/agent_reports/worldmodel_recent.md) 第 3 部分有完整 recipe（关键词正则 → 固定机位过滤 → VLM 复核持久变化 → crop-pan 造对）。池子按优先级：ChronoMagic-Pro（mp4 直接托管）、Koala-36M、Panda-70M、HowTo100M + Action100M、OpenVid-1M；除 ChronoMagic 和 OpenVid 外都只给 YouTube ID。
   - 360°：Sekai2 Panoramic（173 段，20 h）；MUGEN（1,318 h，只发了标注）和 360-1M（110 万段）的视频都要从 YouTube 取。
   - 仿真：HM-World（59K 段）、ReMind1M 的 Kubric look_return 子集。
4. **license 注意**：
   - IntPhys 2 禁止训练生成模型；CASTLE、MPII 禁止再分发；Physics-IQ、MemoBench 是公开 benchmark，拿来训练会污染评测。
   - 非商用：ReMind1M、WROP、PersistBench、PAWA；EvoWorld 只限研究。
   - EgoLife 画面有烧录的时间戳和人名。
   - Ego4D 的 demo 取自第三方托管的 EgoSchema 片段。

---

## 6. 文件和工具

- `notes/agent_reports/*.md`：每个数据集的详细卡片（规模、license、怎么用、缺点、跨范围线索、放弃的候选及原因）
- [notes/demo_index.md](notes/demo_index.md)：全部 demo 的时长、分辨率、大小（自动生成）
- `tools/remote_zip.py`：用 HTTP Range 从远程大 zip（含分卷）里只抽单个文件，不用整包下载
- `tools/render_list.py`：把 `notes/DATA_LIST.template.md` 渲染成本文件，并检查有没有 demo 文件夹漏掉
- 工具环境用 project 下的 miniforge3。`envs/lyra2/bin/` 里有 ffmpeg、ffprobe、hf；系统自带的 ffmpeg 是坏的。

## 维护记录
- 2026-12-08 第 1 轮：建单子；本地 9 个数据集做了 demo；7 路并行搜索，按任务和形态分类；所有 demo 统一转成 H.264 yuv420p；合并了重复的 demo 文件夹（MPII Cooking 2、CMU-MMAC）。
- 2026-12-08 第 1 轮补充：并入 2025–26 年 world model 新工作（3.8 节；MemoBench、Sekai2 Panoramic、HM-World 进总览）；两个 WorldMem demo 文件夹合并为一个；又有 3 个 yuvj420p 片段转成 yuv420p；顶部的 demo 统计改为渲染时自动生成。
