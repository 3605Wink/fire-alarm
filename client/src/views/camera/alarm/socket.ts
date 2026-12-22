// src/socket.ts
import { reactive } from 'vue';
import { io } from 'socket.io-client';
export interface AiValidation {
    is_real_fire: boolean | null;
    reason: string;
    ai_confidence: number | null;
}

export interface AlarmData {
    event_id: string;
    camera_id: string;
    camera_name: string;
    alarm_time: string;
    labels: string[];
    max_confidence: number;

    video_path: string;
    image_path: string;

    // 新增：两个加载状态
    ai_loading: boolean;
    video_loading: boolean;

    ai_validation: AiValidation;
}

export const state = reactive({
    connected: false,
    alarmList: [] as AlarmData[],
    newAlarm: {} as AlarmData
});

// 开发环境使用本地地址，生产环境可自动从 window.location 计算
const URL = 'http://127.0.0.1:5000';

export const socket = io(URL, {
    transports: ['websocket', 'polling'], // 优先 WebSocket，失败时回退到 polling
    autoConnect: true,
    reconnection: true,
    reconnectionAttempts: Infinity,       // 无限重连
    reconnectionDelay: 3000,             // 初始重连延迟 3 秒
    reconnectionDelayMax: 10000          // 最大重连延迟 10 秒
});

// 连接成功
socket.on('connect', () => {
    state.connected = true;
    console.log('Socket.IO 已连接');
    // 请求历史报警记录
    socket.emit('get_history');
});

// 断开连接
socket.on('disconnect', (reason) => {
    state.connected = false;
    console.log('Socket.IO 已断开:', reason);
});

// 第一阶段：YOLO 初步报警，立即显示
socket.on('alarm', (data: AlarmData) => {
    const exists = findAlarm(data.event_id);

    if (exists) {
        Object.assign(exists, data);
    } else {
        state.alarmList.unshift(data);
    }

    state.newAlarm = data;

    console.log('收到初始报警:', data);

    // 首次报警时弹窗
    window.dispatchEvent(
        new CustomEvent('new-alarm', { detail: data })
    );
});


// 第二阶段：AI 校验完成
socket.on('alarm_ai_result', (data: {
    event_id: string;
    camera_id: string;
    ai_loading: boolean;
    ai_validation: AiValidation;
}) => {
    const alarm = findAlarm(data.event_id);

    if (alarm) {
        alarm.ai_loading = data.ai_loading;
        alarm.ai_validation = data.ai_validation;

        // 如果当前正在展示此报警详情，同步更新
        if (state.newAlarm.event_id === data.event_id) {
            Object.assign(state.newAlarm, alarm);
        }
    }

    console.log('AI 校验完成:', data);
});


// 第三阶段：视频与截图保存完成
socket.on('alarm_video_saved', (data: {
    event_id: string;
    camera_id: string;
    video_loading: boolean;
    video_path: string;
    image_path: string;
}) => {
    const alarm = findAlarm(data.event_id);

    if (alarm) {
        alarm.video_loading = data.video_loading;
        alarm.video_path = data.video_path;
        alarm.image_path = data.image_path;

        if (state.newAlarm.event_id === data.event_id) {
            Object.assign(state.newAlarm, alarm);
        }
    }

    console.log('视频保存完成:', data);
});

// 接收历史报警记录
socket.on('history', (data: any) => {
    state.alarmList = data.data || [];
    console.log('收到历史记录:', data);
});

// 接收心跳确认
socket.on('pong', () => {
    console.log('心跳响应');
});

// 连接错误
socket.on('connect_error', (error) => {
    console.error('Socket.IO 连接错误:', error);
});


function findAlarm(eventId: string): AlarmData | undefined {
    return state.alarmList.find(item => item.event_id === eventId);
}
