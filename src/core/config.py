"""
配置管理 - 支持环境变量、配置文件和多 Key 轮询
"""
import os
from dataclasses import dataclass, field
from typing import Optional, List
from threading import Lock


# ==================== API Key 池 ====================
class KeyPool:
    """
    API Key 池 - 支持多个 Key 轮询使用，避免单个 Key 达到 token 上限。
    从环境变量 AGENS_API_KEYS 读取，逗号分隔（支持空格）。
    
    用法：
        export AGENS_API_KEYS="key1,key2,key3"
        key = KeyPool.get()  # 自动轮询返回下一个可用 Key
    """
    
    def __init__(self, keys: List[str]):
        self._keys = [k.strip() for k in keys if k.strip()]
        self._index = 0
        self._lock = Lock()
        
        if not self._keys:
            raise ValueError("AGENS_API_KEYS 未提供任何有效的 API Key")
        
        print(f"[KeyPool] 已加载 {len(self._keys)} 个 API Key")
    
    def get(self) -> str:
        """轮询获取下一个 API Key"""
        with self._lock:
            key = self._keys[self._index % len(self._keys)]
            self._index += 1
            return key
    
    def size(self) -> int:
        """返回 Key 数量"""
        return len(self._keys)
    
    def __repr__(self):
        return f"KeyPool(keys={len(self._keys)}, current_index={self._index})"


# 全局 Key 池实例
_key_pool: Optional[KeyPool] = None


def get_key_pool() -> KeyPool:
    """获取全局 KeyPool 实例"""
    global _key_pool
    if _key_pool is None:
        raw = os.getenv("AGENS_API_KEYS", "")
        if not raw:
            # 兼容旧环境变量
            fallback = os.getenv("AGENS_API_KEY", "")
            if fallback:
                raw = fallback
        keys = [k.strip() for k in raw.split(",") if k.strip()]
        _key_pool = KeyPool(keys)
    return _key_pool


def reset_key_pool():
    """重置 KeyPool（用于测试或动态更新）"""
    global _key_pool
    _key_pool = None


@dataclass
class AgnesConfig:
    """Agnes AI API 配置（支持多 Key 轮询）"""
    base_url: str = "https://apihub.agnes-ai.com/v1"
    api_key: str = ""  # 兼容旧字段，实际从 KeyPool 获取
    timeout: int = 300

    def __post_init__(self):
        # 优先从 KeyPool 获取，如果为空则尝试旧环境变量
        if not self.api_key:
            try:
                pool = get_key_pool()
                self.api_key = pool.get()
                print(f"[AgnesConfig] 已从 KeyPool 获取 API Key")
            except Exception as e:
                raise ValueError(str(e))


@dataclass
class LLMConfig:
    """LLM 模型配置"""
    model: str = "agnes-2.0-flash"
    max_tokens: int = 8000
    temperature: float = 0.7


@dataclass
class ImageConfig:
    """图像生成配置"""
    model: str = "agnes-image-2.1-flash"
    default_size: str = "1024x768"
    timeout: int = 600  # Agnes AI 生图实际耗时 1-3min，600s 兜底


@dataclass
class VideoConfig:
    """视频生成配置"""
    model: str = "agnes-video-v2.0"
    default_size: str = "1152x768"
    default_frames: int = 121
    default_fps: int = 24
    poll_interval: int = 5
    poll_timeout: int = 300


@dataclass
class AgentConfig:
    """Agent 配置"""
    max_steps: int = 10
    timeout: int = 300
    system_prompt: str = "你是一个智能助手，可以帮助用户完成各种任务。"


@dataclass
class AppConfig:
    """应用配置"""
    agnes: AgnesConfig = field(default_factory=AgnesConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    image: ImageConfig = field(default_factory=ImageConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    
    @classmethod
    def from_env(cls) -> "AppConfig":
        """从环境变量加载配置"""
        # 获取默认配置
        default_agnes = AgnesConfig()
        default_llm = LLMConfig()
        default_image = ImageConfig()
        default_video = VideoConfig()
        default_agent = AgentConfig()
        
        return cls(
            agnes=AgnesConfig(
                base_url=os.getenv("AGENS_BASE_URL", default_agnes.base_url),
                api_key=os.getenv("AGENS_API_KEY", default_agnes.api_key),
                timeout=int(os.getenv("AGENS_TIMEOUT", str(default_agnes.timeout))),
            ),
            llm=LLMConfig(
                model=os.getenv("AGENS_LLM_MODEL", default_llm.model),
                max_tokens=int(os.getenv("AGENS_LLM_MAX_TOKENS", str(default_llm.max_tokens))),
                temperature=float(os.getenv("AGENS_LLM_TEMPERATURE", str(default_llm.temperature))),
            ),
            image=ImageConfig(
                model=os.getenv("AGENS_IMAGE_MODEL", default_image.model),
                default_size=os.getenv("AGENS_IMAGE_SIZE", default_image.default_size),
            ),
            video=VideoConfig(
                model=os.getenv("AGENS_VIDEO_MODEL", default_video.model),
                default_size=os.getenv("AGENS_VIDEO_SIZE", default_video.default_size),
            ),
            agent=AgentConfig(
                max_steps=int(os.getenv("AGENS_AGENT_MAX_STEPS", str(default_agent.max_steps))),
            ),
        )


# 全局配置实例
_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    """获取全局配置"""
    global _config
    if _config is None:
        _config = AppConfig.from_env()
    return _config


def set_config(config: AppConfig) -> None:
    """设置全局配置"""
    global _config
    _config = config
