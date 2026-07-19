"""
TTS配音模块 - 使用 edge-tts 生成台词音频
"""
import os
import asyncio
import edge_tts
from typing import Dict, List, Optional


# 可用音色映射
VOICE_MAP = {
    "晓晓": "zh-CN-XiaoxiaoNeural",
    "云扬": "zh-CN-YunyangNeural",
    "云希": "zh-CN-YunxiNeural",
    "云野": "zh-CN-YunyeNeural",
    "晓伊": "zh-CN-XiaoyiNeural",
    "云健": "zh-CN-YunjianNeural",
    "晓墨": "zh-CN-XiaomoNeural",
    "晓辰": "zh-CN-XiaochenNeural",
    "male": "zh-CN-YunxiNeural",
    "female": "zh-CN-XiaoxiaoNeural",
}

DEFAULT_VOICE = "zh-CN-YunxiNeural"


class TTSGenerator:
    """TTS音频生成器"""
    
    def __init__(self, output_dir: str = "output/tts"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
    
    def _resolve_voice(self, voice: str) -> str:
        """解析音色名称"""
        return VOICE_MAP.get(voice, voice) if voice else DEFAULT_VOICE
    
    async def generate_line(
        self,
        text: str,
        output_path: str,
        voice: str = "male",
        rate: str = "+0%",
        volume: str = "+0%",
    ) -> str:
        """生成单条台词音频"""
        voice_id = self._resolve_voice(voice)
        communicate = edge_tts.Communicate(text, voice_id, rate=rate, volume=volume)
        await communicate.save(output_path)
        return output_path
    
    async def generate_shot_audio(
        self,
        shot_id: str,
        dialogue: str,
        voice: str = "male",
        rate: str = "+0%",
    ) -> Optional[str]:
        """为单个分镜生成配音"""
        if not dialogue or not dialogue.strip():
            return None
        
        output_path = os.path.join(self.output_dir, f"shot_{shot_id}.mp3")
        try:
            await self.generate_line(dialogue, output_path, voice=voice, rate=rate)
            return output_path
        except Exception as e:
            print(f"TTS生成失败 shot={shot_id}: {e}")
            return None
    
    async def generate_episode_audio(
        self,
        shots: List[Dict],
        voice: str = "male",
        rate: str = "+0%",
    ) -> Dict[str, str]:
        """为整集所有分镜生成配音
        
        Args:
            shots: [{"shot_id": "1", "dialogue": "台词内容", ...}, ...]
        
        Returns:
            {"shot_id": "audio_path", ...}
        """
        results = {}
        for shot in shots:
            shot_id = str(shot.get("shot_id", ""))
            dialogue = shot.get("dialogue", "")
            path = await self.generate_shot_audio(shot_id, dialogue, voice, rate)
            if path:
                results[shot_id] = path
        return results
    
    def get_audio_duration(self, audio_path: str) -> float:
        """获取音频时长（秒），使用ffprobe"""
        import subprocess
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-show_entries", "format=duration",
                "-of", "csv=p=0",
                audio_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            return float(result.stdout.strip())
        except Exception:
            return 0.0


# 全局实例
tts_generator = TTSGenerator()
