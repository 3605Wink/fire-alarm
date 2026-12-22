# 火焰 / 烟雾智能检测系统

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-42B883?logo=vue.js&logoColor=white)
![YOLO](https://img.shields.io/badge/Ultralytics-YOLO-111F68)

基于 **YOLO + Flask + Vue 3** 的多路摄像头火焰烟雾检测平台：从 RTSP 摄像头实时拉流推理，命中火情后自动录制报警前后视频、保存最佳画面、推送实时告警，并调用通义千问视觉模型做二次校验，降低误报。

![系统界面](docs/showcase/ui.png)

## 核心功能

- **多路 RTSP 接入**：每路摄像头独立抓帧线程，断流按配置间隔自动重连，始终消费最新帧，避免画面延迟堆积。
- **实时火焰 / 烟雾检测**：Ultralytics YOLO，8 FPS 推理，检测框实时绘制。
- **报警前后录像**：命中后自动拼接报警前缓存与报警后画面，事件级 mp4 保存。
- **最佳帧截图**：在事件期间挑选置信度最高的画面作为报警图片。
- **实时推送**：Socket.IO 三阶段推送（初次命中 → AI 校验完成 → 视频保存完成），前端无需轮询。
- **AI 二次校验**：调用通义千问视觉模型判断真实火情与误报，输出结论、概率和中文判定理由。
- **WebRTC 预览**：浏览器直接观看带检测框的实时画面。
- **自动清理**：录像、截图、日志分别按数量上限滚动清理，避免磁盘写满。
- **Web 管理端**：摄像头列表、检测开关、实时预览、报警列表与详情弹窗。

## 报警效果

报警弹窗中同时展示截图、录像、模型置信度与 AI 校验结论：

| 真实火情（杯中明火，模型 0.78 / AI 95%） | 屏幕火焰误报（AI 判定为手机屏幕内容） |
| --- | --- |
| ![真实火情](docs/showcase/alarm-fire-cup.jpg) | ![屏幕误报](docs/showcase/alarm-phone-fire-2.jpg) |

检测框示例（火焰位于手持手机屏幕内，模型置信度 0.88）：

![检测框示例](docs/showcase/alarm-phone-fire-1.jpg)

车道相机报警示例：

![车道相机](docs/showcase/alarm-lane-camera.jpg)

演示视频：[docs/showcase/alarm-demo.mp4](docs/showcase/alarm-demo.mp4)

> 以上素材来自测试环境，仅用于演示系统效果，已隐去摄像头地址与账号信息。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 检测 | Ultralytics YOLO、OpenCV |
| 后端 | Python、Flask、Flask-SocketIO、aiortc |
| AI 校验 | 阿里云百炼 · 通义千问视觉模型（OpenAI 兼容接口） |
| 前端 | Vue 3、Vite、Tailwind CSS、DaisyUI、Socket.IO Client、ky |

## 目录结构

```
fire-alarm/
├─ config.json                  # 检测参数：报警类别、录像时长、存储路径、AI 校验开关
├─ db/
│  └─ camera_db.example.json    # 摄像头配置示例（复制为 camera_db.json 后填写）
├─ models/best.pt               # YOLO 火焰/烟雾权重
├─ src/                         # 后端服务
│  ├─ app.py                    # 入口，默认 0.0.0.0:5000
│  └─ camera/
│     ├─ engine.py              # 检测、录像、截图、日志核心引擎
│     ├─ manager.py             # 多摄像头引擎管理
│     ├─ grabber.py             # RTSP 抓帧与自动重连
│     ├─ qwen_validator.py      # Qwen 视觉二次校验
│     ├─ alarm_socketio.py      # Socket.IO 事件广播
│     ├─ webrtc_server.py       # WebRTC 推流
│     ├─ index.py               # 摄像头增删改查接口
│     ├─ play.py                # 检测开关、WebRTC 信令
│     └─ static_files.py        # 报警图片/视频静态服务
├─ client/                      # 前端（Vue 3 + Vite）
├─ docs/
│  ├─ 操作文档.md               # 完整部署与操作说明
│  └─ showcase/                 # README 演示素材
├─ fireAiDetection.py           # 单摄像头独立检测脚本（调试用）
└─ requirements.txt
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
pip install flask-socketio
```

> `requirements.txt` 未包含 `flask-socketio`，需要单独安装。

### 2. 配置摄像头

```bash
cp db/camera_db.example.json db/camera_db.json
```

编辑 `db/camera_db.json`，填写摄像头 IP、RTSP 地址与账号。RTSP 密码含 `@`、`:` 等字符时必须 URL 编码（例如 `@` 写作 `%40`）。

### 3. 配置 AI 校验（可选）

```bash
# Windows PowerShell
$env:DASHSCOPE_API_KEY="sk-xxxxxxxx"

# Linux / macOS
export DASHSCOPE_API_KEY="sk-xxxxxxxx"
```

未配置密钥时请把 `config.json` 中的 `ENABLE_AI_VALIDATION` 改为 `false`。

### 4. 启动后端

```bash
cd src
python app.py
```

后端监听 `http://127.0.0.1:5000`。需在 `src` 目录下启动（代码使用包内绝对导入）。

### 5. 启动前端

```bash
cd client
npm install
npm run dev
```

浏览器打开 `http://localhost:5173`，在左侧列表点击「开始检测」，再点击播放即可查看带检测框的实时画面。

## 配置说明

`config.json` 主要参数：

| 参数 | 说明 | 默认值 |
| --- | --- | --- |
| `ALARM_FLAG` | 触发报警的模型类别 | `["fire", "smoke", "other "]` |
| `EXCLUDE_ALARM_FLAG` | 不参与报警的类别 | `["other"]` |
| `RECORDING_VIDEO_TIME` | `[报警前秒数, 报警后秒数]` | `[3, 7]` |
| `ALARM_THROTTLING_TIME` | 两次报警的最小间隔（秒） | `30` |
| `RECONNECT_TIME` | RTSP 断流重连间隔（秒） | `10` |
| `YOLO_MODEL_PATH` | 模型路径 | `models/best.pt` |
| `ALARM_VIDEO_PATH` / `ALARM_IMAGE_PATH` / `ALARM_LOG_PATH` | 存储目录模板，`${id}` 替换为摄像头 ID | `alarm_videos/${id}` 等 |
| `ALARM_VIDEO_MAX_SIZE` / `ALARM_IMAGE_MAX_SIZE` / `ALARM_LOG_MAX_SIZE` | 单摄像头保留文件/记录上限 | `50` / `100` / `1000` |
| `ENABLE_AI_VALIDATION` | 是否启用 Qwen 二次校验 | `true` |

推理置信度阈值与帧率当前写死在 `src/camera/engine.py`（`conf=0.6`、`target_fps=8`）。

## 主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/cameras` | 摄像头列表 |
| POST | `/api/add-camera` | 新增摄像头 |
| POST | `/api/update-camera/<id>` | 修改摄像头 / 启停状态 |
| POST | `/api/del-camera/<id>` | 删除摄像头 |
| POST | `/api/camera/toggle-detection` | 开启/关闭 AI 检测（`start` / `stop`） |
| GET | `/api/camera/detection-status` | 查询检测运行状态 |
| POST | `/api/webrtc/offer` | WebRTC 信令 |
| GET | `/alarm_images/...`、`/alarm_videos/...` | 报警素材读取 |

Socket.IO 事件：`alarm`（初次命中）、`alarm_ai_result`（AI 校验完成）、`alarm_video_saved`（视频保存完成）、`history` / `get_history`（历史记录）。

## 已知限制

- WebRTC 信令、Socket.IO 与素材地址在前端写死为 `127.0.0.1:5000`，默认仅支持本机浏览器访问；跨机部署需改为服务器 IP，并调整后端 CORS 白名单。
- 服务退出时会重置摄像头 `detectionState`，重启后端后需重新手动开启检测。
- 部分 Windows 环境缺少 `avc1`（H.264）编码器，如报警视频无法生成，可将 `engine.py` 中的 `cv2.VideoWriter_fourcc(*"avc1")` 改为 `*"mp4v"`。
- 模型权重 `models/best.pt` 仅适用于演示与学习，不构成专业消防预警能力。

## 文档

完整的部署、配置、日常操作与故障排查见 [docs/操作文档.md](docs/操作文档.md)。

## 声明

本项目用于学习与技术验证，不能替代符合国家标准的火灾报警系统。演示素材来自测试环境，如涉及隐私或版权问题请联系删除。
