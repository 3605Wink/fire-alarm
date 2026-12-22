from flask import Blueprint, request, jsonify
import json
import os
import uuid

# 创建摄像头业务蓝图
camera_bp = Blueprint('camera', __name__)

# 动态定位到项目根目录下的 db/camera_db.json
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_FILE = os.path.join(BASE_DIR, 'db', 'camera_db.json')

def read_db():
    """读取本地摄像头 JSON 数据库"""
    if not os.path.exists(DB_FILE):
        return []
    try:
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError:
        return []

def write_db(data):
    """写入本地摄像头 JSON 数据库"""
    # 确保 db 文件夹存在
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

@camera_bp.route('/api/cameras', methods=['GET'])
def get_cameras():
    """获取所有摄像头配置列表"""
    return jsonify({"code": 200, "data": read_db(), "msg": "获取成功"})

@camera_bp.route('/api/add-camera', methods=['POST'])
def add_camera():
    """新增摄像头配置"""
    data = request.json
    required_fields = ['name', 'ip', 'rtsp_url', 'username', 'password']
    if not data or not all(field in data for field in required_fields):
        return jsonify({"code": 400, "msg": "缺少必要参数（name, ip, rtsp_url, username, password 为必填）"}), 400
        
    db = read_db()
    if any(cam['ip'] == data['ip'] for cam in db):
        return jsonify({"code": 400, "msg": "该摄像头 IP 已存在"}), 400

    new_camera = {
        "id": f"cam_{uuid.uuid4().hex[:8]}",
        "name": data['name'],
        "brand": data.get('brand', '未知品牌'),
        "ip": data['ip'],
        "port": int(data.get('port', 554)),
        "rtsp_url": data['rtsp_url'],
        "username": data['username'],
        "password": data['password'],
        "status": data.get('status', 'offline'),
        "detectionState":0
    }
    
    db.append(new_camera)
    write_db(db)
    return jsonify({"code": 200, "data": new_camera, "msg": "摄像头新增成功"})

@camera_bp.route('/api/update-camera/<camera_id>', methods=['POST'])
def edit_camera(camera_id):
    """编辑摄像头配置"""
    data = request.json
    db = read_db()
    target_camera = next((cam for cam in db if cam['id'] == camera_id), None)
    
    if not target_camera:
        return jsonify({"code": 404, "msg": "未找到该摄像头配置"}), 404

    # ✨ 允许在基础修改接口中动态传递并修改 detectionState 状态
    fields_to_update = ['name', 'brand', 'ip', 'port', 'rtsp_url', 'username', 'password', 'status', 'detectionState']
    for field in fields_to_update:
        if field in data:
            if field == 'port':
                target_camera[field] = int(data[field])
            else:
                target_camera[field] = str(data[field]) if field == 'detectionState' else data[field]

    write_db(db)
    return jsonify({"code": 200, "data": target_camera, "msg": "摄像头修改成功"})

@camera_bp.route('/api/del-camera/<camera_id>', methods=['POST'])
def delete_camera(camera_id):
    """删除摄像头配置"""
    db = read_db()
    new_db = [cam for cam in db if cam['id'] != camera_id]
    
    if len(db) == len(new_db):
        return jsonify({"code": 404, "msg": "未找到该摄像头配置"}), 404
        
    write_db(new_db)
    return jsonify({"code": 200, "msg": "摄像头删除成功"})
