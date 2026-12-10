# object_state：物体自身状态变化（烹饪 / 组装 / 叠衣 / 倒水 / 相变 / 绘画）数据集调研

调研日期：2026-12-08。共 17 张卡片，比建议的 15 张多 2 张（最后两张是低优先级），按推荐度排序。
11 个数据集下载了 raw demo，共 20 个文件，约 165 MiB。每个文件 ≤60 s、≤30 MB，H.264 yuv420p，无音频；全部用 ffprobe 检查过，并逐个抽帧目检，确认描述与画面一致。
几个大包不用整包下载：VOST.zip（54 GB，公开 S3）、IndustReal 的 zip（4TU）、MECCANO 的 zip（11.9 GB）、HoloAssist 的视频 tar（197.8 GB，公开 Azure）、CaptainCook4D 的 4K 原片（Box，单文件 3–10 GB），都支持 HTTP Range。可以按成员抽单个视频，或者用 ffmpeg 直接对远程 URL 做 `-ss` 截取。本报告的 demo 都是这样拿到的，后面批量取数也可以照此办理。

---

### Assembly101 (CVPR 2022)
- 链接: https://assembly-101.github.io/ ｜ https://arxiv.org/abs/2203.14712
- 状态变化: 拆装 101 种 take-apart 玩具车（15 个类别）：零件一个个拆下、摆满桌面，再一步步装回成品。桌面零件的布局和车的完整度持续变化，并且一直保持。
- 规模: 4321 videos（362 段录制 × 12 视角），513 h，平均 7.1 min/段；固定视角为 1920×1080 RGB（非官方公开镜像是 720p AV1 @60 fps），第一人称是 4 路 640×480 单色；动作标注 >100K coarse + 1M fine，另有 18M 帧 3D 手部姿态
- 相机: 多视角同步：8 个固定 RGB（装在桌子周围的支架上，5 俯视 + 3 侧面）+ 头戴设备四角的 4 路单色第一人称，带相机标定
- 获取: 官方 gated（HF `cvml-nus/assembly101` 要点同意，Google Drive 要申请）。另有非官方公开镜像 HF `pablovela5620/assembly101-720p`（不 gated，720p AV1，视频约 369 GB，另有 72 GB 的 AssemblyPoses.zip）。CC BY-NC 4.0
- 怎么用: 在俯视固定机位上开虚拟裁剪窗：从正在拆装的玩具平移到桌面其它区域，停几十秒再移回，真实的后续帧就是 GT。8 路同步视角还能给出"看走期间"其它视角的真值，fine-grained 动作时间戳能精确说明看走期间发生了什么。四项条件（持续变化、前后可见、时长、out-of-view GT）都满足。
- 缺点: 场景单一（同一张白色实验桌、暗色背景，只有玩具车）；原始 1080p 要申请；镜像是 AV1，需要 dav1d/libaom 解码；参与者头戴采集设备。
- Demo: `demos/Assembly101/demo1_disassembly_overhead.mp4` — 俯视固定机位 C10115：拆黄色玩具挖掘机，红色螺丝和黑色履带逐渐摆满桌面，60 s，1280×720@60；`demos/Assembly101/demo2_reassembly_frontview.mp4` — 正面固定机位 C10118，同一录制后段：桌上的零件被逐个装回，最后成车出现，60 s，1280×720@60（两段都取自非官方 720p 镜像，录制 `nusar-2021_action_both_9011-a01`）
- 推荐度: ★★★★★

### CaptainCook4D (NeurIPS 2024 D&B)
- 链接: https://captaincook4d.github.io/captain-cook/ ｜ https://arxiv.org/abs/2312.14556
- 状态变化: 完整做完 24 个 WikiHow 菜谱：切（整→块）、打蛋搅拌、煎炒（生→熟、变色）、微波/烤箱（物体被关进去，拿出来已经变了）、装盘
- 规模: 384 recordings，94.5 h（单段 3.3–41.2 min）；GoPro Hero 11 录 4K（实测 3840×2160 HEVC @29.97 fps，另有 360p 版）；部分录制同时有 HoloLens2（360p RGB@30 + AHAT 深度 + 头/手位姿 + IMU）；5.3K 条 step 标注，10K 条 fine-grained action 标注
- 相机: 第一人称（头戴 GoPro，宽 FOV）+ 头戴 HoloLens2（部分录制有位姿和深度）
- 获取: 直接下载。GitHub `CaptainCook4D/downloader` 的 `metadata/download_links.json` 给了每段录制的公开 Box 直链，不用申请。4K 单文件 3.4–9.9 GB，总量未确认（估计 TB 级）。Apache-2.0（官网所述）
- 怎么用: 头戴相机本身就在频繁看走、看回（看平板上的菜谱、转身去碗架或水槽、回到灶台），用 step 时间戳就能截出"看走前 / 看回后"的配对。微波、烤箱、盖锅这类步骤天然就是 out-of-view 演化。4K 宽视角还能再做虚拟裁剪。HoloLens 子集带头部位姿，可以作相机轨迹条件。看走期间的 GT 只有 step 标签（文字 + 时间），没有第二视角。
- 缺点: 只有第一人称，相机晃动大；4K 文件极大，只能远程截取；含故意做错的录制，要按需筛选；部分录制没有 HoloLens 数据。
- Demo: `demos/CaptainCook4D/demo1_tofu_flip_browned.mp4` — 录制 25_1（Pan Fried Tofu）：白豆腐块下锅，再被夹子逐块翻面，翻过来的一面已煎黄。头戴视角有转头和低头（画面会扫到台面和地面），锅大部分时间都在画面里。60 s，1920×1080@29.97（从 4K HEVC 原片远程截取后缩放；为了不超过 30 MB 用了 crf 25）；`demos/CaptainCook4D/demo2_pancake_cooking.mp4` — 录制 21_3（Blender Banana Pancakes）：面糊倒进锅里摊成饼；人转身看平板菜谱、去碗架拿盘子，回来时饼已成形。60 s，1920×1080@29.97
- 推荐度: ★★★★☆

