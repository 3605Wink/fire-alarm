<!-- src/components/CameraList.vue -->
<script setup lang="ts">
// Props 定义
const props = defineProps<{
    playingCameraId: string | null;
    isConnecting: boolean;
}>();

// Emits 定义
const emit = defineEmits<{
    (e: 'play', cameraId: string | number): void;
    (e: 'stop'): void;
}>();

// 获取相机列表
const { loading, data: cameras, refresh } = useRequest(async () => {
    const result = await getAllCameras();
    return result.data || [];
});

// 切换检测状态
const { run: toggleDetectionRun } = useRequest(
    async (params: { camera_id: string; action: 'start' | 'stop' }) => {
        const result = await toggleDetection(params.camera_id, params.action);
        // 后端切换状态成功后刷新列表，确保 detectionState 同步
        refresh();
        return result.data || [];
    },
    {
        manual: true
    }
);

// 处理播放按钮点击
function handlePlayClick(cameraId: string | number) {
    const id = String(cameraId);
    if (props.playingCameraId === id) {
        emit('stop');
    } else {
        emit('play', cameraId);
    }
}
</script>

<template>
    <div class="card bg-base-100">
        <div class="list  gap-6 card-body">
            <div class="text-base-content">摄像头列表</div>
            <div class="list flex-1 overflow-auto">
                <div class="list-row px-0 gap-2 items-center" v-for="(item, index) in cameras" :key="item.id">
                    <div class="text-3xl font-thin opacity-30 tabular-nums">
                        {{ index + 1 < 10 ? `0${index + 1}` : index + 1 }} </div>
                            <div class="list-col-grow">
                                <div>{{ item.name }}</div>
                                <div class="text-xs uppercase font-semibold opacity-60">{{ item.brand }}</div>
                            </div>
                            <button class="btn btn-xs btn-round text-white" @click="toggleDetectionRun({
                                camera_id: item.id,
                                action: item.detectionState === '1' ? 'stop' : 'start'
                            })" :class="[item.detectionState === '1' ? 'btn-error' : 'btn-success']">
                                {{ item.detectionState === '1' ? '关闭检测' : '开始检测' }}
                            </button>
                            <button class="btn btn-square btn-ghost" :disabled="isConnecting"
                                @click="handlePlayClick(item.id)">
                                <span v-if="playingCameraId === String(item.id)">■</span>
                                <svg v-else class="size-[1.2em]" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
                                    <g stroke-linejoin="round" stroke-linecap="round" stroke-width="2" fill="none"
                                        stroke="currentColor">
                                        <path d="M6 3L20 12 6 21 6 3z"></path>
                                    </g>
                                </svg>
                            </button>
                    </div>
                </div>
            </div>
        </div>
</template>

<style scoped lang="less"></style>
