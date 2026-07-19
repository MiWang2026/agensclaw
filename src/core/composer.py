"""
视频合成引擎 - FFmpeg拼接分镜短片为完整单集
支持：拼接、字幕、配音、BGM、转场
"""
import os
import json
import shutil
import platform
import subprocess
import tempfile
from typing import Dict, List, Optional, Any


# ---------------------------------------------------------------------------
# 字幕字体：自动探测系统 CJK 字体 + 可配置覆盖
# ---------------------------------------------------------------------------
# 各平台候选字体（按优先级）。ffmpeg/libass 通过 FontName 解析，
# Windows 用 DirectWrite，Linux/macOS 用 fontconfig。
_CJK_FONT_CANDIDATES: Dict[str, List[str]] = {
    "Windows": ["Microsoft YaHei", "Microsoft YaHei UI", "SimHei", "SimSun", "Noto Sans CJK SC"],
    "Darwin": ["PingFang SC", "Heiti SC", "STHeiti", "Songti SC", "Noto Sans CJK SC"],
    "Linux": ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "Source Han Sans SC"],
}

# Windows 字体文件名 → 字体族名 映射（用于按文件存在性探测）
_WINDOWS_FONT_FILE_MAP = {
    "msyh.ttc": "Microsoft YaHei", "msyh.ttf": "Microsoft YaHei",
    "msyhl.ttc": "Microsoft YaHei Light",
    "simhei.ttf": "SimHei",
    "simsun.ttc": "SimSun", "simsun.ttf": "SimSun",
    "notosanscjksc-regular.otf": "Noto Sans CJK SC",
    "notosanscjksc-regular.ttc": "Noto Sans CJK SC",
}

# macOS 字体文件名 → 字体族名 映射
_DARWIN_FONT_FILE_MAP = {
    "PingFang.ttc": "PingFang SC",
    "STHeiti Light.ttc": "Heiti SC",
    "Songti.ttc": "Songti SC",
    "Hiragino Sans GB.ttc": "Hiragino Sans GB",
}

_DEFAULT_CJK_FONT: Optional[str] = None


def _detect_cjk_font() -> str:
    """探测系统中实际存在的 CJK 字体族名，供 ffmpeg subtitles 滤镜使用。"""
    system = platform.system()
    if system == "Windows":
        fonts_dir = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")
        for fname, font_name in _WINDOWS_FONT_FILE_MAP.items():
            if os.path.exists(os.path.join(fonts_dir, fname)):
                return font_name
        return "Microsoft YaHei"
    if system == "Darwin":
        for d in ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]:
            for fname, font_name in _DARWIN_FONT_FILE_MAP.items():
                if os.path.exists(os.path.join(d, fname)):
                    return font_name
        # 回退：fontconfig
        found = _detect_via_fc_list(_CJK_FONT_CANDIDATES["Darwin"])
        return found or "PingFang SC"
    # Linux / 其它：fontconfig
    found = _detect_via_fc_list(_CJK_FONT_CANDIDATES["Linux"])
    return found or "Noto Sans CJK SC"


def _detect_via_fc_list(candidates: List[str]) -> Optional[str]:
    """通过 fc-list 探测已安装字体。"""
    try:
        out = subprocess.run(
            ["fc-list", ": family"], capture_output=True, text=True, timeout=10
        ).stdout
    except Exception:
        return None
    installed = {line.strip().lower() for line in out.splitlines() if line.strip()}
    for c in candidates:
        cl = c.lower()
        for fam in installed:
            if cl in fam or fam in cl:
                return c
    return None


def get_subtitle_font() -> str:
    """获取字幕字体（带缓存）。

    优先级：环境变量 AGENS_CLAW_SUBTITLE_FONT > 自动探测系统字体。
    可被 add_subtitles / compose_episode 的 font_name / subtitle_style 参数覆盖。
    """
    global _DEFAULT_CJK_FONT
    if _DEFAULT_CJK_FONT is None:
        env_font = os.environ.get("AGENS_CLAW_SUBTITLE_FONT")
        _DEFAULT_CJK_FONT = env_font or _detect_cjk_font()
    return _DEFAULT_CJK_FONT


