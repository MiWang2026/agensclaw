"""
Agent 模块 - 智能体工作流
"""
import json
import asyncio
from typing import Any, Dict, List, Optional
from datetime import datetime
from dataclasses import dataclass, field
from core.config import get_config
from core.llm import llm_client
from core.tools import tool_registry
from core.events import event_bus, TaskCreated, TaskCompleted, TaskFailed, ToolCalled


@dataclass
class Message:
    """消息"""
    role: str  # system, user, assistant, tool
    content: str = ""
    tool_call_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        d = {"role": self.role}
        if self.content:
            d["content"] = self.content
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        return d


@dataclass
class Task:
    """任务"""
    id: str
    prompt: str
    status: str = "pending"  # pending, running, completed, failed
    messages: List[Message] = field(default_factory=list)
    result: Optional[str] = None
    error: Optional[str] = None
    steps: int = 0
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "prompt": self.prompt,
            "status": self.status,
            "result": self.result,
            "error": self.error,
            "steps": self.steps,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class Agent:
    """智能体"""
    
    def __init__(self, system_prompt: Optional[str] = None):
        self._config = get_config()
        self._system_prompt = system_prompt or self._config.agent.system_prompt
        self._max_steps = self._config.agent.max_steps
        self._tasks: Dict[str, Task] = {}
    
    async def _execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """执行工具"""
        # 触发工具调用事件
        await event_bus.emit_async(ToolCalled(
            name="tool_called",
            data={"tool_name": tool_name, "arguments": arguments}
        ))
        
        # 执行工具
        result = await tool_registry.execute(tool_name, **arguments)
        return result
    
    async def _process_tool_calls(
        self,
        task: Task,
        tool_calls: List[Dict[str, Any]],
    ) -> None:
        """处理工具调用"""
        for tool_call in tool_calls:
            tool_name = tool_call["name"]
            arguments = tool_call["arguments"]
            
            # 执行工具
            result = await self._execute_tool(tool_name, arguments)
            
            # 添加工具结果到消息历史
            task.messages.append(Message(
                role="tool",
                content=json.dumps(result, ensure_ascii=False),
                tool_call_id=tool_call["id"],
            ))
    
    async def run(self, prompt: str, task_id: Optional[str] = None) -> Task:
        """执行任务"""
        # 创建任务
        task = Task(
            id=task_id or f"task_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            prompt=prompt,
        )
        self._tasks[task.id] = task
        
        # 触发任务创建事件
        await event_bus.emit_async(TaskCreated(
            name="task_created",
            data={"task_id": task.id}
        ))
        
        # 初始化消息
        task.messages = [
            Message(role="system", content=self._system_prompt),
            Message(role="user", content=prompt),
        ]
        
        task.status = "running"
        
        try:
            # 获取工具定义
            tools = tool_registry.get_openai_format()
            
            # 执行步骤
            for step in range(self._max_steps):
                task.steps = step + 1
                
                # 调用 LLM
                messages = [m.to_dict() for m in task.messages]
                response = await llm_client.chat_with_tools(messages, tools)
                
                # 添加助手回复
                if response["content"]:
                    task.messages.append(Message(
                        role="assistant",
                        content=response["content"],
                    ))
                
                # 如果没有工具调用，任务完成
                if not response["tool_calls"]:
                    task.status = "completed"
                    task.result = response["content"]
                    task.completed_at = datetime.now()
                    
                    # 触发任务完成事件
                    await event_bus.emit_async(TaskCompleted(
                        name="task_completed",
                        data={"task_id": task.id, "result": task.result}
                    ))
                    
                    return task
                
                # 处理工具调用
                await self._process_tool_calls(task, response["tool_calls"])
            
            # 达到最大步数
            task.status = "completed"
            task.result = "已达到最大执行步数"
            task.completed_at = datetime.now()
            
        except Exception as e:
            task.status = "failed"
            task.error = str(e)
            task.completed_at = datetime.now()
            
            # 触发任务失败事件
            await event_bus.emit_async(TaskFailed(
                name="task_failed",
                data={"task_id": task.id, "error": str(e)}
            ))
        
        return task
    
    def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务"""
        return self._tasks.get(task_id)
    
    def list_tasks(self) -> List[Task]:
        """列出所有任务"""
        return list(self._tasks.values())


# 全局 Agent 实例
agent = Agent()