### MPII Cooking 2 (IJCV 2016)
- 链接: https://www.mpi-inf.mpg.de/departments/computer-vision-and-machine-learning/research/human-activity-recognition/mpii-cooking-2-dataset ｜ https://arxiv.org/abs/1502.06648
- 状态变化: 备餐和简单烹饪：切片/切丁（整→片）、削皮、打蛋、下锅煎炒、装盘。砧板、锅、盘里的内容持续变化。
- 规模: 273 videos，30 名受试者，总计 30.6 GB；1624×1224 @29.4 fps；单段约 0.6–41 min，总时长约 27 h（按文件码率估算，未确认）
- 相机: 单一固定机位（文件名为 cam-002），高位斜俯视整个操作台（电磁炉、砧板区、水槽和后方橱柜）
- 获取: 直接下载，每个视频都有 AVI 直链（`https://datasets.d2.mpi-inf.mpg.de/MPII-Cooking-2/videos/sSS-dDD-cam-002.avi`），也有 29 GB 总包。仅限科研使用，禁止再分发
- 怎么用: 1624×1224 的广角画面里开一个虚拟窗口，从砧板平移到橱柜或水槽，再回到砧板，真实后续帧就是 GT。看走期间砧板一直在原画面里，所以 out-of-view 真值是完整的。有细粒度动作标注（起止帧，attributesAnnotations .mat），可以用来挑片段。
- 缺点: 年代早（数据集 2015 年前后发布），msmpeg4v2 编码，画面偏暗，人物在画面中占比小；单视角；菜品偏简单，以切配为主。
- Demo: `demos/MPII-Cooking-2/demo1_slicing_static_wide.mp4` — s28-d46，固定广角：菠萝被切开、切成片装盘，中途人离开砧板去后方橱柜取盘子，60 s，1434×1080（由 1624×1224 等比缩放）@29.4；`demos/MPII-Cooking-2/demo2_board_to_pan_frying.mp4` — s28-d27：切配完，从橱柜取出平底锅放上灶台，再把砧板上的食材刮进锅里，60 s，同规格
- 推荐度: ★★★★☆

### Ego-Exo4D (CVPR 2024)
- 链接: https://ego-exo4d-data.org/ ｜ https://arxiv.org/abs/2311.18259
- 状态变化: Cooking（564 h）、Bike Repair（82 h）、Health（114.5 h）等程序性活动里食材和零件的状态变化
- 规模: ego+exo 共 1286 h，5035 takes，740 名参与者，123 个场地；ego 用 Aria（8MP RGB + SLAM 相机），exo 是 4–5 台固定 GoPro
- 相机: 多视角同步：第一人称 Aria + 4–5 台固定 exo GoPro，全部标定并时间同步，带 Aria 6DoF 定位和 GoPro 位姿
- 获取: gated。要在 lab22.ai 签 Ego-Exo4D license（约 2 天审批），再用 CLI 下载。总大小未确认（TB 级）。Ego-Exo4D license
- 怎么用: 在 exo 固定机位上做虚拟平移裁剪，ego 视角会自然看走再看回。ego 看走期间，同步的 exo 视角就是真值，keystep 标注说明期间做了哪些步骤。cooking 子集和本范围最贴合。
- 缺点: 要签协议，数据量巨大；可能和 Ego4D / 多视角 agent 重叠，请 lead 去重。
- Demo: 链接 https://ego-exo4d-data.org/ （gated，未下载）
- 推荐度: ★★★★☆

