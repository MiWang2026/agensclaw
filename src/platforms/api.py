"""
FastAPI Web API 服务
支持异步任务、SSE流式输出、静态文件服务
"""
import os
import json
import asyncio
import uuid
from typing import Optional, Dict, Any, List
from datetime import datetime

from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from core.agent import agent
from core.tools import tool_registry
from tools import init_tools as init_all_tools
from core.storage import media_store
from core.pipeline import drama_pipeline
from core.drama_agent import drama_agent, _to_view
from platforms.media_async import ImageTaskManager, VideoTaskManager

# 确保工具注册表初始化（FastAPI 直接导入 api.py 时调用）
init_all_tools()


# ==================== Pydantic 模型 ====================

class AgentRequest(BaseModel):
    prompt: str
    system_prompt: Optional[str] = None

class ToolCallRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = {}

class DramaCreateRequest(BaseModel):
    title: str
    synopsis: str = ""
    script: str = ""
    input_type: str = "synopsis"
    genre: str = ""
    target_duration: int = 60
    style: str = ""
    seed: int = 0
    negative_prompt: str = ""
    subtitle_font: Optional[str] = None
    episode_count: int = 1

class DramaRunRequest(BaseModel):
    project_id: str
    start_stage: str = "structure"
    end_stage: str = "compose"

class DramaRunStageRequest(BaseModel):
    project_id: str
    stage: str

class DramaEditShotRequest(BaseModel):
    project_id: str
    shot_id: str
    image_prompt: Optional[str] = None
    video_prompt: Optional[str] = None
    duration: Optional[float] = None

class DramaAgentChatRequest(BaseModel):
    project_id: str
    message: str

class MediaDeleteRequest(BaseModel):
    id: str


# ==================== 异步任务管理 ====================

class TaskManager:
    """异步任务管理器"""
    
    def __init__(self):
        self.tasks: Dict[str, Dict] = {}
    
    def create_task(self, task_type: str, data: Dict = None) -> str:
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        self.tasks[task_id] = {
            "id": task_id,
            "type": task_type,
            "status": "pending",
            "progress": 0,
            "result": None,
            "error": None,
            "created_at": datetime.now().isoformat(),
            "data": data or {},
        }
        return task_id
    
    def update_task(self, task_id: str, **kwargs):
        if task_id in self.tasks:
            self.tasks[task_id].update(kwargs)
    
    def get_task(self, task_id: str) -> Optional[Dict]:
        return self.tasks.get(task_id)
    
    def list_tasks(self, task_type: str = None) -> List[Dict]:
        tasks = list(self.tasks.values())
        if task_type:
            tasks = [t for t in tasks if t["type"] == task_type]
        return sorted(tasks, key=lambda t: t["created_at"], reverse=True)


task_manager = TaskManager()


# ==================== 后台执行函数 ====================

async def run_pipeline_background(task_id: str, project_id: str, from_stage: str, to_stage: str):
    """后台执行流水线"""
    try:
        task_manager.update_task(task_id, status="running", progress=10)
        
        project = await drama_pipeline.run_all_stages(
            project_id=project_id,
            from_stage=from_stage,
            to_stage=to_stage,
        )
        
        task_manager.update_task(
            task_id, status="completed", progress=100,
            result=project.to_full_dict()
        )
    except Exception as e:
        task_manager.update_task(task_id, status="failed", error=str(e))


async def run_stage_background(task_id: str, project_id: str, stage: str):
    """后台执行单个阶段"""
    try:
        task_manager.update_task(task_id, status="running", progress=30)
        
        project = await drama_pipeline.run_stage(project_id, stage)
        
        task_manager.update_task(
            task_id, status="completed", progress=100,
            result=project.to_full_dict()
        )
    except Exception as e:
        task_manager.update_task(task_id, status="failed", error=str(e))


# ==================== FastAPI 应用 ====================

app = FastAPI(title="AgensClaw API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))


# ==================== 健康检查 ====================

@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "AgensClaw", "version": "2.0"}


# ==================== Agent API ====================

@app.post("/api/agent")
async def agent_task(req: AgentRequest):
    try:
        if req.system_prompt:
            agent._system_prompt = req.system_prompt
        task = await agent.run(req.prompt)
        return task.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 工具 API ====================

@app.get("/api/tools")
async def list_tools():
    return {"tools": tool_registry.get_openai_format()}


@app.post("/api/tools/call")
async def call_tool(req: ToolCallRequest):
    try:
        result = await tool_registry.execute(req.tool_name, **req.arguments)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 异步媒体生成 API ====================

class MediaAsyncRequest(BaseModel):
    prompt: str
    size: Optional[str] = "2K"
    ratio: Optional[str] = "4:3"
    reference_images: Optional[List[str]] = None
    duration: Optional[float] = 5
    image_url: Optional[str] = None
    images: Optional[List[str]] = None
    mode: Optional[str] = None


