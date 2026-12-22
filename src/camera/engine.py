import os
import json
import time
import cv2
import threading
from collections import deque
from datetime import datetime
from ultralytics import YOLO

from camera.grabber import RTSPFrameGrabber
from camera.alarm_socketio import (
    broadcast_alarm,
    broadcast_ai_result,
    broadcast_video_saved
)
from camera.qwen_validator import QwenFireValidator


BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

CONFIG_DB = os.path.join(BASE_DIR, "config.json")
DB_FILE = os.path.join(BASE_DIR, 'db', 'camera_db.json')
def read_db(camera_id=None):
    """
    读取本地摄像头 JSON 数据库。
    
    参数:
        camera_id: 可选，指定摄像头 ID。如果提供，则返回该摄像头的配置；
                   如果未提供，则返回所有摄像头配置列表。
    
    返回:
        如果 camera_id 为 None，返回所有摄像头配置的列表；
        如果 camera_id 指定且找到，返回该摄像头的配置字典；
        如果 camera_id 指定但未找到，返回 None。
    """
    if not os.path.exists(DB_FILE):
        return [] if camera_id is None else None
    
    try:
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except json.JSONDecodeError:
        return [] if camera_id is None else None
    
    # 如果未指定 camera_id，返回全部数据
    if camera_id is None:
        return data
    
    # 如果指定了 camera_id，查找匹配的摄像头配置
    # 注意：数据中的字段是 'id'，不是 'camera_id'
    if isinstance(data, list):
        for camera in data:
            if isinstance(camera, dict) and camera.get('id') == camera_id:
                return camera
        return None  # 未找到
    elif isinstance(data, dict):
        # 如果 data 本身是字典，可能以 id 为键
        return data.get(camera_id)
    
    return None


def read_json_config(file_path):
    """读取 JSON 配置文件。"""
    if not os.path.exists(file_path):
        print(f"⚠️ 配置文件不存在: {file_path}")
        return {}

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"❌ config.json 格式错误，请移除 // 注释和多余逗号: {e}")
        return {}
    except Exception as e:
        print(f"❌ 读取配置失败: {e}")
        return {}


def resolve_save_path(path_template, camera_id):
    """
    替换 ${id}，并将相对路径转换为基于项目根目录的绝对路径。
    """
    path = str(path_template).replace("${id}", str(camera_id))

    if not os.path.isabs(path):
        path = os.path.join(BASE_DIR, path)

    return os.path.abspath(path)


def cleanup_old_files(directory, max_count, extensions=None):
    """
    保留最新 max_count 个文件，超出时删除最旧文件。
    """
    if max_count <= 0 or not os.path.exists(directory):
        return

    files = []

    for filename in os.listdir(directory):
        full_path = os.path.join(directory, filename)

        if not os.path.isfile(full_path):
            continue

        if extensions:
            suffix = os.path.splitext(filename)[1].lower()
            if suffix not in extensions:
                continue

        files.append(full_path)

    files.sort(key=os.path.getmtime)

    while len(files) > max_count:
        old_file = files.pop(0)
        try:
            os.remove(old_file)
            print(f"🗑️ 已清理旧报警文件: {old_file}")
        except Exception as e:
            print(f"⚠️ 清理旧文件失败: {old_file}, 原因: {e}")


