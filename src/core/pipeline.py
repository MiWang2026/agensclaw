"""
短剧流水线 - 专业级短剧生成工作流
从梗概/剧本输入 → 架构 → 大纲 → 细纲 → 分镜 → 提示词 → 生图 → 生视频 → TTS配音 → FFmpeg合成
"""
import json
import asyncio
import os
import tempfile
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from core.config import get_config
from core.llm import llm_client
from core.tools import tool_registry
from core.events import event_bus, Event
from core.tts import tts_generator
from core.composer import video_composer


# 流水线阶段定义 —— 对齐 Pavo 8 步工作流
# 内部 stage 名（用于 handler 注册 / API 调用）
PIPELINE_STAGES = [
    "structure",      # 步骤0: 需求卡生成（故事架构 + 核心设定）
    "outline",        # 步骤1: 大纲生成（分集大纲）
    "detailed",       # 步骤2: 角色/场景/道具设计（非图片，纯文字描述）
    "prompts",        # 步骤2b: 资产提示词生成（为后续生图准备英文 prompt）
    "assets_image",   # 步骤3: 角色/场景/道具图生成（图片资产）
    "storyboard",     # 步骤4: 分镜拆解（镜头叙事脚本）
    "keyframe",       # 步骤5: 关键帧生成（每个分镜的静态预览图）
    "videos",         # 步骤6: 分镜视频生成（文生视频/图生视频）
    "compose",        # 步骤7: 合成成片（TTS + FFmpeg 拼接）
]

# 步骤编号 → 用户可见标签（前端进度条用）
STEPS = [
    {"step": 1, "name": "需求",          "stage": "structure"},
    {"step": 2, "name": "大纲",          "stage": "outline"},
    {"step": 3, "name": "角色/场景/道具", "stages": ["detailed", "prompts"]},  # 子步骤合并为一个逻辑步骤
    {"step": 4, "name": "资产图",         "stage": "assets_image"},
    {"step": 5, "name": "分镜",          "stage": "storyboard"},
    {"step": 6, "name": "关键帧",         "stage": "keyframe"},
    {"step": 7, "name": "分镜视频",       "stage": "videos"},
    {"step": 8, "name": "成片导出",       "stage": "compose"},
]

STAGE_NAMES = {
    "structure": "需求卡生成",
    "outline": "大纲生成",
    "detailed": "角色/场景/道具设计",
    "prompts": "资产提示词生成",
    "assets_image": "资产图生成",
    "storyboard": "分镜拆解",
    "keyframe": "关键帧生成",
    "videos": "分镜视频生成",
    "compose": "合成成片",
}

# 反向映射：stage name → step number
STAGE_TO_STEP = {}
for s in STEPS:
    if "stage" in s:
        STAGE_TO_STEP[s["stage"]] = s["step"]
    elif "stages" in s:
        for stage in s["stages"]:
            STAGE_TO_STEP[stage] = s["step"]


@dataclass
class Character:
    """角色定义"""
    name: str
    description: str = ""
    personality: str = ""  # 性格
    appearance: str = ""  # 外貌描述（用于生图）
    prompt: str = ""  # 图片生成提示词
    image_url: str = ""  # 生成的图片URL
    reference_images: List[str] = field(default_factory=list)  # 参考图


@dataclass
class Prop:
    """道具定义"""
    name: str
    description: str = ""
    prompt: str = ""  # 图片生成提示词
    image_url: str = ""


@dataclass
class Scene:
    """场景定义"""
    id: str
    name: str = ""
    description: str = ""
    location: str = ""
    time_of_day: str = ""
    mood: str = ""
    prompt: str = ""  # 图片生成提示词
    image_url: str = ""


@dataclass
class Shot:
    """镜头/分镜定义"""
    id: str
    episode_id: str = ""
    scene_id: str = ""
    description: str = ""  # 镜头描述
    dialogue: str = ""  # 对白
    action: str = ""  # 动作描述
    camera: str = ""  # 镜头运动
    duration: float = 5.0  # 时长
    characters: List[str] = field(default_factory=list)  # 出场角色
    props: List[str] = field(default_factory=list)  # 使用道具
    image_prompt: str = ""  # 图片生成提示词
    video_prompt: str = ""  # 视频生成提示词
    image_url: str = ""  # 生成的图片URL
    video_url: str = ""  # 生成的视频URL
    video_id: str = ""  # 视频任务ID
    status: str = "pending"  # pending/generating/done