### HoloAssist (ICCV 2023)
- 链接: https://holoassist.github.io/ ｜ https://arxiv.org/abs/2309.17024
- 状态变化: 16 种物体上的 20 个操作任务：IKEA 家具（凳子、推车、托盘桌、床头柜）的组装和拆卸；Nespresso/咖啡机做咖啡（加水、放胶囊、杯子被灌满、倒胶囊盒）；大/小打印机装纸、换墨盒；GoPro/DSLR/Switch 换电池和设置；还有 NavVis 扫描仪、ATV 摩托、换皮带、断路器等实验室设备
- 规模: 166 h（官网写 169 h），222 名参与者 / 350 对指导者-执行者；RGB 896×504 @30 fps（样例实测）；另有深度（AHAT）、头部位姿、手部位姿、眼动、IMU
- 相机: 第一人称（HoloLens 2）+ 头部 6DoF 位姿
- 获取: 直接下载。公开 Azure blob，视频包是 `https://hl2data.z5.web.core.windows.net/holoassist-data-release/video_pitch_shifted.tar`（197.8 GB），可以按 session 用 Range 抽单个 mp4（目录根路径不可浏览，返回 404）。全部模态约 1.13 TB（各 tar 之和）。CDLA-Permissive-2.0
- 怎么用: 移动相机带位姿，可以用头部位姿判断物体何时离开、何时重新进入视野，回看的真实帧就是 GT。任务长达几分钟，状态变化（杯子装满、家具组装进度）一直保持。有细粒度动作和错误标注。
- 缺点: 分辨率低（896×504）；只有第一人称，没有固定机位；执行者是在指导者口头指导下操作的，节奏里有停顿和纠错。
- Demo: `demos/HoloAssist/demo1_nespresso_cup_fills.mp4` — R012-7July-Nespresso：开头视线移向桌上的插线板，再转回咖啡机；随后放胶囊、按键，咖啡流进杯子，液面逐渐升高。60 s，896×504@30
- 推荐度: ★★★★☆

### IndustReal (WACV 2024)
- 链接: https://timschoonbeek.github.io/industreal.html ｜ https://arxiv.org/abs/2310.17323
- 状态变化: 组装和维修一辆 STEMFIE 积木玩具车（散件→底盘→装轮→成车），含程序性错误（漏步）和执行错误
- 规模: 84 videos，27 名参与者；HoloLens 2 RGB 1280×720 @10 fps，另有双目灰度、深度 320×288@5 fps、眼动、手部、头部位姿；总时长未确认
- 相机: 第一人称（HoloLens 2，带头部位姿）
- 获取: 直接下载。4TU.ResearchData：https://data.4tu.nl/datasets/b008dd74-020d-4ea4-a8ba-7bb60769d224 ，其中 `all_rgb_videos.zip` 4.96 GB，可以远程按成员抽取。全部 18 个文件共约 77 GB，其中包括约 16 GB 的 ASD 合成数据和模型权重。Apache-2.0
- 怎么用: 有 assembly state detection 标注（22 个合法状态 + 27 个错误状态，COCO 框），也就是"回看时物体处于哪个装配状态"的离散 GT，非常干净，适合做 look-back 状态正确率评测。头部位姿可以作相机条件。
- 缺点: 只有 10 fps；白色桌面，场景单一；只有第一人称；规模小（84 段）。
- Demo: `demos/IndustReal/demo1_assembly_chassis_0-60s.mp4` — 01_assy_0_1 前 60 s：用螺栓把白色梁件拼成底盘，中间转头看桌上的纸质说明书再看回，60 s，1280×720@10；`demos/IndustReal/demo2_assembly_wheels_120-180s.mp4` — 同一视频 120–180 s：装上四个车轮，成车出现；中间视线移到零件区再回来，60 s，1280×720@10
- 推荐度: ★★★★☆

### COM Kitchens (ECCV 2024)
- 链接: https://github.com/omron-sinicx/com_kitchens ｜ https://arxiv.org/abs/2408.02272
- 状态变化: 真实家庭厨房里按菜谱做饭（切、混合、加热、装盘），全程未剪辑
- 规模: 论文标注集为 145 videos（70 个家庭厨房，共 40 h，平均 16.6 min，139 个菜谱）。NII IDR 目前共提供 216 段（91 个家庭，187 个菜谱；2026-10 加入了测试集），压缩后约 310 GB。iPhone 11 Pro 录制，1920×1080@30（有 2 段是 60 fps）
- 相机: 固定机位：三脚架上的 iPhone 后置超广角（等效 13 mm），俯视覆盖从水槽到灶台的整个台面
- 获取: 需申请（NII IDR 表单 https://www.nii.ac.jp/dsc/idr/rdata/COM_Kitchens/ ）。以研究室为单位申请，代表者须为常勤教职员，学生不能申请。严格限学术用途，不能把数据集画面发到个人网页或 SNS 做宣传，每年要交一次利用报告。数据按 OSX 利用规约提供（代码为 MIT）
- 怎么用: 1080p 超广角俯视、未剪辑、平均 16 分钟，是最理想的虚拟裁剪素材之一：窗口从砧板移到水槽再移回，真实后续帧就是 GT，看走期间台面一直在原画面里。visual action graph 标注说明了每一步作用在哪个食材上。
- 缺点: 申请门槛高（要常勤教职员当代表，还要交年度报告）；单视角；没拿到样例。
- Demo: 链接 https://www.nii.ac.jp/dsc/idr/rdata/COM_Kitchens/ （需申请，未下载）
- 推荐度: ★★★★☆

