import os
import time
import threading
from collections import deque
from datetime import datetime

import cv2
from ultralytics import YOLO



# ==================== 配置区域 ====================
# 获取当前脚本所在目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 拼接模型文件路径
MODEL_PATH = os.path.join(BASE_DIR, "models", "best.pt")

# 拼接数据保存目录（假设 captured_data 与脚本同级）
SAVE_ROOT = os.path.join(BASE_DIR, "captured_data")


# 注意: RTSP 密码中若含有 @、: 等特殊字符,需要做 URL 编码,例如 @ -> %40
RTSP_URL = 'rtsp://admin:YOUR_PASSWORD@192.168.1.64:554/cam/realmonitor?channel=1&subtype=0'

CONF_THRESHOLD = 0.25
IGNORE_LABELS = {'other'}          # 不作为触发依据的类别(仅作为辅助信息打印)
TARGET_FPS = 8                      # 处理/录制统一使用的目标帧率(自己锁死节奏,彻底解决倍速问题)
PRE_REC_SECONDS = 5                  # 触发前保留的历史时长
POST_REC_SECONDS = 5                 # 触发后继续录制的时长
ALERT_COOLDOWN_SECONDS = 60          # 两次报警事件之间的最短间隔(节流,防止反复触发)
PRINT_THROTTLE_SECONDS = 2           # 控制台日志打印节流
RECONNECT_DELAY = 5                  # RTSP 断流后的重连等待时间(秒)

os.makedirs(SAVE_ROOT, exist_ok=True)
# ==================================================


class RTSPFrameGrabber:
    """
    独立线程持续读取 RTSP 画面,只保留"最新一帧"。
    这样即使推理端处理得慢,也不会积压旧帧导致画面延迟/错位,
    断流时会自动重连,保证主循环不被 IO 阻塞。
    """

    def __init__(self, url, reconnect_delay=5):
        self.url = url
        self.reconnect_delay = reconnect_delay
        self.cap = None
        self.frame = None
        self.lock = threading.Lock()
        self.running = False
        self.thread = None
        self.connected = False

    def _connect(self):
        if self.cap is not None:
            self.cap.release()
        self.cap = cv2.VideoCapture(self.url)
        try:
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # 减小内部缓冲,尽量拿到最新帧
        except Exception:
            pass
        self.connected = self.cap.isOpened()
        if self.connected:
            print("✅ 摄像头连接成功")
        return self.connected

    def start(self):
        self.running = True
        self._connect()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def _loop(self):
        while self.running:
            if not self.connected or self.cap is None or not self.cap.isOpened():
                print("⚠️ 摄像头未连接,尝试重连...")
                if not self._connect():
                    time.sleep(self.reconnect_delay)
                    continue

            try:
                ok, frame = self.cap.read()
            except Exception as e:
                print(f"⚠️ 读取帧异常: {e}")
                ok = False

            if not ok:
                print("⚠️ 读取帧失败,可能断流,准备重连...")
                self.connected = False
                time.sleep(self.reconnect_delay)
                continue

            with self.lock:
                self.frame = frame

    def read(self):
        with self.lock:
            return None if self.frame is None else self.frame.copy()

    def stop(self):
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=2)
        if self.cap is not None:
            self.cap.release()


