# timelapse_nature：自然/环境过程类数据集调研（live world）

范围：time-lapse（植物生长、开花、融化、施工、云/天空）、光照/天气/昼夜/季节（长期 webcam 档案）、火/烟/水，以及固定地点的长期变化。
共 15 张卡片，按推荐度排序；其中 12 个数据集有 demo，一共 22 个 mp4，总计约 160 MB，都放在 `/sfs/gpfs/tardis/project/sds-rise/ethan/live_world/demos/` 下。所有 demo 都已用 ffprobe 检查过：≤30 MB、≤60 s、≤1080p，且没有额外加框、字幕或拼接。图像序列类的 demo 是我按时间顺序拼成的 mp4，帧率在每张卡片里写明。
小结：最适合做 look-away / look-back 的是“长期固定机位 + 大画幅”的数据，即 PhenoCam、SkyFinder/AMOS、FIgLib、ChronoMagic-ProH 中的固定机位片段。

### PhenoCam Network / PhenoCam Dataset v2.0–v3.0 (Scientific Data 2019；v3.0 ORNL DAAC 2025)
- 链接: https://phenocam.nau.edu/webcam/ ｜ https://doi.org/10.1038/s41597-019-0229-9 （v2.0 论文；v3.0 影像 DOI 10.3334/ORNLDAAC/2364，引用信息见 https://phenocam.nau.edu/webcam/fairuse_statement/ ）
- 状态变化: 落叶林物候（冬季光秃→展叶→全绿→秋色→落叶）、积雪出现/融化、农田翻耕→播种出苗→作物长高→枯黄→收割→裸地→下雪；另外每 30 分钟一张，也能看到昼夜光照和天气变化
- 规模: v2.0 有 393 个站点、约 1,783 site-years（2000–2018）；v3.0 延伸到 2023 年（站点数未确认）；网络 API 当前登记了 1,095 台相机；白天一般每 30 分钟一张（间隔因站点而异）；分辨率因相机而异（实测有 1296×960、1280×1024）
- 相机: 固定机位（塔顶/杆顶长期架设，同一视角持续多年）
- 获取: 直接下载。`https://phenocam.nau.edu/data/archive/<site>/<yyyy>/<mm>/<site>_yyyy_mm_dd_hhmmss.jpg` 不用登录，已实测；每月的浏览页会列出每天的 midday 图。ORNL DAAC 另有按 site-month 打包的 tar.gz（v2.0 共 19,312 个）。总大小未确认；CC BY 4.0
- 怎么用: 在大图上裁一个虚拟相机窗口：t0 看区域 A，平移到区域 B（或移出画面）停留 N 小时/天/月，再回看 A，真实的 t1 帧就是 GT。同一站点有多年数据，look-away 间隔可以从 30 分钟取到几个月。农田站点（如 uiefmaize）有播种、收割这类离散事件，适合检验“离开期间发生了什么”
- 缺点: 分辨率中等（多为 1–1.3 MP）；左上角有 PhenoCam 自带的信息条；有雨滴、起雾或镜头偶尔被遮挡；部分站点换过相机或微调过角度；场景都是植被，没有人或物体交互
- Demo: `demos/PhenoCam/demo1_harvard_forest_2019_daily_leafout_autumn_leafoff.mp4` — Harvard Forest 2019 年每天 1 张 midday 图（350 帧）：光秃→春季展叶→盛夏浓绿→秋色→落叶，43.8 s，972×720@8fps（原图 1296×960）；`demos/PhenoCam/demo2_uiefmaize_2018_daily_planting_growth_harvest_snow.mp4` — UIUC Energy Farm 玉米田 2018 年每天 1 张（365 帧）：积雪→翻耕裸地→出苗→玉米长到一人多高→枯黄→收割机入画→残茬→再下雪，45.6 s，1280×1024@8fps
- 推荐度: ★★★★★

