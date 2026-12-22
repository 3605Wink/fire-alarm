from flask import send_from_directory, abort, Blueprint
import os

# 获取项目根目录（假设此文件在 src/camera/ 下，需要向上两级）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALARM_IMAGE_DIR = os.path.join(BASE_DIR, "alarm_images")
ALARM_VIDEO_DIR = os.path.join(BASE_DIR, "alarm_videos")

file_process = Blueprint('file_process', __name__)

@file_process.route('/alarm_images/<camera_id>/<filename>')
def serve_alarm_image(camera_id, filename):
    directory = os.path.join(ALARM_IMAGE_DIR, camera_id)
    print(f"Serving alarm image from directory: {directory}, filename: {filename}")
    # 防止路径穿越攻击
    safe_dir = os.path.abspath(directory)
    if not safe_dir.startswith(os.path.abspath(ALARM_IMAGE_DIR)):
        abort(403)
    return send_from_directory(safe_dir, filename)


@file_process.route('/alarm_videos/<camera_id>/<filename>')
def serve_alarm_video(camera_id, filename):
    # 1. 使用绝对路径确保安全
    base_dir = os.path.abspath(ALARM_VIDEO_DIR)
    target_dir = os.path.abspath(os.path.join(base_dir, camera_id))
    
    # 2. 安全检查：确保目标目录确实在根目录下
    if not target_dir.startswith(base_dir):
        abort(403)
        
    # 3. 检查文件是否存在（避免 send_from_directory 内部抛出异常）
    if not os.path.exists(os.path.join(target_dir, filename)):
        abort(404)

    # 4. 修复拼写错误：将 minetype 改为 mimetype
    return send_from_directory(target_dir, filename, mimetype='video/mp4')