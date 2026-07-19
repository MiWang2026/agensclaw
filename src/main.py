"""
AgensClaw - 多平台智能体应用
主入口文件
"""
import sys
import os

# 添加 src 目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.config import get_config
from core.events import event_bus
from tools import init_tools


def init():
    """初始化应用"""
    # 初始化工具
    init_tools()
    
    # 启动后台轮询
    from core.poller import start_background_poll
    start_background_poll()
    
    # 注册事件处理器
    def on_task_completed(event):
        print(f"[Event] 任务完成: {event.data.get('task_id')}")
    
    def on_media_generated(event):
        print(f"[Event] 媒体生成: {event.data.get('media_type')} - {event.data.get('url')}")
    
    def on_drama_stage(event):
        print(f"[Event] 短剧阶段: {event.data.get('stage_name')} - {event.data.get('project_id')}")
    
    def on_drama_completed(event):
        print(f"[Event] 短剧完成: {event.data.get('title')} - {event.data.get('project_id')}")
    
    def on_drama_failed(event):
        print(f"[Event] 短剧失败: {event.data.get('error')} - {event.data.get('project_id')}")
    
    event_bus.on("task_completed", on_task_completed)
    event_bus.on("media_generated", on_media_generated)
    event_bus.on("drama_stage_started", on_drama_stage)
    event_bus.on("drama_stage_completed", on_drama_stage)
    event_bus.on("drama_completed", on_drama_completed)
    event_bus.on("drama_failed", on_drama_failed)


def main():
    """主函数"""
    init()
    
    if len(sys.argv) > 1 and sys.argv[1] == "server":
        # 启动 FastAPI 服务器
        from platforms.api import start_server
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
        start_server(port=port)
    elif len(sys.argv) > 1 and sys.argv[1] == "server-legacy":
        # 启动旧版 http.server
        from platforms.web import start_server
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
        start_server(port=port)
    else:
        # CLI 模式
        from platforms.cli import main as cli_main
        cli_main()


if __name__ == "__main__":
    main()
