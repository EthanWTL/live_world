# Live World

**写一句话，走进这个世界，边走边改。** 用自己的 OpenAI API Key，让 Astra 先画出入口处的景象。模型看图搭建 3D 场景、编写交互逻辑。接入 [EdenLive](https://github.com/VAST-AI-Research/EdenLive) 后，还能看到跟随视角生成的写实视频。

[English](README.md) · [观看 42 秒演示](docs/media/live-world.mp4?raw=1) · [EdenLive 安装](docs/edenlive.md) · [引擎说明](proxyworld/README.md)

[![面包店、农场、池塘从 Astra 参考图到 3D 搭建，再到第一人称视频的过程](docs/media/preview.webp)](docs/media/live-world.mp4?raw=1)

*短片复用存档里的 Astra 原图，搭建和修改过程做了加速回放。行走镜头按预设路线在 H200 上重新录制，分屏切换展示同一视角下的 3D 场景和视频生成结果。*

## 可以试什么

1. **实时修改**　对准农场入口，按 `/` 输入「在门旁边加一个雨林池塘」。场景会逐步更新，后台测试新逻辑时仍然能继续走。
2. **Astra 参考图**　同一张图指导模型还原布局、配色和初始视角，也是 EdenLive 生成视频的首帧。
3. **内容一致性**　3D 世界记录物体、时间和交互状态。在同一次游玩中，拿走的面包会从货架上消失。
4. **待完善（TBD）**　重新看向走过的地方时，视频里的纹理和小物件仍可能变化。

## 先试面包店

推荐 Linux、Python 3.10 和 NVIDIA 显卡。打开内置示例**无需 API Key 或视频模型权重**。

```bash
git clone https://github.com/EthanWTL/live_world.git
cd live_world
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./proxyworld/run.sh demo
```

打开终端打印的完整地址 `http://127.0.0.1:8770/?token=…`。点击画面后用 **WASD** 移动、**鼠标** 转向，靠近货架对准面包按 **E** 拿取，按 **Esc** 释放鼠标。

## 用自己的 Key 建世界

1. 按 **Ctrl+C** 停掉示例。已有 `.env` 就直接编辑，否则复制 [.env.example](.env.example) 为 `.env`，填入 `OPENAI_API_KEY`。也可以在终端设置同名环境变量。生成和修改会产生 API 费用。
2. 运行 `./proxyworld/run.sh app`。输入「一座有池塘的公园，几只鸭子在水里游，岸边有一条长椅」，点 **Build**，等待参考图出现和场景搭建完成。
3. 进入第一人称后，按 `/` 输入改动，回车发送。存档保存在 `proxyworld/worlds/`，点 **New world** 可以新建世界。

默认由 `gpt-6.3-astra` 调用图像生成工具画图，`gpt-6.2-sol` 写场景和逻辑。可用模型取决于账号权限，分别用 `--concept-model` 和 `--model` 更换。出图失败会自动按文字建场景，也可以用 `--concept-model none` 跳过画图。

要同时看写实视频，先完成 [EdenLive 5B 安装](docs/edenlive.md)，再运行 `./proxyworld/run.sh eden --no-flux --res 640x352`。

## 单张 H200 NVL 实测

只开 3D 视图时，面包店实测 **30 fps**。开启 EdenLive 后，两个视图由同一张显卡渲染。

| 环节 | 面包店 | 农场 | 池塘公园 |
| --- | ---: | ---: | ---: |
| Astra 参考图 | 17.7 秒 | 15.9 秒 | 25.6 秒 |
| 首轮生成场景和逻辑 | 31.0 秒 | 32.9 秒 | 33.5 秒 |
| 应用实际输出的写实视频 | 14.3 fps | 15.0 fps | 13.0 fps |

前两行来自存档的 API 记录，另需等待试跑和可能的修复。最后一行从收到首帧开始，每个场景统计 192 帧。640×352 的 3D 渲染与 1280×704 的视频生成共用一张卡。EdenLive 单独预热时每 12 帧约 0.50 秒，目标为 24 fps。[测试口径与限制](docs/edenlive.md#measurements)