@dataclass
class Episode:
    """剧集定义"""
    id: str
    title: str = ""
    description: str = ""
    scenes: List[str] = field(default_factory=list)  # 场景ID列表
    shots: List[str] = field(default_factory=list)  # 镜头ID列表
    total_duration: float = 0
    video_url: str = ""  # 合成后的视频


@dataclass
class DramaProject:
    """短剧项目"""
    id: str
    title: str = ""
    
    # 输入
    synopsis: str = ""  # 梗概
    script: str = ""  # 剧本（直接上传）
    input_type: str = "synopsis"  # synopsis/script
    
    # 元数据
    genre: str = ""
    target_duration: float = 60
    style: str = ""  # 风格画布 token
    seed: int = 0  # 一致性种子（0 表示不锁定）
    negative_prompt: str = ""  # 反向提示词护栏
    subtitle_font: Optional[str] = None  # 字幕字体族名（None=自动探测系统字体）
    episode_count: int = 1
    output_dir: str = "output"
    voice: str = "male"
    config: Dict[str, Any] = field(default_factory=dict)  # 运行配置（output_dir/voice 等）
    
    # 各阶段产出
    structure: str = ""  # 故事架构JSON（人物卡+三幕结构）
    outline: str = ""  # 大纲JSON
    detailed_outline: str = ""  # 细纲JSON
    
    # 资产
    characters: List[Character] = field(default_factory=list)
    scenes: List[Scene] = field(default_factory=list)
    props: List[Prop] = field(default_factory=list)
    episodes: List[Episode] = field(default_factory=list)
    shots: List[Shot] = field(default_factory=list)
    
    # 状态
    current_stage: str = ""
    status: str = "created"  # created/stage_done/running/completed/failed
    error: str = ""
    stage_progress: Dict[str, str] = field(default_factory=dict)  # stage -> status
    
    # 输出
    output_url: str = ""
    
    # 时间
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "synopsis": self.synopsis[:200] if self.synopsis else "",
            "input_type": self.input_type,
            "genre": self.genre,
            "target_duration": self.target_duration,
            "style": self.style,
            "episode_count": self.episode_count,
            "current_stage": self.current_stage,
            "status": self.status,
            "error": self.error,
            "structure": self.structure,
            "characters_count": len(self.characters),
            "scenes_count": len(self.scenes),
            "props_count": len(self.props),
            "episodes_count": len(self.episodes),
            "shots_count": len(self.shots),
            "stage_progress": self.stage_progress,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
    
    def to_full_dict(self) -> Dict[str, Any]:
        d = self.to_dict()
        d["synopsis"] = self.synopsis
        d["script"] = self.script
        d["structure"] = self.structure
        d["outline"] = self.outline
        d["detailed_outline"] = self.detailed_outline
        d["characters"] = [
            {"name": c.name, "description": c.description, "personality": c.personality,
             "appearance": c.appearance, "prompt": c.prompt, "image_url": c.image_url}
            for c in self.characters
        ]
        d["scenes"] = [
            {"id": s.id, "name": s.name, "description": s.description, "location": s.location,
             "time_of_day": s.time_of_day, "mood": s.mood, "prompt": s.prompt, "image_url": s.image_url}
            for s in self.scenes
        ]
        d["props"] = [
            {"name": p.name, "description": p.description, "prompt": p.prompt, "image_url": p.image_url}
            for p in self.props
        ]
        d["episodes"] = [
            {"id": e.id, "title": e.title, "description": e.description, "shots": e.shots,
             "total_duration": e.total_duration, "video_url": e.video_url}
            for e in self.episodes
        ]
        d["shots"] = [
            {"id": s.id, "episode_id": s.episode_id, "scene_id": s.scene_id,
             "description": s.description, "dialogue": s.dialogue, "action": s.action,
             "camera": s.camera, "duration": s.duration, "characters": s.characters,
             "props": s.props, "image_prompt": s.image_prompt, "video_prompt": s.video_prompt,
             "image_url": s.image_url, "video_url": s.video_url, "status": s.status}
            for s in self.shots
        ]
        return d


