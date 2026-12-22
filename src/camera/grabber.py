import threading
import time
import cv2

class RTSPFrameGrabber:
    """
    独立线程持续读取 RTSP 画面,只保留"最新一帧"。
    这样即使推理端处理得慢,也不会积压旧帧导致画面延迟/错位,
    断流时会自动重连,保证主循环不被 IO 阻塞。
    """
    def __init__(self, url, reconnect_delay=10):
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
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1) # 减小内部缓冲,尽量拿到最新帧
        except Exception:
            pass
        self.connected = self.cap.isOpened()
        if self.connected:
            print(f"✅ 摄像头连接成功: {self.url}")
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
                print(f"⚠️ 摄像头未连接,尝试重连... URL: {self.url}")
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
        self.connected = False

        # 先释放摄像头，避免 cap.read() 卡住
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

        # 再等待抓帧线程退出
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=3)

        self.thread = None
