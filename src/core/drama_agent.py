"""
DramaAgent —— 对话式智能短剧创作搭档

基于现有 Agent(ReAct) 框架与 pipeline 生成能力，把"表单/选项模式"的短剧模块
升级为「对话驱动 + 知识接地」的智能模块：

  - 用户用自然语言给梗概 / 想法 / 修改意见
  - Agent 自主决定下一步，调用工具推进项目
  - 每进入写作类阶段前，先 query_drama_knowledge 拉取红果标准 / 剧本范例 / 台词库
  - 复用 pipeline.run_stage 生成 架构→大纲→细纲→分镜→生图→生视频→合成

工具集（仅 drama 专用，不污染全局 tool_registry）：
  - query_drama_knowledge : 检索 MongoDB 短剧知识
  - run_drama_stage       : 推进项目到某阶段
  - update_project_setting: 调整项目设定（风格/种子/音色/字幕字体等）
"""
import json
from typing import Any, Dict, List, Optional
from datetime import datetime

from core.agent import Message
from core.llm import llm_client
from core.tools import Tool, ToolDefinition, ToolParameter
from core.pipeline import drama_pipeline, PIPELINE_STAGES
from core.drama_knowledge import query_drama_knowledge


SYSTEM_PROMPT = """你是「智能短剧创作总监」，同时具备编剧、分镜导演与制片能力。你帮助用户把一段梗概或想法，逐步创作成符合平台爆款标准的 AI 短剧。

## 协作方式
- 用户用自然语言给你梗概、想法、修改意见或指令。你用中文回复，简洁、专业、有主见。
- 你驱动项目按阶段产出，并在每一步说明你在做什么、依据了哪条知识。
- 多轮对话中记住上下文（用户之前的梗概、已生成的架构/大纲、已提的修改要求）。

## Pavo 8 步工作流（对外可见的进度条步骤）
对外展示给用户看的是以下 8 个步骤，你引导用户按这个节奏走：

  Step 1 · 需求（结构架构 + 故事卡片）
  Step 2 · 大纲（分集大纲）
  Step 3 · 角色/场景/道具设计（文字描述 + 资产图批量生成）
  Step 4 · 资产图（给角色/场景/道具出图）
  Step 5 · 分镜（拆镜头叙事脚本）
  Step 6 · 关键帧（每个分镜生成预览图）
  Step 7 · 分镜视频（图生视频，批量出片）
  Step 8 · 成片导出（TTS + FFmpeg 合成）

注意：Step 3（角色/场景/道具设计）包含两个子步骤：
  - 3a: _stage_detailed → 产出 detailed_outline JSON（含角色/场景/道具的文字设定）
  - 3b: _stage_prompts  → 为每个元素生成英文生图 prompt
  这两个子步骤对用户表现为同一个逻辑步骤"Step 3"。

## 阶段顺序与推进策略
"""


def _coerce(value: Any, key: str) -> Any:
    """把前端/LLM 给的字符串值按字段类型转换。"""
    if key in ("seed",):
        try:
            return int(value)
        except Exception:
            return 0
    if key in ("episode_count", "target_duration"):
        try:
            return int(value) if key == "episode_count" else float(value)
        except Exception:
            return value
    return value


def _stage_summary(proj, stage: str) -> Dict[str, Any]:
    """把一个阶段产出压缩成给 LLM/前端的简洁反馈。"""
    def clip(s, n=400):
        s = s or ""
        return s if len(s) <= n else s[:n] + "…"
    if stage == "structure":
        return {"stage": stage, "done": True, "characters": len(proj.characters),
                "structure_preview": clip(proj.structure)}
    if stage == "outline":
        return {"stage": stage, "done": True, "outline_preview": clip(proj.outline)}
    if stage == "detailed":
        return {"stage": stage, "done": True, "detailed_preview": clip(proj.detailed_outline)}
    if stage == "storyboard":
        return {"stage": stage, "done": True, "shots": len(proj.shots),
                "storyboard_preview": clip(proj.script)}
    if stage == "videos":
        done = sum(1 for s in proj.shots if s.video_url)
        return {"stage": stage, "done": True, "videos_done": done, "total": len(proj.shots)}
    if stage == "compose":
        return {"stage": stage, "done": True, "output_url": proj.output_url}
    return {"stage": stage, "done": True}


# ---- JSON 产物 → 人类可读文本 ----
_FIELD_ZH = {
    "premise": "前提/梗概", "genre": "类型", "theme": "主题", "target_audience": "目标受众",
    "tone": "基调", "hook": "钩子", "conflict": "冲突", "setting": "设定",
    "characters": "角色", "name": "名称", "role": "定位", "description": "简介",
    "personality": "性格", "appearance": "外貌",
    "episodes": "剧集", "episode_number": "集数", "title": "标题",
    "scenes": "场景", "scene_id": "场景ID", "scene": "场景", "location": "地点",
    "time_of_day": "时间", "mood": "氛围", "events": "事件",
    "characters_in_scene": "出场角色", "summary": "概要", "plot": "情节",
    "props": "道具", "significance": "重要度",
    "image_prompt": "生图提示词", "video_prompt": "生视频提示词",
    "dialogue": "台词", "lines": "台词", "beats": "节拍",
    "act": "幕", "act_number": "幕数", "chapter": "章", "notes": "备注",
}


