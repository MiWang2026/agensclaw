"""
CLI 平台适配器
"""
import sys
import json
import asyncio
import argparse
from core.agent import agent
from core.tools import tool_registry


def cmd_chat(args):
    """对话命令"""
    from core.llm import llm_client
    messages = [{"role": "user", "content": args.prompt}]
    response = asyncio.run(llm_client.chat(messages))
    print(response)


def cmd_agent(args):
    """Agent 任务命令"""
    task = asyncio.run(agent.run(args.prompt))
    print(json.dumps(task.to_dict(), ensure_ascii=False, indent=2))


def cmd_tool(args):
    """工具调用命令"""
    result = asyncio.run(tool_registry.execute(args.tool_name, **json.loads(args.arguments)))
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_list_tools(args):
    """列出工具命令"""
    tools = tool_registry.get_definitions()
    print("可用工具:")
    for tool in tools:
        print(f"  - {tool.name}: {tool.description}")


def cmd_list_tasks(args):
    """列出任务命令"""
    tasks = agent.list_tasks()
    print(f"任务列表 (共 {len(tasks)} 个):")
    for task in tasks:
        print(f"  - {task.id}: {task.status} - {task.prompt[:50]}...")


# ==================== 短剧命令 ====================

def cmd_drama_create(args):
    """创建短剧项目"""
    from pipeline.models import PipelineConfig, PipelineResult
    from datetime import datetime
    
    pipeline_id = f"drama_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    config = PipelineConfig(
        title=args.title,
        genre=args.genre or "奇幻",
        theme="成长",
        target_duration=args.duration,
        style=getattr(args, "style", "") or "",
        seed=getattr(args, "seed", 0) or 0,
        negative_prompt=getattr(args, "negative_prompt", "") or "",
        subtitle_font=getattr(args, "subtitle_font", None) or None,
    )
    result = PipelineResult(pipeline_id=pipeline_id, config=config, status="created")
    
    # 保存到临时存储
    import tools.drama as drama_module
    drama_module._drama_projects[pipeline_id] = result
    
    print(json.dumps({"project_id": pipeline_id, "title": args.title, "status": "created"}, ensure_ascii=False, indent=2))


def cmd_drama_run(args):
    """执行短剧流水线"""
    from pipeline.orchestrator import DramaPipeline
    from pipeline.models import PipelineConfig
    import tools.drama as drama_module
    
    # 如果有project_id，使用现有配置
    if args.project_id in drama_module._drama_projects:
        existing = drama_module._drama_projects[args.project_id]
        config = existing.config
    else:
        config = PipelineConfig(
            title=args.title or "AI短剧",
            genre=args.genre or "奇幻",
            theme=args.theme or "成长",
            target_duration=args.duration,
            subtitle_font=getattr(args, "subtitle_font", None) or None,
        )
    
    pipeline = DramaPipeline(config)
    result = asyncio.run(pipeline.run())
    
    # 保存结果
    drama_module._drama_projects[result.pipeline_id] = result
    
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


def cmd_drama_get(args):
    """获取短剧详情"""
    import tools.drama as drama_module
    
    if args.project_id not in drama_module._drama_projects:
        print(f"项目不存在: {args.project_id}")
        return
    
    result = drama_module._drama_projects[args.project_id]
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


def cmd_drama_list(args):
    """列出短剧项目"""
    import tools.drama as drama_module
    
    projects = list(drama_module._drama_projects.values())
    print(f"短剧项目 (共 {len(projects)} 个):")
    for p in projects:
        print(f"  - {p.pipeline_id}: {p.config.title} [{p.status}]")


def cmd_drama_edit_shot(args):
    """编辑分镜"""
    import tools.drama as drama_module
    
    if args.project_id not in drama_module._drama_projects:
        print(f"项目不存在: {args.project_id}")
        return
    
    result = drama_module._drama_projects[args.project_id]
    if not result.script:
        print("项目尚未生成剧本")
        return
    
    shot_id = int(args.shot_id)
    for shot in result.script.shots:
        if shot.shot_id == shot_id:
            if args.image_prompt:
                shot.image_prompt = args.image_prompt
            if args.video_prompt:
                shot.video_prompt = args.video_prompt
            if args.duration:
                shot.duration = args.duration
            print(f"分镜 {shot_id} 已更新")
            return
    
    print(f"分镜不存在: {shot_id}")