def main():
    print("正在加载模型...")
    try:
        model = YOLO(MODEL_PATH)
    except Exception as e:
        print(f"❌ 模型加载失败: {e}")
        return

    grabber = RTSPFrameGrabber(RTSP_URL, RECONNECT_DELAY).start()

    max_buffer_frames = PRE_REC_SECONDS * TARGET_FPS
    post_record_frames = POST_REC_SECONDS * TARGET_FPS
    frame_interval = 1.0 / TARGET_FPS

    # 缓存 (标注后的帧, 该帧最高置信度) ,用于事件触发时导出历史画面 + 挑选最佳快照
    frame_buffer = deque(maxlen=max_buffer_frames)

    state = "IDLE"            # IDLE / RECORDING
    video_writer = None
    event_dir = None
    post_frame_count = 0
    last_alert_end_time = 0.0
    last_print_time = 0.0
    best_conf = 0.0
    best_conf_frame = None

    print(f"🚀 开始监听,目标帧率 {TARGET_FPS} FPS,"
          f"前置 {PRE_REC_SECONDS}s + 后置 {POST_REC_SECONDS}s,单张快照,冷却 {ALERT_COOLDOWN_SECONDS}s")

    next_tick = time.time()
    try:
        while True:
            # 按固定节奏消费画面,保证导出视频的时间轴和真实时间一致
            now = time.time()
            if now < next_tick:
                time.sleep(next_tick - now)
            next_tick = time.time() + frame_interval

            frame = grabber.read()
            if frame is None:
                continue

            try:
                results = model.predict(frame, conf=CONF_THRESHOLD, verbose=False)
                r = results[0]
                annotated = r.plot()
            except Exception as e:
                print(f"⚠️ 推理异常,跳过该帧: {e}")
                continue

            fire_detected = False
            max_conf_this_frame = 0.0

            for box in r.boxes:
                cls_id = int(box.cls[0])
                label = model.names[cls_id]
                conf = float(box.conf[0])
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())  # ✅ 修复坐标解析 bug

                if label in IGNORE_LABELS:
                    continue

                fire_detected = True
                max_conf_this_frame = max(max_conf_this_frame, conf)

                now2 = time.time()
                if now2 - last_print_time > PRINT_THROTTLE_SECONDS:
                    print(f"🔥 [{datetime.now().strftime('%H:%M:%S')}] "
                          f"{label} conf={conf:.2f} bbox=({x1},{y1},{x2},{y2})")
                    last_print_time = now2

            frame_buffer.append((annotated, max_conf_this_frame))

            in_cooldown = (time.time() - last_alert_end_time) < ALERT_COOLDOWN_SECONDS

            # ---- 触发新事件 ----
            if fire_detected and state == "IDLE" and not in_cooldown:
                state = "RECORDING"
                post_frame_count = 0
                best_conf = 0.0
                best_conf_frame = None

                event_time_str = datetime.now().strftime("%Y%m%d_%H%M%S")
                event_dir = os.path.join(SAVE_ROOT, event_time_str)
                os.makedirs(event_dir, exist_ok=True)

                video_path = os.path.join(event_dir, "record.mp4")
                h, w = annotated.shape[:2]
                fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                video_writer = cv2.VideoWriter(video_path, fourcc, TARGET_FPS, (w, h))

                print(f"🚨 触发报警,事件目录: {event_dir}")

                # 写入历史帧,同时挑最佳快照候选
                for hist_frame, hist_conf in frame_buffer:
                    video_writer.write(hist_frame)
                    if hist_conf > best_conf:
                        best_conf = hist_conf
                        best_conf_frame = hist_frame.copy()
                frame_buffer.clear()

            # ---- 录制中 ----
            if state == "RECORDING":
                video_writer.write(annotated)
                post_frame_count += 1

                if fire_detected:
                    post_frame_count = 0  # 火情持续,自动延长录制,不新开事件(本身也是一种节流)
                    if max_conf_this_frame > best_conf:
                        best_conf = max_conf_this_frame
                        best_conf_frame = annotated.copy()

                if post_frame_count >= post_record_frames:
                    video_writer.release()
                    video_writer = None

                    if best_conf_frame is not None:
                        img_path = os.path.join(event_dir, "snapshot.jpg")
                        cv2.imwrite(img_path, best_conf_frame)

                    print(f"💾 事件记录完成,已保存至 {event_dir}\n")
                    state = "IDLE"
                    event_dir = None
                    last_alert_end_time = time.time()  # 冷却期从事件结束时刻开始计算

            cv2.imshow("Fire Detection", annotated)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    except KeyboardInterrupt:
        print("手动停止...")
    finally:
        if video_writer is not None:
            video_writer.release()
        grabber.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