def _readable(obj, depth: int = 0) -> str:
    """递归把 JSON / dict / list 渲染成有层级、带中文标签的可读文本。"""
    indent = "  " * depth
    if isinstance(obj, dict):
        out = []
        for k, v in obj.items():
            if v in (None, "", [], {}):
                continue
            label = _FIELD_ZH.get(k, k)
            if isinstance(v, (dict, list)):
                child = _readable(v, depth + 1)
                out.append(f"{indent}{label}：\n{child}" if child else f"{indent}{label}：")
            else:
                out.append(f"{indent}{label}：{v}")
        return "\n".join(out)
    if isinstance(obj, list):
        out = []
        for i, item in enumerate(obj, 1):
            prefix = f"{indent}{i}. "
            pad = " " * len(prefix)
            if isinstance(item, (dict, list)):
                child = _readable(item, 0).lstrip("\n")
                if child:
                    lines = child.split("\n")
                    lines[0] = lines[0].lstrip()
                    padded = "\n".join(lines[0] if j == 0 else pad + line for j, line in enumerate(lines))
                    out.append(prefix + padded)
                else:
                    out.append(prefix.rstrip())
            else:
                out.append(prefix + str(item))
        return "\n".join(out)
    return f"{indent}{obj}"


def _to_view(raw) -> str:
    """把产物字段（可能是 JSON 串 / dict / 纯文本）转成可读文本。"""
    if not raw:
        return ""
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return ""
        try:
            return _readable(json.loads(s))
        except Exception:
            return raw
    return _readable(raw)


def extract_artifacts(proj) -> Dict[str, Any]:
    """把项目当前状态整理成前端产物面板所需结构。"""
    return {
        "status": proj.status,
        "current_stage": proj.current_stage,
        "stage_progress": proj.stage_progress,
        "synopsis": proj.synopsis,
        "style": proj.style,
        "structure": proj.structure,
        "outline": proj.outline,
        "detailed_outline": proj.detailed_outline,
        "script": proj.script,
        # 人类可读视图（产物面板优先显示，不再显示裸 JSON）
        "structure_view": _to_view(proj.structure),
        "outline_view": _to_view(proj.outline),
        "detailed_view": _to_view(getattr(proj, "detailed_outline", "")),
        "script_view": _to_view(proj.script),
        "characters": [getattr(c, "name", str(c)) for c in proj.characters],
        "shots": [
            {
                "id": getattr(s, "id", ""),
                "image_url": getattr(s, "image_url", ""),
                "video_url": getattr(s, "video_url", ""),
                "image_prompt": getattr(s, "image_prompt", ""),
                "duration": getattr(s, "duration", 0),
            }
            for s in proj.shots
        ],
        "output_url": getattr(proj, "output_url", ""),
    }


class QueryDramaKnowledgeTool(Tool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="query_drama_knowledge",
            description="检索短剧创作知识库：红果双档标准、红线、剧本范例、台词库、流派套路。进入写作类阶段前必须调用。",
            parameters=[
                ToolParameter("query", "string", "检索关键词，如 '甜宠 反转 钩子' / '台词时长占比红线' / '留白设计'", required=True),
                ToolParameter("scope", "string", "检索范围: all(默认) / rules(合规) / scripts(剧本范例) / dialogue(台词库) / tropes(流派套路)", required=False, default="all"),
            ],
        )

    async def execute(self, query: str, scope: str = "all") -> Dict[str, Any]:
        text = query_drama_knowledge(query, scope=scope, top_n=6)
        return {"knowledge": text}


class RunDramaStageTool(Tool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="run_drama_stage",
            description="推进短剧项目到指定阶段并生成对应产物。阶段: structure/outline/detailed/episodes/prompts/assets/storyboard/videos/compose",
            parameters=[
                ToolParameter("stage", "string", "阶段名，必须按 structure→outline→detailed→episodes→prompts→assets→storyboard→videos→compose 顺序", required=True),
            ],
        )

    async def execute(self, stage: str, project_id: str = "") -> Dict[str, Any]:
        try:
            if stage not in PIPELINE_STAGES:
                return {"error": f"未知阶段: {stage}"}
            proj = drama_pipeline.get_project(project_id)
            if proj is None:
                return {"error": "项目不存在"}
            # 自动补齐前置阶段（已 done 的跳过），保证阶段间依赖成立
            target_idx = PIPELINE_STAGES.index(stage)
            for i in range(target_idx + 1):
                s = PIPELINE_STAGES[i]
                if proj.stage_progress.get(s) != "done":
                    proj = await drama_pipeline.run_stage(project_id, s)
            # 返回当前阶段摘要 + 用户可见步骤号
            step_num = PIPELINE_STAGES_TO_STEP.get(stage, -1)
            summary = _stage_summary(proj, stage)
            summary["current_step"] = step_num
            return summary
        except Exception as e:
            return {"error": f"阶段 {stage} 执行失败: {str(e)}"}