### SkyFinder（AMOS 子集）/ AMOS (WACV 2016 / CVPR 2007)
- 链接: https://mvrl.github.io/SkyFinder/ （数据 https://zenodo.org/record/5884485 ；AMOS 全集 https://mvrl.cse.wustl.edu/datasets/amos/ ）｜ https://doi.org/10.1109/WACV.2016.7477637 ；AMOS: https://mvrl.github.io/pdf/jacobs2007amos.pdf
- 状态变化: 季节（积雪↔无雪、树叶枯荣）、天气、昼夜光照；部分相机拍到持久变化，例如 cam 260 校园里一栋楼从钢框架到完工，cam 10917 小镇广场的节日装饰和冬季停用的喷泉
- 规模: SkyFinder 有 53 台全年静止的 AMOS 相机、约 90,000 张图，每台约 1 年（实测 cam 260 有 3,238 张、cam 10917 有 3,568 张，各跨近 2 年），每天只有几张且时间不规则（实测每天 ≤5–9 张）；分辨率因相机而异（实测 1280×720、1280×960）。AMOS 全集有数亿张、约 55 TB（页面没写相机数）
- 相机: 固定机位（公开网络摄像头）
- 获取: SkyFinder 在 Zenodo 直接下载，按相机分 zip（8–585 MB），共 10.5 GB，CC BY 4.0；AMOS 全集需填 Google 表单申请（Google Drive），页面没写 license
- 怎么用: 每天取同一时刻的一帧拼成日更 time-lapse，再裁窗口做天到月级的 look-away，回看帧就是 GT；AMOS 全集时间更密，可以做到小时级
- 缺点: SkyFinder 采样稀疏且不规则，做不了小时级；不少相机有台标或时间戳水印（如 FOX5 那台），偶尔有 PTZ 晃动或缩放变化（如 cam 10917）；分辨率中等；AMOS 全集要申请而且很脏，需要自己挑稳定相机（TLGAN 的 repo 里有一份 good_cams.txt 可参考）
- Demo: `demos/SkyFinder_AMOS/demo1_cam260_campus_building_construction_seasons_daily.mp4` — cam 260 校园俯瞰，2013-01→2014-10，每天取 16:30 UTC 附近 1 帧（325 帧）：中间一栋楼从框架、裹蓝色防水膜到砖墙完工，同时经历两轮积雪↔夏绿，40.6 s，1280×720@8fps；`demos/SkyFinder_AMOS/demo2_cam10917_town_square_seasons_snow_foliage_daily.mp4` — cam 10917 欧洲小镇广场，2011-08→2013-08，每天取 11:00 UTC 附近 1 帧（463 帧）：树叶荣枯、积雪、喷泉夏季摆花冬季停用，57.9 s，960×720@8fps（原 1280×960）
- 推荐度: ★★★★☆

### ChronoMagic-Pro / ChronoMagic-ProH（+ ChronoMagic-Bench）(NeurIPS 2024 D&B Spotlight)
- 链接: https://pku-yuangroup.github.io/ChronoMagic-Bench/ ｜ https://arxiv.org/abs/2406.18522
- 状态变化: metamorphic time-lapse（Bench 把 prompt 分成 4 大类、75 个子类），包括建筑施工、昼→夜、云和天气、积雪、开花、融化、烘焙、植物生长等。ProH 的 caption 里提到 construction 的有 22,954 条，cloud 8,902 条，night 9,357 条，snow 2,141 条
- 规模: Pro 有 460K 段 720p 片段，来自 66,226 个 YouTube 原视频，约 30K 小时（论文 Table 2）；ProH 我实测有 144,654 段，来自 24,712 个源视频，解压后约 718 GB，720p、25/30fps；Bench 有 1,649 条 prompt 和对应的真实参考视频
- 相机: 混合。固定机位 time-lapse 很多（施工监控、城市延时、天空），也有手持、航拍和游戏录屏
- 获取: HF 直接下载。ChronoMagic-Pro 2.06 TB（64 个 32 GB 分卷 zip），ChronoMagic-ProH 716 GB（23 个分卷），Bench 参考视频 12.5 GB；CC-BY-4.0（源视频为 YouTube CC BY）
- 怎么用: 先用 caption 关键词加背景静止检测，筛出“固定机位且有持久变化”的片段，再做虚拟相机平移的 look-away/look-back，GT 就是真实的后续帧。分卷 zip 不必整体下载：用 HTTP Range 读出末尾的 central directory，就能按需抽取单个 mp4。我就是这样抽的，脚本在 `/tmp/claude-15556642/s/459570759181/scratchpad/scripts/remote_zip.py`
- 缺点: 噪声很大。ProH 中有 63,273 条 caption 含 unchanged，3,146 条是 Minecraft，另有大量游戏、手持和硬切镜头；源视频常带水印或字幕；有的施工片段中途重新架过相机；体量巨大
- Demo: `demos/ChronoMagic-ProH/demo1_snowfall_street_day_to_night.mp4` — 78abgkmfRqo.0：高位固定街景，开始下雪→路面和停车场积雪→黄昏→路灯夜景，59.9 s，1280×720@30fps；`demos/ChronoMagic-ProH/demo2_construction_site_excavation_to_building_2xspeed.mp4` — KV3wcnMOs30.1：高位固定的施工监控相机，基坑开挖→打桩→多层楼结构成型（中途机位小幅调整过一次）。原片 100 s，抽帧 2× 加速到 50.3 s，1280×720@25fps
- 推荐度: ★★★★☆

