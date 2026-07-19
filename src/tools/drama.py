"""
短剧生成工具集
"""
import json
import asyncio
from typing import Any, Dict, List, Optional
from core.tools import Tool, ToolDefinition, ToolParameter, tool_registry
from pipeline.orchestrator import DramaPipeline, run_drama_pipeline
from pipeline.models import PipelineConfig, PipelineStage, PipelineResult


# 简单的项目存储（内存）
_drama_projects: Dict[str, PipelineResult] = {}


class CreateDramaTool(Tool):
    """创建短剧项目"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="create_drama",
            description="创建一个新的短剧项目",
            parameters=[
                ToolParameter(
                    name="title",
                    type="string",
                    description="短剧标题",
                    required=True,
                ),
                ToolParameter(
                    name="genre",
                    type="string",
                    description="类型（如：都市爱情、悬疑、奇幻、喜剧等）",
                    required=False,
                    default="奇幻",
                ),
                ToolParameter(
                    name="theme",
                    type="string",
                    description="主题（如：成长、复仇、爱情等）",
                    required=False,
                    default="成长",
                ),
                ToolParameter(
                    name="target_duration",
                    type="number",
                    description="目标时长（秒），默认60秒",
                    required=False,
                    default=60,
                ),
                ToolParameter(
                    name="style",
                    type="string",
                    description="视觉风格（如：电影感、动漫风、写实风等）",
                    required=False,
                ),
            ],
        )
    
    async def execute(
        self,
        title: str,
        genre: str = "奇幻",
        theme: str = "成长",
        target_duration: float = 60,
        style: str = "",
        **kwargs
    ) -> Dict[str, Any]:
        from datetime import datetime
        pipeline_id = f"drama_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        config = PipelineConfig(
            title=title,
            genre=genre,
            theme=theme,
            target_duration=target_duration,
        )
        
        # 创建一个占位的PipelineResult
        result = PipelineResult(
            pipeline_id=pipeline_id,
            config=config,
            status="created",
        )
        
        _drama_projects[pipeline_id] = result
        
        return {
            "project_id": pipeline_id,
            "title": title,
            "genre": genre,
            "theme": theme,
            "target_duration": target_duration,
            "status": "created",
        }


class RunDramaPipelineTool(Tool):
    """执行短剧流水线"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="run_drama_pipeline",
            description="执行短剧生成流水线（从创意到产出）",
            parameters=[
                ToolParameter(
                    name="project_id",
                    type="string",
                    description="短剧项目 ID（可选，不传则使用新参数创建）",
                    required=False,
                ),
                ToolParameter(
                    name="title",
                    type="string",
                    description="短剧标题（当project_id为空时使用）",
                    required=False,
                ),
                ToolParameter(
                    name="genre",
                    type="string",
                    description="题材类型",
                    required=False,
                    default="奇幻",
                ),
                ToolParameter(
                    name="theme",
                    type="string",
                    description="主题",
                    required=False,
                    default="成长",
                ),
                ToolParameter(
                    name="target_duration",
                    type="number",
                    description="目标总时长（秒），默认60秒",
                    required=False,
                    default=60,
                ),
            ],
        )
    
    async def execute(
        self,
        project_id: Optional[str] = None,
        title: str = "AI短剧",
        genre: str = "奇幻",
        theme: str = "成长",
        target_duration: float = 60,
        **kwargs
    ) -> Dict[str, Any]:
        # 如果有project_id，使用现有项目配置
        if project_id and project_id in _drama_projects:
            existing = _drama_projects[project_id]
            config = existing.config
        else:
            config = PipelineConfig(
                title=title,
                genre=genre,
                theme=theme,
                target_duration=target_duration,
            )
        
        pipeline = DramaPipeline(config)
        result = await pipeline.run()
        
        # 保存结果
        _drama_projects[result.pipeline_id] = result
        
        return result.to_dict()


class GetDramaTool(Tool):
    """获取短剧项目详情"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="get_drama",
            description="获取短剧项目的详细信息",
            parameters=[
                ToolParameter(
                    name="project_id",
                    type="string",
                    description="短剧项目 ID",
                    required=True,
                ),
            ],
        )
    
    async def execute(self, project_id: str, **kwargs) -> Dict[str, Any]:
        if project_id not in _drama_projects:
            return {"error": f"项目不存在: {project_id}"}
        
        result = _drama_projects[project_id]
        return result.to_dict()


class ListDramasTool(Tool):
    """列出所有短剧项目"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="list_dramas",
            description="列出所有短剧项目",
            parameters=[],
        )
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        projects = list(_drama_projects.values())
        return {
            "projects": [p.to_dict() for p in projects],
            "total": len(projects),
        }