### CMU-MMAC (CMU-RI-TR-08-22，2008/2009 技术报告)
- 链接: http://kitchen.cs.cmu.edu/ ｜ https://publications.ri.cmu.edu/guide-to-the-carnegie-mellon-university-multimodal-activity-cmu-mmac-database （"Guide to the CMU Multimodal Activity (CMU-MMAC) Database"；官网上的 PDF 链接已失效）
- 状态变化: 5 个菜谱：布朗尼、披萨、三明治、沙拉、炒蛋（蛋液→熟蛋；面糊进烤箱→布朗尼，烤箱里的过程就是天然的 out-of-view）
- 规模: 主数据集为 18 名受试者 × 5 个菜谱（下载表列出 19 个 ID）；单段约 6–7 min（以 S07_Eggs 为例）；固定相机 3 台 1024×768@30 + 2 台 640×480@60，外加头戴 800×600@30；还有 Vicon 动捕（12 台）、IMU、音频
- 相机: 多视角同步：5 个固定机位（含灶台斜俯视、天花板俯视）+ 1 个头戴第一人称 + 动捕
- 获取: 直接下载。每个"受试者 × 菜谱"一个 `*_Video.zip`（例如 `http://kitchen.cs.cmu.edu/Main/S07_Eggs_Video.zip`，97 MB），可远程按成员抽取。总大小未确认。官网条款：研究免费使用，可用于商业产品，但不得直接转售数据
- 怎么用: 灶台机位全程盯着锅，就是看走期间的真值；头戴视角会自然看走看回；每路都有 STime 时间同步文件，可以做跨视角对齐。
- 缺点: 2008 年的数据，分辨率低；受试者穿动捕服、贴 marker；实验室厨房；各视角帧率不同，要靠同步文件对齐。
- Demo: `demos/CMU-MMAC/demo1_scrambled_eggs_stove_topview.mp4` — S07 炒蛋，灶台斜俯视固定机位：蛋液从碗里倒进锅，在锅中慢慢凝固，60 s，640×480@60；`demos/CMU-MMAC/demo2_scrambled_eggs_wearable_lookaway.mp4` — 同一录制的头戴视角：看锅→转向灶台旋钮、水槽（放碗）和地面→再看回锅里的蛋，60 s，800×600@30
- 推荐度: ★★★☆☆

### VOST (CVPR 2023)
- 链接: https://www.vostdataset.org/ ｜ https://arxiv.org/abs/2212.06200
- 状态变化: 物体被切开、剥皮、掰断、打开、揉捏、折叠、撕开等。片段名里约有 50 种动词：cut 184、peel 89、apply 38、break 33、open 31、scoop 28、fold 19、mold 17、knead 12 等，另有少量 weld、paint、saw、sand、melt
- 规模: 713 videos（zip 内有 651 段原始视频），平均 21.2 s，75,547 帧带实例 mask（5 fps 标注）；原视频多为 1920×1080@50，也有 2560×1920@30 等
- 相机: 第一人称（素材来自 EPIC-KITCHENS 和 Ego4D）
- 获取: 直接下载。公开 S3 `https://tri-ml-public.s3.amazonaws.com/datasets/VOST.zip`，单个 54 GB 的 zip，可以用 Range 按成员抽取（其中 Videos/ 20 GB，JPEGImages 28 GB，JPEGImages_10fps 6 GB）。CC BY-NC-SA 4.0
- 怎么用: 变化剧烈但片段短，适合短程 look-away / look-back 评测。第一人称镜头会自然离开、回到物体，mask 可以直接用来算回看时物体的形状和 IoU。
- 缺点: 平均 21 s，太短，out-of-view 间隔只有几秒；第一人称晃动；许可受上游 EPIC/Ego4D 约束。
- Demo: `demos/VOST/demo1_melt_butter.mp4` — 1385_melt_butter：用叉子把黄油挖进灶上的锅里加热，镜头在锅、台面和地面之间来回移动，21 s，1920×1080@50；`demos/VOST/demo2_cut_carrot.mp4` — 1441_cut_carrot：胡萝卜在砧板上被切成条，8 s，1920×1080@50
- 推荐度: ★★★☆☆