### FIgLib — HPWREN Fire Ignition images Library (Remote Sensing 2022)
- 链接: https://www.hpwren.ucsd.edu/FIgLib/ （数据索引 https://cdn.hpwren.ucsd.edu/HPWREN-FIgLib-Data/index.html ）｜ https://doi.org/10.3390/rs14041007 （arXiv 2112.08598）
- 状态变化: 野火起火。起火前 40 分钟到起火后 40 分钟，画面从无烟到烟柱出现，并持续变大、漂移
- 规模: 528 个序列（2016–2026，仍在更新），每个约 81 帧、每分钟 1 帧；主流 mobo-c 相机为 3072×2048，早期 iqeye 分辨率较低；论文版本约有 25,000 张带标签的图；每个序列另附全分辨率 MP4（4 fps）
- 相机: 固定机位（山顶广角 fixed-FoV，有彩色和单色/近红外 mobo-m 两种成像器；同一场火常被多个站点同时拍到）
- 获取: 直接下载（每个序列有 jpg 和 mp4，另有整序列 tgz）；总大小未确认（官方只说 many GB）；CC BY-NC 4.0（HPWREN 存档数据）
- 怎么用: 3072×2048 的广角大图很适合裁虚拟相机：起火前看别处，几十分钟后回看起火方向，真实帧就是 GT。文件名里带有相对“烟柱可见时刻”的秒数偏移（如 `_-02400`、`_+00000`），可以精确控制 look-away 区间；同一场火的多台相机还能做跨视角 GT
- 缺点: 每段只有 80 分钟，变化基本只有烟；较新的相机画面顶部有相机自带的时间戳文字和 HPWREN 水印；license 不允许商用
- Demo: `demos/FIgLib_HPWREN/demo1_whittier_fire_2017_smoke_plume_80min.mp4` — 2017-07-08 Whittier Fire（syp-n-mobo-c）：前半段是晴朗的山谷全景，后半段烟柱出现并长成巨大的烟团，20.25 s，1620×1080@4fps（从 3072×2048 下采样）；`demos/FIgLib_HPWREN/demo2_palisades_fire_2025_smoke_plume_80min.mp4` — 2025-01-07 Palisades Fire（dwpgm-s-mobo-c）：海岸山地视角，烟柱在中段出现并迅速扩大（顶部有相机自带的文字条），20.25 s，1620×1080@4fps
- 推荐度: ★★★★☆

### GrowFlow 多视角植物生长 timelapse (arXiv 2026，venue 未确认)
- 链接: https://weihanluo.ca/growflow/ （数据 https://huggingface.co/datasets/weihan1/growflow_data ）｜ https://arxiv.org/abs/2602.08958
- 状态变化: 植物生长（玉米幼苗长高、展叶；paperwhite 和玫瑰生长、开花），不断长出新的几何结构
- 规模: 真实采集 3 株（corn / paperwhite / rose）。每个时间步转台转一圈，拍 50 个视角（1200×1200），附 COLMAP sparse。公开的 corn 有 70 个时间步，跨约 4.5 天（2025-12-20→12-24，相邻约 1.5 h；硬件采集间隔为 15 min，公开的是 subset4）。另有 7 个合成场景（clematis、tulip、plant1–5）
- 相机: 单相机 + 自动转台（等效于多视角，带标定位姿）；合成部分可以任意渲染
- 获取: HF 直接下载。captured.tar.zst 8.04 GB（单文件超过 3 GB，我只流式读了前 2.8 GB）+ synthetic.tar.zst 1.65 GB；license 未声明
- 怎么用: 每个时间步都有 50 个真实视角。t0 看视角 A，转到视角 B 期间时间推进，t1 回到 A，GT 是真实图像，这是真正的多视角 out-of-view GT。也可以当 4D 一致性评测
- 缺点: 规模极小（只有 3 株真实植物）；黑背景棚拍、单个物体；转台转的是植物，所以光照相对植物在变
- Demo: `demos/GrowFlow/demo1_corn_growth_fixed_view_70timesteps_4.5days.mp4` — 固定视角（frame00001）的 70 个时间步：玉米幼苗从一指高长成细长展开的叶片，11.7 s，1080×1080@6fps；`demos/GrowFlow/demo2_corn_turntable_orbit_day3_then_day5.mp4` — 原始转台 50 视角一圈（12-22 00:00）后接同一圈（12-24 15:49），第二圈植株明显更高，10 s，1080×1080@10fps
- 推荐度: ★★★★☆

