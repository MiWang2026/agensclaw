"""
工具初始化 - 注册所有内置工具
"""
from tools.image import register_image_tools
from tools.video import register_video_tools
from tools.drama import register_drama_tools
from tools.compose import register_compose_tools


def init_tools():
    """初始化所有工具"""
    register_image_tools()
    register_video_tools()
    register_drama_tools()
    register_compose_tools()