# 内部 stage → 用户可见步骤映射
PIPELINE_STAGES_TO_STEP = {}
for s in drama_pipeline.STEPS if hasattr(drama_pipeline, 'STEPS') else []:
    if "stage" in s:
        PIPELINE_STAGES_TO_STEP[s["stage"]] = s["step"]
    elif "stages" in s:
        for stg in s["stages"]:
            PIPELINE_STAGES_TO_STEP[stg] = s["step"]


class UpdateProjectSettingTool(Tool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="update_project_setting",
            description="调整项目设定。key: style/seed/negative_prompt/voice/subtitle_font/episode_count/target_duration",
            parameters=[
                ToolParameter("key", "string", "要改的字段名", required=True),
                ToolParameter("value", "string", "新值", required=True),
            ],
        )

    async def execute(self, key: str, value: str, project_id: str = "") -> Dict[str, Any]:
        proj = drama_pipeline.get_project(project_id)
        if proj is None:
            return {"error": "项目不存在"}
        if not hasattr(proj, key):
            return {"error": f"未知字段: {key}"}
        setattr(proj, key, _coerce(value, key))
        return {"ok": True, "key": key, "value": value}


class DramaAgent:
    """对话式短剧智能体（单例），管理多项目对话历史。"""

    def __init__(self):
        self._tools = [QueryDramaKnowledgeTool(), RunDramaStageTool(), UpdateProjectSettingTool()]
        # 按用户可见步骤组织工具调用（把子步骤合并为 8 步）
        self._tool_map = {t.definition.name: t for t in self._tools}
        self._schemas = [t.definition.to_openai_format() for t in self._tools]
        self._system = SYSTEM_PROMPT
        self._max_steps = 14
        self._histories: Dict[str, List[Message]] = {}

    def _history(self, project_id: str) -> List[Message]:
        return self._histories.setdefault(project_id, [])

    def reset(self, project_id: str) -> None:
        self._histories.pop(project_id, None)

    async def chat(self, project_id: str, user_message: str) -> Dict[str, Any]:
        hist = self._history(project_id)
        hist.append(Message(role="user", content=user_message))

        # 把项目素材注入系统上下文，确保 Agent 始终掌握梗概/风格
        proj = drama_pipeline.get_project(project_id)
        ctx = self._system
        if proj is not None:
            ctx += (
                "\n\n【当前项目上下文】\n"
                f"标题：{proj.title}\n"
                f"梗概：{proj.synopsis}\n"
                f"风格画布：{proj.style or '(未指定)'}\n"
                f"目标时长：{proj.target_duration}秒\n"
                f"已完成的阶段：{', '.join(proj.stage_progress.keys()) or '无'}"
            )

        messages: List[Message] = [Message(role="system", content=ctx)] + list(hist)
        reply = ""
        last_content = ""

        for _ in range(self._max_steps):
            msgs = [m.to_dict() for m in messages]
            resp = await llm_client.chat_with_tools(msgs, self._schemas)
            last_content = resp.get("content") or ""

            if last_content:
                messages.append(Message(role="assistant", content=last_content))

            if not resp.get("tool_calls"):
                reply = last_content
                break

            for tc in resp["tool_calls"]:
                name = tc.get("name", "")
                args = dict(tc.get("arguments", {}))
                if name in ("run_drama_stage", "update_project_setting"):
                    args["project_id"] = project_id
                tool = self._tool_map.get(name)
                if tool is None:
                    result = {"error": f"未知工具: {name}"}
                else:
                    try:
                        result = await tool.execute(**args)
                    except Exception as e:
                        result = {"error": f"工具 {name} 执行异常: {str(e)}"}
                messages.append(Message(
                    role="tool",
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=tc.get("id"),
                ))

        if reply:
            hist.append(Message(role="assistant", content=reply))
        elif last_content:
            hist.append(Message(role="assistant", content=last_content))

        # 控制历史长度
        if len(hist) > 30:
            self._histories[project_id] = hist[-30:]

        proj = drama_pipeline.get_project(project_id)
        artifacts = extract_artifacts(proj) if proj else {}
        return {"reply": reply or last_content or "", "artifacts": artifacts, "status": "ok"}


# 全局实例
drama_agent = DramaAgent()