### ChronoMagic（MagicTime）(TPAMI 2025)
- 链接: https://pku-yuangroup.github.io/MagicTime/ （数据 https://huggingface.co/datasets/BestWishYsh/ChronoMagic ）｜ https://arxiv.org/abs/2404.05014
- 状态变化: 开花（花苞→盛开）、种子发芽→幼苗、果实成熟、冰块融化、面包/蛋糕烘焙、Minecraft 建造
- 规模: 2,265 段视频，每段带 caption；多数为 1280×720@30fps，也有竖屏 360×640；平均 11.4 s，总共约 7 小时（ChronoMagic-Bench Table 2）
- 相机: 以固定机位的棚拍/微距 time-lapse 为主，少量推拉镜头和剪辑
- 获取: HF 直接下载，video.zip 2.66 GB，CC-BY-4.0
- 怎么用: 适合物体级的小范围变化。裁剪窗口只看局部（比如一朵花），移开再回看时旁边那朵已经开了；也可以做短程 look-back 评测，caption 能直接当 prompt
- 缺点: 规模小、片段短；不少源视频带水印或天数计数字幕（例如 “36 DAYS” 计时加台标），还有推拉镜头；混有 Minecraft 和烹饪片段（属于其他 scope）
- Demo: `demos/ChronoMagic/demo1_ice_cubes_melting.mp4` — 固定机位，一摞冰块逐渐融化，桌面水渍扩散，59 s，1280×720@30fps；`demos/ChronoMagic/demo2_lily_blooming.mp4` — 黑背景下的百合花束，从全是花苞到全部盛开（底部有很淡的水印），18.2 s，1280×720@29.97fps
- 推荐度: ★★★☆☆

### Aberystwyth Leaf Evaluation Dataset (Zenodo 2016)
- 链接: https://zenodo.org/records/168158 ｜ 数据说明 https://zenodo.org/records/168158/files/aberystwyth-leaf-evaluation.pdf?download=1 （EPSRC 项目数据集，没有找到对应的会议论文）
- 状态变化: 拟南芥从幼苗长成大莲座丛；实验中会定期收割（整株移走，盆变空），这是很明确的持久、离散变化
- 规模: 4 盘，每盘 20 株；俯拍 2560×1920，每 15 分钟一张，每盘约 1,676 张（Tray031 为 2015-12-14→2016-01-18，共 36 天）；共 13,404 张原图，另有叶片 GT、mask 和收割称重数据
- 相机: 固定机位俯拍（机器人温室）
- 获取: Zenodo 直接下载，images_and_annotations.zip 61.6 GB（可以用 HTTP Range 按文件抽取）；CC BY 4.0
- 怎么用: 裁剪窗口只看托盘的一部分，移开后再回看，其他盆的植株已经长大或被收割；15 分钟一张，所以 look-away 间隔从小时到周都能取
- 缺点: 实验室俯拍、场景单一；有昼夜光照周期；单张约 9 MB，下载量大
- Demo: `demos/AberystwythLeaf/demo1_tray031_arabidopsis_daily_growth_and_harvest_36days.mp4` — Tray031 每天中午 1 帧（36 帧）：从小苗长成大莲座丛，期间多盆被收割变空，9 s，1440×1080@4fps（原 2560×1920）
- 推荐度: ★★★☆☆