### VideoFolding: Video Dataset of Human Demonstrations of Folding Clothing (IJRR 2020)
- 链接: https://adverley.github.io/folding-demonstrations ｜ https://doi.org/10.1177/0278364920940408
- 状态变化: 叠衣服/毛巾：抓起皱乱的衣物→展开→逐次折叠→叠到一摞上。每帧都标了已折叠次数（nb_folds）和子任务
- 规模: 约 1000 个样本，8.5 h（平均约 30 s/样本，按 8.5 h ÷ 1000 估算）；3 台 Kinect（left/middle/right），RGB 1280×720 + 深度，10 fps；另有骨架关键点
- 相机: 多视角同步固定机位（middle 为俯视）
- 获取: 直接下载（imec Nextcloud 公开分享：完整版 https://cloud.ilabt.imec.be/index.php/s/ZQbrpiHcRmosaHe 、20% 样本、5% 样本；5% 样本为 2.85 GB 的 tar.gz）。完整版大小未确认。CC BY 4.0
- 怎么用: 在俯视机位上虚拟平移即可。nb_folds 能告诉你"看走期间折了几次"，是离散 GT；三视角同步可以跨视角核对。
- 缺点: 样本短，10 fps；在多个公共场所找路人录制，人脸被灰色椭圆遮挡（数据自带的匿名化）；以 PNG 帧存储，体积大。
- Demo: `demos/VideoFolding/demo1_shirt_fold_topdown.mp4` — 样本 3，俯视：黄色 T 恤被拿起、抖开铺平，再一步步折成小方块，20.9 s，1280×720@10（由 PNG 帧合成）；`demos/VideoFolding/demo2_shirt_fold_leftview.mp4` — 同一样本的左侧斜视角，20.9 s，1280×720@10
- 推荐度: ★★★☆☆

### HA-ViD (NeurIPS 2023 D&B)
- 链接: https://iai-hrc.github.io/ha-vid ｜ https://arxiv.org/abs/2307.05721
- 状态变化: 组装 Generic Assembly Box（250 mm 见方的箱体，35 个标准/非标准工业零件，3 块工序约束不同的板，需要 4 种标准工具），零件逐步装上去。每个人分 Discovery / Instruction / Practice 三个阶段完成
- 规模: 3222 videos（1074 个组装过程 × 3 视角），1.5M 帧；分辨率、fps、时长未确认
- 相机: 多视角固定机位：3 台 Azure Kinect RGB-D，装在工作台上，从左、前、顶三个方向对着参与者
- 获取: 需申请（页面表单：姓名、邮箱、单位、研究方向，并同意 Code of Conduct）。总大小未确认。CC BY-NC 4.0
- 怎么用: 3 个固定 RGB-D 视角加深度，适合虚拟裁剪和跨视角 GT；组装过程长，状态逐步累积。
- 缺点: 要申请；只有一种工业装配箱；没拿到样例。
- Demo: 链接 https://iai-hrc.github.io/ha-vid （需申请，未下载）
- 推荐度: ★★★☆☆

### FineBio (IJCV 2025)
- 链接: https://github.com/aistairc/FineBio ｜ https://arxiv.org/abs/2402.00293
- 状态变化: 模拟生物实验（细胞裂解、磁珠/离心柱提取 DNA、PCR）：移液和试剂转移、离心管开合、离心柱装卸（试剂用蒸馏水代替）
- 规模: 32 名参与者，226 个 trial，14.5 h（总录制 87 h），平均 3.9 min；5 台固定 GoPro HERO9（4000×3000@30）+ 1 台头戴（3920×2160@30）
- 相机: 多视角同步：5 个固定第三人称（参与者的左后、左前、右后、右前和正上方）+ 1 个头戴第一人称；用 QR 时间码同步（误差 <30 ms），第三人称用棋盘格标定
- 获取: gated（签 license 后提交 Google Form，2–3 个工作日审批，下载链接 2 周有效）。大小未确认。限非商业研究
- 怎么用: 4000×3000 的固定机位非常适合虚拟裁剪；manipulated/affected object 标注和 step 时间戳能说明看走期间发生了什么。
- 缺点: 液体是水，状态变化细微（管内液量、离心柱有无）；黑色工作台；要申请。
- Demo: 链接 https://github.com/aistairc/FineBio （gated，未下载）
- 推荐度: ★★★☆☆

