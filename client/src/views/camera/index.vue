<script setup lang="ts">
import CameraList from './equip/index.vue';
import vAlarm from './alarm/index.vue';

const remoteVideo = ref<HTMLVideoElement | null>(null);
const peerConnection = ref<RTCPeerConnection | null>(null);

const isConnecting = ref(false);
const error = ref<string | null>(null);
const playingCameraId = ref<string | null>(null);

// 当前播放的摄像头名称（用于显示）
const playingCameraName = computed(() => {
    // 这里需要从 CameraList 获取，或者通过其他方式
    // 简单起见，可以在这里维护一个名称映射
    return '';
});

/** 关闭当前 WebRTC 播放 */
function stopWebRTC() {
    const currentPc = peerConnection.value;

    if (currentPc) {
        currentPc.ontrack = null;
        currentPc.oniceconnectionstatechange = null;
        currentPc.close();
        peerConnection.value = null;
    }

    if (remoteVideo.value) {
        remoteVideo.value.pause();
        remoteVideo.value.srcObject = null;
    }

    playingCameraId.value = null;
}

/** 等待本地 ICE Candidate 收集结束 */
function waitForIceGatheringComplete(pc: RTCPeerConnection, timeout = 5000) {
    return new Promise<void>((resolve) => {
        if (pc.iceGatheringState === 'complete') {
            resolve();
            return;
        }

        const timer = window.setTimeout(() => {
            pc.removeEventListener('icegatheringstatechange', checkState);
            resolve();
        }, timeout);

        const checkState = () => {
            if (pc.iceGatheringState === 'complete') {
                window.clearTimeout(timer);
                pc.removeEventListener('icegatheringstatechange', checkState);
                resolve();
            }
        };

        pc.addEventListener('icegatheringstatechange', checkState);
    });
}

/** 播放指定摄像头的 WebRTC 视频 */
async function startWebRTC(cameraId: string | number) {
    const id = String(cameraId);

    // 若当前正在播放同一个摄像头，则点击后关闭播放
    if (playingCameraId.value === id) {
        stopWebRTC();
        return;
    }

    stopWebRTC();

    isConnecting.value = true;
    error.value = null;

    try {
        const connection = new RTCPeerConnection({
            iceServers: [
                { urls: 'stun:stun.l.google.com:19302' },
                { urls: 'stun:stun1.l.google.com:19302' }
            ]
        });

        // 保存连接，避免局部变量遮蔽外部 ref
        peerConnection.value = connection;

        // 仅接收服务端视频
        connection.addTransceiver('video', {
            direction: 'recvonly'
        });

        connection.ontrack = async (event) => {
            const video = remoteVideo.value;

            if (!video) {
                console.warn('video 元素尚未挂载');
                return;
            }

            // 后端通常会在 event.streams[0] 中传回视频流
            const stream = event.streams[0];

            if (stream) {
                video.srcObject = stream;
            } else {
                // 兼容未携带 streams 的 ontrack 事件
                const mediaStream = new MediaStream([event.track]);
                video.srcObject = mediaStream;
            }

            try {
                await video.play();
            } catch (playError) {
                console.warn('浏览器自动播放被拦截：', playError);
            }
        };

        connection.oniceconnectionstatechange = () => {
            console.log('ICE 状态：', connection.iceConnectionState);

            if (
                connection.iceConnectionState === 'failed' ||
                connection.iceConnectionState === 'disconnected' ||
                connection.iceConnectionState === 'closed'
            ) {
                console.warn('WebRTC 连接已中断');
            }
        };

        // 创建 SDP Offer
        const offer = await connection.createOffer();
        await connection.setLocalDescription(offer);

        // 等待 ICE candidate 收集完成，适用于非 Trickle ICE 的后端
        await waitForIceGatheringComplete(connection);

        const response = await fetch('http://127.0.0.1:5000/api/webrtc/offer', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                camera_id: id,
                sdp: connection.localDescription?.sdp,
                type: connection.localDescription?.type
            })
        });

        if (!response.ok) {
            throw new Error(`WebRTC 信令请求失败：HTTP ${response.status}`);
        }

        const result = await response.json();

        if (result.code !== 200 || !result.data?.sdp) {
            throw new Error(result.message || '服务端未返回有效的 WebRTC Answer');
        }

        await connection.setRemoteDescription({
            type: result.data.type || 'answer',
            sdp: result.data.sdp
        });

        playingCameraId.value = id;
        console.log(`WebRTC 连接已建立，camera_id=${id}`);
    } catch (e: any) {
        console.error('WebRTC 播放失败：', e);
        error.value = e?.message || '视频播放连接失败';
        stopWebRTC();
    } finally {
        isConnecting.value = false;
    }
}

onBeforeUnmount(() => {
    stopWebRTC();
});
</script>

<template>
    <div class="grid grid-cols-[300px_1fr_300px] gap-6 grid-rows-1 h-100vh">
        <!-- 使用独立的相机列表组件 -->
        <CameraList :playing-camera-id="playingCameraId" :is-connecting="isConnecting" @play="startWebRTC"
            @stop="stopWebRTC" />

        <div class="card bg-base-100 relative overflow-hidden">
            <div class="card-body">
                <div class="text-2xl font-bold pb-2">{{ playingCameraName }}实时预览</div>
                <video ref="remoteVideo" autoplay playsinline muted controls class="rounded-2xl aspect-video"></video>
            </div>
        </div>

        <vAlarm />
    </div>
</template>

<style scoped lang="less"></style>