### SpaceNet 7 / MUDS (CVPR 2021)
- 链接: https://spacenet.ai/sn7-challenge/ ｜ https://arxiv.org/abs/2102.04420
- 状态变化: 城市扩张，新街区、道路、建筑不断出现（少量拆除）；另有季节性植被和云
- 规模: 100 多个 AOI（S3 上 train 60 个 + test_public 20 个），每个约 24 个月度 Planet 镶嵌图（2017–2020），1024×1024、4 m 分辨率；共有超过 1,100 万个带唯一 ID 的建筑轮廓
- 相机: 俯视卫星（月度正射镶嵌）
- 获取: 公共 S3，可按文件直接下载，不需要账号：`s3://spacenet-dataset/spacenet/SN7_buildings/`（浏览器列表 https://spacenet-dataset.s3.amazonaws.com/?prefix=spacenet/SN7_buildings/&delimiter=/ ）；train tar 9.16 GB，test 1.25 GB；CC BY-SA 4.0
- 怎么用: 在 1024² 的图上裁一个俯视窗口平移，几个月后回看，新建筑已经出现；建筑 ID 跟踪可以直接给出变化 GT
- 缺点: 卫星俯视、月度、4 m 低分辨率；有云、雾霾和镶嵌伪影；和地面视角的 world model 域差大（属于 stretch）
- Demo: `demos/SpaceNet7/demo1_desert_new_district_construction_monthly_2017-07_2019-09.mp4` — L15-1203E-1203N 沙漠新城区 26 个月：空地上陆续出现成片住宅和道路，13 s，1024×1024@2fps；`demos/SpaceNet7/demo2_desert_city_expansion_monthly_2018-01_2020-01.mp4` — L15-1296E-1198N 城市边缘 25 个月的扩张，12.5 s，1024×1024@2fps
- 推荐度: ★★★☆☆

### Glacier Schiaparelli time-lapse camera (Journal of Glaciology 2024)
- 链接: https://zenodo.org/records/7962016 ｜ https://doi.org/10.1017/jog.2024.14
- 状态变化: 冰川末端和冰湖、山体与前景积雪的出现和消退，以及天气、光照；时间跨约两年
- 规模: 上方相机的 raw-cam-images-up.zip 共 5,647 张 JPG。2018-03-20→07-22 有 1,544 张（宽 3456 px），2020–2022 有 4,103 张（5184×3456）；拍摄间隔不规则（实测 2020-03→2021-12 平均每天几张，含夜间帧）
- 相机: 固定机位（Canon EOS 1200D 定时拍摄，架在湖边山坡）
- 获取: Zenodo 直接下载，26.3 GB（可以按文件用 Range 抽取）；CC BY 4.0
- 怎么用: 在 5184×3456 的大图上裁窗口，离开几天到几个月再回看，积雪覆盖和冰湖的变化就是 GT；数据还附带气象、冰流速、末端位置等物理量
- 缺点: 只有一个站点；夜间、起雾、镜头有污渍的帧很多，需要过滤；时间只在 EXIF 里；变化较慢
- Demo: `demos/GlacierSchiaparelli/demo1_glacier_front_lake_2020-03_to_2021-12_weekly.mp4` — 大约每周一帧（去掉过暗的帧后剩 64 帧）：冰川和冰湖，山峰与前景的积雪反复出现、消退，16 s，1620×1080@4fps（原 5184×3456）
- 推荐度: ★★★☆☆

### BigTime (CVPR 2018)
- 链接: https://www.cs.cornell.edu/projects/bigtime/ ｜ https://arxiv.org/abs/1804.00582
- 状态变化: 只有光照变化：阳光移动、下午→黄昏→夜晚、室内开灯（室内、室外都有），基本没有几何变化
- 规模: 200 多个时间序列（项目页数字），每个几十帧（实测 30–63 帧）；分辨率不一（640×360 到 1810×1080）；部分来自 AMOS webcam；附 mask 和 skymask
- 相机: 固定机位
- 获取: 直接下载，一个 17.5 GB 的 tar.gz（超过 3 GB，我只流式读了前 700 MB）；license 未声明
- 怎么用: 用于“回看时全局光照必须一致”的训练和评测，比如离开前是白天，回看时应该是黄昏或夜景，而且灯要亮着
- 缺点: 只有光照变化；序列短，时间戳不全；单个文件很大
- Demo: `demos/BigTime/demo1_seq0139_suburb_afternoon_to_night.mp4` — 序列 0139，俯瞰郊区住宅，2007-12-04 16:30→23:50，下午→黄昏→夜晚，11.3 s，1000×636@4fps；`demos/BigTime/demo2_seq0162_indoor_daylight_to_lamplight.mp4` — 序列 0162，客厅从日光变成傍晚的台灯暖光，8.3 s，1810×1080@4fps
- 推荐度: ★★★☆☆

