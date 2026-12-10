# locomotion_outdoor：位移类（车辆进出/停放、行人/人群、动物移动）数据集调研

范围：静态监控/交通相机、无人机俯视、十亿像素广角、户外多相机、多次重访（multi-traversal）、动物、体育比赛状态、停车场占用。
共 17 张卡片，按推荐度排序。14 个数据集有本地 demo（总计约 261 MB），全部是原始画面，没有框、mask 或字幕叠加；个别例外在对应卡片里写明。
Demo 根目录：`/sfs/gpfs/tardis/project/sds-rise/ethan/live_world/demos/`

---

### MEVA (WACV 2021)
- 链接: https://mevadata.org/ ｜ https://arxiv.org/abs/2012.00914 （视频桶 https://mevadata-public-01.s3.amazonaws.com/ ；标注 https://gitlab.kitware.com/meva/meva-data-repo ）
- 状态变化: 停车场里车开进来、停下、倒车、掉头、开走，位置改变后保持；人上下车后车长时间停放；人搬运物体、放下物体、进出建筑。活动是脚本化与自然行为混合，100 多名演员在 Muscatatuck 城市训练中心连续拍了三周。
- 规模: 公开部分为地面相机 328 小时（516 GB）加 UAV 4.6 小时（官网，2019-12 统计）。论文称总共采集 9300+ 小时，用了 38 台 RGB/热红外相机；144 小时有 37 类活动标注，其中 22 小时公开。视频按 5 分钟切成 .avi，实测 1920×1072、30 fps。
- 相机: 固定机位，多视角同步，部分视野重叠。另有 PTZ 巡航相机（例如 G339 周期性切换预置位），以及两架 DJI Inspire 无人机。桶里还有园区 3D 模型（`mutc-3d-model/`）。
- 获取: 公共 S3 直接下载，不需要账号，curl 加 ListObjects 就能浏览，单文件 100–230 MB；CC BY 4.0。
- 怎么用: ① 在固定机位的 5 分钟长片段上直接平移虚拟窗口做 look-away / look-back，后面的真实帧就是 GT。② `*.activities.yml` / `*.geom.yml` 里有逐帧人和车的框，以及 vehicle_starts/stops/reverses/u_turn 等时间段，可以专挑"车在视野外停下或开走"的窗口。③ 同一个停车场有多台视野重叠的相机：G424 是固定机位，G339 是 PTZ。PTZ 本身就是真实的"转走再转回"，固定相机正好给出 out-of-view GT。
- 缺点: 场景单一（都在同一个训练基地，2018 年 3 月早春阴天）；脚本表演的部分不够自然；大部分片段没有标注；画面里有可辨认的人，要注意 PII。
- Demo: `demos/MEVA/demo1_parkinglot_suv_arrives_minivan_leaves.mp4` — G340 停车场：一辆银色 SUV 驶入，有人指挥它倒车，之后驶出画面；后排一辆白色 SUV 开进车位后一直停着；片尾左侧的深色厢式车倒车开走，车位变空。60 s，1920×1080，30 fps（2018-03-07 16:55 片段的 12–72 s）。`demos/MEVA/demo2_ptz_camera_cycles_presets_sedan_parks.mp4` — G339 PTZ 相机在几个预置位之间巡航：停车场全景 → 建筑和施工工人 → 道路 → 停车场近景，粗看约 1.5 分钟一个周期，会回到同一预置位。近景里一辆黑色轿车驶入停下，司机下车。同一时段固定相机 G424 拍的是同一个停车场。60 s，1920×1080，30 fps。
- 推荐度: ★★★★★

