"""
视频生成工具
"""
import json
import time
import asyncio
import urllib.request
import urllib.error
import urllib.parse
from typing import Any, Dict, Optional
from datetime import datetime
from core.config import get_config
from core.tools import Tool, ToolDefinition, ToolParameter, tool_registry
from core.events import event_bus, MediaGenerated
from core.storage import media_store


class Text2VideoTool(Tool):
    """文生视频 / 图生视频 / 多图生视频工具"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="generate_video",
            description="根据文本描述生成视频，支持文生视频、单图生视频、多图关键帧动画",
            parameters=[
                ToolParameter(
                    name="prompt",
                    type="string",
                    description="视频生成的文本描述",
                    required=True,
                ),
                ToolParameter(
                    name="image_url",
                    type="string",
                    description="可选，单图生视频的输入图像 URL",
                    required=False,
                ),
                ToolParameter(
                    name="images",
                    type="array",
                    description="可选，多图关键帧动画的输入图像 URL 数组",
                    required=False,
                ),
                ToolParameter(
                    name="mode",
                    type="string",
                    description="生成模式：keyframes 为关键帧动画模式",
                    required=False,
                    enum=["keyframes"],
                ),
                ToolParameter(
                    name="duration",
                    type="number",
                    description="视频时长（秒）：3秒=81帧, 5秒=121帧, 10秒=241帧, 18秒=441帧",
                    required=False,
                    default=5,
                ),
                ToolParameter(
                    name="ratio",
                    type="string",
                    description="视频宽高比",
                    required=False,
                    default="16:9",
                    enum=["16:9", "9:16", "1:1", "4:3", "3:4"],
                ),
                ToolParameter(
                    name="negative_prompt",
                    type="string",
                    description="反向提示词，描述需要避免的内容",
                    required=False,
                ),
                ToolParameter(
                    name="seed",
                    type="number",
                    description="随机种子，用于生成可复现结果",
                    required=False,
                ),
                ToolParameter(
                    name="style",
                    type="string",
                    description="风格画布 token，追加到 prompt 末尾以统一视觉风格",
                    required=False,
                ),
            ],
        )
    
    def _snap_frames(self, n: int, fps: int) -> int:
        """规整帧数到 Agnes 要求的 8n+1"""
        n = max(9, min(441, n))
        n = 8 * round((n - 1) / 8) + 1
        return max(9, min(441, n))
    
    def _ratio_to_size(self, ratio: str) -> tuple:
        """根据宽高比返回默认尺寸"""
        sizes = {
            "16:9": (1152, 768),
            "9:16": (768, 1152),
            "1:1": (768, 768),
            "4:3": (1024, 768),
            "3:4": (768, 1024),
        }
        return sizes.get(ratio, (1152, 768))
    
    def _convert_base64_to_url(self, base64_str: str) -> str:
        """将 base64 转换为可访问的 URL（直接返回原字符串，如果已经是 URL）"""
        if base64_str.startswith("http"):
            return base64_str
        # base64 格式，API 可能支持直接使用
        return base64_str
    
    async def _create_task(
        self,
        prompt: str,
        image: Optional[str] = None,
        images: Optional[list] = None,
        mode: Optional[str] = None,
        num_frames: int = 121,
        frame_rate: int = 24,
        ratio: str = "16:9",
        negative_prompt: Optional[str] = None,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        """创建视频生成任务"""
        config = get_config()
        url = f"{config.agnes.base_url}/videos"
        
        w, h = self._ratio_to_size(ratio)
        
        body = {
            "model": config.video.model,
            "prompt": prompt,
            "height": h,
            "width": w,
            "num_frames": num_frames,
            "frame_rate": frame_rate,
        }
        
        # 单图生视频
        if image:
            body["image"] = self._convert_base64_to_url(image)
        
        # 多图关键帧动画
        if images and len(images) > 1:
            body["extra_body"] = {
                "image": [self._convert_base64_to_url(img) for img in images],
                "mode": "keyframes",
            }
        
        if negative_prompt:
            body["negative_prompt"] = negative_prompt
        if seed is not None:
            body["seed"] = seed
        
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {config.agnes.api_key}",
            },
            method="POST",
        )
        
        try:
            with urllib.request.urlopen(req, timeout=config.agnes.timeout) as r:
                resp = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:400]
            raise RuntimeError(f"创建视频任务 HTTP {e.code}: {detail}")
        
        if isinstance(resp, dict) and "error" in resp:
            raise RuntimeError(f"创建视频任务错误: {resp['error']}")
        
        video_id = (resp or {}).get("video_id")
        if not video_id:
            raise RuntimeError(f"未返回 video_id: {str(resp)[:300]}")
        
        return resp
    
    async def _poll_result(self, video_id: str) -> Dict[str, Any]:
        """轮询视频生成结果"""
        config = get_config()
        root_url = config.agnes.base_url.rstrip("/").rsplit("/v1", 1)[0]
        url = f"{root_url}/agnesapi?video_id={urllib.parse.quote(str(video_id))}"
        
        deadline = time.time() + config.video.poll_timeout
        
        while True:
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "Authorization": f"Bearer {config.agnes.api_key}",
                    },
                    method="GET",
                )
                with urllib.request.urlopen(req, timeout=60) as r:
                    last = json.loads(r.read().decode("utf-8"))
            except Exception as e:
                last = {"status": "polling_error", "error": str(e)}
            
            if isinstance(last, dict):
                st = last.get("status")
                if st in ("completed", "failed"):
                    return last
            
            if time.time() >= deadline:
                return last or {"status": "timeout"}
            
            await asyncio.sleep(config.video.poll_interval)
    
    async def execute(
        self,
        prompt: str,
        image_url: Optional[str] = None,
        images: Optional[list] = None,
        mode: Optional[str] = None,
        duration: float = 5,
        ratio: str = "16:9",
        negative_prompt: Optional[str] = None,
        seed: Optional[int] = None,
        style: Optional[str] = None,
        poll: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        config = get_config()
        
        # 风格画布：追加风格 token，统一视觉调性
        if style:
            prompt = f"{prompt}, {style}"
        
        # 计算帧数
        frame_rate = config.video.default_fps
        num_frames = self._snap_frames(round(duration * frame_rate), frame_rate)
        
        # 创建任务
        created = await self._create_task(
            prompt=prompt,
            image=image_url,
            images=images,
            mode=mode,
            num_frames=num_frames,
            frame_rate=frame_rate,
            ratio=ratio,
            negative_prompt=negative_prompt,
            seed=seed,
        )
        
        video_id = created.get("video_id")
        
        mode = "keyframes" if images and len(images) > 1 else ("img2vid" if image_url else "text2vid")
        
        result = {
            "video_id": video_id,
            "task_id": created.get("task_id"),
            "status": created.get("status", "queued"),
            "prompt": prompt,
            "ratio": ratio,
            "duration": duration,
            "num_frames": num_frames,
            "frame_rate": frame_rate,
            "mode": mode,
        }
        
        # 立即保存一条 queued 状态的记录
        media_store.add(
            url="",
            media_type="video",
            prompt=prompt,
            ratio=ratio,
            duration=duration,
            video_id=video_id,
            status="queued",
            mode=mode
        )
        
        # 轮询结果
        if poll:
            final = await self._poll_result(video_id)
            result["status"] = final.get("status", result["status"])
            result["url"] = final.get("url", "")
            result["error"] = final.get("error")
            
            # 更新记录状态
            if result["status"] == "completed" and result.get("url"):
                media_store.update_video(video_id, {
                    "url": result["url"],
                    "status": "completed"
                })
                await event_bus.emit_async(MediaGenerated(
                    name="media_generated",
                    data={
                        "media_type": "video",
                        "url": result["url"],
                        "prompt": prompt,
                        "ratio": ratio,
                    }
                ))
            elif result["status"] == "failed":
                media_store.update_video(video_id, {
                    "status": "failed",
                    "error": result.get("error", "")
                })
        
        return result


class VideoStatusTool(Tool):
    """查询视频状态工具"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="get_video_status",
            description="查询视频生成任务的状态",
            parameters=[
                ToolParameter(
                    name="video_id",
                    type="string",
                    description="视频 ID",
                    required=True,
                ),
            ],
        )
    
    async def execute(self, video_id: str, **kwargs) -> Dict[str, Any]:
        config = get_config()
        root_url = config.agnes.base_url.rstrip("/").rsplit("/v1", 1)[0]
        url = f"{root_url}/agnesapi?video_id={urllib.parse.quote(str(video_id))}"
        
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "Authorization": f"Bearer {config.agnes.api_key}",
                },
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                resp = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            return {"video_id": video_id, "status": "error", "error": str(e)}
        
        return {
            "video_id": video_id,
            "status": resp.get("status"),
            "url": resp.get("url"),
            "error": resp.get("error"),
        }


def register_video_tools():
    """注册视频生成工具"""
    tool_registry.register(Text2VideoTool())
    tool_registry.register(VideoStatusTool())