def main():
    parser = argparse.ArgumentParser(description="AgensClaw CLI - 多平台智能体应用")
    subparsers = parser.add_subparsers(dest="command", help="可用命令")
    
    # chat 命令
    chat_parser = subparsers.add_parser("chat", help="普通对话")
    chat_parser.add_argument("prompt", help="对话内容")
    chat_parser.set_defaults(func=cmd_chat)
    
    # agent 命令
    agent_parser = subparsers.add_parser("agent", help="Agent 任务")
    agent_parser.add_argument("prompt", help="任务描述")
    agent_parser.set_defaults(func=cmd_agent)
    
    # tool 命令
    tool_parser = subparsers.add_parser("tool", help="调用工具")
    tool_parser.add_argument("tool_name", help="工具名称")
    tool_parser.add_argument("--arguments", default="{}", help="工具参数 (JSON)")
    tool_parser.set_defaults(func=cmd_tool)
    
    # list-tools 命令
    list_tools_parser = subparsers.add_parser("list-tools", help="列出可用工具")
    list_tools_parser.set_defaults(func=cmd_list_tools)
    
    # list-tasks 命令
    list_tasks_parser = subparsers.add_parser("list-tasks", help="列出任务")
    list_tasks_parser.set_defaults(func=cmd_list_tasks)
    
    # ==================== 短剧子命令 ====================
    drama_parser = subparsers.add_parser("drama", help="短剧相关命令")
    drama_subparsers = drama_parser.add_subparsers(dest="drama_command", help="短剧命令")
    
    # drama create
    drama_create = drama_subparsers.add_parser("create", help="创建短剧项目")
    drama_create.add_argument("title", help="短剧标题")
    drama_create.add_argument("--premise", help="故事前提")
    drama_create.add_argument("--genre", help="类型")
    drama_create.add_argument("--duration", type=float, default=60, help="目标时长（秒）")
    drama_create.add_argument("--style", help="视觉风格（画布 token）")
    drama_create.add_argument("--seed", type=int, default=0, help="一致性种子（0=不锁定）")
    drama_create.add_argument("--negative-prompt", default="", help="反向提示词护栏")
    drama_create.add_argument("--subtitle-font", default=None, help="字幕字体族名（可选，默认自动探测系统字体）")
    drama_create.set_defaults(func=cmd_drama_create)
    
    # drama run
    drama_run = drama_subparsers.add_parser("run", help="执行短剧流水线")
    drama_run.add_argument("project_id", nargs="?", help="项目 ID（可选）")
    drama_run.add_argument("--title", help="短剧标题")
    drama_run.add_argument("--genre", help="题材类型")
    drama_run.add_argument("--theme", help="主题")
    drama_run.add_argument("--duration", type=float, default=60, help="目标时长（秒）")
    drama_run.add_argument("--subtitle-font", default=None, help="字幕字体族名（可选，默认自动探测系统字体）")
    drama_run.set_defaults(func=cmd_drama_run)
    
    # drama get
    drama_get = drama_subparsers.add_parser("get", help="获取短剧详情")
    drama_get.add_argument("project_id", help="项目 ID")
    drama_get.set_defaults(func=cmd_drama_get)
    
    # drama list
    drama_list = drama_subparsers.add_parser("list", help="列出短剧项目")
    drama_list.set_defaults(func=cmd_drama_list)
    
    # drama edit-shot
    drama_edit_shot = drama_subparsers.add_parser("edit-shot", help="编辑分镜")
    drama_edit_shot.add_argument("project_id", help="项目 ID")
    drama_edit_shot.add_argument("shot_id", help="分镜 ID")
    drama_edit_shot.add_argument("--image-prompt", help="图像提示词")
    drama_edit_shot.add_argument("--video-prompt", help="视频提示词")
    drama_edit_shot.add_argument("--duration", type=float, help="镜头时长")
    drama_edit_shot.set_defaults(func=cmd_drama_edit_shot)
    
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return
    
    # 处理短剧子命令
    if args.command == "drama":
        if not args.drama_command:
            drama_parser.print_help()
            return
        args.func(args)
    else:
        args.func(args)
