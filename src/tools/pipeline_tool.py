"""
短剧流水线工具 - 让Agent可以调用流水线
"""
import json
from typing import Any, Dict, Optional
from core.tools import Tool, ToolDefinition, ToolParameter, tool_registry
from pipeline.orchestrator import DramaPipeline, run_drama_pipeline
from pipeline.models import PipelineConfig


class DramaPipelineTool(Tool):
    """短剧流水线工具 - 一键生成短剧"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="generate_drama",
            description="一键生成短剧：从创意→剧本→分镜→生图→生视频→合成，全自动流水线",
            parameters=[
                ToolParameter(
                    name="title",
                    type="string",
                    description="短剧标题",
                    required=False,
                    default="AI短剧",
                ),
                ToolParameter(
                    name="genre",
                    type="string",
                    description="题材类型",
                    required=False,
                    default="奇幻",
                    enum=["奇幻", "科幻", "爱情", "悬疑", "喜剧", "动作", "古装", "现代", "都市"],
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
                ToolParameter(
                    name="image_ratio",
                    type="string",
                    description="图片/视频宽高比",
                    required=False,
                    default="16:9",
                    enum=["16:9", "9:16", "1:1", "4:3", "3:4"],
                ),
            ],
        )
    
    async def execute(
        self,
        title: str = "AI短剧",
        genre: str = "奇幻",
        theme: str = "成长",
        target_duration: float = 60,
        image_ratio: str = "16:9",
        **kwargs
    ) -> Dict[str, Any]:
        config = PipelineConfig(
            title=title,
            genre=genre,
            theme=theme,
            target_duration=target_duration,
            image_ratio=image_ratio,
            video_ratio=image_ratio,
        )
        
        pipeline = DramaPipeline(config)
        result = await pipeline.run()
        
        return {
            "pipeline_id": result.pipeline_id,
            "title": result.config.title,
            "status": result.status,
            "stages": {
                k: {"status": v.status, "error": v.error}
                for k, v in result.stage_results.items()
            },
            "output_video_url": result.output_video_url,
            "total_shots": len(result.script.shots) if result.script else 0,
            "total_duration": result.script.total_duration if result.script else 0,
        }


class DramaPipelineStatusTool(Tool):
    """查询流水线状态工具"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="get_drama_status",
            description="查询短剧流水线的执行状态",
            parameters=[
                ToolParameter(
                    name="pipeline_id",
                    type="string",
                    description="流水线ID",
                    required=True,
                ),
            ],
        )
    
    async def execute(self, pipeline_id: str, **kwargs) -> Dict[str, Any]:
        # TODO: 从存储中查询流水线状态
        # 目前返回占位信息
        return {
            "pipeline_id": pipeline_id,
            "status": "查询功能待实现",
            "message": "请使用pipeline对象直接查询状态",
        }


def register_pipeline_tools():
    """注册流水线工具"""
    tool_registry.register(DramaPipelineTool())
    tool_registry.register(DramaPipelineStatusTool())