### TeamTrack (CVPRW 2024)
- 链接: https://atomscott.github.io/TeamTrack/ ｜ https://arxiv.org/abs/2404.13868 （CVF: https://openaccess.thecvf.com/content/CVPR2024W/CVsports/html/Scott_TeamTrack_A_Dataset_for_Multi-Sport_Multi-Object_Tracking_in_Full-pitch_Videos_CVPRW_2024_paper.html ）
- 状态变化: 足球、篮球、手球比赛中，所有球员和球的位置都在连续变化（跑位、攻防转换）。全场每一帧的每个人都有框。
- 规模: 论文称 279,900 帧、4,374,900 个框。足球有俯视无人机和侧面鱼眼全景两路，篮球有俯视和两个侧面，手球只有侧面。HF 镜像 trackbench/teamtrack 有 287 个 30 s 片段、243,909 帧、8.06 GB。实测足球全景为 6500×1000@25 fps，无人机为 3840×2160@29.97 fps。
- 相机: 固定超宽全景（鱼眼拼接，覆盖整个球场）加悬停俯视无人机。
- 获取: 官方发布在 Kaggle（需要账号）：https://www.kaggle.com/datasets/atomscott/teamtrack 。第三方重打包的 HF 镜像 https://huggingface.co/datasets/trackbench/teamtrack 可直接下载，视频是逐字节原样的 mp4。许可是 MIT（作者在 Kaggle 上声明）。
- 怎么用: 在全景画面上开一个普通 FOV 的虚拟相机，先跟拍一部分球员，再转开、转回，转回时的真实帧就是 GT。全景覆盖全场，所以离开虚拟视野的球员在全景帧里仍然有框，out-of-view GT 是完整的。俯视无人机画面同理。
- 缺点: 体育场景，以持续运动为主，"永久性"状态变化少；每段只有 30 s（可按片段名里的时间区间拼成连续长段）；HF 镜像不是作者发布的。
- Demo: `demos/TeamTrack/demo1_drone_topdown_full_soccer_pitch_all_players.mp4` — 无人机悬停俯视整个足球场，双方球员跑位。30 s，1920×1080（由 3840×2160 缩小），29.97 fps。`demos/TeamTrack/demo2_fisheye_panorama_soccer_pitch_3664x564.mp4` — 侧面鱼眼拼接出的全场超宽全景，最适合裁虚拟相机。30 s，3664×564，25 fps。注意：原片是 6500×1000，我按总像素约 2 MP（≈1080p 的像素量）等比缩小，宽度因此超过 1920；如果缩到 1920 宽，球员就看不清了。
- 推荐度: ★★★★☆

### WILDTRACK (CVPR 2018)
- 链接: https://www.epfl.ch/labs/cvlab/data/data-wildtrack/ ｜ https://arxiv.org/abs/1707.09299
- 状态变化: ETH Zurich 主楼前广场上的行人进出、穿行、聚集和散开，有些人在台阶附近停留。
- 规模: 7 台同步静态相机（4 台 GoPro Hero 3、3 台 Hero 4），1920×1080，按 60 fps 录制。公开的标注子集每台相机 400 帧（2 fps，约 200 s），每帧约 20 人。子集 zip 实测 6.8 GB。每台相机的全量视频单独放在 Google Drive。
- 相机: 多视角同步，有联合标定（内外参），视野大面积重叠。
- 获取: zip 可直接下载，支持 Range，能只抽单个成员（注意这个 zip 是 macOS 打包的超 4 GB 文件，偏移量会回绕，需要特殊处理）；全量视频在 Google Drive；页面上没写 license（未确认）。
- 怎么用: 用一台相机的虚拟窗口做 look-away，其余 6 台相机和地面网格坐标就是 out-of-view GT（`annotations_positions` 给出每个人的地面位置和各视角的框）。标定齐全，还能检查 3D 一致性。
- 缺点: 公开标注只有 2 fps × 200 s；只有行人；场景单一；60 fps 全量视频要从 Google Drive 取，单文件大小未确认。
- Demo: `demos/WILDTRACK/demo1_cam1_ETH_plaza_pedestrians_2fps.mp4` — C1 视角，广场上行人往来。60 s（120 帧，2 fps，即标注子集本身的帧率），1920×1080。`demos/WILDTRACK/demo2_cam5_same_moments_synchronized_view_2fps.mp4` — 同一时段的 C5 视角（正对主楼台阶），和 demo1 逐帧同步。60 s，1920×1080，2 fps。
- 推荐度: ★★★★☆

### Street Scene (WACV 2020)
- 链接: https://www.merl.com/research/license/StreetScene ｜ https://arxiv.org/abs/1902.05872 （数据 https://doi.org/10.5281/zenodo.10870471 ）
- 状态变化: 双车道街道带自行车道和人行道。车辆驶入或驶离路边车位，有停车、开走、掉头；行人和骑车人穿行。测试集另有 17 类异常（违停、乱穿马路等），共 205 个事件。
- 规模: 训练 46 段、测试 35 段，共 202,545 帧，按 15 fps 约合 3.75 小时；1280×720；连续两个夏天的白天采集。
- 相机: 固定机位，高处 USB 相机俯视街道。
- 获取: Zenodo 上只有一个 StreetScene.zip（49 GB），支持 Range，可以按序列抽帧；CC BY-SA 4.0。
- 怎么用: 长时间固定机位，直接平移虚拟窗口即可；路边车位上的"车停下、过一会儿开走"是典型的持久状态变化；测试集的异常框可以当部分事件的 GT。
- 缺点: 帧是从原视频按 15 fps 抽出的 JPEG；普通车辆和行人没有逐帧轨迹标注，只有异常事件有框；只有一个场景。
- Demo: `demos/StreetScene/demo1_Train001_static_street_cars_bikes_pedestrians_15fps.mp4` — Train001 开头：先有几辆车驶过或驶离，之后车道基本空了，右侧路边那辆深色 SUV 一直停在原位，偶尔有骑车人和行人经过。60 s（900 帧，15 fps），1280×720。
- 推荐度: ★★★★☆