### MECCANO (WACV 2021；扩展版 CVIU 2023)
- 链接: https://iplab.dmi.unict.it/MECCANO/ ｜ https://arxiv.org/abs/2010.05654 （扩展版 https://arxiv.org/abs/2209.08691）
- 状态变化: 照说明书组装玩具摩托车（零件→成车）
- 规模: 20 videos，20 名受试者；RGB 1920×1080 @12 fps，深度 640×480@12，眼动 200 Hz；总时长未确认（样例 0009 长 12.6 min）
- 相机: 第一人称（定制头戴设备）
- 获取: 直接下载（`https://iplab.dmi.unict.it/sharing/MECCANO/MECCANO_RGB_Videos.zip`，11.9 GB；单个视频 0.3–1.1 GB，可远程抽取）。license 未确认（官网未写明）
- 怎么用: 视线在说明书和模型之间频繁切换，天然就是 look-away / look-back；有 active object 和 next-active object 框，可以定位物体。
- 缺点: 规模小，12 fps，只有第一人称；组装发生在手里，常被手挡住。
- Demo: `demos/MECCANO/demo1_motorbike_assembly_ego.mp4` — 视频 0009 的 560–620 s：给红色摩托车装黑色轮子，视线在桌上的说明书和车之间切换，60 s，1920×1080@12
- 推荐度: ★★★☆☆

### HowToChange / VidOSC (CVPR 2024)
- 链接: https://vision.cs.utexas.edu/projects/VidOSC/ ｜ https://arxiv.org/abs/2312.11782
- 状态变化: 20 种状态转变（chopping、slicing、peeling、frying、melting、whipping、mashing、grating、browning、roasting 等）× 134 种物体 = 409 个 OSC
- 规模: 评测集 5,423 clips（人工标注 initial / transitioning / end 时间段；91% 的 clip 长 40 s，共 62.5 h），训练集 36,075 clips（伪标注）；来自 HowTo100M 的 YouTube 视频
- 相机: 网络教学视频（多为俯视或固定机位拍的烹饪，但有剪辑切镜）
- 获取: 只给 YouTube ID + 起止时间（GitHub `facebookresearch/VidOSC` 的 `data_files/howtochange_eval.csv`）；要完整视频需填表；代码 CC-BY-NC
- 怎么用: 标注直接给出状态前、变化中、状态后的时间段，可以把 initial 段和 end 段分别当作看走前、看回后的 GT。它也是 SPOC/WhereToChange（WACV 2026）和 OSCBench（ACL 2026）的数据源。
- 缺点: YouTube 剪辑视频（跳切、字幕、片头），视频可能下架；按规定不能用 yt-dlp 下载。
- Demo: 链接 https://www.youtube.com/watch?v=itDvr0u0coU&t=211s — melting_sugar：喷枪炙烤焦糖布丁表面的糖，相对 211 s：0–10.5 s 初态，10.6–31.3 s 变化中，31.3–40 s 终态；https://www.youtube.com/watch?v=y4hUNVlrAj0&t=502s — browning_onion：1.5–9.1 s 初态，9.1–28.7 s 变化中，28.7–40 s 终态（YouTube 来源，未下载）
- 推荐度: ★★★☆☆

### ChangeIt (CVPR 2022)
- 链接: https://github.com/soCzech/ChangeIt ｜ https://arxiv.org/abs/2203.11637
- 状态变化: 44 类：苹果/牛油果/菠萝/火龙果去皮切块；剥蒜、洋葱、玉米、鸡蛋；融化黄油/巧克力，煮牛奶；煎培根/土豆，翻煎饼；打发奶油，打蛋，擀面团，蛋糕抹面；倒啤酒/果汁/牛奶/茶；包礼物/卷饼，折纸飞机，系领带/蝴蝶结/绳结，扎染 T 恤；给球充气，点蜡烛，生炭火，拧魔方；钻木、装插座、切瓷砖、砍树、除草；清洁锅/鞋等
- 规模: 34,384 个 YouTube 视频（各类 csv 行数之和），>2600 h；667 个测试视频有逐秒标注（state1 / action / state2）
- 相机: 网络教学视频（有剪辑）
- 获取: 只给 YouTube ID；作者可以提供约 480p 的副本（需用机构邮箱发邮件申请）
- 怎么用: 测试集逐秒的 state1 / state2 标签就是"变化前 / 变化后"的 GT 时间点，适合做弱监督训练和粗评测。
- 缺点: 同 HowToChange（剪辑、视频下架、要用 YouTube 下载）；有标注的只占很小一部分。
- Demo: 链接 https://www.youtube.com/watch?v=0TxJQk72378&t=94s — 用玻璃纸包礼品篮：state1 94–100 s → action 101–202 s → state2 203–205 s；https://www.youtube.com/watch?v=UzPyN4eHkbI — 微波炉融化黄油：state1 0–9 s，action 10–32 s，state2 33–35 s（YouTube 来源，未下载）
- 推荐度: ★★★☆☆

