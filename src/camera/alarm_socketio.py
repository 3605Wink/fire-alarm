from flask_socketio import SocketIO, emit
import json
import os
import threading

socketio = SocketIO(
    cors_allowed_origins="*",
    async_mode='threading',  # 使用 threading 模式
    ping_timeout=60,
    ping_interval=25
)


def init_socketio(app):
    socketio.init_app(app)

@socketio.on('connect')
def handle_connect():
    print('客户端已连接')
    emit('connected', {'message': '连接成功'})

@socketio.on('disconnect')
def handle_disconnect():
    print('客户端已断开')

@socketio.on('ping')
def handle_ping():
    """处理客户端心跳"""
    emit('pong', {'type': 'pong'})

@socketio.on('get_history')
def handle_get_history():
    """客户端请求历史报警记录"""
    history = read_alarm_history()
    emit('history', {
        'type': 'history',
        'data': history
    })

def broadcast_alarm(alarm_data):
    """向所有客户端广播报警消息"""
    socketio.emit('alarm', alarm_data)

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

def broadcast_ai_result(data):
    """
    第二阶段：
    AI 校验完成后发送。
    """
    socketio.emit("alarm_ai_result", data)

def broadcast_video_saved(data):
    """
    第三阶段：
    视频、截图保存完成后发送。
    """
    socketio.emit("alarm_video_saved", data)

