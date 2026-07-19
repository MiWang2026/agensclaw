"""
视频合成工具
"""
import json
import os
import subprocess
import tempfile
from typing import Any, Dict, List, Optional
from core.tools import Tool, ToolDefinition, ToolParameter, tool_registry
from core.composer import video_composer


class VideoComposeTool(Tool):
    """视频合成工具 - 将多个视频片段合成为一个完整视频"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="compose_videos",
            description="将多个视频片段合成为一个完整视频，支持转场效果和字幕",
            parameters=[
                ToolParameter(
                    name="video_urls",
                    type="array",
                    description="视频URL或本地路径列表",
                    required=True,
                ),
                ToolParameter(
                    name="output_path",
                    type="string",
                    description="输出文件路径（可选，默认自动生成）",
                    required=False,
                ),
                ToolParameter(
                    name="transition",
                    type="string",
                    description="转场效果：cut/fade/dissolve/wipe",
                    required=False,
                    default="fade",
                    enum=["cut", "fade", "dissolve", "wipe"],
                ),
                ToolParameter(
                    name="transition_duration",
                    type="number",
                    description="转场时长（秒）",
                    required=False,
                    default=0.5,
                ),
                ToolParameter(
                    name="subtitles",
                    type="array",
                    description="字幕列表，每项包含 {text, start_time, end_time}",
                    required=False,
                ),
                ToolParameter(
                    name="background_music",
                    type="string",
                    description="背景音乐URL或本地路径（可选）",
                    required=False,
                ),
                ToolParameter(
                    name="music_volume",
                    type="number",
                    description="背景音乐音量（0-1）",
                    required=False,
                    default=0.3,
                ),
            ],
        )
    
    async def execute(
        self,
        video_urls: List[str],
        output_path: Optional[str] = None,
        transition: str = "fade",
        transition_duration: float = 0.5,
        subtitles: Optional[List[Dict]] = None,
        subtitle_font: Optional[str] = None,
        background_music: Optional[str] = None,
        music_volume: float = 0.3,
        **kwargs
    ) -> Dict[str, Any]:
        # 检查ffmpeg是否可用
        try:
            subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            return {
                "status": "error",
                "error": "ffmpeg未安装，请先安装ffmpeg",
                "video_urls": video_urls,
            }
        
        # 生成输出路径
        if not output_path:
            output_path = os.path.join(
                tempfile.gettempdir(),
                f"composed_video_{hash(tuple(video_urls))}.mp4"
            )
        
        # 创建临时目录存放下载的视频
        temp_dir = tempfile.mkdtemp()
        local_videos = []
        
        try:
            # 下载视频（如果是URL）
            for i, url in enumerate(video_urls):
                if url.startswith("http"):
                    local_path = os.path.join(temp_dir, f"video_{i}.mp4")
                    await self._download_video(url, local_path)
                    local_videos.append(local_path)
                else:
                    local_videos.append(url)
            
            # 使用ffmpeg合成
            if len(local_videos) == 1:
                # 单个视频，直接复制
                cmd = ["ffmpeg", "-y", "-i", local_videos[0], "-c", "copy", output_path]
            else:
                # 多个视频，使用concat或转场
                if transition == "cut":
                    cmd = self._build_concat_cmd(local_videos, output_path)
                else:
                    cmd = self._build_xfade_cmd(local_videos, output_path, transition, transition_duration)
            
            # 执行ffmpeg命令
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                return {
                    "status": "error",
                    "error": f"ffmpeg执行失败: {result.stderr[:500]}",
                    "video_urls": video_urls,
                }
            
            # 添加字幕（如果有）
            if subtitles:
                output_path = await self._add_subtitles(output_path, subtitles, subtitle_font)
            
            # 添加背景音乐（如果有）
            if background_music:
                output_path = await self._add_background_music(
                    output_path, background_music, music_volume
                )
            
            return {
                "status": "success",
                "output_path": output_path,
                "total_videos": len(video_urls),
                "transition": transition,
            }
            
        except Exception as e:
            return {
                "status": "error",
                "error": str(e),
                "video_urls": video_urls,
            }
        finally:
            # 清理临时文件
            import shutil
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
    
    async def _download_video(self, url: str, output_path: str):
        """下载视频文件"""
        import urllib.request
        urllib.request.urlretrieve(url, output_path)
    
    def _build_concat_cmd(self, videos: List[str], output: str) -> List[str]:
        """构建简单拼接命令"""
        # 创建concat列表文件
        concat_file = os.path.join(tempfile.gettempdir(), "concat.txt")
        with open(concat_file, "w") as f:
            for v in videos:
                f.write(f"file '{v}'\n")
        
        return [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_file,
            "-c", "copy",
            output
        ]
    
    def _build_xfade_cmd(
        self, videos: List[str], output: str,
        transition: str, duration: float
    ) -> List[str]:
        """构建带转场的合成命令"""
        if len(videos) == 2:
            # 两个视频使用xfade
            return [
                "ffmpeg", "-y",
                "-i", videos[0],
                "-i", videos[1],
                "-filter_complex",
                f"xfade=transition={transition}:duration={duration}:offset=0",
                "-c:v", "libx264",
                "-preset", "fast",
                output
            ]
        else:
            # 多个视频，先两两合并
            # 简化处理：使用concat
            return self._build_concat_cmd(videos, output)
    
    async def _add_subtitles(
        self, video_path: str, subtitles: List[Dict], subtitle_font: Optional[str] = None
    ) -> str:
        """添加字幕（委托给已修复的 video_composer.add_subtitles：自动规避 Windows 路径冒号 + 字体自动探测）"""
        output_path = video_path.replace(".mp4", "_sub.mp4")

        # 生成SRT字幕文件
        srt_path = os.path.join(tempfile.gettempdir(), "subtitles.srt")
        with open(srt_path, "w", encoding="utf-8") as f:
            for i, sub in enumerate(subtitles, 1):
                start = sub.get("start_time", 0)
                end = sub.get("end_time", 0)
                text = sub.get("text", "")
                f.write(f"{i}\n")
                f.write(f"{self._format_time(start)} --> {self._format_time(end)}\n")
                f.write(f"{text}\n\n")

        # 复用 core.composer 的修复实现：字体自动探测 + 相对临时文件规避 Windows 冒号解析 bug
        return video_composer.add_subtitles(
            video_path, srt_path, output_path, font_name=subtitle_font
        )
    
    async def _add_background_music(
        self, video_path: str, music_path: str, volume: float
    ) -> str:
        """添加背景音乐"""
        output_path = video_path.replace(".mp4", "_music.mp4")
        
        # 下载音乐（如果是URL）
        if music_path.startswith("http"):
            local_music = os.path.join(tempfile.gettempdir(), "bgm.mp3")
            await self._download_video(music_path, local_music)
            music_path = local_music
        
        # 使用ffmpeg混合音频
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-i", music_path,
            "-filter_complex",
            f"[1:a]volume={volume}[bg];[0:a][bg]amix=inputs=2:duration=first",
            "-c:v", "copy",
            output_path
        ]
        
        subprocess.run(cmd, capture_output=True)
        return output_path
    
    def _format_time(self, seconds: float) -> str:
        """格式化时间为SRT格式"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


class VideoConcatTool(Tool):
    """简单视频拼接工具"""
    
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="concat_videos",
            description="简单拼接多个视频（无转场效果）",
            parameters=[
                ToolParameter(
                    name="video_urls",
                    type="array",
                    description="视频URL或本地路径列表",
                    required=True,
                ),
                ToolParameter(
                    name="output_path",
                    type="string",
                    description="输出文件路径",
                    required=False,
                ),
            ],
        )
    
    async def execute(
        self,
        video_urls: List[str],
        output_path: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        compose_tool = VideoComposeTool()
        return await compose_tool.execute(
            video_urls=video_urls,
            output_path=output_path,
            transition="cut",
        )


def register_compose_tools():
    """注册合成工具"""
    tool_registry.register(VideoComposeTool())
    tool_registry.register(VideoConcatTool())
