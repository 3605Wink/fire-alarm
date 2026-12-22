<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from 'vue';
import { socket, state } from './socket';
import type { AlarmData } from './socket';

// 当前选中的报警数据
const selectedAlarm = ref<AlarmData | null>(null);

// 心跳保活（Socket.IO 内置了心跳，此处为额外的心跳逻辑）
let heartbeatTimer: number | null = null;

function startHeartbeat() {
    heartbeatTimer = window.setInterval(() => {
        if (socket.connected) {
            socket.emit('ping');
        }
    }, 30000);
}

onMounted(() => {
    // 如果 socket 尚未连接，手动连接
    if (!socket.connected) {
        socket.connect();
    }
    startHeartbeat();

    // 监听新报警事件，自动打开详情弹窗
    window.addEventListener('new-alarm', handleNewAlarm);
});

onBeforeUnmount(() => {
    if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
    }
    // 移除事件监听
    window.removeEventListener('new-alarm', handleNewAlarm);
    // 注意：通常不建议在组件卸载时断开连接
    // 如果多个页面共享同一个 socket，只应在 App.vue 中管理连接生命周期
    // socket.disconnect();
});

// 处理新报警，自动打开详情弹窗
function handleNewAlarm(event: Event) {
    const alarm = (event as CustomEvent).detail as AlarmData;
    openDetail(alarm);
}

// 打开详情弹窗
function openDetail(alarm: AlarmData) {
    selectedAlarm.value = alarm;
    (document.getElementById('alarmDetailModal') as HTMLDialogElement)?.showModal();
}

// 关闭详情弹窗
function closeDetail() {
    (document.getElementById('alarmDetailModal') as HTMLDialogElement)?.close();
}

// 监听 selectedAlarm 的变化，确保弹窗内容实时更新
watch(selectedAlarm, (newAlarm) => {
    if (newAlarm) {
        // 可以在这里添加额外的逻辑，比如播放提示音等
        console.log('当前选中的报警已更新:', newAlarm.event_id);
    }
});

const classTypes = [
    //     fire - Active flames
    // smoke - Smoke plumes
    // other - Related fire indicators
    { value: 'fire', label: '火焰', icon: 'icon-[solar--fire-bold]' },
    { value: 'smoke', label: '烟雾', icon: 'icon-[lucide--cigarette]' },
    { value: 'other', label: '其他', icon: 'icon-[si--info-duotone]' }
]

// 报警类型标签映射
const labelMap: Record<string, string> = {
    fire: '火焰',
    smoke: '烟雾',
    other: '其他'
};

// 图片加载失败处理
function handleImageError(e: Event) {
    const img = e.target as HTMLImageElement;
    img.src = 'data:image/svg+xml;base64,' + btoa(`
        <svg xmlns="http://www.w3.org/2000/svg" width="200" height="200" viewBox="0 0 24 24" fill="none" stroke="#999" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect>
            <circle cx="8.5" cy="8.5" r="1.5"></circle>
            <polyline points="21 15 16 10 5 21"></polyline>
        </svg>
    `);
    img.classList.add('p-8', 'opacity-50');
}

// 视频加载失败处理
function handleVideoError(e: Event) {
    const video = e.target as HTMLVideoElement;
    video.style.display = 'none';
    // 可以在这里显示错误提示
    // 失败原因
    const error = video.error;
    console.log(error);
}

// 辅助函数：判断是否正在加载 AI 结果
function isAILoading(alarm: AlarmData | null): boolean {
    return alarm?.ai_loading ?? false;
}

// 辅助函数：判断是否正在保存视频
function isVideoLoading(alarm: AlarmData | null): boolean {
    return alarm?.video_loading ?? false;
}

// 辅助函数：获取 AI 审核状态显示文本
function getAIStatusText(alarm: AlarmData | null): string {
    if (!alarm) return '--';
    if (alarm.ai_loading) return 'AI 正在分析中...';
    if (alarm.ai_validation?.is_real_fire === null) return '等待 AI 分析...';
    return alarm.ai_validation?.is_real_fire ? '高风险告警' : '低风险告警';
}

// 辅助函数：获取视频保存状态显示文本
function getVideoStatusText(alarm: AlarmData | null): string {
    if (!alarm) return '--';
    if (alarm.video_loading) return '视频保存中...';
    if (alarm.video_path) return '视频已保存';
    return '等待视频保存...';
}
</script>

