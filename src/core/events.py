"""
事件系统 - 发布/订阅模式
"""
from typing import Callable, Dict, List, Any
from dataclasses import dataclass, field
from datetime import datetime
import asyncio


@dataclass
class Event:
    """事件基类"""
    name: str
    data: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class TaskCreated(Event):
    """任务创建事件"""
    task_id: str = ""


@dataclass
class TaskCompleted(Event):
    """任务完成事件"""
    task_id: str = ""
    result: Any = None


@dataclass
class TaskFailed(Event):
    """任务失败事件"""
    task_id: str = ""
    error: str = ""


@dataclass
class ToolCalled(Event):
    """工具调用事件"""
    tool_name: str = ""
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MediaGenerated(Event):
    """媒体生成事件"""
    media_type: str = ""  # image, video
    url: str = ""
    local_path: str = ""


@dataclass
class DramaStageStarted(Event):
    """短剧阶段开始事件"""
    project_id: str = ""
    stage: str = ""
    stage_name: str = ""


@dataclass
class DramaStageCompleted(Event):
    """短剧阶段完成事件"""
    project_id: str = ""
    stage: str = ""
    stage_name: str = ""


@dataclass
class DramaCompleted(Event):
    """短剧项目完成事件"""
    project_id: str = ""
    title: str = ""


@dataclass
class DramaFailed(Event):
    """短剧项目失败事件"""
    project_id: str = ""
    error: str = ""


class EventBus:
    """事件总线"""
    
    def __init__(self):
        self._handlers: Dict[str, List[Callable]] = {}
        self._async_handlers: Dict[str, List[Callable]] = {}
    
    def on(self, event_name: str, handler: Callable) -> None:
        """注册同步事件处理器"""
        if event_name not in self._handlers:
            self._handlers[event_name] = []
        self._handlers[event_name].append(handler)
    
    def on_async(self, event_name: str, handler: Callable) -> None:
        """注册异步事件处理器"""
        if event_name not in self._async_handlers:
            self._async_handlers[event_name] = []
        self._async_handlers[event_name].append(handler)
    
    def emit(self, event: Event) -> None:
        """触发同步事件"""
        handlers = self._handlers.get(event.name, [])
        for handler in handlers:
            try:
                handler(event)
            except Exception as e:
                print(f"Event handler error: {e}")
    
    async def emit_async(self, event: Event) -> None:
        """触发异步事件"""
        # 执行同步处理器
        sync_handlers = self._handlers.get(event.name, [])
        for handler in sync_handlers:
            try:
                handler(event)
            except Exception as e:
                print(f"Event handler error: {e}")
        
        # 执行异步处理器
        async_handlers = self._async_handlers.get(event.name, [])
        for handler in async_handlers:
            try:
                await handler(event)
            except Exception as e:
                print(f"Async event handler error: {e}")
    
    def remove(self, event_name: str, handler: Callable) -> None:
        """移除事件处理器"""
        if event_name in self._handlers:
            self._handlers[event_name] = [
                h for h in self._handlers[event_name] if h != handler
            ]


# 全局事件总线
event_bus = EventBus()
