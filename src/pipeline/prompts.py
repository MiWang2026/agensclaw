"""
短剧流水线提示词模板
"""


IDEA_PROMPT = """你是一个创意策划专家。根据以下要求，生成一个短剧创意。

【要求】
- 题材：{genre}
- 主题：{theme}
- 目标时长：约{duration}秒
- 风格：紧凑、有吸引力、适合短视频平台

请输出以下内容（JSON格式）：
{{
    "title": "剧名",
    "genre": "具体题材",
    "theme": "核心主题",
    "synopsis": "100字以内的剧情简介",
    "hook": "开场钩子（前3秒吸引观众）",
    "climax": "高潮点",
    "ending": "结尾设计"
}}"""


SCRIPT_PROMPT = """你是一个专业短剧编剧。根据以下创意，编写完整的短剧剧本。

【创意信息】
- 剧名：{title}
- 题材：{genre}
- 主题：{theme}
- 简介：{synopsis}
- 钩子：{hook}
- 高潮：{climax}
- 结尾：{ending}

【要求】
- 分为{shot_count}个镜头
- 每个镜头3-5秒
- 台词简洁有力，适合短视频
- 画面描述具体，便于AI生图/生视频

请输出以下内容（JSON格式）：
{{
    "characters": [
        {{
            "name": "角色名",
            "description": "角色简介",
            "appearance": "详细外貌描述（发型、服装、特征）",
            "personality": "性格特征",
            "voice_style": "说话风格"
        }}
    ],
    "scenes": [
        {{
            "name": "场景名",
            "description": "场景描述",
            "location": "地点",
            "time_of_day": "day/night/sunset",
            "mood": "氛围"
        }}
    ],
    "shots": [
        {{
            "shot_id": 1,
            "scene_name": "场景名",
            "description": "镜头描述",
            "duration": 3,
            "characters": ["角色名"],
            "dialogue": "台词内容",
            "action": "动作描述",
            "camera": "镜头运动（固定/推/拉/摇/跟）"
        }}
    ]
}}"""


STORYBOARD_PROMPT = """你是一个分镜脚本专家。根据以下剧本，优化分镜脚本，确保每个镜头都适合AI生成。

【剧本信息】
- 剧名：{title}
- 角色：{characters}
- 场景：{scenes}

【视觉风格画布（必须贯穿所有镜头）】
{style}

【当前分镜】
{current_shots}

【要求】
1. 每个镜头的image_prompt必须包含：
   - 画面内容描述
   - 角色外貌细节
   - 场景环境
   - 光线氛围
   - 画面风格（如：电影质感、动漫风格等）
   - 必须严格沿用上方【视觉风格画布】，保证全片视觉一致

2. 每个镜头的video_prompt必须包含：
   - 画面动作
   - 镜头运动
   - 画面变化
   - 必须延续同样的视觉风格画布

请输出优化后的分镜（JSON格式）：
{{
    "shots": [
        {{
            "shot_id": 1,
            "scene_name": "场景名",
            "description": "镜头描述",
            "duration": 3,
            "characters": ["角色名"],
            "dialogue": "台词",
            "action": "动作",
            "camera": "镜头运动",
            "image_prompt": "详细的生图提示词（含风格画布）",
            "video_prompt": "详细的生视频提示词（含风格画布）"
        }}
    ]
}}"""


ASSET_EXTRACTION_PROMPT = """你是一个资产提取专家。从剧本中提取所有需要生成的视觉资产。

【剧本信息】
- 角色列表：{characters}
- 场景列表：{scenes}

【要求】
为每个角色和场景生成详细的参考图提示词。

请输出以下内容（JSON格式）：
{{
    "character_prompts": {{
        "角色名": "详细的外貌描述提示词（用于生成角色参考图）"
    }},
    "scene_prompts": {{
        "场景名": "详细的场景描述提示词（用于生成场景参考图）"
    }}
}}"""


IMAGE_PROMPT_TEMPLATE = """{scene_description}, {character_appearance}, {mood}, {style}, 高质量, 电影质感, 视觉风格一致"""


VIDEO_PROMPT_TEMPLATE = """{action_description}, {camera_movement}, {scene_atmosphere}, {style}, 流畅动画, 高质量, 视觉风格一致"""
