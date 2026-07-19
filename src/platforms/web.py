"""
Web API 平台适配器
"""
import os
import json
import asyncio
import uuid
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from threading import Thread
from typing import Dict, Optional, Any
from core.agent import agent
from core.tools import tool_registry
from core.storage import media_store
from core.pipeline import drama_pipeline, event_bus

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))


# ==================== 异步任务管理器 ====================
_async_tasks: Dict[str, Dict[str, Any]] = {}


def _run_stage_task(task_id: str, project_id: str, stage: str) -> None:
    """后台线程执行阶段任务（独立事件循环，避免阻塞主线程）"""
    try:
        _async_tasks[task_id]["status"] = "running"
        _async_tasks[task_id]["progress"] = 10
        _async_tasks[task_id]["message"] = f"🔄 正在执行: {stage}..."
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        proj = loop.run_until_complete(drama_pipeline.run_stage(project_id, stage))
        loop.close()
        
        _async_tasks[task_id]["status"] = "completed"
        _async_tasks[task_id]["progress"] = 100
        _async_tasks[task_id]["result"] = proj.to_dict()
        _async_tasks[task_id]["message"] = "✅ 执行完成"
    except Exception as e:
        _async_tasks[task_id]["status"] = "failed"
        _async_tasks[task_id]["error"] = str(e)
        _async_tasks[task_id]["message"] = f"❌ 执行失败: {str(e)}"


