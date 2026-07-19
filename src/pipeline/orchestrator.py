"""
短剧流水线编排器
"""
import json
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime
from core.llm import llm_client
from core.tools import tool_registry
from core.events import event_bus
from pipeline.models import (
    PipelineConfig, PipelineResult, PipelineStage,
    StageResult, Script, AssetCollection, Character, Scene, Shot
)
from pipeline.prompts import (
    IDEA_PROMPT, SCRIPT_PROMPT, STORYBOARD_PROMPT,
    ASSET_EXTRACTION_PROMPT
)


class DramaPipeline:
    """短剧流水线"""
    
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.result: Optional[PipelineResult] = None
        self._stage_handlers = {
            PipelineStage.IDEA: self._stage_idea,
            PipelineStage.SCRIPT: self._stage_script,
            PipelineStage.STORYBOARD: self._stage_storyboard,
            PipelineStage.ASSETS: self._stage_assets,
            PipelineStage.IMAGE_GEN: self._stage_image_gen,
            PipelineStage.VIDEO_GEN: self._stage_video_gen,
            PipelineStage.COMPOSE: self._stage_compose,
            PipelineStage.OUTPUT: self._stage_output,
        }
    
    async def run(self, pipeline_id: str = None) -> PipelineResult:
        """执行完整流水线"""
        pipeline_id = pipeline_id or f"drama_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        self.result = PipelineResult(
            pipeline_id=pipeline_id,
            config=self.config,
        )
        
        stages = list(PipelineStage)
        
        for stage in stages:
            await self._run_stage(stage)
            
            if self.result.stage_results[stage.value].status == "failed":
                self.result.status = "failed"
                return self.result
        
        self.result.status = "completed"
        self.result.completed_at = datetime.now()
        return self.result
    
    async def _run_stage(self, stage: PipelineStage):
        """执行单个阶段"""
        stage_result = StageResult(
            stage=stage,
            status="running",
            started_at=datetime.now(),
        )
        self.result.stage_results[stage.value] = stage_result
        
        try:
            handler = self._stage_handlers[stage]
            data = await handler()
            stage_result.data = data
            stage_result.status = "completed"
            stage_result.completed_at = datetime.now()
            
            await event_bus.emit_async({
                "name": "pipeline_stage_completed",
                "data": {
                    "pipeline_id": self.result.pipeline_id,
                    "stage": stage.value,
                }
            })
            
        except Exception as e:
            stage_result.status = "failed"
            stage_result.error = str(e)
            stage_result.completed_at = datetime.now()
            
            await event_bus.emit_async({
                "name": "pipeline_stage_failed",
                "data": {
                    "pipeline_id": self.result.pipeline_id,
                    "stage": stage.value,
                    "error": str(e),
                }
            })
    
    async def _call_llm(self, prompt: str, system_prompt: str = None) -> str:
        """调用LLM"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        
        return await llm_client.chat(
            messages=messages,
            temperature=self.config.temperature,
        )
    
    async def _call_llm_json(self, prompt: str, system_prompt: str = None) -> Dict[str, Any]:
        """调用LLM并解析JSON"""
        response = await self._call_llm(prompt, system_prompt)
        
        # 尝试提取JSON
        try:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0]
            else:
                json_str = response
            
            return json.loads(json_str.strip())
        except json.JSONDecodeError:
            # 如果解析失败，返回原始响应
            return {"raw_response": response}
    
    async def _stage_idea(self) -> Dict[str, Any]:
        """阶段1: 创意生成"""
        prompt = IDEA_PROMPT.format(
            genre=self.config.genre,
            theme=self.config.theme,
            duration=self.config.target_duration,
        )
        
        data = await self._call_llm_json(prompt, self.config.system_prompt)
        
        # 计算镜头数
        shot_count = int(self.config.target_duration / self.config.video_duration)
        data["shot_count"] = shot_count
        
        return data
    
    async def _stage_script(self) -> Dict[str, Any]:
        """阶段2: 剧本编写"""
        idea_data = self.result.stage_results[PipelineStage.IDEA.value].data
        
        prompt = SCRIPT_PROMPT.format(
            title=idea_data.get("title", self.config.title),
            genre=idea_data.get("genre", self.config.genre),
            theme=idea_data.get("theme", self.config.theme),
            synopsis=idea_data.get("synopsis", ""),
            hook=idea_data.get("hook", ""),
            climax=idea_data.get("climax", ""),
            ending=idea_data.get("ending", ""),
            shot_count=idea_data.get("shot_count", 10),
        )
        
        data = await self._call_llm_json(prompt, self.config.system_prompt)
        
        # 构建Script对象
        script = Script(
            title=idea_data.get("title", self.config.title),
            genre=idea_data.get("genre", self.config.genre),
            theme=idea_data.get("theme", self.config.theme),
            synopsis=idea_data.get("synopsis", ""),
        )
        
        # 解析角色
        for char_data in data.get("characters", []):
            character = Character(
                name=char_data.get("name", ""),
                description=char_data.get("description", ""),
                appearance=char_data.get("appearance", ""),
                personality=char_data.get("personality", ""),
                voice_style=char_data.get("voice_style", ""),
            )
            script.characters.append(character)
        
        # 解析场景
        for scene_data in data.get("scenes", []):
            scene = Scene(
                name=scene_data.get("name", ""),
                description=scene_data.get("description", ""),
                location=scene_data.get("location", ""),
                time_of_day=scene_data.get("time_of_day", "day"),
                mood=scene_data.get("mood", ""),
            )
            script.scenes.append(scene)
        
        # 解析镜头
        for shot_data in data.get("shots", []):
            shot = Shot(
                shot_id=shot_data.get("shot_id", 0),
                scene_name=shot_data.get("scene_name", ""),
                description=shot_data.get("description", ""),
                duration=shot_data.get("duration", self.config.video_duration),
                characters=shot_data.get("characters", []),
                dialogue=shot_data.get("dialogue", ""),
                action=shot_data.get("action", ""),
                camera=shot_data.get("camera", ""),
            )
            script.shots.append(shot)
            script.total_duration += shot.duration
        
        self.result.script = script
        return data
    
    async def _stage_storyboard(self) -> Dict[str, Any]:
        """阶段3: 分镜脚本优化"""
        script = self.result.script
        
        canvas = self.config.canvas()
        style_block = canvas.style or "（未指定，请保持自然、统一的电影质感）"
        
        # 准备当前分镜信息
        shots_info = []
        for shot in script.shots:
            shots_info.append({
                "shot_id": shot.shot_id,
                "scene_name": shot.scene_name,
                "description": shot.description,
                "duration": shot.duration,
                "characters": shot.characters,
                "dialogue": shot.dialogue,
                "action": shot.action,
                "camera": shot.camera,
            })
        
        prompt = STORYBOARD_PROMPT.format(
            title=script.title,
            characters=json.dumps([c.name for c in script.characters], ensure_ascii=False),
            scenes=json.dumps([s.name for s in script.scenes], ensure_ascii=False),
            style=style_block,
            current_shots=json.dumps(shots_info, ensure_ascii=False, indent=2),
        )
        
        data = await self._call_llm_json(prompt, self.config.system_prompt)
        
        # 更新镜头的提示词
        optimized_shots = data.get("shots", [])
        for i, shot in enumerate(script.shots):
            if i < len(optimized_shots):
                opt = optimized_shots[i]
                shot.image_prompt = opt.get("image_prompt", "")
                shot.video_prompt = opt.get("video_prompt", "")
        
        return data
    
    async def _stage_assets(self) -> Dict[str, Any]:
        """阶段4: 提取资产"""
        script = self.result.script
        
        prompt = ASSET_EXTRACTION_PROMPT.format(
            characters=json.dumps(
                [{"name": c.name, "appearance": c.appearance} for c in script.characters],
                ensure_ascii=False
            ),
            scenes=json.dumps(
                [{"name": s.name, "description": s.description} for s in script.scenes],
                ensure_ascii=False
            ),
        )
        
        data = await self._call_llm_json(prompt, self.config.system_prompt)
        
        # 构建资产集合
        assets = AssetCollection(
            characters=script.characters,
            scenes=script.scenes,
        )
        
        self.result.assets = assets
        return data
    
    async def _stage_image_gen(self) -> Dict[str, Any]:
        """阶段5: 生成图片（角色参考图 + 场景参考图 + 逐镜头分镜图，统一风格画布）"""
        script = self.result.script
        assets = self.result.assets
        canvas = self.config.canvas()
        
        results = []
        
        # 生成角色参考图（1:1 用于视频一致性）
        asset_prompts = self.result.stage_results[PipelineStage.ASSETS.value].data
        character_prompts = asset_prompts.get("character_prompts", {})
        
        for char in script.characters:
            if char.name in character_prompts:
                prompt = character_prompts[char.name]
                try:
                    result = await tool_registry.execute(
                        "generate_image",
                        prompt=prompt,
                        size=self.config.image_size,
                        ratio="1:1",
                        seed=canvas.seed,
                        negative_prompt=canvas.negative_prompt,
                        style=canvas.style or char.style_prompt,
                    )
                    if result.get("status") == "success":
                        image_url = result["result"].get("url", "")
                        assets.character_images[char.name] = image_url
                        char.reference_image = image_url
                        results.append({"type": "character", "name": char.name, "url": image_url})
                except Exception as e:
                    print(f"生成角色参考图失败: {char.name}, {e}")
        
        # 生成场景参考图
        scene_prompts = asset_prompts.get("scene_prompts", {})
        for scene in script.scenes:
            if scene.name in scene_prompts:
                prompt = scene_prompts[scene.name]
                try:
                    result = await tool_registry.execute(
                        "generate_image",
                        prompt=prompt,
                        size=self.config.image_size,
                        ratio=self.config.image_ratio,
                        seed=canvas.seed,
                        negative_prompt=canvas.negative_prompt,
                        style=canvas.style or scene.style_prompt,
                    )
                    if result.get("status") == "success":
                        image_url = result["result"].get("url", "")
                        assets.scene_images[scene.name] = image_url
                        scene.reference_image = image_url
                        results.append({"type": "scene", "name": scene.name, "url": image_url})
                except Exception as e:
                    print(f"生成场景参考图失败: {scene.name}, {e}")
        
        # 生成逐镜头分镜图（每个 shot 一张，写入 shot.image_url 供视频阶段复用）
        for shot in script.shots:
            shot_prompt = shot.image_prompt or shot.description
            if not shot_prompt:
                continue
            # 优先使用镜头所属场景/角色专属风格，否则使用全局画布
            scene_obj = next((s for s in script.scenes if s.name == shot.scene_name), None)
            shot_style = (scene_obj.style_prompt if scene_obj else "") or canvas.style
            try:
                result = await tool_registry.execute(
                    "generate_image",
                    prompt=shot_prompt,
                    size=self.config.image_size,
                    ratio=self.config.image_ratio,
                    seed=canvas.seed,
                    negative_prompt=canvas.negative_prompt,
                    style=shot_style,
                )
                if result.get("status") == "success":
                    image_url = result["result"].get("url", "")
                    shot.image_url = image_url
                    results.append({"type": "shot", "shot_id": shot.shot_id, "url": image_url})
            except Exception as e:
                print(f"生成镜头分镜图失败: Shot {shot.shot_id}, {e}")
        
        return {"generated_images": results}
    
    async def _stage_video_gen(self) -> Dict[str, Any]:
        """阶段6: 生成视频（优先使用本镜头分镜图作参考，统一风格画布）"""
        script = self.result.script
        assets = self.result.assets
        canvas = self.config.canvas()
        
        results = []
        
        for shot in script.shots:
            try:
                # 参考图优先级：本镜头分镜图 > 角色参考图 > 场景参考图
                reference_image = shot.image_url
                if not reference_image and shot.characters:
                    char_name = shot.characters[0]
                    if char_name in assets.character_images:
                        reference_image = assets.character_images[char_name]
                if not reference_image and shot.scene_name in assets.scene_images:
                    reference_image = assets.scene_images[shot.scene_name]
                
                # 构建视频提示词
                video_prompt = shot.video_prompt or shot.description
                if shot.dialogue:
                    video_prompt += f"，角色说：{shot.dialogue}"
                
                # 生成视频（注入风格画布）
                result = await tool_registry.execute(
                    "generate_video",
                    prompt=video_prompt,
                    image_url=reference_image,
                    duration=shot.duration,
                    ratio=self.config.video_ratio,
                    seed=canvas.seed,
                    negative_prompt=canvas.negative_prompt,
                    style=canvas.style,
                )
                
                if result.get("status") == "success":
                    video_data = result["result"]
                    shot.video_url = video_data.get("url", "")
                    results.append({
                        "shot_id": shot.shot_id,
                        "video_id": video_data.get("video_id"),
                        "status": video_data.get("status"),
                        "url": video_data.get("url"),
                    })
                    
            except Exception as e:
                print(f"生成视频失败: Shot {shot.shot_id}, {e}")
                results.append({
                    "shot_id": shot.shot_id,
                    "status": "failed",
                    "error": str(e),
                })
        
        return {"generated_videos": results}
    
    async def _stage_compose(self) -> Dict[str, Any]:
        """阶段7: 合成视频（调用已实现的 compose_videos 工具）"""
        script = self.result.script
        
        # 按镜头顺序收集所有生成的视频URL
        video_urls = []
        for shot in script.shots:
            if shot.video_url:
                video_urls.append(shot.video_url)
        
        if not video_urls:
            return {"error": "没有可合成的视频", "video_urls": []}
        
        # 按镜头时间线生成字幕（可选）
        subtitles = []
        cursor = 0.0
        for shot in script.shots:
            if shot.video_url and shot.dialogue:
                subtitles.append({
                    "text": shot.dialogue,
                    "start_time": round(cursor, 2),
                    "end_time": round(cursor + shot.duration, 2),
                })
            cursor += shot.duration
        
        # 调用视频合成工具
        result = await tool_registry.execute(
            "compose_videos",
            video_urls=video_urls,
            transition="fade",
            transition_duration=0.5,
            subtitles=subtitles if subtitles else None,
            subtitle_font=self.config.subtitle_font,
        )
        
        if result.get("status") == "success":
            compose_result = result["result"]
            self.result.output_video_path = compose_result.get("output_path")
            return {
                "video_urls": video_urls,
                "total_videos": len(video_urls),
                "output_path": compose_result.get("output_path"),
                "transition": compose_result.get("transition"),
                "status": "composed",
            }
        
        # 合成失败也不阻塞：降级返回视频列表供外部处理
        return {
            "video_urls": video_urls,
            "total_videos": len(video_urls),
            "status": "compose_failed",
            "error": result.get("error"),
        }
    
    async def _stage_output(self) -> Dict[str, Any]:
        """阶段8: 输出"""
        compose_data = self.result.stage_results[PipelineStage.COMPOSE.value].data
        
        video_urls = compose_data.get("video_urls", [])
        output_path = compose_data.get("output_path")
        
        # 优先使用合成后的完整视频；否则降级取首个镜头视频作预览
        if output_path:
            self.result.output_video_url = output_path
        elif video_urls:
            self.result.output_video_url = video_urls[0]
        
        return {
            "output_video_url": self.result.output_video_url,
            "output_video_path": output_path,
            "total_shots": len(self.result.script.shots) if self.result.script else 0,
            "pipeline_id": self.result.pipeline_id,
        }


async def run_drama_pipeline(
    title: str = "AI短剧",
    genre: str = "奇幻",
    theme: str = "成长",
    target_duration: float = 60,
    **kwargs
) -> PipelineResult:
    """运行短剧流水线的便捷函数"""
    config = PipelineConfig(
        title=title,
        genre=genre,
        theme=theme,
        target_duration=target_duration,
        **kwargs
    )
    
    pipeline = DramaPipeline(config)
    return await pipeline.run()
