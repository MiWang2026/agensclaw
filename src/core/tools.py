"""
工具系统 - 插件化设计，支持动态加载
"""
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
import json


@dataclass
class ToolParameter:
    """工具参数定义"""
    name: str
    type: str  # string, number, boolean, array, object
    description: str = ""
    required: bool = False
    default: Any = None
    enum: Optional[List[Any]] = None
    
    def to_schema(self) -> Dict[str, Any]:
        """转换为 JSON Schema 格式"""
        schema = {
            "type": self.type,
            "description": self.description,
        }
        if self.enum:
            schema["enum"] = self.enum
        if self.default is not None:
            schema["default"] = self.default
        return schema


@dataclass
class ToolDefinition:
    """工具定义"""
    name: str
    description: str
    parameters: List[ToolParameter] = field(default_factory=list)
    
    def to_openai_format(self) -> Dict[str, Any]:
        """转换为 OpenAI function calling 格式"""
        properties = {}
        required = []
        
        for param in self.parameters:
            properties[param.name] = param.to_schema()
            if param.required:
                required.append(param.name)
        
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                }
            }
        }


class Tool(ABC):
    """工具基类"""
    
    def __init__(self):
        self._definition: Optional[ToolDefinition] = None
    
    @abstractmethod
    def get_definition(self) -> ToolDefinition:
        """获取工具定义"""
        pass
    
    @abstractmethod
    async def execute(self, **kwargs) -> Dict[str, Any]:
        """执行工具"""
        pass
    
    @property
    def definition(self) -> ToolDefinition:
        if self._definition is None:
            self._definition = self.get_definition()
        return self._definition


class ToolRegistry:
    """工具注册表"""
    
    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._tool_classes: Dict[str, type] = {}
    
    def register(self, tool: Tool) -> None:
        """注册工具实例"""
        definition = tool.get_definition()
        self._tools[definition.name] = tool
    
    def register_class(self, tool_class: type) -> None:
        """注册工具类（延迟实例化）"""
        # 先创建临时实例获取定义
        temp_instance = tool_class.__new__(tool_class)
        definition = temp_instance.get_definition()
        self._tool_classes[definition.name] = tool_class
    
    def get(self, name: str) -> Optional[Tool]:
        """获取工具实例"""
        if name in self._tools:
            return self._tools[name]
        
        # 延迟实例化
        if name in self._tool_classes:
            tool = self._tool_classes[name]()
            self._tools[name] = tool
            return tool
        
        return None
    
    def get_all(self) -> List[Tool]:
        """获取所有工具"""
        tools = list(self._tools.values())
        # 实例化未实例化的工具类
        for name, tool_class in self._tool_classes.items():
            if name not in self._tools:
                tool = tool_class()
                self._tools[name] = tool
                tools.append(tool)
        return tools
    
    def get_definitions(self) -> List[ToolDefinition]:
        """获取所有工具定义"""
        return [tool.get_definition() for tool in self.get_all()]
    
    def get_openai_format(self) -> List[Dict[str, Any]]:
        """获取 OpenAI function calling 格式的工具定义"""
        return [defn.to_openai_format() for defn in self.get_definitions()]
    
    async def execute(self, name: str, **kwargs) -> Dict[str, Any]:
        """执行工具"""
        tool = self.get(name)
        if tool is None:
            return {"error": f"Tool not found: {name}"}
        
        try:
            result = await tool.execute(**kwargs)
            return {"status": "success", "result": result}
        except Exception as e:
            return {"status": "error", "error": str(e)}


# 全局工具注册表
tool_registry = ToolRegistry()