class TaskManager:
    """异步任务管理器"""
    
    @staticmethod
    def submit(project_id: str, stage: str) -> Dict[str, Any]:
        """提交任务并返回 task_id"""
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        _async_tasks[task_id] = {
            "task_id": task_id,
            "project_id": project_id,
            "stage": stage,
            "status": "pending",
            "progress": 0,
            "message": "等待执行...",
            "result": None,
            "error": None,
        }
        
        # 启动后台线程
        t = Thread(target=_run_stage_task, args=(task_id, project_id, stage), daemon=True)
        t.start()
        
        return {"task_id": task_id}
    
    @staticmethod
    def get(task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务状态"""
        return _async_tasks.get(task_id)


class APIHandler(BaseHTTPRequestHandler):
    """HTTP API 处理器"""
    
    def _send_json(self, data, status=200):
        """发送 JSON 响应"""
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    
    def _read_body(self):
        """读取请求体"""
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            return {}
        body = self.rfile.read(content_length)
        return json.loads(body.decode("utf-8"))
    
    def _serve_file(self, filename, content_type):
        """提供静态文件"""
        filepath = os.path.join(STATIC_DIR, filename)
        if os.path.exists(filepath):
            with open(filepath, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.end_headers()
            self.wfile.write(content)
        else:
            self._send_json({"error": "文件不存在"}, 404)
    
    def do_OPTIONS(self):
        """处理 CORS 预检请求"""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
    
    def do_GET(self):
        """处理 GET 请求"""
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)
        
        # 静态文件服务
        if path == "/" or path == "/index.html":
            self._serve_file("index.html", "text/html")
            return
        
        # API 路由
        if path == "/api/health":
            self._send_json({"status": "ok", "service": "AgensClaw"})
        elif path == "/api/tools":
            tools = tool_registry.get_openai_format()
            self._send_json({"tools": tools})
        elif path == "/api/tasks":
            tasks = [t.to_dict() for t in agent.list_tasks()]
            self._send_json({"tasks": tasks})
        elif path == "/api/task":
            task_id = params.get("task_id", [None])[0]
            if not task_id:
                self._send_json({"error": "缺少 task_id 参数"}, 400)
                return
            task = agent.get_task(task_id)
            if task:
                self._send_json(task.to_dict())
            else:
                self._send_json({"error": "任务不存在"}, 404)
        elif path == "/api/media":
            # 获取媒体历史记录
            limit = int(params.get("limit", ["100"])[0])
            offset = int(params.get("offset", ["0"])[0])
            records = media_store.list_all(limit, offset)
            self._send_json({"records": records})
        elif path == "/api/media/delete":
            # 删除媒体记录
            record_id = params.get("id", [None])[0]
            if not record_id:
                self._send_json({"error": "缺少 id 参数"}, 400)
                return
            success = media_store.delete(record_id)
            self._send_json({"success": success})
        
        # ==================== 短剧 API ====================
        elif path == "/api/dramas":
            # 列出短剧项目
            projects = drama_pipeline.list_projects()
            self._send_json({"projects": [p.to_dict() for p in projects]})
        
        elif path == "/api/drama":
            # 获取短剧详情
            project_id = params.get("project_id", [None])[0]
            if not project_id:
                self._send_json({"error": "缺少 project_id 参数"}, 400)
                return
            project = drama_pipeline.get_project(project_id)
            if project:
                self._send_json(project.to_full_dict())
            else:
                self._send_json({"error": "项目不存在"}, 404)
        
        elif path.startswith("/api/drama/task/"):
            # 获取异步任务状态
            task_id = path.split("/api/drama/task/")[-1]
            task = TaskManager.get(task_id)
            if task:
                self._send_json({
                    "task_id": task["task_id"],
                    "status": task["status"],
                    "stage": task["stage"],
                    "progress": task["progress"] if task["status"] == "running" else 100,
                    "message": task["message"],
                    "error": task.get("error"),
                    "result": task.get("result") if task["status"] in ("completed", "failed") else None,
                })
            else:
                self._send_json({"error": "任务不存在"}, 404)
        
        else:
            # 尝试作为静态文件
            file_path = path.lstrip("/")
            if os.path.exists(os.path.join(STATIC_DIR, file_path)):
                content_type = "text/plain"
                if file_path.endswith(".html"):
                    content_type = "text/html"
                elif file_path.endswith(".js"):
                    content_type = "application/javascript"
                elif file_path.endswith(".css"):
                    content_type = "text/css"
                self._serve_file(file_path, content_type)
            else:
                self._send_json({"error": "未找到接口"}, 404)
    
    def do_POST(self):
        """处理 POST 请求"""
        parsed = urlparse(self.path)
        path = parsed.path
        
        try:
            body = self._read_body()
        except Exception as e:
            self._send_json({"error": f"请求体解析失败: {e}"}, 400)
            return
        
        import asyncio
        
        if path == "/api/agent":
            # Agent 任务
            prompt = body.get("prompt", "")
            system_prompt = body.get("system_prompt")
            if not prompt:
                self._send_json({"error": "缺少 prompt 参数"}, 400)
                return
            
            if system_prompt:
                agent._system_prompt = system_prompt
            
            task = asyncio.run(agent.run(prompt))
            self._send_json(task.to_dict())
        
        elif path == "/api/tools/call":
            # 直接调用工具
            tool_name = body.get("tool_name", "")
            arguments = body.get("arguments", {})
            if not tool_name:
                self._send_json({"error": "缺少 tool_name 参数"}, 400)
                return
            
            result = asyncio.run(tool_registry.execute(tool_name, **arguments))
            self._send_json(result)
        
        # ==================== 短剧 API ====================
        elif path == "/api/drama/create":
            # 创建短剧项目
            title = body.get("title", "")
            if not title:
                self._send_json({"error": "缺少 title 参数"}, 400)
                return
            
            project = drama_pipeline.create_project(
                title=title,
                synopsis=body.get("synopsis", ""),
                script=body.get("script", ""),
                input_type=body.get("input_type", "synopsis"),
                genre=body.get("genre", ""),
                target_duration=body.get("target_duration", 60),
                style=body.get("style", ""),
                episode_count=body.get("episode_count", 1),
            )
            self._send_json(project.to_dict())
        
        elif path == "/api/drama/run":
            # 执行短剧流水线（全部阶段）
            project_id = body.get("project_id", "")
            if not project_id:
                self._send_json({"error": "缺少 project_id 参数"}, 400)
                return
            
            project = asyncio.run(drama_pipeline.run_all_stages(
                project_id=project_id,
                from_stage=body.get("start_stage", "outline"),
                end_stage=body.get("end_stage", "compose"),
            ))
            self._send_json(project.to_dict())
        
        elif path == "/api/drama/run-stage":
            # 执行单个阶段（异步非阻塞）
            project_id = body.get("project_id", "")
            stage = body.get("stage", "")
            if not project_id or not stage:
                self._send_json({"error": "缺少 project_id 或 stage 参数"}, 400)
                return
            
            result = TaskManager.submit(project_id, stage)
            self._send_json(result)
        
        elif path == "/api/drama/edit-shot":
            # 编辑分镜
            project_id = body.get("project_id", "")
            shot_id = body.get("shot_id", "")
            if not project_id or not shot_id:
                self._send_json({"error": "缺少 project_id 或 shot_id 参数"}, 400)
                return
            
            project = drama_pipeline.get_project(project_id)
            if not project:
                self._send_json({"error": "项目不存在"}, 404)
                return
            
            for shot in project.shots:
                if shot.id == shot_id:
                    if "image_prompt" in body:
                        shot.image_prompt = body["image_prompt"]
                    if "video_prompt" in body:
                        shot.video_prompt = body["video_prompt"]
                    if "duration" in body:
                        shot.duration = body["duration"]
                    self._send_json({"status": "success", "shot": shot.id})
                    return
            
            self._send_json({"error": "分镜不存在"}, 404)
        
        else:
            self._send_json({"error": "未找到接口"}, 404)


def start_server(host="0.0.0.0", port=8000):
    """启动 HTTP 服务器"""
    server = HTTPServer((host, port), APIHandler)
    print(f"AgensClaw 服务器启动: http://localhost:{port}")
    print("打开浏览器访问 http://localhost:{port} 使用 Web UI")
    server.serve_forever()
