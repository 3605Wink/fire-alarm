import asyncio
import json
import os
import threading
import atexit
from flask import Blueprint, request, jsonify
from camera.webrtc_server import handle_offer, close_camera_connections
from camera.manager import detection_manager

# 创建蓝图
play_camera = Blueprint('play_camera', __name__)

# 创建专用事件循环，在独立线程中运行
_loop = asyncio.new_event_loop()

def _start_event_loop(loop):
    """在独立线程中运行事件循环。"""
    asyncio.set_event_loop(loop)
    loop.run_forever()

_loop_thread = threading.Thread(
    target=_start_event_loop,
    args=(_loop,),
    daemon=True
)
_loop_thread.start()

def run_async(coro):
    """在 WebRTC 专用事件循环中执行异步任务，同步等待结果。"""
    future = asyncio.run_coroutine_threadsafe(coro, _loop)
    return future.result(timeout=10)

@atexit.register
def cleanup():
    """应用退出时清理事件循环和 WebRTC 连接。"""
    if _loop and _loop.is_running():
        _loop.call_soon_threadsafe(_loop.stop)

@play_camera.route('/api/webrtc/offer', methods=['POST'])
def webrtc_offer():
    """
    WebRTC 信令接口：接收浏览器的 Offer SDP，返回 Answer SDP。

    入参 JSON:
    {
        "camera_id": "cam_001",
        "sdp": "v=0\\r\\n...",
        "type": "offer"
    }
    """
    data = request.get_json(silent=True) or {}

    camera_id = str(data.get("camera_id", "")).strip()
    sdp = data.get("sdp", "")
    sdp_type = data.get("type", "offer")

    if not camera_id or not sdp:
        return jsonify({"code": 400, "msg": "缺少 camera_id 或 sdp"}), 400

    engine = detection_manager.get_engine(camera_id)

    if engine is None:
        return jsonify({
            "code": 404,
            "msg": "该摄像头未启动 AI 检测，请先调用 toggle-detection start"
        }), 404

    try:
        answer = run_async(
            handle_offer(
                camera_id=camera_id,
                sdp=sdp,
                sdp_type=sdp_type,
                engine=engine
            )
        )
        return jsonify({"code": 200, "data": answer})

    except Exception as e:
        return jsonify({"code": 500, "msg": f"WebRTC 协商失败: {str(e)}"}), 500

# 动态定位到项目根目录下的 db/camera_db.json
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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

def write_db(data):
    """
    将数据写回 camera_db.json 文件。
    
    参数:
        data: 要写入的完整数据库数据（列表或字典）
    """
    # 确保 db 目录存在
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def update_camera_detection_status(camera_id: str, enabled: str) -> bool:
    """
    更新指定摄像头的 detectionState 状态。
    
    参数:
        camera_id: 摄像头 ID
        enabled: 1 表示启用检测，0 表示禁用检测
    
    返回:
        bool: 更新成功返回 True，失败返回 False
    """
    if not os.path.exists(DB_FILE):
        return False
    
    try:
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return False
    
    updated = False
    
    if isinstance(data, list):
        for camera in data:
            if isinstance(camera, dict) and camera.get('id') == camera_id:
                camera['detectionState'] = str(enabled)
                updated = True
                break
    elif isinstance(data, dict):
        if camera_id in data:
            data[camera_id]['detectionState'] = str(enabled)
            updated = True
    
    if updated:
        write_db(data)
    
    return updated


@play_camera.route('/api/camera/toggle-detection', methods=['POST'])
def toggle_detection():
    data = request.get_json(silent=True) or {}
    camera_id = str(data.get("camera_id", "")).strip()
    action = str(data.get("action", "")).strip()

    if not camera_id or action not in ("start", "stop"):
        return jsonify({"code": 400, "msg": "缺少 camera_id 或 action 参数（start/stop）"}), 400

    camera = read_db(camera_id)
    print(f"📡 请求 {action} 摄像头 {camera_id} 的 AI 检测, camera 配置: {camera}")

    # 防御性检查：确保 camera 存在
    if camera is None:
        return jsonify({"code": 404, "msg": f"摄像头 {camera_id} 不存在"}), 404

    try:
        if action == "start":
            # 确保 rtsp_url 存在
            rtsp_url = camera.get("rtsp_url", "")
            if not rtsp_url:
                return jsonify({"code": 400, "msg": f"摄像头 {camera_id} 未配置 RTSP 地址"}), 400
            
            engine = detection_manager.start_engine(camera_id, rtsp_url)
            
            try:
                update_camera_detection_status(camera_id, enabled='1')
            except Exception as db_error:
                detection_manager.stop_engine(camera_id)
                raise db_error

            return jsonify({
                "code": 200,
                "msg": f"摄像头 {camera_id} AI 检测已启动",
                "data": {"engine_id": engine.id if engine else None}
            })
        else:  # stop
            detection_manager.stop_engine(camera_id)
            
            try:
                run_async(close_camera_connections(camera_id))
            except Exception as conn_error:
                print(f"⚠️ 关闭 WebRTC 连接失败: {conn_error}")
            
            try:
                update_camera_detection_status(camera_id, enabled='0')
            except Exception as db_error:
                try:
                    detection_manager.start_engine(camera_id, camera.get("rtsp_url", ""))
                except:
                    pass
                raise db_error

            return jsonify({
                "code": 200,
                "msg": f"摄像头 {camera_id} AI 检测已停止"
            })
    except Exception as e:
        # 打印完整堆栈以便调试
        import traceback
        traceback.print_exc()
        return jsonify({"code": 500, "msg": f"操作失败: {str(e)}"}), 500



@play_camera.route('/api/camera/detection-status', methods=['GET'])
def detection_status():
    """
    查询指定摄像头的 AI 检测状态。
    
    查询参数: camera_id
    """
    camera_id = request.args.get("camera_id", "").strip()
    if not camera_id:
        return jsonify({"code": 400, "msg": "缺少 camera_id 参数"}), 400

    engine = detection_manager.get_engine(camera_id)
    is_running = engine is not None

    return jsonify({
        "code": 200,
        "data": {
            "camera_id": camera_id,
            "is_running": is_running,
            "engine_info": str(engine) if engine else None
        }
    })