class EditDramaShotTool(Tool):
    """编辑短剧分镜"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="edit_drama_shot",
            description="编辑短剧项目的分镜信息",
            parameters=[
                ToolParameter(
                    name="project_id",
                    type="string",
                    description="短剧项目 ID",
                    required=True,
                ),
                ToolParameter(
                    name="shot_id",
                    type="number",
                    description="分镜 ID（序号）",
                    required=True,
                ),
                ToolParameter(
                    name="image_prompt",
                    type="string",
                    description="更新图像生成提示词",
                    required=False,
                ),
                ToolParameter(
                    name="video_prompt",
                    type="string",
                    description="更新视频生成提示词",
                    required=False,
                ),
                ToolParameter(
                    name="duration",
                    type="number",
                    description="更新镜头时长（秒）",
                    required=False,
                ),
                ToolParameter(
                    name="dialogue",
                    type="string",
                    description="更新台词",
                    required=False,
                ),
            ],
        )
    
    async def execute(
        self,
        project_id: str,
        shot_id: int,
        image_prompt: Optional[str] = None,
        video_prompt: Optional[str] = None,
        duration: Optional[float] = None,
        dialogue: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        if project_id not in _drama_projects:
            return {"error": f"项目不存在: {project_id}"}
        
        result = _drama_projects[project_id]
        if not result.script:
            return {"error": "项目尚未生成剧本"}
        
        for shot in result.script.shots:
            if shot.shot_id == shot_id:
                if image_prompt is not None:
                    shot.image_prompt = image_prompt
                if video_prompt is not None:
                    shot.video_prompt = video_prompt
                if duration is not None:
                    shot.duration = duration
                if dialogue is not None:
                    shot.dialogue = dialogue
                return {"status": "success", "shot_id": shot_id}
        
        return {"error": f"分镜不存在: {shot_id}"}


class RegenerateDramaShotTool(Tool):
    """重新生成短剧分镜的图像/视频"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="regenerate_drama_shot",
            description="重新生成短剧项目的某个分镜的图像或视频",
            parameters=[
                ToolParameter(
                    name="project_id",
                    type="string",
                    description="短剧项目 ID",
                    required=True,
                ),
                ToolParameter(
                    name="shot_id",
                    type="number",
                    description="分镜 ID（序号）",
                    required=True,
                ),
                ToolParameter(
                    name="media_type",
                    type="string",
                    description="要重新生成的媒体类型",
                    required=True,
                    enum=["image", "video"],
                ),
            ],
        )
    
    async def execute(
        self,
        project_id: str,
        shot_id: int,
        media_type: str,
        **kwargs
    ) -> Dict[str, Any]:
        if project_id not in _drama_projects:
            return {"error": f"项目不存在: {project_id}"}
        
        result = _drama_projects[project_id]
        if not result.script:
            return {"error": "项目尚未生成剧本"}
        
        shot = None
        for s in result.script.shots:
            if s.shot_id == shot_id:
                shot = s
                break
        
        if not shot:
            return {"error": f"分镜不存在: {shot_id}"}
        
        try:
            if media_type == "image" and shot.image_prompt:
                tool = tool_registry.get("generate_image")
                if tool:
                    res = await tool.execute(
                        prompt=shot.image_prompt,
                        size="2K",
                        ratio="16:9",
                    )
                    if res.get("status") == "success":
                        shot.image_url = res["result"].get("url")
                        return {"status": "success", "url": shot.image_url}
            
            elif media_type == "video" and (shot.video_prompt or shot.image_url):
                tool = tool_registry.get("generate_video")
                if tool:
                    res = await tool.execute(
                        prompt=shot.video_prompt or shot.description,
                        image_url=shot.image_url,
                        duration=shot.duration,
                        ratio="16:9",
                    )
                    if res.get("status") == "success":
                        shot.video_url = res["result"].get("url")
                        return {"status": "success", "url": shot.video_url}
            
            return {"error": f"无法重新生成: {media_type}"}
            
        except Exception as e:
            return {"error": str(e)}


def register_drama_tools():
    """注册短剧工具"""
    tool_registry.register(CreateDramaTool())
    tool_registry.register(RunDramaPipelineTool())
    tool_registry.register(GetDramaTool())
    tool_registry.register(ListDramasTool())
    tool_registry.register(EditDramaShotTool())
    tool_registry.register(RegenerateDramaShotTool())