### Sky Timelapse (CVPR 2018)
- 链接: https://sites.google.com/site/whluoimperial/mdgan （代码和数据链接见 https://github.com/weixiong-ur/mdgan ）｜ https://arxiv.org/abs/1709.07592
- 状态变化: 云的生成和消散、晴转阴、日出日落和昼夜交替，少数片段有雾
- 规模: 训练集是 997 个长视频切成的 2,392 个短视频（35,383 个 32 帧 clip）；测试集是 111 个长视频切成的 225 个短视频（2,815 个 clip）；约 127 万张 640×360 的 JPG 帧，没有 fps 信息
- 相机: 多为固定机位（含鱼眼仰拍）
- 获取: 官方放在 Google Drive；HF 镜像 maxin-cn/SkyTimelapse 有 sky_timelapse.zip（29.3 GB，上传者标的是 apache-2.0，原始 license 未声明）；素材来自 YouTube
- 怎么用: 做天空和光照的短程 look-back，比如离开时是晴天，回看时已经转阴或入夜；也可以和地面区域一起裁剪
- 缺点: 分辨率低，没有时间戳；以瞬时的云运动为主，缺少持久的地物变化；个别片段带字幕
- Demo: `demos/SkyTimelapse/demo1_clear_sky_to_overcast_halo.mp4` — 73hcilIuNZo_1：晴空里的太阳→卷层云日晕→全阴。原片 7,328 帧，每 5 帧取 1（5× 加速），48.9 s，640×360@30fps；`demos/SkyTimelapse/demo2_beach_dusk_night_dawn_fog.mp4` — J5rGi1-vSU8_1：海边房屋的固定机位，黄昏→星空夜（屋里亮灯）→黎明→雾墙涌入→阴天，1,329 帧全部保留，44.3 s，640×360@30fps
- 推荐度: ★★☆☆☆

### Nordland (NRK 2013；分割版 Olid et al. 2018)
- 链接: https://nrkbeta.no/2013/01/15/nordlandsbanen-minute-by-minute-season-by-season/ ｜ https://arxiv.org/abs/1808.06516
- 状态变化: 同一条铁路线的四季外观：夏季绿、秋季黄、冬季积雪、春季残雪
- 规模: 4 条各约 10 小时的 1080p 车头视频（每季一条，用 GPS 同步）；HF 上的 fansel/nordland 按 1 fps 抽帧，去掉隧道和停站后每季 28,865 张（1920×1080）
- 相机: 移动相机（列车车头），多次通行（multi-traversal）
- 获取: 原始视频是 NRK 发布的 BitTorrent 种子（放在 Dropbox 上，文章说素材以 Creative Commons 发布，具体条款未确认；评论说部分链接已失效，未验证）；HF 上 fansel/nordland 为 184 GB parquet（CC BY 4.0），Somayeh-h/Nordland 为 47.6 GB（CC BY-NC-SA 4.0）
- 怎么用: 按 frame_id 对齐，可以得到同一地点不同季节的配对 GT，相当于“离开几个月后回到同一位置”；不适合固定机位裁剪
- 缺点: 移动相机，更属于 multi-traversal 那个范围；只有 4 个时间点；1 fps 时相邻帧相距 1–25 m；画面有 NRK 台标
- Demo: `demos/Nordland/demo1_fall_frames150-299_1fps_sampled.mp4` — 秋季 test_section1 的第 150–299 帧（1 fps 抽帧，按 5 fps 播放），30 s，1920×1080；`demos/Nordland/demo2_winter_same_frames150-299_1fps_sampled.mp4` — 同样 frame_id 的冬季画面（铁轨两侧积雪），30 s，1920×1080
- 推荐度: ★★☆☆☆