### CDnet 2014 – intermittentObjectMotion (CVPRW 2014)
- 链接: https://changedetection.net/ ｜ https://openaccess.thecvf.com/content_cvpr_workshops_2014/W12/html/Wang_CDnet_2014_An_2014_CVPR_paper.html
- 状态变化: 这是专门的"间歇运动物体"类别：车开进停车场停下（parking）；积雪的车被清扫后开走（winterDriveway）；路口车辆停驻（streetLight）；街角放下箱子、车辆停靠（abandonedBox）；电车站（tramstop）。物体静止后会变成背景，之后又被移走，正好对应持久状态变化。
- 规模: 全集 53 段视频、11 个类别。IOM 类 6 段：abandonedBox 4500 帧，parking 2500，streetLight 3200，sofa 2750（室内），tramstop 3200，winterDriveway 2500。多数为 320×240（abandonedBox 是 432×288）。每帧都有前景 GT mask。
- 相机: 固定机位（监控）。
- 获取: 直接下载：IOM 类 zip 420 MB，全集 dataset2014.zip 3.9 GB（均实测）。页面只要求引用，没写 license。
- 怎么用: 视频短，但状态变化很密集，适合做小规模 eval。例如把镜头从车位移开，回来时车已经停好或已经开走；GT mask 给出每一帧的变化区域。
- 缺点: 分辨率低，片段短（1–3 分钟）；帧率没有标注，我统一按 30 fps 合成（parking 按画面 OSD 时间戳推算约 30 fps，streetLight 的 OSD 写的是 27 fps）；parking 和 streetLight 画面里有相机自带的 OSD 时间戳和文字，是原生画面的一部分，不是标注叠加。
- Demo: `demos/CDnet2014/demo1_winterDriveway_snowed_car_cleared_then_drives_away.mp4` — 雪地车道上停着两辆积雪的车，一个人清掉车上的雪、上车把车开走，原地只剩车辙。60 s（1800 帧，按 30 fps 合成），320×240。`demos/CDnet2014/demo2_parking_lot_car_drives_in_and_parks.mp4` — 停车场里一辆车驶入车位停下并一直停着，画面底部有相机 OSD 时间戳。50 s（1500 帧，30 fps），320×240。
- 推荐度: ★★★☆☆

### SoccerNet Game State Reconstruction (CVPRW 2024)
- 链接: https://github.com/SoccerNet/sn-gamestate ｜ https://arxiv.org/abs/2404.11335 （数据 https://huggingface.co/datasets/SoccerNet/SN-GSR-2025 ）
- 状态变化: 转播镜头跟着球摇移，球员频繁出画和入画；"比赛状态"（每名球员在球场平面上的位置、角色、队伍、号码）持续变化。
- 规模: 每个片段 30 s、750 帧，1920×1080，25 fps（实测）。SN-GSR-2025 分成四个 zip：train 9.8 GB、valid 11.2 GB（58 个片段）、test 8.8 GB、challenge 5.3 GB。总片段数约 200（未确认）。
- 相机: 移动相机，即真实转播主机位的摇移和变焦；有逐帧相机标定（基于球场线和关键点）。
- 获取: HF 直接下载，没有 gated；HF 上标的许可是 GPL-3.0；zip 支持 Range，可以只抽一个片段。
- 怎么用: 这本身就是"镜头转走再转回"的真实素材。逐帧的球场平面坐标（minimap）GT 可以用来约束：镜头转回某区域时，球员在画外期间的位移是否合理。
- 缺点: GT 只覆盖画面内看得见的球员，画外期间没有标注，只能用转回后的位置做终点约束；体育场景；每段只有 30 s。
- Demo: `demos/SoccerNet_GSR/demo1_SNGS-021_broadcast_camera_follows_play_players_leave_enter_view.mp4` — 转播镜头从中线附近跟着进攻摇向右半场，球员不断出画、入画。30 s，1920×1080，25 fps（用 valid/SNGS-021 的原始帧合成）。
- 推荐度: ★★★☆☆