### M3-VOS (CVPR 2025)
- 链接: https://zixuan-chen.github.io/M-cube-VOS.github.io/ ｜ https://arxiv.org/abs/2412.13803
- 状态变化: 相变和形变：融化（巧克力、奶酪、胶棒、黄金）、凝固（水、铝、铁、黄金）、结晶、升华（干冰、碘）、燃烧、溶解、煎炸、拉面、揉橡皮泥、拼装等。官方统计 23 种 transition（13 intra-phase + 10 inter-phase），6 种 phase，14 种场景
- 规模: 479 videos（HF 上有 471 段原视频，6.4 GB），平均 14.27 s，205,181 个 mask（30 fps 标注）；分辨率和帧率不统一（两个样例分别是 1920×1080@23.98 和 1280×720@30）
- 相机: 以网络视频为主（YouTube / Bilibili，含延时和高速镜头），少量实验室拍摄
- 获取: HF 直接下载（`Lijiaxin0111/M3_VOS`；镜像 `zdbfv/M3_VOS` 有部分文件 404）。HF 上标的是 Apache-2.0，但原视频版权属于上传者，论文称只提供 URL
- 怎么用: 当作"相变类"短程评测：用 mask 追踪融化或凝固的物体，看回看时的形态对不对。
- 缺点: 片段很短；大量网络视频带水印或烧录字幕，不符合 raw 要求；很多是剪辑或变速过的。
- Demo: `demos/M3-VOS/demo1_assemble_puzzle.mp4` — 0075_assemble_puzzle_1：深浅两色的木质立体拼图被逐块拼合，20 s，1920×1080@23.98（无水印）；`demos/M3-VOS/demo2_deep_fry.mp4` — 0337_fry_egg_1（数据集标签是 fry_egg，画面看起来像炸面坯或蛋，没法确认）：生坯下油锅后膨胀起泡、逐渐变黄，16 s，1280×720@30（右上角有 bilibili 小水印）
- 推荐度: ★★☆☆☆

### Sound of Water (ICASSP 2025)
- 链接: https://huggingface.co/datasets/bpiyush/sound-of-water ｜ https://arxiv.org/abs/2411.11222
- 状态变化: 倒水：容器从空到满，液位持续上升；50 多个容器，涵盖 4 种形状、5 种材质，冷水和热水
- 规模: 805 clips（已裁到倒水起止），HF 版本为 270×480 @29.8 fps，共 0.45 GB；带容器几何尺寸和框。两个样例分别长 14.7 s 和 20.9 s
- 相机: 固定机位（手机）
- 获取: HF 直接下载；license 未注明
- 怎么用: 最简单的"液位"状态：把虚拟窗口从容器移开几秒再移回，液位涨了多少可以用容器尺寸和流速近似算出来。适合当 toy-level 的 sanity check。
- 缺点: 规模小，HF 版本分辨率低，片段短，背景单一；水壶和倒水人（偶尔露出下半张脸）会入镜。
- Demo: `demos/SoundOfWater/demo1_pour_cylinder_fill.mp4` — 白色水壶往细高的透明圆柱杯里倒水，液面升到接近杯口，14.7 s，270×480@29.8；`demos/SoundOfWater/demo2_pour_jug_fill.mp4` — 量杯从空倒到约四分之三满，20.9 s，270×480@29.8
- 推荐度: ★★☆☆☆

---

## 跨范围线索
- ObjChangeVR-Dataset（EACL 2026，arXiv 2603.06648）：VR 第一人称 QA，5 个 VR 场景（35 个区域）、729 个目标物体，物体会在用户没看着时在背景里改变状态，几乎就是"看不见时发生变化"的仿真版。https://arxiv.org/abs/2603.06648 （归 sim/games 或 world-model agent）
- Ego4D OSCC/PNR 和 Ego4D-OSCA（MDPI Sensors 2026，给 Ego4D 片段补了一致的前/后状态标签和"无变化"类）：https://ego4d-data.org/ ，https://www.mdpi.com/1424-8220/26/14/4611 （归 Ego4D agent）
- OSCaR（2024，基于 EPIC-KITCHENS + Ego4D 的物体状态描述数据集）、EPIC-KITCHENS VISOR：归 indoor/daily agent
- Ego-Exo4D 的多视角部分也可能被 occlusion/4D/多视角 agent 覆盖（本报告已出卡，请去重）
- Flat'n'Fold 的机器人叠衣部分（887 条 robot demo）、UW Liquid Pouring（仿真 + 真机倒水，原页面 https://rse-lab.cs.washington.edu/lpd/ 现在返回 404）：归 sim/robotics agent
- 本地已有、和本范围高度相关的（lead 处理）：IKEA ASM（家具组装，多视角）、HOI4D、Something-Something v2（大量"把 X 撕开/折叠/倒入"类短片）、KIT Bimanual、HD-EPIC