### Transient Attributes (SIGGRAPH 2014)
- 链接: http://transattr.cs.brown.edu/ （https 证书已过期，请用 http）｜ http://transattr.cs.brown.edu/files/TransientAttributes-paper.pdf
- 状态变化: 40 种瞬态属性，如雪、春/夏/秋/冬、雾、雨、黄昏、夜晚、晴、多云等
- 规模: 101 台 webcam 共 8,571 张，每张有 40 个属性分数；分 aligned 和 unaligned 两个版本
- 相机: 固定机位（webcam）
- 获取: 直接下载。aligned_images.tar 1.89 GB，unaligned_images.tar 1.85 GB，annotations.tar 3.7 MB；CC BY 4.0
- 怎么用: 这不是视频，但可以当作“同一视角、不同时间/季节”的配对数据，用属性标签评测 look-back 之后天气和季节是否正确
- 缺点: 每台相机只有约 85 张离散快照，没有时间戳，也不连续；aligned 版是下采样过的
- Demo: 没有。链接 http://transattr.cs.brown.edu/ 。原因：图像是无序快照，拼不成连续视频，而且要整包下载 1.9 GB 的 tar
- 推荐度: ★★☆☆☆

### Webcam Clip Art (SIGGRAPH Asia 2009)
- 链接: http://graphics.cs.cmu.edu/projects/webcamdataset/ ｜ https://www.cs.cmu.edu/~ILIM/projects/IL/webcamclipart/webcamindex.html
- 状态变化: 全天的光照和太阳位置、天气、季节（每台相机约拍一年）
- 规模: 54 个 webcam 序列，约 58 万张，合计 10,500 天（约 28 年），34 GB；XML 元数据里有日期、太阳位置和相机参数
- 相机: 固定机位（webcam，带标定）
- 获取: XML 元数据公开；图像要发邮件向管理员申请，属于 gated；版权归作者，非商用
- 怎么用: 和 AMOS 类似，可以做小时到月级的 look-back；有太阳位置和相机参数，方便做光照一致性分析
- 缺点: 图像要申请；2009 年的 webcam 分辨率低
- Demo: 没有。链接 http://graphics.cs.cmu.edu/projects/webcamdataset/ 。原因：图像需要邮件申请
- 推荐度: ★★☆☆☆

### Neural Scene Chronology / 5PointZ chronology (CVPR 2023)
- 链接: https://zju3dv.github.io/neusc ｜ https://arxiv.org/abs/2306.07970
- 状态变化: 地标多年间的持久变化，比如 5Pointz 涂鸦墙不断被重画
- 规模: 论文里有 4 个场景，但只公开了 5PointZ：一个 2.44 GB 的 zip，约 6.5k 张文件名带日期的网络照片（可见 2008–2013 年等），附 COLMAP dense 重建
- 相机: 网络照片，多视角，带 SfM 位姿（不是视频）
- 获取: 直接下载 https://landmark.cs.cornell.edu/data/neural_scene_chronology/5pointz.zip ；license 未声明
- 怎么用: 利用位姿和时间戳，评测“几年后回到同一视角”时外观是否对得上；也可以训练带时间条件的 4D 模型
- 缺点: 不是视频，视角和曝光很杂，时间戳有噪声；只公开了一个场景
- Demo: 没有。链接 https://zju3dv.github.io/neusc 。原因：数据是无序的网络照片，拼不成原始视频
- 推荐度: ★★☆☆☆

## 跨范围线索
- WALT（CVPR 2022）：12 台固定的 4K/1080p 城市路口相机拍了约一年，可用于遮挡和监控类数据 — https://www.cs.cmu.edu/~walt/
- CDnet 2014：固定相机的变化检测视频，属于监控范围 — http://changedetection.net/
- Physics-IQ（Google DeepMind）：真实物理现象视频 benchmark，用于 world model 的物理评测 — https://github.com/google-deepmind/physics-IQ-benchmark
- Bambu Timelapse Dataset（HF，CC BY 4.0，36 GB）：3D 打印机内置相机拍的延时，物体逐层生长出来，属于物体状态变化/组装范围 — https://huggingface.co/datasets/v2thegreat/bambu-timelapse-dataset
- LILA camera traps（Snapshot Serengeti 等）：野外固定相机，有昼夜和季节变化，但是触发式连拍，属于户外/监控范围 — https://lila.science/datasets
- PCD Panoramic Change Detection：海啸前后的街景全景配对，属于 360°/变化检测范围 — https://kensakurada.github.io/pcd_dataset.html
- Roundshot / Panomax 景区 360° webcam 存档：约每 10 分钟一张 360° 全景、保存多年，但是商业站点，需要授权；roundshot.com 对 curl 返回 403，未核实，属于 360° 范围 — https://www.roundshot.com/
- iVISION-2DCD（arXiv 2607.03553）：无人机和 LiDAR 拍的长期施工变化检测，属于航拍/4D 范围 — https://arxiv.org/abs/2607.03553
- AgriChrono（arXiv 2508.18694）：机器人沿作物行反复多视角采集油菜生长（带 pose，160 个 session），没找到下载，属于 robotics/multi-traversal 范围 — https://arxiv.org/abs/2508.18694
- Oxford RobotCar Seasons / CMU Seasons：同一路线的跨季节驾驶数据，属于 multi-traversal driving 范围 — https://www.visuallocalization.net/datasets/