class DramaPipeline:
    """短剧生成流水线"""
    
    def __init__(self):
        self._projects: Dict[str, DramaProject] = {}
        self._config = get_config()
    
    def create_project(
        self,
        title: str,
        synopsis: str = "",
        script: str = "",
        input_type: str = "synopsis",
        genre: str = "",
        target_duration: float = 60,
        style: str = "",
        seed: int = 0,
        negative_prompt: str = "",
        subtitle_font: Optional[str] = None,
        episode_count: int = 1,
        output_dir: str = "output",
        voice: str = "male",
    ) -> DramaProject:
        """创建短剧项目"""
        project = DramaProject(
            id=f"drama_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            title=title,
            synopsis=synopsis,
            script=script,
            input_type=input_type,
            genre=genre,
            target_duration=target_duration,
            style=style,
            seed=seed,
            negative_prompt=negative_prompt,
            subtitle_font=subtitle_font,
            episode_count=episode_count,
            output_dir=output_dir,
            voice=voice,
            config={"output_dir": output_dir, "voice": voice},
        )
        self._projects[project.id] = project
        return project
    
    def get_project(self, project_id: str) -> Optional[DramaProject]:
        return self._projects.get(project_id)
    
    def list_projects(self) -> List[DramaProject]:
        return list(self._projects.values())
    
    async def run_stage(self, project_id: str, stage: str) -> DramaProject:
        """执行单个阶段"""
        project = self.get_project(project_id)
        if not project:
            raise ValueError(f"项目不存在: {project_id}")
        
        project.current_stage = stage
        project.status = "running"
        project.updated_at = datetime.now()
        
        try:
            handler = getattr(self, f"_stage_{stage}")
            await handler(project)
            project.stage_progress[stage] = "done"
            project.status = "stage_done"
            project.updated_at = datetime.now()
            
            await event_bus.emit_async(Event(
                name="drama_stage_completed",
                data={"project_id": project.id, "stage": stage, "stage_name": STAGE_NAMES.get(stage, stage)}
            ))
        except Exception as e:
            project.status = "failed"
            project.error = str(e)
            project.stage_progress[stage] = "failed"
            project.updated_at = datetime.now()
            
            await event_bus.emit_async(Event(
                name="drama_stage_failed",
                data={"project_id": project.id, "stage": stage, "error": str(e)}
            ))
        
        return project
    
    async def run_all_stages(self, project_id: str, from_stage: str = "structure", to_stage: str = "compose") -> DramaProject:
        """执行从from_stage到to_stage的所有阶段"""
        project = self.get_project(project_id)
        if not project:
            raise ValueError(f"项目不存在: {project_id}")
        
        start_idx = PIPELINE_STAGES.index(from_stage) if from_stage in PIPELINE_STAGES else 0
        end_idx = PIPELINE_STAGES.index(to_stage) if to_stage in PIPELINE_STAGES else len(PIPELINE_STAGES) - 1
        
        for i in range(start_idx, end_idx + 1):
            stage = PIPELINE_STAGES[i]
            project = await self.run_stage(project_id, stage)
            if project.status == "failed":
                break
        
        if project.status != "failed":
            project.status = "completed"
            project.updated_at = datetime.now()
        
        return project
    
    # ==================== 各阶段实现 ====================
    
    async def _stage_structure(self, project: DramaProject):
        """阶段0: 故事架构 - 从梗概推导人物卡+三幕结构+核心冲突"""
        input_text = project.script if project.input_type == "script" else project.synopsis
        
        system_prompt = """你是一个专业的故事架构师。根据用户提供的梗概，推导出完整的故事架构。

你必须输出严格的JSON格式，包含以下要素：

{
    "premise": "一句话概括故事核心（30字内）",
    "genre": "具体题材细分（如：都市甜宠、古装权谋、悬疑反转）",
    "theme": "核心主题（如：成长、救赎、复仇、爱情）",
    "target_audience": "目标受众（如：18-25岁女性）",
    "characters": [
        {
            "name": "角色名",
            "role": "主角/配角/反派",
            "description": "角色背景故事（50字内）",
            "personality": "性格特征（3个关键词）",
            "appearance": "外貌描述（用于AI生图，英文）",
            "arc": "角色成长弧线（从A到B的变化）",
            "voice_style": "说话风格/口头禅"
        }
    ],
    "three_act_structure": {
        "act1_setup": {
            "title": "第一幕：建置",
            "summary": "故事开端、角色日常、世界建立（100字内）",
            "inciting_incident": "激励事件：打破日常的转折点"
        },
        "act2_confrontation": {
            "title": "第二幕：对抗",
            "summary": "主角追求目标、遇到障碍、盟友与敌人（150字内）",
            "midpoint": "中点反转：局势逆转的关键时刻",
            "lowest_point": "最低谷：主角看似彻底失败"
        },
        "act3_resolution": {
            "title": "第三幕：解决",
            "summary": "高潮对决、最终决战（100字内）",
            "climax": "高潮场景描述",
            "resolution": "结局走向（开放/封闭/反转）"
        }
    },
    "core_conflict": "核心冲突（主角vs什么，50字内）",
    "world_setting": "世界观设定（如：现代都市/架空古代/未来科幻）",
    "visual_style": "视觉风格建议（如：电影质感、赛博朋克、水墨国风）"
}"""
        
        user_prompt = f"""用户梗概：
{input_text}

请基于这个梗概，推导出完整的故事架构。注意：
1. 角色外貌必须用英文描述（用于AI生图）
2. 三幕结构要逻辑自洽，有起承转合
3. 角色之间要有化学反应和冲突
4. 视觉风格要适合短视频平台"""
        
        response = await llm_client.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        
        data = json.loads(self._extract_json(response))
        
        # 保存架构数据
        project.structure = json.dumps(data, ensure_ascii=False)
        
        # 从架构中提取角色信息（预填充）
        if "characters" in data:
            project.characters = [
                Character(
                    name=c.get("name", ""),
                    description=c.get("description", ""),
                    personality=c.get("personality", ""),
                    appearance=c.get("appearance", ""),
                )
                for c in data["characters"]
            ]
        
        # 世界观和视觉风格已保存在structure JSON中
        
        await event_bus.emit_async(Event(
            name="drama_stage_completed",
            data={"project_id": project.id, "stage": "structure", "stage_name": "故事架构"}
        ))
    
    async def _stage_outline(self, project: DramaProject):
        """阶段1: 大纲生成（基于架构推导分集大纲）"""
        # 读取架构数据
        structure = {}
        if hasattr(project, 'structure') and project.structure:
            try:
                structure = json.loads(project.structure) if isinstance(project.structure, str) else project.structure
            except:
                pass
        
        system_prompt = f"""你是一个专业的短剧编剧。根据故事架构，生成分集大纲。

输出格式（JSON）：
{{
    "title": "短剧标题",
    "logline": "一句话概括（50字内）",
    "episodes": [
        {{
            "episode_number": 1,
            "title": "剧集标题",
            "summary": "本集概要（100-200字）",
            "key_events": ["关键事件1", "关键事件2"],
            "emotional_arc": "情感走向",
            "hook": "本集结尾钩子（吸引看下一集）"
        }}
    ]
}}

要求：
1. 每集必须有独立的小冲突和高潮
2. 集与集之间要有悬念钩子
3. 遵循三幕结构的节奏
4. 每集时长约{project.target_duration}秒"""
        
        user_prompt = f"""标题：{project.title}
类型：{structure.get('genre', project.genre or '不限')}
主题：{structure.get('theme', '不限')}
核心冲突：{structure.get('core_conflict', '未定义')}
目标受众：{structure.get('target_audience', '泛人群')}
视觉风格：{structure.get('visual_style', project.style or '不限')}

三幕结构：
{json.dumps(structure.get('three_act_structure', {}), ensure_ascii=False, indent=2)}

角色：
{json.dumps(structure.get('characters', []), ensure_ascii=False, indent=2)}

目标：{project.episode_count}集，每集{project.target_duration}秒

请基于以上架构生成分集大纲。"""
        
        response = await llm_client.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        
        project.outline = self._extract_json(response)
    
    async def _stage_detailed(self, project: DramaProject):
        """阶段2: 细纲生成"""
        system_prompt = """你是一个专业的短剧编剧。根据大纲，生成详细的分集细纲。

输出格式（JSON）：
{
    "episodes": [
        {
            "episode_number": 1,
            "title": "剧集标题",
            "scenes": [
                {
                    "scene_id": "s1_e1",
                    "name": "场景名称",
                    "description": "场景描述",
                    "location": "地点",
                    "time_of_day": "时间",
                    "mood": "氛围",
                    "events": ["本场景发生的事"],
                    "characters_in_scene": ["出场角色"]
                }
            ]
        }
    ],
    "characters": [
        {
            "name": "角色名",
            "description": "角色简介",
            "personality": "性格特点",
            "appearance": "详细外貌描述（用于AI生图，英文，100-200词）"
        }
    ],
    "props": [
        {
            "name": "道具名",
            "description": "道具描述",
            "significance": "重要程度"
        }
    ]
}"""
        
        user_prompt = f"""标题：{project.title}
大纲：
{project.outline}

请生成详细的分集细纲，包括场景、角色、道具。"""
        
        response = await llm_client.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        
        data = json.loads(self._extract_json(response))
        project.detailed_outline = self._extract_json(response)
        
        # 解析角色
        project.characters = [
            Character(
                name=c.get("name", ""),
                description=c.get("description", ""),
                personality=c.get("personality", ""),
                appearance=c.get("appearance", ""),
            )
            for c in data.get("characters", [])
        ]
        
        # 解析道具
        project.props = [
            Prop(
                name=p.get("name", ""),
                description=p.get("description", ""),
            )
            for p in data.get("props", [])
        ]
        
        # 解析场景和剧集
        for ep_data in data.get("episodes", []):
            episode = Episode(
                id=f"ep_{ep_data.get('episode_number', 1)}",
                title=ep_data.get("title", ""),
                description=ep_data.get("summary", ""),
            )
            
            for scene_data in ep_data.get("scenes", []):
                scene = Scene(
                    id=scene_data.get("scene_id", f"s_{len(project.scenes)+1}"),
                    name=scene_data.get("name", ""),
                    description=scene_data.get("description", ""),
                    location=scene_data.get("location", ""),
                    time_of_day=scene_data.get("time_of_day", ""),
                    mood=scene_data.get("mood", ""),
                )
                project.scenes.append(scene)
                episode.scenes.append(scene.id)
            
            project.episodes.append(episode)
    
    async def _stage_episodes(self, project: DramaProject):
        """阶段3: 剧集生成（补充剧集详情）"""
        # 剧集已在细纲阶段生成，这里可以做补充和优化
        # 计算每集的目标时长
        total_episodes = len(project.episodes)
        if total_episodes > 0:
            per_episode_duration = project.target_duration / total_episodes
            for ep in project.episodes:
                ep.total_duration = per_episode_duration
    
    async def _stage_prompts(self, project: DramaProject):
        """阶段4: 提示词生成（场景/人物/道具）"""
        system_prompt = """你是一个AI图像提示词专家。根据角色、场景、道具的描述，生成高质量的图片生成提示词。

要求：
1. 提示词必须是英文
2. 详细描述外观、光影、构图
3. 包含风格、质量关键词
4. 角色提示词要保持一致性描述

输出格式（JSON）：
{
    "characters": [
        {
            "name": "角色名",
            "prompt": "完整的图片生成提示词"
        }
    ],
    "scenes": [
        {
            "id": "场景ID",
            "prompt": "完整的图片生成提示词"
        }
    ],
    "props": [
        {
            "name": "道具名",
            "prompt": "完整的图片生成提示词"
        }
    ]
}"""
        
        chars_desc = "\n".join([
            f"- {c.name}: {c.description}, 性格: {c.personality}, 外貌: {c.appearance}"
            for c in project.characters
        ])
        
        scenes_desc = "\n".join([
            f"- {s.id} ({s.name}): {s.description}, 地点: {s.location}, 氛围: {s.mood}"
            for s in project.scenes
        ])
        
        props_desc = "\n".join([
            f"- {p.name}: {p.description}"
            for p in project.props
        ])
        
        user_prompt = f"""风格：{project.style or '电影感写实风格'}

角色：
{chars_desc}

场景：
{scenes_desc}

道具：
{props_desc}

请为每个元素生成图片提示词。"""
        
        response = await llm_client.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        
        data = json.loads(self._extract_json(response))
        
        # 更新角色提示词
        for char_prompt in data.get("characters", []):
            for char in project.characters:
                if char.name == char_prompt.get("name"):
                    char.prompt = char_prompt.get("prompt", "")
        
        # 更新场景提示词
        for scene_prompt in data.get("scenes", []):
            for scene in project.scenes:
                if scene.id == scene_prompt.get("id"):
                    scene.prompt = scene_prompt.get("prompt", "")
        
        # 更新道具提示词
        for prop_prompt in data.get("props", []):
            for prop in project.props:
                if prop.name == prop_prompt.get("name"):
                    prop.prompt = prop_prompt.get("prompt", "")
    
    async def _stage_assets_image(self, project: DramaProject):
        """步骤2b-3: 细纲设计 + 提示词生成 + 资产图批量产出"""
        await self._stage_detailed(project)
        await self._stage_prompts(project)
        
        # 调用图片 API 生成资产图
        tool = tool_registry.get("generate_image")
        if not tool:
            raise RuntimeError("generate_image 工具不可用")
        
        # 风格画布参数（画布模块一致性锁）
        canvas_kwargs = {
            "style": project.style or None,
            "seed": project.seed or None,
            "negative_prompt": project.negative_prompt or None,
        }
        
        # 生成角色图片
        for char in project.characters:
            if char.prompt and not char.image_url:
                try:
                    result = await tool.execute(
                        prompt=char.prompt, size="2K", ratio="3:4", **canvas_kwargs
                    )
                    if result.get("url"):
                        char.image_url = result["url"]
                        await event_bus.emit_async(Event(
                            name="drama_asset_generated",
                            data={"project_id": project.id, "type": "character", "name": char.name, "url": result["url"]}
                        ))
                except Exception as e:
                    print(f"生成角色图片失败: {char.name} - {e}")
        
        # 生成场景图片
        for scene in project.scenes:
            if scene.prompt and not scene.image_url:
                try:
                    result = await tool.execute(
                        prompt=scene.prompt, size="2K", ratio="16:9", **canvas_kwargs
                    )
                    if result.get("url"):
                        scene.image_url = result["url"]
                        await event_bus.emit_async(Event(
                            name="drama_asset_generated",
                            data={"project_id": project.id, "type": "scene", "name": scene.name, "url": result["url"]}
                        ))
                except Exception as e:
                    print(f"生成场景图片失败: {scene.name} - {e}")
        
        # 生成道具图片
        for prop in project.props:
            if prop.prompt and not prop.image_url:
                try:
                    result = await tool.execute(
                        prompt=prop.prompt, size="2K", ratio="1:1", **canvas_kwargs
                    )
                    if result.get("url"):
                        prop.image_url = result["url"]
                        await event_bus.emit_async(Event(
                            name="drama_asset_generated",
                            data={"project_id": project.id, "type": "prop", "name": prop.name, "url": result["url"]}
                        ))
                except Exception as e:
                    print(f"生成道具图片失败: {prop.name} - {e}")
    
    async def _stage_storyboard(self, project: DramaProject):
        """阶段6: 分镜提示词生成"""
        # 构建资产描述
        chars_desc = "\n".join([
            f"- {c.name}: {c.appearance}" for c in project.characters if c.image_url
        ])
        
        scenes_desc = "\n".join([
            f"- {s.id} ({s.name}): {s.description}" for s in project.scenes if s.image_url
        ])
        
        system_prompt = f"""你是一个专业的分镜师。根据细纲和已有资产，生成详细的分镜脚本。

可用角色（保持外貌一致）：
{chars_desc}

可用场景：
{scenes_desc}

输出格式（JSON）：
{{
    "episodes": [
        {{
            "episode_id": "ep_1",
            "shots": [
                {{
                    "id": "shot_e1_s1",
                    "scene_id": "场景ID",
                    "description": "镜头描述（中文）",
                    "dialogue": "对白（如有）",
                    "action": "动作描述",
                    "camera": "镜头运动（推/拉/摇/移/跟/固定）",
                    "duration": 5,
                    "characters": ["出场角色名"],
                    "props": ["使用道具名"],
                    "image_prompt": "图片生成提示词（英文，详细描述画面，包含角色外貌关键词保持一致性）",
                    "video_prompt": "视频生成提示词（英文，描述动态效果和镜头运动）"
                }}
            ]
        }}
    ]
}}"""
        
        user_prompt = f"""标题：{project.title}
细纲：
{project.detailed_outline}

请为每集生成分镜脚本，每个镜头3-8秒。"""
        
        response = await llm_client.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        
        data = json.loads(self._extract_json(response))
        
        for ep_data in data.get("episodes", []):
            ep_id = ep_data.get("episode_id", "")
            
            # 找到对应剧集
            episode = None
            for e in project.episodes:
                if e.id == ep_id:
                    episode = e
                    break
            
            for shot_data in ep_data.get("shots", []):
                shot = Shot(
                    id=shot_data.get("id", f"shot_{len(project.shots)+1}"),
                    episode_id=ep_id,
                    scene_id=shot_data.get("scene_id", ""),
                    description=shot_data.get("description", ""),
                    dialogue=shot_data.get("dialogue", ""),
                    action=shot_data.get("action", ""),
                    camera=shot_data.get("camera", ""),
                    duration=shot_data.get("duration", 5),
                    characters=shot_data.get("characters", []),
                    props=shot_data.get("props", []),
                    image_prompt=shot_data.get("image_prompt", ""),
                    video_prompt=shot_data.get("video_prompt", ""),
                )
                project.shots.append(shot)
                if episode:
                    episode.shots.append(shot.id)
    
    async def _stage_keyframe(self, project: DramaProject):
        """步骤5: 关键帧生成 — 为每个分镜 shot 生成静态预览图"""
        tool = tool_registry.get("generate_image")
        if not tool:
            raise RuntimeError("generate_image 工具不可用")
        
        canvas_kwargs = {
            "style": project.style or None,
            "seed": project.seed or None,
            "negative_prompt": project.negative_prompt or None,
        }
        
        # 收集相关角色参考图（用于 img2img 锁定一致性）
        ref_images_map = {}
        for char in project.characters:
            if char.image_url:
                ref_images_map[char.name] = char.image_url
        
        generated_count = 0
        for shot in project.shots:
            if shot.image_url or not shot.image_prompt:
                continue
            
            shot.status = "generating"
            try:
                # 收集该镜头出场角色的参考图
                ref_images = [ref_images_map[c] for c in shot.characters if c in ref_images_map][:3]
                
                if ref_images:
                    img_tool = tool_registry.get("generate_image_with_reference")
                    result = await img_tool.execute(
                        prompt=shot.image_prompt,
                        reference_images=ref_images,
                        size="2K",
                        ratio="16:9",
                        **canvas_kwargs,
                    ) if img_tool else None
                else:
                    result = await tool.execute(
                        prompt=shot.image_prompt,
                        size="2K",
                        ratio="16:9",
                        **canvas_kwargs,
                    )
                
                if result.get("url"):
                    shot.image_url = result["url"]
                    shot.status = "done"
                    generated_count += 1
                    await event_bus.emit_async(Event(
                        name="drama_keyframe_generated",
                        data={"project_id": project.id, "shot_id": shot.id, "url": result["url"]}
                    ))
            except Exception as e:
                print(f"生成关键帧失败: {shot.id} - {e}")
        
        print(f"[keyframe] 生成完成: {generated_count}/{len(project.shots)} 个镜头")
    
    async def _stage_videos(self, project: DramaProject):
        """步骤6: 分镜视频生成"""
        video_tool = tool_registry.get("generate_video")
        img_tool = tool_registry.get("generate_image_with_reference")
        
        if not video_tool:
            raise RuntimeError("generate_video 工具不可用")
        
        # 风格画布参数（画布模块一致性锁）
        canvas_kwargs = {
            "style": project.style or None,
            "seed": project.seed or None,
            "negative_prompt": project.negative_prompt or None,
        }
        
        for shot in project.shots:
            if shot.video_url or shot.status == "done":
                continue
            
            shot.status = "generating"
            
            try:
                # 先生成分镜图片（如果没有）
                if not shot.image_url and shot.image_prompt:
                    if img_tool:
                        # 收集相关角色参考图
                        ref_images = []
                        for char_name in shot.characters:
                            for char in project.characters:
                                if char.name == char_name and char.image_url:
                                    ref_images.append(char.image_url)
                                    break
                        
                        if ref_images:
                            result = await img_tool.execute(
                                prompt=shot.image_prompt,
                                reference_images=ref_images[:3],
                                size="2K",
                                ratio="16:9",
                                **canvas_kwargs,
                            )
                        else:
                            result = await tool_registry.get("generate_image").execute(
                                prompt=shot.image_prompt,
                                size="2K",
                                ratio="16:9",
                                **canvas_kwargs,
                            )
                        
                        if result.get("url"):
                            shot.image_url = result["url"]
                    else:
                        result = await tool_registry.get("generate_image").execute(
                            prompt=shot.image_prompt,
                            size="2K",
                            ratio="16:9",
                            **canvas_kwargs,
                        )
                        if result.get("url"):
                            shot.image_url = result["url"]
                
                # 生成视频
                video_prompt = shot.video_prompt or shot.description
                result = await video_tool.execute(
                    prompt=video_prompt,
                    image_url=shot.image_url if shot.image_url else None,
                    duration=shot.duration,
                    ratio="16:9",
                    poll=True,
                    **canvas_kwargs,
                )
                
                if result.get("url"):
                    shot.video_url = result["url"]
                    shot.status = "done"
                    await event_bus.emit_async(Event(
                        name="drama_video_generated",
                        data={"project_id": project.id, "shot_id": shot.id, "url": result["url"]}
                    ))
                elif result.get("video_id"):
                    shot.video_id = result["video_id"]
                    
            except Exception as e:
                shot.status = "pending"
                print(f"生成视频失败: {shot.id} - {e}")
    
    async def _stage_compose(self, project: DramaProject):
        """阶段8: TTS配音 + FFmpeg合成完整单集"""
        output_dir = os.path.join(project.output_dir or "output", project.id)
        os.makedirs(output_dir, exist_ok=True)
        
        for episode in project.episodes:
            episode_shots = []
            for shot_id in episode.shots:
                for shot in project.shots:
                    if shot.id == shot_id:
                        episode_shots.append(shot)
            
            if not episode_shots:
                continue
            
            # 按镜号排序
            episode_shots.sort(key=lambda s: s.id)
            
            # Step 1: TTS配音
            print(f"[compose] 生成配音: {episode.id}, {len(episode_shots)}个镜头")
            tts_results = await tts_generator.generate_episode_audio(
                shots=[{
                    "shot_id": s.id,
                    "dialogue": s.dialogue,
                } for s in episode_shots],
                voice=project.voice or "male",
            )
            
            # 为每个镜头关联音频路径
            shot_data = []
            for shot in episode_shots:
                shot_dict = {
                    "shot_id": shot.id,
                    "video_url": shot.video_url or "",
                    "audio_path": tts_results.get(shot.id, ""),
                    "dialogue": shot.dialogue,
                    "duration": shot.duration,
                }
                shot_data.append(shot_dict)
            
            # Step 2: FFmpeg合成
            episode_output = os.path.join(output_dir, f"{episode.id}.mp4")
            print(f"[compose] 合成视频: {episode_output}")
            
            try:
                result_path = video_composer.compose_episode(
                    shots=shot_data,
                    output_path=episode_output,
                    transition="fade",
                    transition_duration=0.5,
                    subtitle_style=(
                        {"font_name": project.subtitle_font}
                        if project.subtitle_font else None
                    ),
                )
                if result_path and os.path.exists(result_path):
                    episode.video_url = result_path
                    episode.total_duration = sum(s.duration for s in episode_shots)
                    print(f"[compose] 合成完成: {result_path}")
                else:
                    print(f"[compose] 合成失败，使用拼接列表记录")
                    episode.video_url = json.dumps({
                        "shot_count": len(episode_shots),
                        "total_duration": sum(s.duration for s in episode_shots),
                        "shots": [s.id for s in episode_shots],
                    }, ensure_ascii=False)
            except Exception as e:
                print(f"[compose] FFmpeg合成异常: {e}")
                episode.video_url = json.dumps({
                    "error": str(e),
                    "shot_count": len(episode_shots),
                }, ensure_ascii=False)
        
        # 项目总结
        all_videos = [s for s in project.shots if s.video_url]
        composed_episodes = [ep for ep in project.episodes if ep.video_url and not str(ep.video_url).startswith("{")]
        project.output_url = json.dumps({
            "total_shots": len(project.shots),
            "completed_shots": len(all_videos),
            "total_duration": sum(s.duration for s in all_videos),
            "episodes": len(project.episodes),
            "composed_episodes": len(composed_episodes),
            "output_dir": output_dir,
        }, ensure_ascii=False)
    
    def _extract_json(self, text: str) -> str:
        """从LLM响应中提取JSON，带容错处理"""
        import re
        
        # 尝试提取代码块中的JSON
        if "```json" in text:
            json_str = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            json_str = text.split("```")[1].split("```")[0].strip()
        else:
            json_str = text.strip()
        
        # 尝试修复常见问题：尾部逗号
        json_str = re.sub(r',\s*([}\]])', r'\1', json_str)
        
        # 尝试解析验证
        try:
            json.loads(json_str)
            return json_str
        except json.JSONDecodeError:
            # 如果解析失败，尝试找到第一个{和最后一个}
            start = json_str.find('{')
            end = json_str.rfind('}')
            if start != -1 and end != -1 and end > start:
                candidate = json_str[start:end+1]
                try:
                    json.loads(candidate)
                    return candidate
                except:
                    pass
            # 返回原始字符串，让调用者处理错误
            return json_str


# 全局流水线实例
drama_pipeline = DramaPipeline()
