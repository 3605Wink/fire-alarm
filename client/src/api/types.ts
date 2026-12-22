// src/api/types.ts

// ==================== 通用响应类型 ====================

/**
 * 后端统一响应格式
 */
export interface ApiResponse<T = any> {
    code: number;
    message: string;
    data: T;
}

// ==================== 摄像头配置类型 ====================

/**
 * 摄像头配置
 */
export interface CameraConfig {
    brand: string;
    detectionState: string;
    id: string;
    ip: string;
    name: string;
    password: string;
    port: number;
    rtsp_url: string;
    status: string;
    username: string;
}

/**
 * 创建摄像头配置的请求参数
 * 部分字段可选，因为后端会填充默认值
 */
export interface CreateCameraRequest {
    device_name?: string;
    device_manufacturer?: string;
    rtsp_url: string; // 必填
    threshold?: number;
    ignore_labels?: string[];
    target_fps?: number;
    pre_rec_seconds?: number;
    post_rec_seconds?: number;
    alert_cooldown_seconds?: number;
    print_throttle_seconds?: number;
    reconnect_delay?: number;
    record_video?: boolean;
    fire_threshold?: number;
    smoke_threshold?: number;
    model_path?: string;
    enabled?: boolean;
}

/**
 * 更新摄像头配置的请求参数
 * 所有字段都可选
 */
export type UpdateCameraRequest = Partial<CreateCameraRequest>;

// ==================== 摄像头操作类型 ====================

/**
 * 测试连接结果
 */
export interface TestConnectionResult {
    camera_id: string;
    rtsp_url: string;
    status: 'pending' | 'success' | 'failed';
    test_time: string;
}

/**
 * 启动/停止摄像头结果
 */
export interface CameraOperationResult {
    camera_id: string;
    status: 'started' | 'stopped';
}

/**
 * 摄像头状态
 */
export interface CameraStatus {
    camera_id: string;
    device_name: string;
    enabled: boolean;
    is_running: boolean;
    last_update: string;
}

/**
 * 启用/禁用摄像头请求
 */
export interface SetEnabledRequest {
    enabled: boolean;
}

// ==================== 配置管理类型 ====================

/**
 * 默认配置模板
 */
export type DefaultConfig = CameraConfig;

/**
 * 导出配置结果
 */
export type ExportConfigResult = CameraConfig[];

/**
 * 导入配置请求
 */
export type ImportConfigRequest = Partial<CreateCameraRequest>[];

/**
 * 导入配置结果
 */
export type ImportConfigResult = CameraConfig[];

// ==================== 健康检查类型 ====================

/**
 * 健康检查结果
 */
export interface HealthCheckResult {
    status: 'healthy' | 'unhealthy';
    timestamp: string;
}

// ==================== 错误类型 ====================

/**
 * API 错误
 */
export interface ApiError {
    code: number;
    message: string;
    data?: any;
}