## 没找到/放弃
- Ego4D OSCC/PNR：按分工只作参考，未下载（归 Ego4D agent）。
- COIN（CVPR 2019，11,827 个 YouTube 视频，180 个任务，有步骤时间戳）：剪辑视频、要从 YouTube 下载，降级。示例：https://www.youtube.com/watch?v=DNaR6gR9Txc&t=9s （组装橱柜，9–179 s 共 5 个步骤段），https://www.youtube.com/watch?v=KtLp_DrHUDo&t=15s （贴墙砖，15–84 s）
- YouCook2（AAAI 2018，约 2000 个 YouTube 烹饪视频，89 个菜谱；trainval 标注 1,790 个）：同上，降级。示例：https://www.youtube.com/watch?v=acMP2DOpWeA&t=116s （116–123 s 倒面糊，124–132 s 冒泡后翻面，133–136 s 煎另一面）
- CrossTask（CVPR 2019，4.7K 个 YouTube 视频，83 个任务）：同上，降级。示例：https://www.youtube.com/watch?v=28jB3HoQkdQ&t=13s （做浮动搁板：13–34 s 锯板，34–63 s 组装，64–115 s 打磨，116–133 s 上漆）
- GenHowTo（CVPR 2024）：是从 COIN/ChangeIt 挖出来的"初态 / 动作 / 终态"图像三元组，不是视频，放弃。https://soczech.github.io/genhowto/
- Breakfast（CVPR 2014，77 h，3–5 个固定机位，320×240@15fps，CC BY 4.0）：原视频只在 Google Drive 上，是一个 3.9 GB 的单包（超过 3 GB 上限，而且配额已满）；HF `Serrelab/breakfast-actions` 只有特征和标注。分辨率也太低，放弃。
- 50 Salads（UbiComp 2013，50 段，RGB-D 640×480@30，CC BY-NC-SA）：Dundee 的下载服务器 cvip.computing.dundee.ac.uk 目前 DNS 解析不了，没拿到样例。https://discovery.dundee.ac.uk/en/datasets/50-salads/
- EgoPER（CVPR 2024，HoloLens2 1280×720@15fps，28 h，5 个烹饪任务，213 段正常 + 173 段出错）：要发邮件申请 OneDrive 链接，属 gated，放弃。https://www.khoury.northeastern.edu/home/eelhami/egoper.htm
- Tasty Videos V2（4022 个固定俯视菜谱视频，非常合适）：要填表申请，属 gated。https://cvml.comp.nus.edu.sg/tasty/index.html （curl 访问返回 406，浏览器应该能打开）
- Flat'n'Fold（2024，叠衣服：1,212 条人类 + 887 条机器人 demo，44 件衣物，多视角 RGB-D，CC BY 4.0）：主数据约 2 TB，只能申请，没有公开样例。https://researchdata.gla.ac.uk/1881/
- CORSMAL Containers Manipulation（1,140 段倒水/装填录制，4 个视角 RGB-D-IR，训练集约 300 GB，CC BY-NC 4.0）：corsmal.eecs.qmul.ac.uk 目前解析不了，未取样。
- EgoExoLearn（CVPR 2024，HF 公开，MIT）：exo "示范视频"实为网络教程，带水印和烧录字幕；HF 上抽查的 ego 视频只有 320×320 鱼眼。放弃。https://huggingface.co/datasets/hyf015/EgoExoLearn
- 绘画过程：Timecraft（CVPR 2020，117 个数字绘画 + 116 个水彩延时视频）只给 pickle 元数据和 YouTube/Vimeo ID，预处理好的水彩数据要发邮件向作者要。示例：https://www.youtube.com/watch?v=jRhpIU_UPlc （iPad 绘画录屏，画布固定、内容逐渐变化）。Inverse Painting（实为 SIGGRAPH Asia 2024，不是 CVPR'24）只开源代码；Loomis Painter（arXiv 2511.17344，整理了 737 个 YouTube 绘画教程：丙烯 81、油画 151、铅笔 298、Loomis 207）数据未随论文发布；ProcessPainter / PaintsUndo 没有可用的真实视频数据。
- 素描/绘画过程的真实视频：没找到公开数据集（VideoSketcher、AnimatePainter 都用合成数据）。QuickDraw 的笔画序列可以渲染成"画布逐步变化"的合成视频。
- IKEA Video Manuals / IKEA-Manuals-at-Work（NeurIPS 2024 D&B，98 个 YouTube 家具组装视频，带逐帧零件 6DoF 位姿和 mask，标注 json 206 MB）：视频来自 YouTube，降级为链接。示例：https://www.youtube.com/watch?v=KPs0ik2FcsY&t=20s （IKEA ÄPPLARÖ 长凳组装）
- VSCOS（ICCV 2023）：从现有状态变化视频构建，和 VOST 重复，放弃。https://github.com/venom12138/VSCOS
- SPOC / WhereToChange（WACV 2026）和 OSCBench（ACL 2026）：都由 HowToChange 衍生（前者给 YouTube 片段加空间 mask，后者是文生视频 prompt 基准），没有新的 raw 视频。
- 清洁类：没找到专门的数据集。ChangeIt（pan/shoes cleaning）和 COIN（十几个 Clean* 任务）里有 YouTube 片段。