### VIRAT Video Dataset – Ground (CVPR 2011)
- 链接: https://viratdata.org/ ｜ https://people.csail.mit.edu/jenny/papers/cvpr2011_virat.pdf （doi:10.1109/CVPR.2011.5995586）
- 状态变化: 停车场和街道上车辆进出车位、停下、开走，人上下车，装卸货，开关后备箱，进出建筑。
- 规模: Release 2.0 约 8.5 小时高清固定机位视频，11 个户外场景，12 类事件，帧率 2–30 Hz（以上均为官网数据）。Kitware 数据集合总大小约 111.5 GB（API 显示）。新版标注（46 类活动）在 https://gitlab.kitware.com/viratdata/viratannotations 。
- 相机: 固定机位（高处监控远景）；另有 Aerial 子集。
- 获取: 从 data.kitware.com 下载地面数据前，必须接受 VIRAT Video Dataset Usage / Protection Agreement（点击同意条款）。按规定我没有下载。Aerial 子集标为 "Distribution A, Release Unlimited"，官网没有提到需要签协议。
- 怎么用: 和 MEVA 是同一团队、同一套标注体系。停车场里"车停下、静止很久、再开走"的长片段很适合 look-away / look-back，逐帧目标轨迹可以当 out-of-view GT。
- 缺点: 要签协议；年代早；场景之间没有重叠视角。
- Demo: 链接 https://data.kitware.com/#collection/56f56db28d777f753209ba9f/folder/56f57e748d777f753209bed6 。下载前须接受使用协议，所以没有下载；同类素材可看 MEVA 的 demo。
- 推荐度: ★★★☆☆

### UA-DETRAC (CVIU 2020)
- 链接: https://detrac-db.rit.albany.edu/ ｜ https://arxiv.org/abs/1511.04136
- 状态变化: 城市道路和路口的车辆驶入驶出；公交车在站台停靠、上下客后开走；路口车辆红灯停、绿灯走。
- 规模: 100 段序列（训练 60、测试 40），约 14 万帧，960×540，25 fps，约 10 小时，拍摄于北京和天津的 24 个地点（论文数据）；有逐帧车辆框和轨迹 ID。
- 相机: 固定机位（天桥或高处的交通相机）。
- 获取: 官网能打开，但下载链接现在是否可用未确认。HF 镜像 https://huggingface.co/datasets/abhineet123/ua_detrac 不需登录（train zip 5.6 GB，test zip 4.3 GB，支持 Range，可以按序列抽帧）。官方 license 是 CC BY-NC-SA 3.0（未二次确认）。
- 怎么用: 交通相机的长镜头。车离开虚拟窗口后继续行驶，公交车停站后离开；逐帧轨迹给出画外车辆的位置 GT（直到它驶出原图）。
- 缺点: 分辨率低；每段只有 1–2 分钟；以过路车流为主，"停下并保持"的事件少。
- Demo: `demos/UA-DETRAC/demo1_MVI_20063_bus_stop_bus_arrives_departs.mp4` — 公交站：公交车停在站台，乘客上车，片尾起步离站。32 s（整段 800 帧），960×540，25 fps。`demos/UA-DETRAC/demo2_MVI_40732_intersection_cars_stop_and_go.mp4` — 路口：车辆和公交在信号灯下走走停停、转弯。60 s（前 1500 帧），960×540，25 fps。
- 推荐度: ★★★☆☆

### MOTChallenge: MOT17 / MOT20 / CroHD-HT21 (arXiv 2016 / arXiv 2020 / CVPR 2021)
- 链接: https://motchallenge.net/data/MOT17/ 、https://motchallenge.net/data/MOT20/ 、https://motchallenge.net/data/Head_Tracking_21/ ｜ https://arxiv.org/abs/1603.00831 、https://arxiv.org/abs/2003.09003 、https://arxiv.org/abs/2103.13516
- 状态变化: 街道、广场、车站里的行人走动和人群流动；MOT17-04 里有一辆车始终停着，可以当对照。
- 规模: MOT17 共 14 段（训练 7、测试 7），分辨率 640×480 到 1920×1080，14–30 fps。MOT20 共 8 段拥挤场景，25 fps。CroHD（HT21）共 9 段（训练 4、测试 5），约 11.5k 帧，1920×1080，25 fps，标注的是头部框和 ID。zip 实测大小：MOT17 5.9 GB，MOT20 5.0 GB，HT21 4.4 GB。
- 相机: 以固定机位为主，MOT17 有部分移动相机序列。
- 获取: 直接下载。每个 zip 都大于 3 GB，但支持 Range，可以只抽一个序列。官网还给每个序列提供 `*-raw.webm` 预览，但 MOT20 和 HT21 的预览上烧了帧号和 "RAW" 字样，所以 CroHD 的 demo 我是用原始帧重新合成的。许可 CC BY-NC-SA 3.0。
- 怎么用: 固定机位的序列直接平移虚拟窗口；训练集的逐帧 GT 轨迹给出画外（但仍在原图内）每个人的位置；CroHD 的高密度人群可以用来测"人群整体流动"在画外的演化。
- 缺点: 序列短（几十秒到 2 分钟）；只有行人；大多是穿行，持久状态变化少。
- Demo: `demos/MOT17_MOT20/demo1_MOT17-04_static_street_pedestrians_parked_car.mp4` — 夜间步行街，高处固定机位，行人往来，一辆白色轿车始终停着。35 s，960×540（官网 raw 预览，原图是 1920×1080），30 fps。`demos/CroHD/demo1_HT21-02_dense_crowd_topdown_static.mp4` — 夜间广场，几百人的密集人群缓慢流动。40 s（前 1000 帧，用原始帧合成），1920×1080，25 fps。
- 推荐度: ★★★☆☆