@app.post("/api/image/generate-async")
async def generate_image_async(req: MediaAsyncRequest):
    """提交异步图片生成任务（立即返回 task_id）"""
    try:
        task_id = ImageTaskManager.submit(
            prompt=req.prompt,
            reference_images=req.reference_images,
            size=req.size or "2K",
            ratio=req.ratio or "4:3",
        )
        return {"task_id": task_id, "status": "submitted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/image/task/{task_id}")
async def get_image_task(task_id: str):
    """查询异步图片生成任务状态"""
    task = ImageTaskManager.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {
        "task_id": task["task_id"],
        "status": task["status"],
        "progress": task["progress"],
        "message": "正在生成中..." if task["status"] == "running" else "已完成" if task["status"] == "completed" else "",
        "error": task.get("error"),
        "result_url": task.get("result_url"),
    }


@app.post("/api/video/generate-async")
async def generate_video_async(req: MediaAsyncRequest):
    """提交异步视频生成任务（立即返回 task_id）"""
    try:
        task_id = VideoTaskManager.submit(
            prompt=req.prompt,
            duration=req.duration or 5,
            ratio=req.ratio or "16:9",
            image_url=req.image_url,
            images=req.images,
            mode=req.mode,
        )
        return {"task_id": task_id, "status": "submitted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/video/task/{task_id}")
async def get_video_task(task_id: str):
    """查询异步视频生成任务状态"""
    task = VideoTaskManager.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {
        "task_id": task["task_id"],
        "status": task["status"],
        "progress": task["progress"],
        "message": "生成中..." if task["status"] == "processing" else "已完成" if task["status"] == "completed" else "",
        "error": task.get("error"),
        "result_url": task.get("result_url"),
    }


# ==================== 任务 API ====================

@app.get("/api/tasks")
async def list_tasks(type: Optional[str] = None):
    return {"tasks": task_manager.list_tasks(type)}


@app.get("/api/task/{task_id}")
async def get_task(task_id: str):
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


# ==================== 媒体 API ====================

@app.get("/api/media")
async def list_media(limit: int = 100, offset: int = 0):
    return {"records": media_store.list_all(limit, offset)}


@app.get("/api/media/delete")
async def delete_media(id: str = Query(...)):
    success = media_store.delete(id)
    return {"success": success}


# ==================== 短剧 API ====================

@app.get("/api/dramas")
async def list_dramas():
    projects = drama_pipeline.list_projects()
    return {"projects": [p.to_dict() for p in projects]}


@app.get("/api/drama")
async def get_drama(project_id: str = Query(...)):
    project = drama_pipeline.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    d = project.to_full_dict()
    # 补充人类可读视图（产物面板优先显示，避免直接暴露裸 JSON）
    d["structure_view"] = _to_view(project.structure)
    d["outline_view"] = _to_view(project.outline)
    d["detailed_view"] = _to_view(project.detailed_outline)
    d["script_view"] = _to_view(project.script)
    
    # 补充 8 步进度信息
    from core.pipeline import STEPS, STAGE_NAMES
    steps_data = []
    for step_info in STEPS:
        step_num = step_info["step"]
        step_name = step_info["name"]
        
        if "stage" in step_info:
            stages = [step_info["stage"]]
        else:
            stages = step_info.get("stages", [])
        
        done_count = sum(1 for stg in stages if project.stage_progress.get(stg) == "done")
        is_done = done_count == len(stages) and len(stages) > 0
        current_stage = project.current_stage in stages
        
        steps_data.append({
            "step": step_num,
            "name": step_name,
            "stages": stages,
            "done_count": done_count,
            "total_count": len(stages),
            "is_done": is_done,
            "is_current": current_stage,
        })
    
    # 找出当前所在步骤
    current_step = max(1, min(8, done_count + 1))
    for sd in steps_data:
        if sd["is_current"] or (sd["is_done"] and all(not s.get("is_current") for s in steps_data)):
            current_step = sd["step"]
            break
    
    d["steps"] = steps_data
    d["current_step"] = current_step
    
    return d


@app.post("/api/drama/create")
async def create_drama(req: DramaCreateRequest):
    if not req.title:
        raise HTTPException(status_code=400, detail="缺少 title 参数")
    
    project = drama_pipeline.create_project(
        title=req.title,
        synopsis=req.synopsis,
        script=req.script,
        input_type=req.input_type,
        genre=req.genre,
        target_duration=req.target_duration,
        style=req.style,
        seed=req.seed,
        negative_prompt=req.negative_prompt,
        subtitle_font=req.subtitle_font,
        episode_count=req.episode_count,
    )
    return project.to_dict()