## 没找到/放弃
- Time-lapse Mining from Internet Photos（SIGGRAPH 2015）：只有结果视频，页面写着 “Code and more results will be published soon”，没有数据 — https://grail.cs.washington.edu/projects/timelapse/
- Time-lapse-D（ACM MM 2021，16,874 段 Flickr time-lapse，40% 以上为 720p、30% 以上为 1080p）：论文里没有下载链接 — https://arxiv.org/abs/2109.02216
- QST（DTVNet+，1,167 段 4K 天空延时）：HF 镜像 bitmind/Quick-Sky-Time-Dataset 里的 DTVNet.zip 和 SkyTimelapse 的 zip 字节数完全相同（29,310.4 MB），疑似传错了文件；官方用提取码下载的渠道未验证 — https://huggingface.co/datasets/bitmind/Quick-Sky-Time-Dataset
- DynTex：动态纹理（水、火、树叶）是平稳过程，没有持久状态变化，而且要注册才能下载 — https://dyntex.univ-lr.fr/
- ScalarFlow（TOG 2019）：104 段真实烟柱，5 台相机同步拍摄 1080p@60fps，每段 150 帧；全集约 450 GB，单段约 4.5 GB，超过单文件 3 GB 的限制；而且是秒级的混沌流动，不是持久变化 — https://ge.in.tum.de/publications/2019-scalarflow-eckert/
- KOMATSUNA（ICCVW 2017）：只有 10 个按天的时间点（多视角版 3 台相机共 180 张，RGB-D 版 60 张），太短 — https://limu.ait.kyushu-u.ac.jp/~agri/komatsuna/
- WeatherStream（CVPR 2023）：雨/雪/雾图像和干净 GT 的配对，属于瞬时天气，不是持久变化；项目页用 curl 打不开 — https://visual.ee.ucla.edu/wstream.htm
- Laval HDR Sky DB：只有天空 HDR，需要签 license，公开子集只有 3 天 — http://sky.hdrdb.com/
- SKIPP'D（Stanford，2017–2019，每分钟一张天空鱼眼图）：只有云，和 Sky Timelapse 同质，没有深入看 — https://arxiv.org/abs/2207.00913
- TLGAN “Disentangling Random and Cyclic Effects in Time-Lapse Sequences”（SIGGRAPH 2022）：用的是 AMOS（需申请）加自采序列，没有发布数据；repo 里的 AMOS 稳定相机列表 good_cams.txt 可以参考 — https://github.com/harskish/tlgan
- FujiView（arXiv 2611.18707，ACCV 2026 workshop）：富士山周边 webcam 档案，没有发布数据 — https://arxiv.org/abs/2611.18707
- Columbia Glacier time-lapse（NCAR EOL 106.376，2004–2011，968×648）：页面是纯 JS，确认不了下载方式（可能要下单申请）— https://data.eol.ucar.edu/dataset/106.376
- eldorado-timelapse-full（HF，99,953 帧，74.7 GB，GardenWatchCam 沙漠定点相机 2010–2015）：没有 README 和 license，用途不明，没采用 — https://huggingface.co/datasets/khatfie2/eldorado-timelapse-full
- 固定机位的施工进度 time-lapse 数据集：没找到公开、长时、固定相机的（Universidad de Lima 那份只有 1,046 张、4 台相机、约 3 个月，而且只有检测标注）。建议用 ChronoMagic-ProH 的 construction 片段和 SkyFinder cam 260 代替
- Plant-Time-Lapse-Seedling（HF，0.46 GB）：从 YouTube 剪的片段，来源和版权不明，规模也小 — https://huggingface.co/datasets/ChenruiFan220617/Plant-Time-Lapse-Seedling
