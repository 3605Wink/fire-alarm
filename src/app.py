from flask import Flask, jsonify, make_response, request
from camera.alarm_socketio import socketio, init_socketio
# 移除 Flask-Sock 相关导入
# from camera.alarm_ws import alarm_ws, alarm_ws_manager

# 采用相对包导入方式引入 camera 蓝图
from camera.index import camera_bp
from camera.play import play_camera
from camera.static_files import file_process
from camera.shutdown_handler import register_shutdown_handler

app = Flask(__name__)

init_socketio(app)

# 注册摄像头业务路由
app.register_blueprint(camera_bp)
app.register_blueprint(play_camera)
app.register_blueprint(file_process)
register_shutdown_handler()
# 移除 WebSocket 蓝图注册
# app.register_blueprint(alarm_ws)

# 全局钩子：在所有响应中添加 CORS 头
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = 'http://localhost:5173'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type,Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'GET,POST,PUT,DELETE,OPTIONS'
    response.headers['Access-Control-Allow-Credentials'] = 'true'
    return response

@app.before_request
def handle_options():
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers['Access-Control-Allow-Origin'] = 'http://localhost:5173'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type,Authorization'
        response.headers['Access-Control-Allow-Methods'] = 'GET,POST,PUT,DELETE,OPTIONS'
        response.headers['Access-Control-Allow-Credentials'] = 'true'
        return response
    
if __name__ == '__main__':
    # 使用 socketio.run 启动，而不是 app.run
    socketio.run(app, host='0.0.0.0', port=5000, debug=False,  use_reloader=False)
