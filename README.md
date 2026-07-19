# AgensClaw - 多平台智能体应用

基于 Agnes AI 的多平台智能体应用，采用事件驱动、插件化架构设计。

## 架构特点

### 1. 事件驱动
- 发布/订阅模式
- 解耦组件通信
- 支持异步事件处理

### 2. 插件化工具系统
- 工具动态加载
- 统一的工具接口
- 支持自定义工具扩展

### 3. 平台适配器
- 统一核心层
- 多平台支持（Web API、CLI）
- 易于扩展新平台

## 项目结构

```
AgensClaw/
├── src/
│   ├── core/                # 核心模块
│   │   ├── config.py       # 配置管理
│   │   ├── events.py       # 事件系统
│   │   ├── tools.py        # 工具系统
│   │   ├── llm.py          # LLM 客户端
│   │   ├── agent.py        # Agent 模块
│   │   ├── pipeline.py     # 短剧流水线
│   │   ├── storage.py      # 媒体存储
│   │   └── poller.py       # 后台轮询
│   ├── tools/               # 工具实现
│   │   ├── image.py        # 图像生成工具
│   │   ├── video.py        # 视频生成工具
│   │   └── drama.py        # 短剧工具集
│   ├── platforms/           # 平台适配器
│   │   ├── web.py          # Web API
│   │   └── cli.py          # 命令行接口
│   └── main.py              # 主入口
├── run.py                   # 启动脚本
└── README.md
```

## 快速开始

### 1. 配置环境变量

```bash
# 设置 API Key（必须）
export AGENS_API_KEY="your_api_key"

# 或者直接修改 src/core/config.py 中的默认值
```

### 2. 启动服务器

```bash
python run.py server 8000
```

### 3. 使用 CLI

```bash
# 普通对话
python run.py chat "你好"

# Agent 任务
python run.py agent "生成一张日落海滩的图片"

# 调用工具
python run.py tool generate_image --arguments '{"prompt": "日落海滩"}'

# 列出工具
python run.py list-tools
```

## API 接口

### 健康检查
```
GET /api/health
```

### Agent 任务
```
POST /api/agent
{
  "prompt": "生成一张日落海滩的图片",
  "system_prompt": "你是一个智能助手"
}
```

### 工具调用
```
POST /api/tools/call
{
  "tool_name": "generate_image",
  "arguments": {
    "prompt": "日落海滩",
    "size": "1024x768"
  }
}
```

### 查询任务
```
GET /api/task?task_id=xxx
```

## 可用工具

### generate_image
文生图工具，根据文本描述生成图像。

**参数：**
- `prompt` (必填): 图像描述
- `size` (可选): 图像尺寸，默认 "1024x768"

### generate_image_with_reference
图生图工具，基于参考图像生成新图像。

**参数：**
- `prompt` (必填): 图像描述
- `reference_images` (必填): 参考图像 URL 列表
- `size` (可选): 图像尺寸，默认 "1024x768"

### generate_video
视频生成工具，支持文生视频和图生视频。

**参数：**
- `prompt` (必填): 视频描述
- `image_url` (可选): 参考图像 URL（用于图生视频）
- `duration` (可选): 视频时长（秒），默认 5
- `size` (可选): 视频尺寸，默认 "1152x768"

### get_video_status
查询视频生成任务状态。

**参数：**
- `video_id` (必填): 视频 ID

## 短剧流水线

短剧流水线支持从创意到产出的完整生成流程。

### 流水线阶段

1. **创意构思** - 生成故事概念、类型、主题
2. **剧本创作** - 编写完整剧本
3. **分镜脚本** - 拆分场景、镜头、对话
4. **资产提取** - 提取角色、场景信息
5. **图像生成** - 生成角色参考图和分镜图像
6. **视频生成** - 为每个分镜生成视频
7. **视频合成** - 合成所有视频片段
8. **最终输出** - 生成完整短剧

### 短剧 API

#### 创建短剧项目
```
POST /api/drama/create
{
  "title": "都市爱情短剧",
  "premise": "一个女孩在咖啡店遇到了她的真命天子",
  "genre": "都市爱情",
  "target_duration": 60,
  "style": "电影感"
}
```