### VisDrone (TPAMI 2021)
- 链接: https://github.com/VisDrone/VisDrone-Dataset ｜ https://arxiv.org/abs/2001.06303
- 状态变化: 无人机视角下的路口车流，行人和电动车穿行，车辆转弯、停车等候。
- 规模: VisDrone2019 共 288 段视频（261,908 帧）和 10,209 张静态图（论文数据），MOT 子集有逐帧框和 ID。Voxel51 的 HF 镜像只有 val 集：7 个序列，2846 帧，1.64 GB。
- 相机: 无人机，大多悬停或缓慢移动，俯视或斜视。
- 获取: 官方走 Google Drive 或百度网盘；HF 镜像 https://huggingface.co/datasets/Voxel51/visdrone-mot 不需登录。Voxel51 卡片标的是 CC BY-SA 3.0，官方 license 未确认。
- 怎么用: 悬停视角接近固定相机，可以平移虚拟窗口；MOT 标注给出画外目标的轨迹 GT（限于原图范围内）。
- 缺点: 每段很短（val 序列 184–978 帧）；无人机有漂移；官方没给帧率，我按 25 fps 合成。
- Demo: `demos/VisDrone/demo1_val_scene6_topdown_intersection_traffic.mp4` — 俯视路口，车辆转弯、直行，有公交车经过。9.3 s（233 帧），1904×1070（原 1904×1071，裁掉 1 行以满足编码要求）。`demos/VisDrone/demo2_val_scene5_oblique_busy_intersection_cars_bikes.mp4` — 斜视繁忙路口，汽车和大量电动车、行人穿行。11 s（275 帧），1920×1080（由 2688×1512 缩小）。
- 推荐度: ★★★☆☆

### Stanford Drone Dataset (ECCV 2016)
- 链接: https://cvgl.stanford.edu/projects/uav_data/ ｜ https://link.springer.com/chapter/10.1007/978-3-319-46484-8_33
- 状态变化: 斯坦福校园俯视画面：行人、自行车、滑板、汽车、校车、高尔夫球车穿行，在环岛和路口交汇，也有停车。
- 规模: 8 个场景、60 段视频（gates 9、little 4、nexus 12、coupa 4、bookstore 7、deathCircle 5、quad 4、hyang 15）；整个数据集只有一个约 69 GB 的 zip（Academic Torrents 镜像标的是 71 GB）。分辨率、帧率、时长未确认。
- 相机: 悬停俯视无人机，接近固定机位。
- 获取: 官方只提供单个 zip（http://vatic2.stanford.edu/stanford_campus_dataset.zip ），本次连接超时；Academic Torrents 有种子镜像；CC BY-NC-SA 3.0。
- 怎么用: 悬停俯视画面直接平移虚拟窗口；每段视频都有全体目标的逐帧轨迹（含 lost/occluded 标志），画外 GT 完整。
- 缺点: 只有一个 69 GB 的大 zip，没有单文件下载，超过 3 GB 限制，服务器本次也连不上；无人机有抖动。
- Demo: 链接 https://cvgl.stanford.edu/projects/uav_data/ 。官方 zip 服务器超时，单文件 69 GB 也超限，所以没下载。
- 推荐度: ★★★☆☆

### PANDA (CVPR 2020)
- 链接: http://www.panda-dataset.com/ （本次无法访问）、https://thu-luvision.github.io/Datasets_and_benchmark/panda.html ｜ https://arxiv.org/abs/2003.04852
- 状态变化: 十亿像素级的广角场景（大学食堂、十字路口、火车站广场、操场、东门街道等）里，成百上千的行人和骑车人移动、聚集。
- 规模: 共 21 个户外场景；视频 15 段，约 43.7k 帧，多数 30 Hz（3 段是 12 Hz），每段约 2 分钟，分辨率大于 25k×14k（论文）。标注有 15.97M 个框、12.7k 条轨迹，以及群组和交互。
- 相机: 固定机位，十亿像素阵列相机，视场约 1 km²。
- 获取: 需要在官网注册申请；官网现在打不开，是否迁到了 gigavision.cn 未确认；许可 CC BY-NC-SA 4.0（论文）。
- 怎么用: 在十亿像素画面里开一个小窗当虚拟相机，look-away / look-back 的 GT 就在同一张大画面里；全场轨迹标注提供 out-of-view GT。这是"宽 FOV + 高分辨率"的理想形态。
- 缺点: 要申请，官网失联；数据量极大；部分场景只有 12 Hz。
- Demo: 链接 https://arxiv.org/abs/2003.04852 。需要注册申请，没下载。
- 推荐度: ★★★☆☆