@app.post("/api/drama/run")
async def run_drama(req: DramaRunRequest, background_tasks: BackgroundTasks):
    """执行流水线（异步后台）"""
    if not req.project_id:
        raise HTTPException(status_code=400, detail="缺少 project_id 参数")
    
    project = drama_pipeline.get_project(req.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    
    # 创建异步任务
    task_id = task_manager.create_task("pipeline", {
        "project_id": req.project_id,
        "start_stage": req.start_stage,
        "end_stage": req.end_stage,
    })
    
    # 后台执行
    background_tasks.add_task(
        run_pipeline_background, task_id, req.project_id,
        req.start_stage, req.end_stage
    )
    
    return {"task_id": task_id, "status": "started"}


@app.post("/api/drama/run-stage")
async def run_drama_stage(req: DramaRunStageRequest, background_tasks: BackgroundTasks):
    """执行单个阶段（异步后台）"""
    if not req.project_id or not req.stage:
        raise HTTPException(status_code=400, detail="缺少 project_id 或 stage 参数")
    
    project = drama_pipeline.get_project(req.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    
    task_id = task_manager.create_task("stage", {
        "project_id": req.project_id,
        "stage": req.stage,
    })
    
    background_tasks.add_task(
        run_stage_background, task_id, req.project_id, req.stage
    )
    
    return {"task_id": task_id, "status": "started"}


@app.post("/api/drama/run-stage-sync")
async def run_drama_stage_sync(req: DramaRunStageRequest):
    """同步执行单个阶段（用于小任务）"""
    if not req.project_id or not req.stage:
        raise HTTPException(status_code=400, detail="缺少 project_id 或 stage 参数")
    
    project = drama_pipeline.get_project(req.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    
    try:
        project = await drama_pipeline.run_stage(req.project_id, req.stage)
        return project.to_full_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/drama/agent/chat")
async def drama_agent_chat(req: DramaAgentChatRequest):
    """对话式智能短剧：把用户消息交给 DramaAgent，返回回复 + 当前产物。"""
    if not req.project_id or not req.message:
        raise HTTPException(status_code=400, detail="缺少 project_id 或 message 参数")
    project = drama_pipeline.get_project(req.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    try:
        result = await drama_agent.chat(req.project_id, req.message)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/drama/agent/reset")
async def drama_agent_reset(req: DramaAgentChatRequest):
    """清空某项目的对话历史。"""
    drama_agent.reset(req.project_id)
    return {"ok": True}


@app.get("/api/drama/task/{task_id}")
async def get_drama_task(task_id: str):
    """获取短剧异步任务状态"""
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    # 解析 stage 名称
    stage_name_map = {
        "structure": "需求卡",
        "outline": "大纲",
        "detailed": "角色/场景/道具",
        "episodes": "剧集",
        "prompts": "提示词",
        "assets_image": "资产图",
        "storyboard": "分镜",
        "keyframe": "关键帧",
        "videos": "视频",
        "compose": "合成",
    }
    stage_key = task.get("data", {}).get("stage", "")
    
    return {
        "task_id": task["id"],
        "status": task["status"],
        "stage": stage_name_map.get(stage_key, stage_key or ""),
        "stage_key": stage_key,
        "progress": task["progress"],
        "message": stage_name_map.get(stage_key, stage_key),
        "error": task.get("error"),
    }


@app.post("/api/drama/edit-shot")
async def edit_shot(req: DramaEditShotRequest):
    if not req.project_id or not req.shot_id:
        raise HTTPException(status_code=400, detail="缺少 project_id 或 shot_id 参数")
    
    project = drama_pipeline.get_project(req.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    
    for shot in project.shots:
        if shot.id == req.shot_id:
            if req.image_prompt is not None:
                shot.image_prompt = req.image_prompt
            if req.video_prompt is not None:
                shot.video_prompt = req.video_prompt
            if req.duration is not None:
                shot.duration = req.duration
            return {"status": "success", "shot": shot.id}
    
    raise HTTPException(status_code=404, detail="分镜不存在")


# ==================== 静态文件服务 ====================

@app.get("/")
async def serve_index():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "AgensClaw API v2.0"}


# 本地产物静态目录（合成视频 / 分镜图等）
OUTPUT_DIR = os.path.join(os.getcwd(), "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
app.mount("/output", StaticFiles(directory=OUTPUT_DIR), name="output_files")


# 其他静态文件
@app.get("/{file_path:path}")
async def serve_static(file_path: str):
    full_path = os.path.join(STATIC_DIR, file_path)
    if os.path.exists(full_path) and os.path.isfile(full_path):
        return FileResponse(full_path)
    raise HTTPException(status_code=404, detail="未找到文件")


# ==================== 启动 ====================

def start_server(host="0.0.0.0", port=8000):
    import uvicorn
    print(f"AgensClaw FastAPI 服务器启动: http://localhost:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
