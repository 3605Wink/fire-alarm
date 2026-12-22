import base64
import json
import os
import random
from openai import OpenAI

class QwenFireValidator:
    """使用 Qwen 视觉模型校验火焰检测结果（通过阿里云百炼 OpenAI 兼容接口）"""
    
    def __init__(self, api_keys=None, workspace_id=None, base_url=None, base_dir=None):
        """
        初始化 Qwen 校验器
        
        参数:
            api_keys: API Key 列表，默认使用提供的两个 Key
            workspace_id: 百炼业务空间 ID（用于拼接 base_url）
            base_url: 自定义 API 地址（如果提供，则忽略 workspace_id）
            base_dir: 项目根目录（用于解析 Linux 风格路径）
        """
        # 生产环境请通过环境变量 DASHSCOPE_API_KEY 提供密钥，避免写入仓库
        self.api_key = os.getenv("DASHSCOPE_API_KEY", "")
    # 修正：qwen_validator.py 位于 src/camera/ 下，需要向上三级到达项目根目录
        # 或者更稳妥的方式：向上查找包含 alarm_images 的目录
        if base_dir:
            self.base_dir = base_dir
        else:
            # 方法1：固定向上三级
            # self.base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            
            # 方法2（更稳妥）：向上查找包含 alarm_images 的目录
            current_dir = os.path.dirname(os.path.abspath(__file__))
            while True:
                if os.path.exists(os.path.join(current_dir, "alarm_images")):
                    self.base_dir = current_dir
                    break
                parent = os.path.dirname(current_dir)
                if parent == current_dir:  # 到达根目录仍未找到
                    self.base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                    break
                current_dir = parent
                     
        self.base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        self.model = "qwen3.7-flash"

    def _resolve_path(self, image_path):
        """将 Linux 风格路径转换为 Windows 实际路径"""
        if image_path.startswith("/") and not image_path.startswith(("C:/", "D:/", "E:/")):
            relative_path = image_path.lstrip("/")
            resolved = os.path.join(self.base_dir, relative_path)
            print(f"🔧 路径转换: {image_path} -> {resolved}")
            return resolved
        return image_path

    def _create_client(self):
        """创建 OpenAI 客户端"""
        if not self.api_key:
            raise RuntimeError("未配置 DASHSCOPE_API_KEY 环境变量，无法进行 AI 二次校验")

        return OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=30.0
        )
    
    def validate_fire(self, image_path, labels, confidence):
        """
        校验图片是否为真火
        
        参数:
            image_path: 截图路径（支持 Linux 风格路径）
            labels: 检测到的标签列表
            confidence: 最高置信度
            
        返回:
            (is_real_fire, reason, confidence_score)
        """
        try:
            # 路径转换：处理 Linux 风格路径
            image_path = self._resolve_path(image_path)
            
            # 检查图片是否存在
            if not os.path.exists(image_path):
                print(f"⚠️ 图片路径不存在: {image_path}")
                return True, "图片不存在，无法校验", confidence
            
            # 读取图片并转为 base64
            with open(image_path, "rb") as f:
                image_base64 = base64.b64encode(f.read()).decode("utf-8")
            
            # 构建提示词
            prompt = f"""
            你是一个专业的火灾检测专家。请仔细分析这张图片，判断是否真的存在火焰或烟雾。
            
            检测系统初步识别到以下信息：
            - 检测标签: {labels}
            - 置信度: {confidence:.2f}
            
            请仔细查看图片，判断：
            1. 图片中是否真的有火焰或烟雾？
            2. 是否有可能是误报（如灯光、红色物体、蒸汽、晚霞等）？
            3. 火焰的严重程度如何？
            
            请以 JSON 格式回复，不要包含其他内容：
            {{
                "is_fire": true/false,
                "confidence": 0.0-1.0,
                "reason": "判断理由（中文）",
                "severity": "low/medium/high"
            }}
            """
            
            print(f"🤖 调用 Qwen 视觉模型进行校验...")
            print(f"   API 地址: {self.base_url}")
            
            # 创建客户端并调用
            client = self._create_client()
            
            completion = client.chat.completions.create(
                model=self.model,
                messages=[
                    { 
                        "role": "system", 
                        "content": prompt
                    },
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_base64}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=500,
                response_format={"type": "json_object"},  # <-- 强制输出合法 JSON
                temperature=0.1
            )
            # 请求需要几秒钟，打印返回的内容长度
            content = completion.choices[0].message.content
            
            # 解析 JSON 响应
            try:
                json_start = content.find("{")
                json_end = content.rfind("}") + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = content[json_start:json_end]
                    validation = json.loads(json_str)
                else:
                    print(f"⚠️ 无法从响应中提取 JSON: {content[:200]}")
                    validation = {"is_fire": False, "confidence": confidence, "reason": "无法解析响应"}
            except json.JSONDecodeError as e:
                print(f"⚠️ JSON 解析失败: {e}")
                validation = {"is_fire": False, "confidence": confidence, "reason": f"响应解析失败: {e}"}
            
            is_fire = validation.get("is_fire", False)
            reason = validation.get("reason", "")
            ai_confidence = float(validation.get("confidence", confidence))
            severity = validation.get("severity", "unknown")
            
            print(f"🤖 Qwen 校验结果: is_fire={is_fire}, confidence={ai_confidence:.2f}, severity={severity}")
            print(f"   原因: {reason}")
            
            return is_fire, reason, ai_confidence
            
        except Exception as e:
            print(f"❌ Qwen 校验异常: {e}")
            return True, f"校验异常: {e}", confidence


if __name__ == "__main__":
    validator = QwenFireValidator()
    
    test_image = "/alarm_images/1893454688983548/20260806_172549_070833_snapshot.jpg"
    
    # 调试：打印路径转换结果
    print(f"项目根目录: {validator.base_dir}")
    resolved_path = validator._resolve_path(test_image)
    print(f"转换后路径: {resolved_path}")
    print(f"文件是否存在: {os.path.exists(resolved_path)}")
    
    if os.path.exists(resolved_path):
        is_fire, reason, conf = validator.validate_fire(test_image, ["fire"], 0.85)
        print(f"\n最终结果: is_fire={is_fire}")
        print(f"原因: {reason}")
        print(f"置信度: {conf:.2f}")
    else:
        print("❌ 文件不存在，请检查路径配置")