### Boreas (IJRR 2023)
- 链接: https://www.boreas.utias.utoronto.ca/ ｜ https://arxiv.org/abs/2203.10168
- 状态变化: 同一条多伦多路线（Glen Shields）一年内反复行驶。每次经过同一地点时，路边停放的车辆、集装箱和施工设施、积雪、植被都不一样，属于长期重访。
- 规模: 公共桶里有 126 个序列目录（2020-11 到 2025-01，其中有 2024-12 新增的序列）。相机为 2448×2048，实测 2021-06 的序列是 10 Hz，2020-12 的序列约 20 Hz。另有 128 线 LiDAR、360° 雷达和 Applanix 后处理位姿。每个序列附一个 video.mp4（相机帧按 30 fps 快放）。
- 相机: 车载前视相机，移动拍摄，有 GNSS/INS 后处理的精确位姿。
- 获取: 公共 S3（s3://boreas，us-west-2），可以直接 https 下载；CC BY 4.0（AWS Open Data 页面）。
- 怎么用: 用位姿把不同日期同一地点的帧对齐，就得到"离开很久后再回来"的 look-back，GT 是另一次经过时的真实画面。可以评测长期变化，比如停放车辆和施工现场变了没有。
- 缺点: 两次经过之间的过程看不到，只有终点状态，没有 out-of-view 过程 GT；只有前视单目；季节和光照变化会和物体位移混在一起。
- Demo: `demos/Boreas/demo1_traversal_2021-06-03_summer_start_UTIAS.mp4` — 夏季序列的起点：从 UTIAS 圆顶建筑旁出发，沿园区道路行驶，路边有停放的车辆和集装箱。60 s 实时，按原生 10 Hz，1290×1080（由 2448×2048 缩小）。`demos/Boreas/demo2_traversal_2020-12-04_winter_same_route_start.mp4` — 冬季同一路线的起点：同一座圆顶建筑和园区道路，地上有积雪，停放物也不同。60 s 实时，20 fps，1290×1080。两段都取自序列自带的 video.mp4（无叠加），我把时间轴从快放改回了实时。
- 推荐度: ★★★☆☆

### MammAlps (CVPR 2025)
- 链接: https://github.com/eceo-epfl/MammAlps ｜ https://arxiv.org/abs/2503.18223 （数据 https://zenodo.org/records/15040900 ）
- 状态变化: 瑞士国家公园的林间空地，鹿等野生动物进入画面、穿行、离开，可能从一台相机的视野走进另一台相机的视野。
- 规模: 3 个站点，每个站点 3 台相机陷阱，共 9 台。有 14 小时以上的带音频视频，其中 8.5 小时有逐个体轨迹和物种、行为标注；另有 397 个多视角长时事件（Benchmark II）。原始视频实测 1920×1080、30 fps。全部数据是一个 87.9 GB 的 zip。
- 相机: 固定机位，多视角：同一个事件编号在多台相机下都有录像（是否严格同步未确认）。
- 获取: Zenodo 直接下载，支持 Range，可以按文件抽取；CC BY-NC 4.0。
- 怎么用: 利用同一事件的多机位：动物离开 A 相机后出现在 B 相机，B 就是 A 的 out-of-view GT；轨迹标注可以用来定位。
- 缺点: 相机陷阱是触发式录制，每段只有 20 s 左右，不是连续长时；夜间红外画面多，动物在画面里很小；只能非商用。
- Demo: `demos/MammAlps/demo1_S2_C2_E265_night_IR_deer_walking_camtrap_view2.mp4` — 夜间红外画面，林间空地远处有鹿走动。20.5 s，1920×1080，30 fps。`demos/MammAlps/demo2_S2_C3_E265_same_event_other_camera_view3.mp4` — 同一事件 E265 的另一台相机视角。20.5 s，1920×1080，30 fps。
- 推荐度: ★★★☆☆

