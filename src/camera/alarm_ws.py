import json
import os
import threading
from flask import Blueprint
from flask_sock import Sock

# 创建 WebSocket 蓝图
alarm_ws = Blueprint('alarm_ws', __name__)

# 全局 WebSocket 管理器
class AlarmWebSocketManager:
    """管理所有 WebSocket 客户端连接，并广播报警消息。"""

    def __init__(self):
        self._clients = set()          # 所有已连接的 WebSocket 客户端
        self._lock = threading.Lock()  # 线程安全锁

    def add_client(self, ws):
        """添加新的 WebSocket 客户端连接。"""
        with self._lock:
            self._clients.add(ws)

    def remove_client(self, ws):
        """移除断开的 WebSocket 客户端连接。"""
        with self._lock:
            self._clients.discard(ws)

    def broadcast(self, message: dict):
        """
        向所有已连接的客户端广播报警消息。
        消息格式为 JSON 字符串。
        """
        if not self._clients:
            return

        payload = json.dumps(message, ensure_ascii=False)

        with self._lock:
            clients = list(self._clients)

        for ws in clients:
            try:
                ws.send(payload)
            except Exception as e:
                print(f"⚠️ 发送 WebSocket 消息失败: {e}")
                self.remove_client(ws)


# 创建全局单例
alarm_ws_manager = AlarmWebSocketManager()


@alarm_ws.route('/ws/alarm')
def alarm_socket(ws):
    """
    WebSocket 端点：前端连接后，持续接收报警推送。
    前端连接地址: ws://localhost:5000/ws/alarm
    """
    alarm_ws_manager.add_client(ws)
    print(f"✅ WebSocket 客户端已连接，当前连接数: {len(alarm_ws_manager._clients)}")

    try:
        # 保持连接，持续接收消息（前端可发送心跳）
        while True:
            # 接收客户端消息（如心跳 ping）
            message = ws.receive()

            if message is None:
                break

            # 处理心跳或客户端请求
            if message == "ping":
                ws.send(json.dumps({"type": "pong"}))
            elif message == "get_history":
                # 客户端请求历史报警记录
                history = read_alarm_history()
                ws.send(json.dumps({
                    "type": "history",
                    "data": history
                }))

    except Exception as e:
        print(f"⚠️ WebSocket 连接异常: {e}")
    finally:
        alarm_ws_manager.remove_client(ws)
        print(f"❌ WebSocket 客户端已断开，剩余连接数: {len(alarm_ws_manager._clients)}")


def read_alarm_history(limit=100):
    """
    读取所有摄像头的报警日志，返回最近 limit 条记录。
    按时间倒序排列。
    """
    import glob

    # 项目根目录
    BASE_DIR = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )

    # 查找所有 alarm_log.json 文件
    log_files = glob.glob(
        os.path.join(BASE_DIR, "alarm_logs", "*", "alarm_log.json")
    )

    all_records = []

    for log_file in log_files:
        try:
            with open(log_file, "r", encoding="utf-8") as f:
                records = json.load(f)

            if isinstance(records, list):
                all_records.extend(records)
        except Exception:
            continue

    # 按时间倒序排列
    all_records.sort(
        key=lambda x: x.get("alarm_time", ""),
        reverse=True
    )

    return all_records[:limit]
