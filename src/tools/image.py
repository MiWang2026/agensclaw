"""
图像生成工具
"""
import json
import asyncio
import urllib.request
import urllib.error
import base64
from typing import Any, Dict, List, Optional
from datetime import datetime
from core.config import get_config
from core.tools import Tool, ToolDefinition, ToolParameter, tool_registry
from core.events import event_bus, MediaGenerated
from core.storage import media_store


def _get_ratio_dimensions(ratio: str, base_size: int = 1024) -> tuple:
    """根据比例返回宽高"""
    ratios = {
        "1:1": (1, 1),
        "3:4": (3, 4),
        "4:3": (4, 3),
        "16:9": (16, 9),
        "9:16": (9, 16),
        "2:3": (2, 3),
        "3:2": (3, 2),
        "21:9": (21, 9),
    }
    w_ratio, h_ratio = ratios.get(ratio, (1, 1))
    # 计算尺寸，保持较长边为 base_size
    if w_ratio >= h_ratio:
        w = base_size
        h = int(base_size * h_ratio / w_ratio)
    else:
        h = base_size
        w = int(base_size * w_ratio / h_ratio)
    return w, h


class Text2ImageTool(Tool):
    """文生图工具"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="generate_image",
            description="根据文本描述生成图像",
            parameters=[
                ToolParameter(
                    name="prompt",
                    type="string",
                    description="图像生成的文本描述",
                    required=True,
                ),
                ToolParameter(
                    name="size",
                    type="string",
                    description="图像尺寸档位：1K, 2K, 3K, 4K",
                    required=False,
                    default="2K",
                    enum=["1K", "2K", "3K", "4K"],
                ),
                ToolParameter(
                    name="ratio",
                    type="string",
                    description="宽高比",
                    required=False,
                    default="4:3",
                    enum=["1:1", "3:4", "4:3", "16:9", "9:16", "2:3", "3:2", "21:9"],
                ),
                ToolParameter(
                    name="seed",
                    type="number",
                    description="随机种子，用于生成可复现、风格一致的结果",
                    required=False,
                ),
                ToolParameter(
                    name="negative_prompt",
                    type="string",
                    description="反向提示词，描述需要避免的内容（画质/一致性护栏）",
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
    
    async def execute(
        self,
        prompt: str,
        size: str = "2K",
        ratio: str = "4:3",
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        style: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        config = get_config()
        url = f"{config.agnes.base_url}/images/generations"
        
        # 风格画布：追加风格 token，统一视觉调性
        if style:
            prompt = f"{prompt}, {style}"
        
        # 构建 extra_body，转发 seed / negative_prompt（画布一致性锁）
        extra_body: Dict[str, Any] = {"response_format": "url"}
        if seed is not None:
            extra_body["seed"] = seed
        if negative_prompt:
            extra_body["negative_prompt"] = negative_prompt
        
        body = {
            "model": config.image.model,
            "prompt": prompt,
            "size": size,
            "ratio": ratio,
            "extra_body": extra_body,
        }
        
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
        
        import time as _time
        for retry in range(3):
            try:
                with urllib.request.urlopen(req, timeout=config.image.timeout) as r:
                    resp = json.loads(r.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "ignore")[:400]
                if e.code == 503 and retry < 2:
                    _time.sleep(5)
                    continue
                raise RuntimeError(f"生图 HTTP {e.code}: {detail}")
            except urllib.error.URLError as e:
                # 捕获超时/连接中断
                if retry < 2:
                    _time.sleep(10)
                    continue
                raise RuntimeError(f"生图请求失败: {e.reason}")
        
        if isinstance(resp, dict) and "error" in resp:
            raise RuntimeError(f"生图错误: {resp['error']}")
        
        data_list = (resp or {}).get("data") or []
        if not data_list or not data_list[0].get("url"):
            raise RuntimeError(f"生图未返回 URL: {str(resp)[:300]}")
        
        image_url = data_list[0]["url"]
        
        # 触发媒体生成事件
        await event_bus.emit_async(MediaGenerated(
            name="media_generated",
            data={
                "media_type": "image",
                "url": image_url,
                "prompt": prompt,
                "size": size,
            }
        ))
        
        # 保存记录
        media_store.add(
            image_url, "image", prompt=prompt, size=size, ratio=ratio,
            model=config.image.model, seed=seed, negative_prompt=negative_prompt, style=style,
        )
        
        return {
            "url": image_url,
            "prompt": prompt,
            "size": size,
            "ratio": ratio,
            "model": config.image.model,
            "seed": seed,
            "negative_prompt": negative_prompt,
            "style": style,
        }


class Img2ImgTool(Tool):
    """图生图工具"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="generate_image_with_reference",
            description="基于参考图像生成新图像（图生图）",
            parameters=[
                ToolParameter(
                    name="prompt",
                    type="string",
                    description="图像生成的文本描述",
                    required=True,
                ),
                ToolParameter(
                    name="reference_images",
                    type="array",
                    description="参考图像的 URL 列表或 Data URI Base64",
                    required=True,
                ),
                ToolParameter(
                    name="size",
                    type="string",
                    description="图像尺寸档位：1K, 2K, 3K, 4K",
                    required=False,
                    default="2K",
                    enum=["1K", "2K", "3K", "4K"],
                ),
                ToolParameter(
                    name="ratio",
                    type="string",
                    description="宽高比",
                    required=False,
                    default="4:3",
                    enum=["1:1", "3:4", "4:3", "16:9", "9:16", "2:3", "3:2", "21:9"],
                ),
                ToolParameter(
                    name="seed",
                    type="number",
                    description="随机种子，用于生成可复现、风格一致的结果",
                    required=False,
                ),
                ToolParameter(
                    name="negative_prompt",
                    type="string",
                    description="反向提示词，描述需要避免的内容（画质/一致性护栏）",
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
    
    async def execute(
        self,
        prompt: str,
        reference_images: List[str],
        size: str = "2K",
        ratio: str = "4:3",
        seed: Optional[int] = None,
        negative_prompt: Optional[str] = None,
        style: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        from PIL import Image
        from io import BytesIO
        
        config = get_config()
        url = f"{config.agnes.base_url}/images/generations"
        
        # 自动添加外貌保持指令
        if not any(k in prompt for k in ("保持", "保留", "preserv", "keep", "不变")):
            prompt = prompt + "，严格保持参考图中人物的五官、发型、服饰与外貌特征不变"
        
        # 风格画布：追加风格 token，统一视觉调性
        if style:
            prompt = f"{prompt}, {style}"
        
        # 图生图时，API 不支持 ratio，需要预处理参考图到目标比例
        processed_images = []
        target_w, target_h = _get_ratio_dimensions(ratio, 1024)
        
        for img_url in reference_images:
            try:
                # 下载图片
                req = urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    img_data = r.read()
                
                img = Image.open(BytesIO(img_data))
                orig_w, orig_h = img.size
                
                # 计算裁剪区域（居中裁剪到目标比例）
                target_ratio = target_w / target_h
                orig_ratio = orig_w / orig_h
                
                if orig_ratio > target_ratio:
                    # 原图更宽，裁剪宽度
                    new_w = int(orig_h * target_ratio)
                    left = (orig_w - new_w) // 2
                    img = img.crop((left, 0, left + new_w, orig_h))
                elif orig_ratio < target_ratio:
                    # 原图更高，裁剪高度
                    new_h = int(orig_w / target_ratio)
                    top = (orig_h - new_h) // 2
                    img = img.crop((0, top, orig_w, top + new_h))
                
                # 转换为 base64
                buf = BytesIO()
                img.save(buf, format='PNG')
                b64_data = base64.b64encode(buf.getvalue()).decode()
                processed_images.append(f"data:image/png;base64,{b64_data}")
            except Exception as e:
                # 如果处理失败，使用原图
                processed_images.append(img_url)
        
        # 合并画布反向提示词（默认护栏 + 用户自定义）
        neg = "deformed face, inconsistent character, blurry"
        if negative_prompt:
            neg = f"{neg}, {negative_prompt}"
        
        extra_body: Dict[str, Any] = {
            "image": processed_images,
            "ratio": ratio,
            "response_format": "url",
            "negative_prompt": neg,
        }
        if seed is not None:
            extra_body["seed"] = seed
        
        body = {
            "model": config.image.model,
            "prompt": prompt,
            "size": size,
            "extra_body": extra_body,
        }
        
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
        
        import time as _time
        for retry in range(3):
            try:
                with urllib.request.urlopen(req, timeout=config.image.timeout) as r:
                    resp = json.loads(r.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "ignore")[:400]
                if e.code == 503 and retry < 2:
                    _time.sleep(5)
                    continue
                raise RuntimeError(f"图生图 HTTP {e.code}: {detail}")
            except urllib.error.URLError as e:
                # 捕获超时/连接中断
                if retry < 2:
                    _time.sleep(10)
                    continue
                raise RuntimeError(f"图生图请求失败: {e.reason}")
        
        if isinstance(resp, dict) and "error" in resp:
            raise RuntimeError(f"图生图错误: {resp['error']}")
        
        data_list = (resp or {}).get("data") or []
        if not data_list or not data_list[0].get("url"):
            raise RuntimeError(f"图生图未返回 URL: {str(resp)[:400]}")
        
        image_url = data_list[0]["url"]
        
        # 触发媒体生成事件
        await event_bus.emit_async(MediaGenerated(
            name="media_generated",
            data={
                "media_type": "image",
                "url": image_url,
                "prompt": prompt,
                "size": size,
                "reference_images": reference_images,
            }
        ))
        
        # 保存记录
        media_store.add(image_url, "image", prompt=prompt, size=size, ratio=ratio,
                        model=config.image.model, reference_images=reference_images,
                        seed=seed, negative_prompt=negative_prompt, style=style)
        
        return {
            "url": image_url,
            "prompt": prompt,
            "size": size,
            "ratio": ratio,
            "model": config.image.model,
            "reference_images": reference_images,
            "seed": seed,
            "negative_prompt": negative_prompt,
            "style": style,
        }


def register_image_tools():
    """注册图像生成工具"""
    tool_registry.register(Text2ImageTool())
    tool_registry.register(Img2ImgTool())
