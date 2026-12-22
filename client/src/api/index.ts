// src/api/index.ts
import ky, { HTTPError } from 'ky';

import type {
    ApiResponse,
    CameraConfig,
    CreateCameraRequest,
    UpdateCameraRequest,
    TestConnectionResult,
    CameraOperationResult,
    CameraStatus,
    SetEnabledRequest,
    DefaultConfig,
    ExportConfigResult,
    ImportConfigRequest,
    ImportConfigResult,
    HealthCheckResult,
} from './types';


// 创建ky实例，配置基础URL和通用选项
const api = ky.create({
    prefix: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:5000/api',
    timeout: 30000,
    headers: {
        'Content-Type': 'application/json',
    },
    hooks: {
        beforeError: [
            async (state) => {
                const error = state.error;

                if (error instanceof HTTPError) {
                    try {
                        const body = await error.response.clone().json() as ApiResponse;
                        error.message = body.message || error.message;
                        // 使用类型断言绕过字面量类型限制
                        error.name = `HTTPError_${error.response.status}` as typeof error.name;
                        // 或者直接断言为 "HTTPError"
                        // error.name = "HTTPError" as typeof error.name;
                        (error as any).data = body;
                    } catch {
                        // 忽略解析错误
                    }
                }

                return error;
            },
        ],
    },
});

// 统一响应处理
async function handleResponse<T>(request: Promise<Response>): Promise<ApiResponse<T>> {
    try {
        const response = await request;
        const data = await response.json() as ApiResponse<T>;
        return data;
    } catch (error) {
        console.error('API请求失败:', error);
        throw error;
    }
}

// ==================== 摄像头配置接口 ====================

/**
 * 获取所有摄像头配置
 */
export const getAllCameras = (): Promise<ApiResponse<CameraConfig[]>> =>
    handleResponse<CameraConfig[]>(api.get('cameras'));

/**
 * 启动、关闭检测 /camera/toggle-detection
 */
export const toggleDetection = (camera_id: string, action: 'start' | 'stop'): Promise<ApiResponse<CameraOperationResult>> =>
    handleResponse<CameraOperationResult>(api.post(`camera/toggle-detection`, {
        json: { camera_id, action }
    }));

/**
 * 启动摄像头处理
 * @param cameraId - 摄像头ID
 */
export const startCamera = (cameraId: string): Promise<ApiResponse<CameraOperationResult>> =>
    handleResponse<CameraOperationResult>(api.post(`cameras/${cameraId}/play`));

/**
 * 停止摄像头处理
 * @param cameraId - 摄像头ID
 */
export const stopCamera = (cameraId: string): Promise<ApiResponse<CameraOperationResult>> =>
    handleResponse<CameraOperationResult>(api.post(`cameras/${cameraId}/pause`));

// 默认导出所有API方法
export default {
    getAllCameras,
    startCamera,
    stopCamera,
};
