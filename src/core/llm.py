"""
LLM 客户端 - 异步调用 Agnes AI API
"""
import json
import asyncio
from typing import Any, Dict, List, Optional
import urllib.request
import urllib.error
from core.config import get_config


class LLMClient:
    """LLM 客户端"""
    
    def __init__(self):
        self._config = get_config()
        self._base_url = self._config.agnes.base_url
        self._api_key = self._config.agnes.api_key
        self._timeout = self._config.agnes.timeout
    
    def _get_headers(self) -> Dict[str, str]:
        """获取请求头"""
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
    
    async def _post(self, url: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """发送 POST 请求"""
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers=self._get_headers(),
            method="POST",
        )
        
        try:
            # 使用同步请求（可改为 aiohttp）
            with urllib.request.urlopen(req, timeout=self._timeout) as r:
                raw = r.read().decode("utf-8")
            return json.loads(raw)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:300]
            raise RuntimeError(f"HTTP {e.code}: {detail}")
        except Exception as e:
            raise RuntimeError(f"请求失败: {e}")
    
    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = None,
        max_tokens: int = None,
    ) -> str:
        """普通对话"""
        config = self._config.llm
        url = f"{self._base_url}/chat/completions"
        
        body = {
            "model": config.model,
            "messages": messages,
            "temperature": temperature or config.temperature,
            "max_tokens": max_tokens or config.max_tokens,
            "stream": False,
        }
        
        resp = await self._post(url, body)
        
        if "error" in resp:
            raise RuntimeError(f"LLM 错误: {resp['error']}")
        
        content = resp["choices"][0]["message"].get("content", "").strip()
        return content
    
    async def chat_with_tools(
        self,
        messages: List[Dict[str, str]],
        tools: List[Dict[str, Any]],
        temperature: float = None,
        max_tokens: int = None,
    ) -> Dict[str, Any]:
        """带工具调用的对话"""
        config = self._config.llm
        url = f"{self._base_url}/chat/completions"
        
        body = {
            "model": config.model,
            "messages": messages,
            "temperature": temperature or config.temperature,
            "max_tokens": max_tokens or config.max_tokens,
            "stream": False,
            "tools": tools,
            "tool_choice": "auto",
        }
        
        resp = await self._post(url, body)
        
        if "error" in resp:
            raise RuntimeError(f"LLM 错误: {resp['error']}")
        
        msg = resp["choices"][0]["message"]
        content = msg.get("content", "").strip()
        raw_calls = msg.get("tool_calls") or []
        
        tool_calls = []
        for c in raw_calls:
            if c.get("type") != "function":
                continue
            fn = c.get("function", {})
            arg_s = fn.get("arguments", "{}") or "{}"
            try:
                args = json.loads(arg_s)
            except Exception:
                args = {}
            tool_calls.append({
                "id": c.get("id"),
                "name": fn.get("name"),
                "arguments": args,
            })
        
        return {"content": content, "tool_calls": tool_calls}


# 全局 LLM 客户端
llm_client = LLMClient()