class FireDetectionEngine:
    """火焰/烟雾检测、报警录像、截图与日志记录引擎。"""

    def __init__(self, camera_id, rtsp_url):
        config = read_json_config(CONFIG_DB)
        
        self.enable_ai_validation = config.get("ENABLE_AI_VALIDATION", True)
        self.camera_id = str(camera_id)
        self.rtsp_url = rtsp_url
        self.camera_name = read_db(self.camera_id).get("name")  # 新增
        self.latest_annotated_frame = None
        self.running = False
        self.thread = None
        self.grabber = None

        # 新增：Qwen 校验器
        self.qwen_validator = QwenFireValidator()
        
        # 新增：是否启用 AI 校验
        self.enable_ai_validation = config.get("ENABLE_AI_VALIDATION", True)
        
        # 新增：AI 校验超时时间（秒）
        self.ai_validation_timeout = float(config.get("AI_VALIDATION_TIMEOUT", 15))

        print(f"🔧 初始化检测引擎: camera_id={self.camera_id}, rtsp_url={self.rtsp_url}, camera_name={self.camera_name}")

        
        # 告警类别：统一去除首尾空格，避免 "other " 与 "other" 匹配失败
        self.alarm_flags = {
            str(x).strip()
            for x in config.get("ALARM_FLAG", ["fire", "smoke"])
        }

        self.exclude_flags = {
            str(x).strip()
            for x in config.get("EXCLUDE_ALARM_FLAG", ["other"])
        }

        recording_time = config.get("RECORDING_VIDEO_TIME", [3,7])

        if not isinstance(recording_time, (list, tuple)) or len(recording_time) != 2:
            print("⚠️ RECORDING_VIDEO_TIME 配置无效，使用默认值 [3,7]")
            recording_time = [3,7]

        try:
            self.pre_record_seconds = max(0, float(recording_time[0]))
            self.post_record_seconds = max(0, float(recording_time[1]))
        except (TypeError, ValueError):
            print("⚠️ RECORDING_VIDEO_TIME 含有非数值，使用默认值 [3,7]")
            self.pre_record_seconds = 3.0
            self.post_record_seconds = 7.0
        
        self.cooldown_time = max(
            0,
            float(config.get("ALARM_THROTTLING_TIME", 30))
        )
        self.reconnect_time = max(
            1,
            float(config.get("RECONNECT_TIME", 10))
        )

        model_path = config.get("YOLO_MODEL_PATH", "best.pt")
        if not os.path.isabs(model_path):
            model_path = os.path.join(BASE_DIR, model_path)

        # 保存路径
        self.video_dir = resolve_save_path(
            config.get("ALARM_VIDEO_PATH", "alarm_videos/${id}"),
            self.camera_id
        )
        self.image_dir = resolve_save_path(
            config.get("ALARM_IMAGE_PATH", "alarm_images/${id}"),
            self.camera_id
        )
        self.log_dir = resolve_save_path(
            config.get("ALARM_LOG_PATH", "alarm_logs/${id}"),
            self.camera_id
        )

        self.video_max_size = int(config.get("ALARM_VIDEO_MAX_SIZE", 50))
        self.image_max_size = int(config.get("ALARM_IMAGE_MAX_SIZE", 100))
        self.log_max_size = int(config.get("ALARM_LOG_MAX_SIZE", 1000))
        self.log_file_name = config.get("ALARM_LOG_FILE", "alarm_log.json")

        os.makedirs(self.video_dir, exist_ok=True)
        os.makedirs(self.image_dir, exist_ok=True)
        os.makedirs(self.log_dir, exist_ok=True)

        # 推理频率
        self.target_fps = 8
        self.frame_interval = 1.0 / self.target_fps
        self.max_buffer_frames = max(1, int(self.pre_record_seconds * self.target_fps))
        self.post_record_frames = max(1, int(self.post_record_seconds * self.target_fps))

        self.model = None

        try:
            self.model = YOLO(model_path)
            self.grabber = RTSPFrameGrabber(
                self.rtsp_url,
                reconnect_delay=self.reconnect_time
            ).start()

            print(
                f"✅ 检测引擎初始化成功，camera_id={self.camera_id}，"
                f"报警类别={self.alarm_flags - self.exclude_flags}"
            )

        except Exception as e:
            print(f"❌ 引擎初始化失败: {e}")

    def start(self):
        """启动后台检测线程。"""
        if self.running:
            return

        if self.model is None or self.grabber is None:
            print("❌ 检测引擎未正确初始化，无法启动。")
            return

        self.running = True
        self.thread = threading.Thread(
            target=self._run_inference,
            name=f"fire-detection-{self.camera_id}",
            daemon=True
        )
        self.thread.start()

        print(f"▶️ 摄像头 {self.camera_id} 后台检测已启动。")

    def stop(self):
        """停止检测，等待线程释放录像资源。"""
        print(f"⏹️ 正在停止摄像头 {self.camera_id} 的检测任务...")
        self.running = False

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=10)

        if self.grabber:
            self.grabber.stop()

        print(f"✅ 摄像头 {self.camera_id} 的检测任务已停止。")

    def _get_alarm_info(self, result):
        """
        从 YOLO 推理结果中提取报警标签与最高置信度。
        返回:
            (是否报警, 最高置信度, 告警标签集合)
        """
        detected_labels = set()
        max_conf = 0.0

        if result.boxes is None:
            return False, max_conf, detected_labels

        for box in result.boxes:
            cls_id = int(box.cls[0])
            label = str(self.model.names[cls_id]).strip()
            conf = float(box.conf[0])

            if label in self.alarm_flags and label not in self.exclude_flags:
                detected_labels.add(label)
                max_conf = max(max_conf, conf)

        return bool(detected_labels), max_conf, detected_labels

    def _append_alarm_log(self, event_id, labels, confidence, video_path, image_path,ai_validation=None):
        """写入报警日志，并控制日志最大数量。"""
        log_path = os.path.join(self.log_dir, self.log_file_name)

        records = []

        try:
            if os.path.exists(log_path):
                with open(log_path, "r", encoding="utf-8") as f:
                    records = json.load(f)

                if not isinstance(records, list):
                    records = []
        except Exception:
            records = []

        record = {
            "event_id": event_id,
            "camera_id": self.camera_id,
            "camera_name": self.camera_name,  # 使用真实名称
            "alarm_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "labels": sorted(list(labels)),
            "max_confidence": round(float(confidence), 4),
            "video_path": video_path,
            "image_path": image_path,
            "ai_validation": ai_validation or {}
        }

        records.append(record)

        if self.log_max_size > 0 and len(records) > self.log_max_size:
            records = records[-self.log_max_size:]

        try:
            with open(log_path, "w", encoding="utf-8") as f:
                json.dump(records, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"⚠️ 报警日志写入失败: {e}")

    def _finalize_event(self, video_writer, event_id, video_path, best_frame, best_conf, alarm_labels):
        """结束录像、保存截图、写入日志、清理旧文件（图片优先版）"""
        
        # 1. 保存最佳帧截图（如果比初始截图更好）
        image_path = ""
        if best_frame is not None:
            image_path = os.path.join(self.image_dir, f"{event_id}_snapshot.jpg")
            try:
                cv2.imwrite(image_path, best_frame)
                print(f"📸 最佳帧截图已更新: {image_path}")
            except Exception as e:
                print(f"⚠️ 报警截图保存失败: {e}")
                image_path = ""

        # 2. 生成 URL
        image_url = f"/alarm_images/{self.camera_id}/{event_id}_snapshot.jpg" if image_path else ""
        video_url = f"/alarm_videos/{self.camera_id}/{event_id}.mp4" if video_path else ""

        # 3. 启动视频保存线程（释放视频写入器 + 广播）
        def save_video():
            # 释放视频写入器（视频保存）
            if video_writer is not None:
                try:
                    video_writer.release()
                except Exception:
                    pass
            
            # 广播视频保存完成
            broadcast_video_saved({
                "type": "alarm_video_saved",
                "event_id": event_id,
                "camera_id": self.camera_id,
                "video_loading": False,
                "video_path": video_url,
                "image_path": image_url
            })
        
        video_thread = threading.Thread(target=save_video)
        video_thread.daemon = True
        video_thread.start()

        # 4. 启动 AI 校验线程（同时进行）
        ai_result = {"is_real_fire": True, "reason": "AI 校验中", "ai_confidence": best_conf}
        
        if self.enable_ai_validation and image_path:
            def do_validation():
                try:
                    result = self.qwen_validator.validate_fire(image_path, alarm_labels, best_conf)
                    ai_result['is_real_fire'], ai_result['reason'], ai_result['ai_confidence'] = result
                except Exception as e:
                    print(f"❌ AI 校验异常: {e}")
                    ai_result['reason'] = f"校验异常: {e}"
                finally:
                    # AI 校验完成，通知前端
                    broadcast_ai_result({
                        "type": "alarm_ai_result",
                        "event_id": event_id,
                        "camera_id": self.camera_id,
                        "ai_loading": False,
                        "ai_validation": {
                            "is_real_fire": ai_result['is_real_fire'],
                            "reason": ai_result['reason'],
                            "ai_confidence": round(float(ai_result['ai_confidence']), 4)
                        }
                    })
                    
                    # AI 校验完成后写入日志
                    self._append_alarm_log(
                        event_id=event_id,
                        labels=alarm_labels,
                        confidence=best_conf,
                        video_path=video_url,
                        image_path=image_url,
                        ai_validation=ai_result
                    )
            
            validation_thread = threading.Thread(target=do_validation)
            validation_thread.daemon = True
            validation_thread.start()
        else:
            # 未启用 AI 校验，直接写入日志
            ai_result['reason'] = "未启用 AI 二次校验"
            
            broadcast_ai_result({
                "type": "alarm_ai_result",
                "event_id": event_id,
                "camera_id": self.camera_id,
                "ai_loading": False,
                "ai_validation": {
                    "is_real_fire": True,
                    "reason": ai_result['reason'],
                    "ai_confidence": round(float(best_conf), 4)
                }
            })
            
            # 直接写入日志
            self._append_alarm_log(
                event_id=event_id,
                labels=alarm_labels,
                confidence=best_conf,
                video_path=video_url,
                image_path=image_url,
                ai_validation=ai_result
            )

        # 5. 清理旧文件
        cleanup_old_files(self.video_dir, self.video_max_size, extensions={".mp4", ".avi"})
        cleanup_old_files(self.image_dir, self.image_max_size, extensions={".jpg", ".jpeg", ".png"})

        print(f"✅ 报警事件保存完成：视频={video_path}，图片={image_path}，最高置信度={best_conf:.3f}")



    def _run_inference(self):
        """后台检测主循环"""
        frame_buffer = deque(maxlen=self.max_buffer_frames)
        
        state = "IDLE"
        video_writer = None
        video_path = None
        event_id = None
        
        post_frame_count = 0
        last_alert_end_time = 0.0
        
        best_conf = 0.0
        best_conf_frame = None
        event_labels = set()
        
        # 使用更精确的时间控制
        frame_interval = 1.0 / self.target_fps
        next_tick = time.time()
        
        while self.running:
            # 精确的时间控制，避免累积误差
            current_time = time.time()
            if current_time < next_tick:
                time.sleep(next_tick - current_time)
            
            # 计算实际经过的时间
            actual_interval = time.time() - next_tick + frame_interval
            next_tick = time.time() + frame_interval
            
            frame = self.grabber.read() if self.grabber else None
            if frame is None:
                continue
            
            try:
                results = self.model.predict(frame, conf=0.6, verbose=False)
                result = results[0]
                annotated = result.plot()
                self.latest_annotated_frame = annotated.copy()
            except Exception as e:
                print(f"⚠️ 模型推理失败: {e}")
                continue
            
            fire_detected, max_conf_this_frame, labels_this_frame = \
                self._get_alarm_info(result)
            
            # IDLE 阶段持续存储前置缓存
            if state == "IDLE":
                frame_buffer.append(
                    (annotated.copy(), max_conf_this_frame, labels_this_frame)
                )
            
            in_cooldown = (
                time.time() - last_alert_end_time < self.cooldown_time
            )
            
            # 触发新报警录像
            if fire_detected and state == "IDLE" and not in_cooldown:
                state = "RECORDING"
                post_frame_count = 0
                best_conf = 0.0
                best_conf_frame = None
                event_labels = set()
                
                event_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

                # 先构造未来的视频和截图访问地址
                video_url = f"/alarm_videos/{self.camera_id}/{event_id}.mp4"
                image_url = f"/alarm_images/{self.camera_id}/{event_id}_snapshot.jpg"

                # ===== 新增：立即保存当前帧为截图并推送 =====
                # 保存当前报警帧作为初始截图
                initial_image_path = os.path.join(self.image_dir, f"{event_id}_snapshot.jpg")
                try:
                    cv2.imwrite(initial_image_path, annotated)
                    print(f"📸 报警截图已保存: {initial_image_path}")
                except Exception as e:
                    print(f"⚠️ 报警截图保存失败: {e}")
                    initial_image_path = ""

                # 第一阶段：YOLO 一检测到报警就立即推送给前端（包含图片）
                broadcast_alarm({
                    "type": "alarm",
                    "event_id": event_id,
                    "camera_id": self.camera_id,
                    "camera_name": self.camera_name,
                    "alarm_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "labels": sorted(list(labels_this_frame)),
                    "max_confidence": round(float(max_conf_this_frame), 4),

                    # 图片已保存，可以立即展示
                    "video_path": video_url,
                    "image_path": image_url,

                    # 图片已就绪，视频仍在保存中
                    "image_ready": True,
                    "video_loading": True,
                    "ai_loading": True,

                    # 初始时 AI 结果未知
                    "ai_validation": {
                        "is_real_fire": None,
                        "reason": "AI 正在识别中",
                        "ai_confidence": None
                    }
                })

                video_path = os.path.join(self.video_dir, f"{event_id}.mp4")
                
                h, w = annotated.shape[:2]
                fourcc = cv2.VideoWriter_fourcc(*"avc1")
                video_writer = cv2.VideoWriter(
                    video_path, fourcc, self.target_fps, (w, h)
                )
                
                if not video_writer.isOpened():
                    print(f"❌ 无法创建视频文件: {video_path}")
                    state = "IDLE"
                    video_writer = None
                    continue
                
                print(f"🚨 检测到报警：camera={self.camera_id}, "
                    f"labels={labels_this_frame}, "
                    f"confidence={max_conf_this_frame:.3f}")
                
                # 写入报警前缓存画面（确保不丢失）
                for hist_frame, hist_conf, hist_labels in frame_buffer:
                    video_writer.write(hist_frame)
                    if hist_conf > best_conf:
                        best_conf = hist_conf
                        best_conf_frame = hist_frame.copy()
                    event_labels.update(hist_labels)
                
                frame_buffer.clear()
            
            # 报警录制状态
            if state == "RECORDING" and video_writer is not None:
                video_writer.write(annotated)
                
                if fire_detected:
                    post_frame_count = 0
                    event_labels.update(labels_this_frame)
                    if max_conf_this_frame > best_conf:
                        best_conf = max_conf_this_frame
                        best_conf_frame = annotated.copy()
                else:
                    post_frame_count += 1
                
                if post_frame_count >= self.post_record_frames:
                    self._finalize_event(
                        video_writer=video_writer,
                        event_id=event_id,
                        video_path=video_path,
                        best_frame=best_conf_frame,
                        best_conf=best_conf,
                        alarm_labels=event_labels
                    )
                    video_writer = None
                    state = "IDLE"
                    last_alert_end_time = time.time()
                    best_conf = 0.0
                    best_conf_frame = None
                    event_labels = set()

