# camera/manager.py

import json
import threading
import os
from camera.engine import FireDetectionEngine

class DetectionManager:
    """
    摄像头检测引擎管理器：
    - 管理多个 FireDetectionEngine 实例
    - 从 JSON 配置文件读取摄像头列表并启动/停止检测
    - 提供线程安全的引擎访问方法
    """

    def __init__(self, config_path='camera_db.json'):
        self.config_path = config_path
        self._engines = {}          # {camera_id: FireDetectionEngine}
        self._lock = threading.Lock()
        self._load_config()
        self._auto_restart()

    def _load_config(self):
        """加载摄像头配置文件"""
        if os.path.exists(self.config_path):
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
        else:
            self.config = {"cameras": []}

    def _auto_restart(self):
        """服务重启后，自动恢复 detectionState=1 的摄像头检测"""
        for cam in self.config.get("cameras", []):
            if cam.get("detectionState") == "1":
                self.start_engine(cam["id"], cam.get("rtsp_url", ""))

    def start_engine(self, camera_id, rtsp_url):
        """创建并启动指定摄像头的检测引擎"""
        with self._lock:
            if camera_id in self._engines:
                return  # 已存在，避免重复启动

            engine = FireDetectionEngine(
                camera_id=camera_id,
                rtsp_url=rtsp_url
            )
            engine.start()
            self._engines[camera_id] = engine

    def stop_engine(self, camera_id):
        """停止并移除指定摄像头的检测引擎"""
        with self._lock:
            engine = self._engines.pop(camera_id, None)
            if engine:
                engine.stop()

    def get_engine(self, camera_id):
        """线程安全地获取指定摄像头的引擎实例"""
        with self._lock:
            return self._engines.get(camera_id)

    def get_all_engines(self):
        """返回所有引擎的快照"""
        with self._lock:
            return dict(self._engines)

    def stop_all(self):
        """停止所有引擎（用于应用退出时的清理）"""
        with self._lock:
            engines = list(self._engines.items())
            self._engines.clear()

        for camera_id, engine in engines:
            try:
                engine.stop()
            except Exception as e:
                print(f"⚠️ 停止摄像头 {camera_id} 检测任务失败: {e}")


# 创建全局单例
detection_manager = DetectionManager()