<template>
    <div class="card bg-base-100">
        <div class="list gap-2 card-body overflow-hidden">
            <div class="text-base-content flex items-center gap-4 text-xl">
                <div class="inline-grid *:[grid-area:1/1]">
                    <div class="status status-error animate-ping status-xl"></div>
                    <div class="status status-error status-xl"></div>
                </div>报警监控
            </div>
            <div class="list flex-1 overflow-auto">
                <div class="list-row px-0 gap-2 items-center" v-for="item in state.alarmList" :key="item.event_id">
                    <div :class="classTypes.find(t => t.value === item.labels[0])?.icon" class="size-11 bg-error ">
                    </div>
                    <div class="list-col-grow">
                        <div class="">{{ item.camera_name }}</div>
                        <div class="text-xs mt-1 uppercase font-semibold opacity-60">{{ item.alarm_time }}</div>
                    </div>

                    <!-- 显示加载状态指示器 -->
                    <div v-if="item.ai_loading || item.video_loading" class="flex flex-col gap-1">
                        <span v-if="item.ai_loading" class="badge badge-warning badge-xs animate-pulse">
                            <span class="loading loading-spinner loading-xs mr-1"></span>
                            AI分析中
                        </span>
                        <span v-if="item.video_loading" class="badge badge-info badge-xs animate-pulse">
                            <span class="loading loading-spinner loading-xs mr-1"></span>
                            保存中
                        </span>
                    </div>

                    <div class="radial-progress bg-error font-bold text-xs border-error text-white border-4"
                        :style="`--value:${item.max_confidence * 100}; --size:2.4rem; --thickness: 0.2rem;`"
                        :aria-valuenow="item.max_confidence * 100" role="progressbar">
                        {{ Math.round(item.max_confidence * 100) }}%
                    </div>
                    <button class="btn btn-error btn-xs btn-outline " @click="openDetail(item)">查看</button>
                </div>
            </div>
        </div>

        <!-- 报警详情 Modal -->
        <dialog id="alarmDetailModal" class="modal">
            <div class="modal-box grid gap-4 p-8 max-w-4xl border-3 border-base-100 bg-base-100/76 backdrop-blur-2xl">
                <form method="dialog">
                    <div class="inline-grid *:[grid-area:1/1] absolute left-5 top-5 ">
                        <div class="status status-error animate-ping status-xl"></div>
                        <div class="status status-error status-xl"></div>
                    </div>
                    <button class="btn btn-sm btn-circle btn-ghost absolute right-2 top-2">✕</button>
                </form>

                <!-- 基础信息卡片 -->
                <section class="card bg-base-100/80 backdrop-blur-sm card-border border-base-100 border-3">
                    <div class="stats px-4 py-2">
                        <div class="stat  px-4">
                            <div class="stat-title">摄像头位置（名称）</div>
                            <div class="stat-value text-xl">{{ selectedAlarm?.camera_name || '--' }}</div>
                        </div>
                        <div class="stat px-4">
                            <div class="stat-title">报警时间</div>
                            <div class="stat-value text-error  text-xl">{{ selectedAlarm?.alarm_time || '--' }}
                            </div>
                        </div>
                        <div class="stat  px-4">
                            <div class="stat-title">报警类型</div>
                            <div v-if="selectedAlarm?.labels?.length" class="flex stat-value flex-wrap gap-1 mt-1">
                                <span v-for="label in selectedAlarm.labels" :key="label"
                                    class="badge badge-error  badge-sm">
                                    {{ labelMap[label] || label }}
                                </span>
                            </div>
                        </div>
                    </div>
                </section>

                <div class="grid grid-cols-2 gap-4">
                    <!-- 图片预览 -->
                    <div class="card p-6 bg-base-100/80 backdrop-blur-sm card-border border-base-100 border-3">
                        <h4 class="font-semibold mb-4 text-xl flex items-center gap-2">
                            <div class="icon-[solar--album-bold-duotone] size-7"></div>
                            报警图片
                        </h4>
                        <!-- 图片预览 - 独立判断 -->
                        <div class=" card overflow-hidden card-border  aspect-video bg-base-200">
                            <!-- 图片已保存，立即展示 -->
                            <img v-if="selectedAlarm?.image_path"
                                :src="`http://127.0.0.1:5000${selectedAlarm.image_path}`" alt="报警图片"
                                class="w-full h-auto max-h-64 aspect-video" @error="handleImageError" />
                            <!-- 图片未保存 -->
                            <div v-else class="p-8 text-center text-base-content/50">暂无图片</div>
                        </div>

                    </div>

                    <!-- 视频预览 -->
                    <div class="card p-6 bg-base-100/80 backdrop-blur-sm card-border border-base-100 border-3">
                        <h4 class="font-semibold mb-4 text-xl flex items-center gap-2">
                            <div class="icon-[solar--video-library-broken] size-7"></div>
                            报警视频
                        </h4>
                        <div class="card overflow-hidden card-border aspect-video bg-base-200">
                            <!-- 视频保存中显示加载动画 -->
                            <div v-if="isVideoLoading(selectedAlarm)"
                                class="flex flex-col items-center justify-center p-8 min-h-48">
                                <div class="loading loading-spinner loading-lg text-info"></div>
                                <div class="mt-3 text-sm text-base-content/60">报警视频正在保存...</div>
                            </div>

                            <!-- 视频已保存 -->
                            <video v-else-if="selectedAlarm?.video_path"
                                :src="`http://127.0.0.1:5000${selectedAlarm.video_path}`" controls
                                class="w-full h-auto aspect-video" @error="handleVideoError">
                                您的浏览器不支持视频播放
                            </video>

                            <!-- 暂无视频 -->
                            <div v-else class="p-8 text-center text-base-content/50">暂无视频</div>
                        </div>
                    </div>
                </div>

                <!-- AI 分析卡片 -->
                <section class="card bg-base-100/80 backdrop-blur-sm card-border border-base-100  border-3">
                    <div class="card-body">
                        <div class="flex items-center justify-between">
                            <h4 class="flex items-center gap-2 text-xl font-semibold">
                                <div class="icon-[solar--magic-stick-3-bold-duotone] size-8 text-warning"></div>
                                AI 分析结果
                            </h4>

                            <!-- AI 加载状态 -->
                            <div v-if="isAILoading(selectedAlarm)" class="flex items-center gap-2">
                                <span class="loading loading-spinner loading-sm text-warning"></span>
                                <span class="badge badge-warning  animate-pulse">AI 正在分析中...</span>
                            </div>

                            <!-- AI 完成状态 -->
                            <span v-else-if="selectedAlarm?.ai_validation" class="badge font-bold!" :class="selectedAlarm.ai_validation.is_real_fire
                                ? 'badge-error'
                                : 'badge-success'
                                ">
                                {{ getAIStatusText(selectedAlarm) }}
                            </span>
                        </div>

                        <!-- AI 加载中状态 -->
                        <div v-if="isAILoading(selectedAlarm)"
                            class="flex min-h-36 flex-col items-center justify-center gap-3 text-base-content/50">
                            <div class="loading loading-spinner loading-lg text-warning"></div>
                            <div class="flex items-center gap-2">
                                <span class="icon-[solar--magic-stick-3-bold-duotone] size-6 animate-pulse"></span>
                                <span class="text-sm font-medium">AI 正在分析火灾图像，请稍候...</span>
                            </div>
                            <div class="text-xs text-base-content/40">正在进行二次校验，确保报警准确性</div>
                        </div>

                        <!-- 没有 AI 审核数据（且不在加载中） -->
                        <div v-else-if="!selectedAlarm?.ai_validation"
                            class="flex min-h-36 flex-col items-center justify-center gap-2 text-base-content/50">
                            <div class="icon-[solar--document-add-bold-duotone] size-8"></div>
                            <span class="text-sm">该报警暂无 AI 审核结果</span>
                        </div>

                        <!-- 有 AI 审核数据 -->
                        <template v-else>
                            <div class="stats">
                                <div class="stat gap-1">
                                    <div class="stat-title">模型检测置信度</div>
                                    <div class="stat-value" :class="selectedAlarm.ai_validation.is_real_fire
                                        ? 'text-error'
                                        : 'text-success'
                                        ">
                                        {{ (selectedAlarm.max_confidence * 100).toFixed(2) }}%
                                    </div>
                                    <div class="stat-desc" :class="selectedAlarm.ai_validation.is_real_fire
                                        ? 'text-error'
                                        : 'text-success'
                                        ">
                                        {{
                                            selectedAlarm.ai_validation.is_real_fire
                                                ? '确认真实火情'
                                                : '判定为疑似误报'
                                        }}
                                    </div>
                                </div>
                                <div class="stat gap-1">
                                    <div class="stat-title">AI 审核结论</div>
                                    <div class="stat-value" :class="selectedAlarm.ai_validation.is_real_fire
                                        ? 'text-error'
                                        : 'text-success'
                                        ">
                                        {{ `${((selectedAlarm.ai_validation.ai_confidence ?? 0) *
                                            100).toFixed(2)}%${selectedAlarm.ai_validation.is_real_fire
                                                ? '概率为真实火情'
                                                : '概率为疑似误报'
                                            } ` }}
                                    </div>
                                    <div class="stat-desc">
                                        {{
                                            selectedAlarm.ai_validation.is_real_fire
                                                ? '建议立即进行人工处置'
                                                : '建议人工复核现场情况'
                                        }}
                                    </div>
                                </div>
                            </div>



                            <!-- AI 判定原因：独立展示，避免塞在统计格中 -->
                            <div class="pb-4">
                                <div class="rounded-xl border border-base-300 card card-border p-4" :class="selectedAlarm.ai_validation.is_real_fire
                                    ? 'border-l-4 border-l-error'
                                    : 'border-l-4 border-l-success'
                                    ">
                                    <div class="mb-2 flex items-center gap-2 text-sm font-semibold">
                                        <div class="icon-[solar--document-text-bold-duotone] size-5 text-info">
                                        </div>
                                        AI 判定说明
                                    </div>

                                    <p class="whitespace-pre-wrap break-words text-sm leading-6 text-base-content/75">
                                        {{ selectedAlarm.ai_validation.reason || '暂无判定说明' }}
                                    </p>
                                </div>
                            </div>
                        </template>
                    </div>
                </section>

            </div>

            <!-- 点击背景关闭 -->
            <form method="dialog" class="modal-backdrop">
                <button>close</button>
            </form>
        </dialog>
    </div>
</template>