#### 执行流水线
```
POST /api/drama/run
{
  "project_id": "drama_20240101_120000",
  "start_stage": "creative",
  "end_stage": "output"
}
```

#### 获取项目详情
```
GET /api/drama?project_id=drama_20240101_120000
```

#### 列出所有项目
```
GET /api/dramas
```

#### 编辑分镜
```
POST /api/drama/edit-shot
{
  "project_id": "drama_20240101_120000",
  "shot_id": "shot_1",
  "image_prompt": "new prompt",
  "video_prompt": "new video prompt",
  "duration": 5
}
```

### CLI 命令

```bash
# 创建短剧项目
python run.py drama create "都市爱情短剧" --genre "爱情" --duration 60

# 执行流水线（一键生成）
python run.py drama run --title "都市爱情短剧" --genre "爱情" --theme "邂逅" --duration 60

# 执行已有项目
python run.py drama run drama_20240101_120000

# 获取项目详情
python run.py drama get drama_20240101_120000

# 列出所有项目
python run.py drama list

# 编辑分镜
python run.py drama edit-shot drama_20240101_120000 1 --image-prompt "new prompt"
```

## 短剧流水线

AgensClaw 内置了完整的短剧生成流水线，支持从创意到成片的全自动生成。

### 流水线阶段

1. **创意生成** - LLM 根据题材/主题生成故事创意
2. **剧本编写** - 生成完整剧本，包含角色、场景、分镜
3. **分镜优化** - 优化每个镜头的生图/生视频提示词
4. **资产提取** - 提取角色外貌和场景描述
5. **图片生成** - 为角色和场景生成参考图
6. **视频生成** - 为每个镜头生成视频片段
7. **视频合成** - 拼接所有片段，添加转场和字幕
8. **输出** - 输出最终视频

### 使用方式

#### 方式1: CLI 一键生成

```bash
python run.py drama run --title "修仙小猫" --genre "奇幻" --theme "成长" --duration 60
```

#### 方式2: Agent 工具调用

```python
# 通过 Agent 对话
agent.run("帮我生成一个60秒的奇幻短剧，主题是成长")

# 或直接调用工具
tool_registry.execute("generate_drama", title="修仙小猫", genre="奇幻", theme="成长", target_duration=60)
```

#### 方式3: API 调用

```bash
POST /api/tools/call
{
  "tool_name": "generate_drama",
  "arguments": {
    "title": "修仙小猫",
    "genre": "奇幻",
    "theme": "成长",
    "target_duration": 60
  }
}
```

### 自定义流水线配置

```python
from pipeline.orchestrator import DramaPipeline
from pipeline.models import PipelineConfig

config = PipelineConfig(
    title="我的短剧",
    genre="科幻",
    theme="冒险",
    target_duration=90,
    image_size="3K",
    image_ratio="16:9",
    video_ratio="16:9",
    video_duration=5,
    temperature=0.9,
)

pipeline = DramaPipeline(config)
result = await pipeline.run()
```

## 扩展开发

### 添加自定义工具

1. 创建工具类，继承 `Tool` 基类：

```python
from core.tools import Tool, ToolDefinition, ToolParameter

class MyCustomTool(Tool):
    def get_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="my_tool",
            description="我的自定义工具",
            parameters=[
                ToolParameter(
                    name="input",
                    type="string",
                    description="输入参数",
                    required=True,
                ),
            ],
        )
    
    async def execute(self, input: str, **kwargs) -> dict:
        # 实现工具逻辑
        return {"result": f"处理: {input}"}
```

2. 注册工具：

```python
from core.tools import tool_registry

tool_registry.register(MyCustomTool())
```

### 添加事件监听

```python
from core.events import event_bus

def on_my_event(event):
    print(f"收到事件: {event.data}")

event_bus.on("my_event", on_my_event)
```

## 技术栈

- Python 3.8+
- Agnes AI API
- 事件驱动架构
- 插件化工具系统

## 许可证

MIT License
