import asyncio
import threading
import time
import fractions

import cv2
from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from aiortc.contrib.media import MediaBlackhole
from av import VideoFrame


class AnnotatedVideoTrack(VideoStreamTrack):
    """
    将 FireDetectionEngine 的 latest_annotated_frame
    封装为 aiortc VideoStreamTrack，直接发送给浏览器。
    """

    kind = "video"

    def __init__(self, engine, target_fps=15):
        super().__init__()
        self.engine = engine
        self.target_fps = target_fps
        self._frame_interval = 1.0 / target_fps
        self._pts = 0
        self._time_base = fractions.Fraction(1, 90000)

    async def recv(self):
        # 等待下一帧
        await asyncio.sleep(self._frame_interval)

        frame_bgr = self.engine.latest_annotated_frame

        if frame_bgr is None:
            # 无帧时发送黑屏，避免 WebRTC 断流
            frame_bgr = _make_black_frame(640, 480)

        # BGR → RGB，aiortc 需要 RGB 格式
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

        video_frame = VideoFrame.from_ndarray(frame_rgb, format="rgb24")
        video_frame.pts = self._pts
        video_frame.time_base = self._time_base

        self._pts += int(90000 / self.target_fps)

        return video_frame


def _make_black_frame(width, height):
    import numpy as np
    return np.zeros((height, width, 3), dtype="uint8")


# 存储活跃的 PeerConnection
_peer_connections: dict[str, set] = {}
_pcs_lock = threading.Lock()


async def handle_offer(camera_id: str, sdp: str, sdp_type: str, engine):
    """
    处理来自浏览器的 WebRTC Offer SDP，返回 Answer SDP。
    """
    pc = RTCPeerConnection()

    with _pcs_lock:
        if camera_id not in _peer_connections:
            _peer_connections[camera_id] = set()
        _peer_connections[camera_id].add(pc)

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        if pc.connectionState in ("failed", "closed", "disconnected"):
            await pc.close()

            with _pcs_lock:
                connections = _peer_connections.get(camera_id, set())
                connections.discard(pc)

    # 添加推理后的视频轨道
    video_track = AnnotatedVideoTrack(engine, target_fps=15)
    pc.addTrack(video_track)

    # 处理 Offer
    offer = RTCSessionDescription(sdp=sdp, type=sdp_type)
    await pc.setRemoteDescription(offer)

    # 生成 Answer
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)

    return {
        "sdp": pc.localDescription.sdp,
        "type": pc.localDescription.type
    }


async def close_camera_connections(camera_id: str):
    """关闭指定摄像头的所有 WebRTC 连接。"""
    with _pcs_lock:
        connections = _peer_connections.pop(camera_id, set())

    for pc in connections:
        await pc.close()