### KABR (WACVW 2024)
- 链接: https://imageomics.github.io/KABR/ ｜ https://openaccess.thecvf.com/content/WACV2024W/CV4Smalls/html/Kholiavchenko_KABR_In-Situ_Dataset_for_Kenyan_Animal_Behavior_Recognition_From_Drone_WACVW_2024_paper.html （原始视频 https://huggingface.co/datasets/imageomics/KABR-raw-videos ）
- 状态变化: 肯尼亚 Mpala 草原上的斑马（平原斑马、细纹斑马）和长颈鹿在行走、吃草、奔跑，群体位置随时间移动。
- 规模: 原始视频 201 个，共 669.6 GB（HF 实测）；4K 或 5.4K（也有 2.7K，比如 DJI_0488），29.97 fps；用 DJI Air 2S 在 10–50 m 高度拍摄，2023 年 1 月采集。论文称标注过的 mini-scene 数据超过 10 小时。
- 相机: 俯视或斜视无人机，多数时间悬停跟随，有时在飞行移动；附带 SRT 飞行遥测（GPS、高度）。
- 获取: HF 直接下载，不需登录；单文件 0.2–3 GB，MP4 支持 Range，可以用 ffmpeg 直接截一段。许可 CC0。
- 怎么用: 悬停的片段接近固定相机，4K/5.4K 的大画幅很适合裁虚拟窗口；动物离开窗口后在全幅里仍然看得见，全幅画面就是 GT（框需要自己跑检测和跟踪来补）。
- 缺点: 原始视频没有全幅逐帧框，行为标注是在裁剪后的 mini-scene 上做的，能否映射回全幅未确认；很多片段是飞行转场或者根本没有动物；动物在画面里偏小。
- Demo: `demos/KABR/demo1_drone_hover_grevys_zebras_walking.mp4` — 无人机悬停，三匹斑马（看起来是细纹斑马，未确认）在草原上慢慢走动，位置逐渐改变。60 s（11_01_23_session_1/DJI_0488 的 335–395 s），1920×1080（由 2720×1530 缩小），29.97 fps。
- 推荐度: ★★★☆☆

### ETH / UCY (ICCV 2009 / Eurographics 2007)
- 链接: https://data.vision.ee.ethz.ch/cvl/aem/ewap_dataset_full.tgz （ETH EWAP）、https://graphics.cs.ucy.ac.cy/research/downloads/crowd-data （UCY，本次连不上） ｜ Pellegrini et al., "You'll Never Walk Alone", ICCV 2009；Lerner et al., "Crowds by Example", Eurographics 2007（论文链接未核实）
- 状态变化: 俯视的行人轨迹。ETH 场景是主楼入口，行人进进出出；Hotel 场景有一个电车站，电车进站停靠、乘客上下车，然后电车离开。
- 规模: ETH seq_eth 为 640×480、25 fps、8.6 分钟；seq_hotel 为 720×576、25 fps、12.9 分钟（均实测）。轨迹按 2.5 fps 标注，用的是世界坐标，附单应矩阵 H。整个压缩包 80 MB。
- 相机: 固定机位，高楼俯视。
- 获取: ETH 部分可直接下载 80 MB 的 tgz（license 没写）；UCY 官网连不上。
- 怎么用: 这是轨迹预测的经典基准，有世界坐标轨迹，可以当画外 GT；适合做低成本的虚拟窗口验证集。
- 缺点: 分辨率低，2009 年的老数据，画质差，时长短。
- Demo: `demos/ETH_UCY/demo1_ETH_hotel_topdown_tram_stop_pedestrians.mp4` — Hotel 场景：画面上方电车停在站台、乘客上下车，后半段电车开走，人行道上行人穿行。60 s（原片 90–150 s），720×576，25 fps。`demos/ETH_UCY/demo2_ETH_univ_entrance_topdown_pedestrians.mp4` — ETH 主楼入口的俯视画面，行人进出。60 s（原片 360–420 s），640×480，25 fps。
- 推荐度: ★★☆☆☆

### PKLot (Expert Systems with Applications 2015)
- 链接: https://web.inf.ufpr.br/vri/databases/parking-lot-database/ ｜ Almeida et al., "PKLot – A robust dataset for parking lot classification", ESWA 42(11):4937–4949, 2015（论文链接未核实）
- 状态变化: 停车场车位的占用情况随时间变化（车来车走）；每张图里的每个车位都有 occupied / vacant 标签。
- 规模: 12,417 张 1280×720 图像，2 个停车场共 3 个视角，涵盖晴、阴、雨三种天气，按采集日期组织；切出的车位小图约 69.6 万张。拍摄间隔未确认，常见说法是 5 分钟。
- 相机: 固定机位定时拍照，得到的是延时图像序列，不是视频。
- 获取: 直接下载 PKLot.tar.gz，实测 4.9 GB，超过 3 GB 所以没下；HF 镜像 https://huggingface.co/datasets/ShantyCam/pklot ；CC BY 4.0。
- 怎么用: 延时序列天然就是 look-away / look-back：任取两张相隔 Δt 的图，车位级占用标签就是"画外期间发生了什么"的离散 GT。适合做"停车场状态预测"的评测。
- 缺点: 不是视频，间隔是分钟级，看不到中间过程；分辨率一般。
- Demo: 链接 https://web.inf.ufpr.br/vri/databases/parking-lot-database/ 。单文件 4.9 GB 超限，而且是延时图像，没有做视频 demo。
- 推荐度: ★★☆☆☆

