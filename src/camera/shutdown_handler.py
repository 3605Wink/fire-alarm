import os
import json
import atexit
import threading

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

CAMERA_DB = os.path.join(BASE_DIR, "db", "camera_db.json")

_shutdown_lock = threading.Lock()
_shutdown_done = False


def reset_all_detection_states():
    """服务退出时，将 camera_db.json 中全部摄像头 detectionState 重置为 0。"""
    global _shutdown_done

    with _shutdown_lock:
        if _shutdown_done:
            return

        _shutdown_done = True

        try:
            if not os.path.exists(CAMERA_DB):
                print(f"⚠️ 摄像头数据库不存在，无法重置状态: {CAMERA_DB}")
                return

            with open(CAMERA_DB, "r", encoding="utf-8") as f:
                data = json.load(f)

            # camera_db.json 是直接列表：
            # [ {"id": "...", "detectionState": "1"}, ... ]
            if isinstance(data, list):
                camera_list = data

            # 兼容：{ "cameras": [ ... ] }
            elif isinstance(data, dict) and isinstance(data.get("cameras"), list):
                camera_list = data["cameras"]

            else:
                print("⚠️ camera_db.json 格式不正确，无法重置 detectionState")
                return

            for camera in camera_list:
                if isinstance(camera, dict):
                    camera["detectionState"] = "0"

            # 先写临时文件，成功后再替换，避免中断时破坏原数据库文件
            temp_file = f"{CAMERA_DB}.tmp"

            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            os.replace(temp_file, CAMERA_DB)

            print("✅ 服务已关闭：全部摄像头 detectionState 已重置为 0。")

        except Exception as e:
            print(f"⚠️ 重置 detectionState 失败: {e}")


def register_shutdown_handler():
    """注册服务关闭回调。"""
    atexit.register(reset_all_detection_states)
