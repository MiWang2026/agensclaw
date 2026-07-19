"""
异步媒体生成任务管理器
为 WebUI 生图/生视频模块提供独立的异步任务轮询支持
"""
import asyncio
import uuid
import os
import json
from typing import Dict, Optional, Any
from datetime import datetime


# ==================== 异步任务存储 ====================
_async_image_tasks: Dict[str, Dict[str, Any]] = {}
_async_video_tasks: Dict[str, Dict[str, Any]] = {}

# 使用脚本所在绝对路径，避免 os.getcwd() 导致的路径问题
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_TASK_DIR = os.path.join(_SCRIPT_DIR, '..', '..', '..', '_media_async_tasks')


def _get_task_dir(task_type: str) -> str:
    """获取任务存储目录"""
    base_dir = _BASE_TASK_DIR
    task_dir = os.path.join(base_dir, task_type)
    os.makedirs(task_dir, exist_ok=True)
    return task_dir


# ==================== 图片生成 ====================

class ImageTaskManager:
    """图片异步生成任务管理器"""
    
    @staticmethod
    def submit(prompt: str, reference_images: list = None, size: str = "2K", ratio: str = "4:3") -> str:
        """提交图片生成任务，返回 task_id"""
        task_id = f"img_{uuid.uuid4().hex[:12]}"
        task_dir = _get_task_dir('images')
        task_file = os.path.join(task_dir, f"{task_id}.json")
        
        task_info = {
            "task_id": task_id,
            "status": "pending",  # pending, running, completed, failed
            "progress": 0,
            "prompt": prompt,
            "reference_images": reference_images or [],
            "size": size,
            "ratio": ratio,
            "result_url": None,
            "error": None,
            "created_at": datetime.now().isoformat(),
            "completed_at": None,
        }
        
        # 持久化任务状态到文件
        with open(task_file, 'w', encoding='utf-8') as f:
            json.dump(task_info, f, ensure_ascii=False, indent=2)
        
        _async_image_tasks[task_id] = task_info
        
        # 启动后台协程执行（在当前事件循环）
        asyncio.create_task(ImageTaskManager._execute_background(task_id))
        
        return task_id
    
    @staticmethod
    async def _execute_background(task_id: str):
        """后台执行图片生成（在线程池中运行，避免阻塞主事件循环）"""
        try:
            # 标记为运行中
            task_info = _async_image_tasks[task_id]
            task_info["status"] = "running"
            task_info["progress"] = 30
            
            # 确保工具已注册（使用 core.tools.tool_registry）
            from core.tools import tool_registry
            if not tool_registry.get("generate_image"):
                from tools.image import register_image_tools
                register_image_tools()
            
            img_tool_name = "generate_image_with_reference" if task_info["reference_images"] else "generate_image"
            img_tool = tool_registry.get(img_tool_name)
            
            if not img_tool:
                raise RuntimeError(f"图片工具不可用: {img_tool_name}")
            
            kwargs = {
                "prompt": task_info["prompt"],
                "size": task_info["size"],
                "ratio": task_info["ratio"],
            }
            
            if task_info["reference_images"]:
                kwargs["reference_images"] = task_info["reference_images"]
            
            # 关键修复：img_tool.execute() 虽然声明为 async def，但内部调用的是同步的 urllib.request.urlopen()
            # 如果不放在线程池里，会在整个生成期间（1-3 分钟）阻塞 FastAPI 的事件循环
            # 导致所有轮询请求 / 网页加载全部卡死
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                lambda: asyncio.run(img_tool.execute(**kwargs))
            )
            
            # 完成
            task_info["progress"] = 100
            task_info["status"] = "completed"
            task_info["result_url"] = result.get("url")
            task_info["completed_at"] = datetime.now().isoformat()
            
            print(f"[ImageTask] {task_id} 完成，结果 URL: {result.get('url')}")
            
        except Exception as e:
            task_info = _async_image_tasks.get(task_id)
            if task_info:
                task_info["status"] = "failed"
                task_info["error"] = str(e)
                task_info["completed_at"] = datetime.now().isoformat()
                print(f"[ImageTask] {task_id} 失败: {e}")
        
        finally:
            # 更新文件
            task_dir = _get_task_dir('images')
            task_file = os.path.join(task_dir, f"{task_id}.json")
            with open(task_file, 'w', encoding='utf-8') as f:
                json.dump(_async_image_tasks[task_id], f, ensure_ascii=False, indent=2)
    
    @staticmethod
    def get(task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务状态"""
        return _async_image_tasks.get(task_id)


# ==================== 视频生成 ====================

class VideoTaskManager:
    """视频异步生成任务管理器"""
    
    @staticmethod
    def submit(prompt: str, duration: float = 5, ratio: str = "16:9", 
               image_url: str = None, images: list = None, mode: str = None) -> str:
        """提交视频生成任务，返回 task_id"""
        task_id = f"vid_{uuid.uuid4().hex[:12]}"
        task_dir = _get_task_dir('videos')
        task_file = os.path.join(task_dir, f"{task_id}.json")
        
        task_info = {
            "task_id": task_id,
            "status": "queued",  # queued, processing, completed, failed
            "progress": 0,
            "prompt": prompt,
            "duration": duration,
            "ratio": ratio,
            "image_url": image_url,
            "images": images or [],
            "mode": mode,
            "result_url": None,
            "video_id": None,
            "error": None,
            "created_at": datetime.now().isoformat(),
            "completed_at": None,
        }
        
        # 持久化
        with open(task_file, 'w', encoding='utf-8') as f:
            json.dump(task_info, f, ensure_ascii=False, indent=2)
        
        _async_video_tasks[task_id] = task_info
        
        # 启动后台协程
        asyncio.create_task(VideoTaskManager._execute_background(task_id))
        
        return task_id
    
    @staticmethod
    async def _execute_background(task_id: str):
        """后台执行视频生成（直接在当前事件循环）"""
        try:
            task_info = _async_video_tasks[task_id]
            task_info["status"] = "processing"
            task_info["progress"] = 20
            
            # 确保工具已注册
            from core.tools import tool_registry
            if not tool_registry.get("generate_video"):
                from tools.video import register_video_tools
                register_video_tools()
            
            video_tool = tool_registry.get("generate_video")
            if not video_tool:
                raise RuntimeError("视频工具不可用")
            
            kwargs = {
                "prompt": task_info["prompt"],
                "duration": task_info["duration"],
                "ratio": task_info["ratio"],
                "poll": True,  # 等待完成
            }
            
            if task_info["image_url"]:
                kwargs["image_url"] = task_info["image_url"]
            if task_info["images"]:
                kwargs["images"] = task_info["images"]
            if task_info["mode"]:
                kwargs["mode"] = task_info["mode"]
            
            # 直接 await（已在协程中）
            result = await video_tool.execute(**kwargs)
            
            # 更新进度和结果
            task_info["progress"] = 100
            task_info["status"] = "completed"
            task_info["result_url"] = result.get("url") or result.get("video_url")
            task_info["video_id"] = result.get("video_id")
            task_info["completed_at"] = datetime.now().isoformat()
            
            print(f"[VideoTask] {task_id} 完成，结果 URL: {result.get('url')}")
            
        except Exception as e:
            task_info = _async_video_tasks.get(task_id)
            if task_info:
                task_info["status"] = "failed"
                task_info["error"] = str(e)
                task_info["completed_at"] = datetime.now().isoformat()
                print(f"[VideoTask] {task_id} 失败: {e}")
        
        finally:
            # 更新文件
            task_dir = _get_task_dir('videos')
            task_file = os.path.join(task_dir, f"{task_id}.json")
            with open(task_file, 'w', encoding='utf-8') as f:
                json.dump(_async_video_tasks[task_id], f, ensure_ascii=False, indent=2)
    
    @staticmethod
    def get(task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务状态"""
        return _async_video_tasks.get(task_id)