---

## 跨范围线索
- MMPTRACK（室内多相机跟踪：零售、大堂、办公、咖啡馆、工厂；有同步多视角和 GT）— https://iccv2021-mmp.github.io/ （室内 / 遮挡范围）
- DIVOTrack（多台手持移动相机同步拍摄的户外行人，跨视角 ID）— https://github.com/shengyuhao/DIVOTrack （遮挡 / 4D）
- RoScenes（大规模路侧多相机 BEV 数据集）— https://github.com/roscenes/RoScenes （多视角 / 4D）
- LUMPI（汉诺威路口的多视角相机加 LiDAR）— https://data.uni-hannover.de/dataset/lumpi （多视角 / 4D）
- TUMTraf / A9（路侧基础设施相机加 LiDAR）— https://www.innovation-mobility.com/en/project-providentia/a9-dataset/ （4D）
- FishEye8K（交通鱼眼相机图像）— https://github.com/MoyoG/FishEye8K （360° / 鱼眼）
- WEPDTOF（顶装鱼眼相机拍行人）— https://vip.bu.edu/projects/vsns/cossy/datasets/wepdtof/ （360° / 鱼眼）
- Mapillary Street-Level Sequences（多年街景重访，可看停放车辆和施工的长期变化）— https://www.mapillary.com/dataset/places （延时 / 长期变化）
- AI City Challenge（含合成多相机 MTMC 等赛道）— https://www.aicitychallenge.org/ （仿真；真实的 CityFlow 需申请，见下）
- Synthehicle（CARLA 合成的多相机交通数据）— https://github.com/fubel/synthehicle （仿真）
- MOTSynth（GTA 合成行人跟踪）— demos 目录里已有其他 agent 做的 `MOTSynth_GTA`（仿真）

## 没找到/放弃
- Oxford Town Centre：官方项目页 404，只剩 Academic Torrents 种子（https://academictorrents.com/details/35e83806d9362a57be736f370c821960eb2f2a01 ）；exposing.ai 把它列为有隐私争议的数据集，不建议用。
- DukeMTMC：2019 年已因隐私问题撤回，不建议用。
- UCY（Zara / Univ）：graphics.cs.ucy.ac.cy 连不上；ETH 部分已给 demo。
- highD / inD / rounD / exiD（levelXdata，https://www.levelxdata.com/ ）：要填申请表；据第三方文档只发布轨迹和背景图，原始航拍视频是否提供未确认。
- CityFlow / AI City Challenge 真实数据（CityFlowV2：46 台相机、3.58 小时）：要通过 Google 表单申请，属于 gated。
- UAVDT：官方走 Google Drive / OneDrive，HF 镜像是一个 4 GB 的分卷，超过 3 GB 限制；用 VisDrone 代替。
- MTMMC（CVPR 2024，16 台 RGB 加热红外相机，3M 帧，校园和工厂场景，https://sites.google.com/view/mtmmc ）：要签使用协议，协议禁止分发图像。
- MARS（CVPR 2024，多车多次重访，https://huggingface.co/datasets/ai4ce/MARS ）：HF 上是约 2.58 TB 的多分卷 zip，没法单文件取样；多次重访的用法用 Boreas 代替。
- Ithaca365 / Oxford RobotCar / 4Seasons / NCLT：都是多次重访的驾驶数据。RobotCar 需要注册，站点本次超时；其余几个的下载方式没逐一核实。Boreas 已经覆盖这个用法。
- SoccerTrack v2（HF）：要点击同意条款（gated: auto），按规定没有接受；TeamTrack 已覆盖。
- SportsMOT（HF，tar 包 6.6–23 GB）：都是广播镜头短片段，SoccerNet GSR 已覆盖。
- BaboonLand（2024，HF）：203 GB 的分卷压缩包，没法单文件取样。
- MMLA（2025，HF）：是 6–15 GB 的帧 zip，没有取样。
- PanAf20K（IJCV 2024，https://data.bris.ac.uk/data/dataset/1h73erszj3ckn2qjwm4sqmr2wt ）：单个 42.2 GiB 的 zip，访问条款没核实。
- Animal Kingdom（https://sutdcv.github.io/Animal-Kingdom/ ）：要填 Google 表单申请。
- MammalNet（https://mammal-net.github.io/ ）：视频来自 YouTube，时间不够，没有逐条提取 URL。
- ChimpACT（https://shirleymaxx.github.io/ChimpACT/ ）：下载方式没核实。
- NGSIM（多相机俯拍的高速和城市道路，带轨迹，https://data.transportation.gov/stories/s/Next-Generation-Simulation-NGSIM-Open-Data/i5zb-xe34/ ）：视频文件的获取方式没核实。
- AMOS（webcam 长期存档）：站点已失效，而且属于延时范围。