class VideoComposer:
    """视频合成器"""
    
    def __init__(self, output_dir: str = "output/final"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
    
    def _run_ffmpeg(self, cmd: List[str], desc: str = "") -> bool:
        """执行ffmpeg命令"""
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=600
            )
            if result.returncode != 0:
                print(f"FFmpeg失败[{desc}]: {result.stderr[:500]}")
                return False
            return True
        except Exception as e:
            print(f"FFmpeg异常[{desc}]: {e}")
            return False
    
    def get_media_duration(self, path: str) -> float:
        """获取音视频时长"""
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-show_entries", "format=duration",
                "-of", "csv=p=0", path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            return float(result.stdout.strip() or 0)
        except Exception:
            return 0.0
    
    def concat_videos(
        self,
        video_paths: List[str],
        output_path: str,
        transition: str = "fade",
        transition_duration: float = 0.5,
    ) -> str:
        """拼接视频片段
        
        Args:
            video_paths: 按顺序的视频文件路径列表
            output_path: 输出文件路径
            transition: 转场类型 (fade/cut/dissolve)
            transition_duration: 转场时长（秒）
        
        Returns:
            输出文件路径
        """
        if not video_paths:
            raise ValueError("没有视频片段可拼接")
        
        if len(video_paths) == 1:
            import shutil
            shutil.copy2(video_paths[0], output_path)
            return output_path
        
        # 创建concat列表文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            concat_file = f.name
            for vp in video_paths:
                # 路径中的单引号需要转义
                safe_path = vp.replace("'", "'\\''")
                f.write(f"file '{safe_path}'\n")
        
        try:
            if transition == "cut":
                # 简单拼接，无转场
                cmd = [
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                    "-i", concat_file, "-c", "copy", output_path
                ]
            else:
                # 带fade转场的拼接 - 需要逐个处理
                return self._concat_with_transitions(
                    video_paths, output_path, transition, transition_duration
                )
            
            success = self._run_ffmpeg(cmd, "concat")
            return output_path if success else ""
        finally:
            os.unlink(concat_file)
    
    def _concat_with_transitions(
        self,
        video_paths: List[str],
        output_path: str,
        transition: str = "fade",
        duration: float = 0.5,
    ) -> str:
        """带转场效果的拼接"""
        if len(video_paths) <= 1:
            if video_paths:
                import shutil
                shutil.copy2(video_paths[0], output_path)
            return output_path
        
        # 获取每个视频的时长
        durations = [self.get_media_duration(vp) for vp in video_paths]
        
        # 构建复杂的filter链
        inputs = []
        for vp in video_paths:
            inputs.extend(["-i", vp])
        
        filter_parts = []
        n = len(video_paths)
        
        for i in range(n):
            d = durations[i]
            fade_out_start = max(0, d - duration)
            
            if i == 0:
                # 第一段：只有fade out
                filter_parts.append(
                    f"[{i}:v]fade=t=out:st={fade_out_start}:d={duration},setpts=PTS-STARTPTS[v{i}]"
                )
            elif i == n - 1:
                # 最后一段：只有fade in
                filter_parts.append(
                    f"[{i}:v]fade=t=in:st=0:d={duration},setpts=PTS-STARTPTS[v{i}]"
                )
            else:
                # 中间段：fade in + fade out
                filter_parts.append(
                    f"[{i}:v]fade=t=in:st=0:d={duration},fade=t=out:st={max(0,d-duration)}:d={duration},setpts=PTS-STARTPTS[v{i}]"
                )
        
        # 音频处理
        for i in range(n):
            filter_parts.append(f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[a{i}]")
        
        # 拼接
        concat_inputs = "".join(f"[v{i}][a{i}]" for i in range(n))
        filter_parts.append(
            f"{concat_inputs}concat=n={n}:v=1:a=1[outv][outa]"
        )
        
        filter_complex = ";\n".join(filter_parts)
        
        cmd = ["ffmpeg", "-y"] + inputs + [
            "-filter_complex", filter_complex,
            "-map", "[outv]", "-map", "[outa]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            output_path
        ]
        
        success = self._run_ffmpeg(cmd, "transitions")
        return output_path if success else ""
    
    def add_audio_track(
        self,
        video_path: str,
        audio_path: str,
        output_path: str,
        audio_volume: float = 1.0,
        mix: bool = True,
    ) -> str:
        """给视频添加音轨
        
        Args:
            video_path: 原始视频
            audio_path: 要添加的音频
            output_path: 输出路径
            audio_volume: 音频音量倍数
            mix: True=混合原音轨, False=替换原音轨
        """
        if mix:
            cmd = [
                "ffmpeg", "-y",
                "-i", video_path, "-i", audio_path,
                "-filter_complex",
                f"[1:a]volume={audio_volume}[a1];[0:a][a1]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                output_path
            ]
        else:
            cmd = [
                "ffmpeg", "-y",
                "-i", video_path, "-i", audio_path,
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                "-shortest",
                output_path
            ]
        
        self._run_ffmpeg(cmd, "add_audio")
        return output_path
    
    def add_subtitles(
        self,
        video_path: str,
        srt_path: str,
        output_path: str,
        font_size: int = 24,
        font_color: str = "white",
        outline_color: str = "black",
        position: str = "bottom",
        font_name: Optional[str] = None,
    ) -> str:
        """烧入字幕到视频

        Args:
            font_name: 字幕字体族名。为 None 时自动探测系统 CJK 字体
                       （Windows→微软雅黑，macOS→苹方，Linux→Noto CJK）。
                       也可用环境变量 AGENS_CLAW_SUBTITLE_FONT 全局覆盖。
        """
        if font_name is None:
            font_name = get_subtitle_font()
        margin_v = 30 if position == "bottom" else -1
        style = (
            f"FontSize={font_size},FontName={font_name},"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            f"Outline=2,Shadow=1,MarginV={margin_v}"
        )

        # Windows 绝对路径含盘符冒号(C:)与反斜杠，会破坏 subtitles 滤镜解析：
        # filtergraph 把 ':' 当成选项分隔符，报 original_size 解析失败。
        # 实测单引号/转义在本机 ffmpeg 均无效，最稳妥做法是把字幕复制为
        # 当前工作目录下的相对临时文件（无冒号），烧录后清理。
        safe_srt = srt_path
        tmp_srt = None
        if ":" in srt_path or "\\" in srt_path:
            tmp_name = f"._sub_{os.getpid()}_{abs(hash(srt_path))}.srt"
            try:
                shutil.copy2(srt_path, tmp_name)
                safe_srt = tmp_name
                tmp_srt = tmp_name
            except Exception as e:
                print(f"[subtitles] 复制字幕到相对路径失败，回退原路径: {e}")
                safe_srt = srt_path

        try:
            cmd = [
                "ffmpeg", "-y",
                "-i", video_path,
                "-vf", f"subtitles={safe_srt}:force_style='{style}'",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "copy",
                output_path
            ]
            self._run_ffmpeg(cmd, "subtitles")
        finally:
            if tmp_srt and os.path.exists(tmp_srt):
                try:
                    os.unlink(tmp_srt)
                except Exception:
                    pass

        return output_path
    
    def add_bgm(
        self,
        video_path: str,
        bgm_path: str,
        output_path: str,
        bgm_volume: float = 0.3,
        fade_in: float = 2.0,
        fade_out: float = 3.0,
    ) -> str:
        """添加背景音乐"""
        video_duration = self.get_media_duration(video_path)
        
        fade_out_start = max(0, video_duration - fade_out)
        
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path, "-i", bgm_path,
            "-filter_complex",
            (
                f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{video_duration},"
                f"volume={bgm_volume},"
                f"afade=t=in:st=0:d={fade_in},"
                f"afade=t=out:st={fade_out_start}:d={fade_out}[bgm];"
                f"[0:a][bgm]amix=inputs=2:duration=first[aout]"
            ),
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
            output_path
        ]
        
        self._run_ffmpeg(cmd, "bgm")
        return output_path
    
    def compose_episode(
        self,
        shots: List[Dict[str, Any]],
        output_path: str,
        bgm_path: Optional[str] = None,
        subtitle_style: Optional[Dict] = None,
        transition: str = "fade",
        transition_duration: float = 0.5,
    ) -> str:
        """合成完整单集
        
        Args:
            shots: 分镜列表，每项包含:
                - video_url: 视频文件路径或URL
                - audio_path: 配音文件路径（可选）
                - dialogue: 台词文本（用于生成字幕）
                - duration: 时长
            output_path: 最终输出路径
            bgm_path: 背景音乐路径（可选）
            subtitle_style: 字幕样式（可选），键支持:
                font_name(字体族名), font_size, font_color,
                outline_color, position。未指定 font_name 时自动探测系统 CJK 字体。
            transition: 转场类型
            transition_duration: 转场时长
        
        Returns:
            最终视频路径
        """
        # 1. 收集有效的视频片段
        video_paths = []
        for shot in shots:
            vp = shot.get("video_url", "")
            if vp and os.path.exists(vp):
                video_paths.append(vp)
        
        if not video_paths:
            raise ValueError("没有可用的视频片段")
        
        # 2. 拼接视频
        with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as tmp:
            concat_output = tmp.name
        
        try:
            self.concat_videos(video_paths, concat_output, transition, transition_duration)
            
            current = concat_output
            
            # 3. 添加配音（如果有）
            audio_files = []
            for shot in shots:
                ap = shot.get("audio_path", "")
                if ap and os.path.exists(ap):
                    audio_files.append(ap)
            
            if audio_files:
                # 创建配音合并音轨
                with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as tmp2:
                    audio_output = tmp2.name
                
                # 合并所有配音为一条音轨
                audio_list_file = os.path.join(tempfile.gettempdir(), "audio_list.txt")
                with open(audio_list_file, 'w') as f:
                    for af in audio_files:
                        f.write(f"file '{af}'\n")
                
                merged_audio = os.path.join(tempfile.gettempdir(), "merged_voice.mp3")
                self._run_ffmpeg([
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                    "-i", audio_list_file, "-c", "copy", merged_audio
                ], "merge_audio")
                
                # 将配音叠加到视频上
                voice_output = os.path.join(tempfile.gettempdir(), "with_voice.mp4")
                self.add_audio_track(current, merged_audio, voice_output, mix=True)
                current = voice_output
                os.unlink(audio_output)
            
            # 4. 添加字幕（如果有对话）
            subtitle_texts = []
            for shot in shots:
                dialogue = shot.get("dialogue", "")
                if dialogue and dialogue.strip():
                    subtitle_texts.append(dialogue)
            
            if subtitle_texts:
                srt_path = self._generate_srt(shots)
                if srt_path:
                    sub_output = os.path.join(tempfile.gettempdir(), "with_subs.mp4")
                    sub_kwargs = dict(subtitle_style) if subtitle_style else {}
                    self.add_subtitles(current, srt_path, sub_output, **sub_kwargs)
                    current = sub_output
            
            # 5. 添加BGM
            if bgm_path and os.path.exists(bgm_path):
                bgm_output = os.path.join(tempfile.gettempdir(), "with_bgm.mp4")
                self.add_bgm(current, bgm_path, bgm_output)
                current = bgm_output
            
            # 6. 复制到最终输出
            shutil.copy2(current, output_path)
            return output_path
        
        finally:
            # 清理临时文件
            for f in [concat_output]:
                if os.path.exists(f):
                    os.unlink(f)
    
    def _generate_srt(self, shots: List[Dict]) -> Optional[str]:
        """根据分镜生成SRT字幕文件"""
        srt_lines = []
        idx = 1
        current_time = 0.0
        
        for shot in shots:
            dialogue = shot.get("dialogue", "")
            duration = shot.get("duration", 3.0)
            
            if dialogue and dialogue.strip():
                start = self._format_srt_time(current_time)
                end = self._format_srt_time(current_time + duration)
                srt_lines.append(f"{idx}")
                srt_lines.append(f"{start} --> {end}")
                srt_lines.append(dialogue.strip())
                srt_lines.append("")
                idx += 1
            
            current_time += duration
        
        if not srt_lines:
            return None
        
        srt_path = os.path.join(tempfile.gettempdir(), "subtitles.srt")
        with open(srt_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(srt_lines))
        return srt_path
    
    @staticmethod
    def _format_srt_time(seconds: float) -> str:
        """秒数转SRT时间格式"""
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms = int((seconds % 1) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# 全局实例
video_composer = VideoComposer()
