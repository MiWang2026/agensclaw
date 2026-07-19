"""
短剧流水线数据模型
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class PipelineStage(Enum):
    """流水线阶段"""
    IDEA = "idea"
    SCRIPT = "script"
    STORYBOARD = "storyboard"
    ASSETS = "assets"
    IMAGE_GEN = "image_gen"
    VIDEO_GEN = "video_gen"
    COMPOSE = "compose"
    OUTPUT = "output"


@dataclass
class Character:
    """角色定义"""
    name: str
    description: str
    appearance: str  # 外貌描述
    personality: str  # 性格特征
    voice_style: str = ""  # 说话风格
    reference_image: Optional[str] = None  # 参考图URL
    style_prompt: str = ""  # 该角色专属风格 token（可选，覆盖全局画布）


@dataclass
class Scene:
    """场景定义"""
    name: str
    description: str
    location: str  # 地点
    time_of_day: str = "day"  # day/night/sunset/dawn
    mood: str = ""  # 氛围
    reference_image: Optional[str] = None
    style_prompt: str = ""  # 该场景专属风格 token（可选，覆盖全局画布）


@dataclass
class Shot:
    """镜头定义"""
    shot_id: int
    scene_name: str
    description: str  # 镜头描述
    duration: float  # 时长（秒）
    characters: List[str] = field(default_factory=list)  # 出场角色名
    dialogue: str = ""  # 台词
    action: str = ""  # 动作描述
    camera: str = ""  # 镜头运动
    image_prompt: str = ""  # 生图提示词
    video_prompt: str = ""  # 生视频提示词
    image_url: Optional[str] = None  # 生成的图片URL
    video_url: Optional[str] = None  # 生成的视频URL


@dataclass
class Script:
    """剧本"""
    title: str
    genre: str  # 题材
    theme: str  # 主题
    synopsis: str  # 简介
    characters: List[Character] = field(default_factory=list)
    scenes: List[Scene] = field(default_factory=list)
    shots: List[Shot] = field(default_factory=list)
    total_duration: float = 0  # 总时长


@dataclass
class AssetCollection:
    """资产集合"""
    characters: List[Character] = field(default_factory=list)
    scenes: List[Scene] = field(default_factory=list)
    character_images: Dict[str, str] = field(default_factory=dict)  # 角色名→参考图URL
    scene_images: Dict[str, str] = field(default_factory=dict)  # 场景名→参考图URL


@dataclass
class StyleCanvas:
    """风格画布（引用画布模块设计理念）

    统一管理整条短剧流水线的视觉一致性：
    - style：风格 token，追加到每个生图/生视频 prompt 末尾
    - seed：固定随机种子，保证角色/场景跨镜头可复现
    - negative_prompt：画质与一致性护栏（默认自动叠加基础护栏）
    """
    style: str = ""
    seed: Optional[int] = None
    negative_prompt: str = ""

    def merged_negative(self, base: str = "deformed face, inconsistent character, blurry, low quality") -> str:
        """合并基础护栏与自定义反向提示词"""
        if not self.negative_prompt:
            return base
        return f"{base}, {self.negative_prompt}"


@dataclass
class PipelineConfig:
    """流水线配置"""
    # 基础配置
    title: str = "AI短剧"
    genre: str = "奇幻"
    theme: str = "成长"
    target_duration: float = 60  # 目标总时长（秒）
    
    # 生成配置
    image_size: str = "2K"
    image_ratio: str = "16:9"
    video_ratio: str = "16:9"
    video_duration: float = 5  # 每个镜头默认时长
    
    # 风格画布（视觉一致性锁）
    style_canvas: Optional[StyleCanvas] = None
    style: str = ""  # 风格 token 快捷字段（等价于 style_canvas.style）
    seed: Optional[int] = None  # 一致性种子（等价于 style_canvas.seed）
    negative_prompt: str = ""  # 反向提示词（等价于 style_canvas.negative_prompt）
    
    # LLM配置
    system_prompt: str = "你是一个专业的短剧编剧和导演。"
    temperature: float = 0.8
    
    # 输出配置
    output_dir: str = "output"
    save_intermediate: bool = True  # 保存中间结果
    subtitle_font: Optional[str] = None  # 字幕字体族名（None=自动探测系统字体，与 Web 路径一致）

    def canvas(self) -> StyleCanvas:
        """返回生效的风格画布（合并快捷字段）"""
        if self.style_canvas is None:
            self.style_canvas = StyleCanvas()
        # 快捷字段优先覆盖画布对应项
        if self.style:
            self.style_canvas.style = self.style
        if self.seed is not None:
            self.style_canvas.seed = self.seed
        if self.negative_prompt:
            self.style_canvas.negative_prompt = self.negative_prompt
        return self.style_canvas


@dataclass
class StageResult:
    """阶段结果"""
    stage: PipelineStage
    status: str  # pending, running, completed, failed
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


@dataclass
class PipelineResult:
    """流水线结果"""
    pipeline_id: str
    config: PipelineConfig
    script: Optional[Script] = None
    assets: Optional[AssetCollection] = None
    stage_results: Dict[str, StageResult] = field(default_factory=dict)
    output_video_url: Optional[str] = None
    output_video_path: Optional[str] = None
    status: str = "pending"
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "pipeline_id": self.pipeline_id,
            "title": self.config.title,
            "status": self.status,
            "stages": {
                k: {"status": v.status, "error": v.error}
                for k, v in self.stage_results.items()
            },
            "output_video_url": self.output_video_url,
            "created_at": self.created_at.isoformat(),
        }
