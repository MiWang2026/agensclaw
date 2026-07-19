> ## Documentation Index

> Fetch the complete documentation index at: https://wiki.agnes-ai.com/llms.txt

> Use this file to discover all available pages before exploring further.



\# Agnes Image 2.1 Flash



> 升级版图像生成模型，优化高信息密度图像生成，并支持文生图与图生图工作流。



<Info>

&#x20; Agnes Image 2.1 Flash 是 Sapiens AI 推出的升级图像生成模型，支持文生图和图生图。相比 2.0 版本，它更适合高信息密度图像、复杂构图和细节丰富的视觉场景。

</Info>



<CardGroup cols={2}>

&#x20; <Card title="模型名称" icon="cube">

&#x20;   `agnes-image-2.1-flash`

&#x20; </Card>



&#x20; <Card title="API Endpoint" icon="link">

&#x20;   `POST /v1/images/generations`

&#x20; </Card>



&#x20; <Card title="核心优化" icon="chart-network">

&#x20;   高信息密度图像、复杂视觉细节和语义对齐。

&#x20; </Card>



&#x20; <Card title="当前价格" icon="tag">

&#x20;   生成图像当前为 `$0 / 张`

&#x20; </Card>

</CardGroup>



\## 概述



Agnes Image 2.1 Flash 可根据文本提示词生成图像，也可基于输入图像进行转换、重绘和风格化编辑。它支持以图像 URL 或 Base64 数据形式返回结果。



<CardGroup cols={2}>

&#x20; <Card title="高信息密度优化" icon="mountain-sun">

&#x20;   更适合复杂场景、丰富构图和多层视觉元素。

&#x20; </Card>



&#x20; <Card title="构图保留" icon="crop">

&#x20;   图生图编辑时可尽量保留原始构图和主体布局。

&#x20; </Card>

</CardGroup>



\## 核心能力



<CardGroup cols={2}>

&#x20; <Card title="文生图" icon="wand-magic-sparkles">

&#x20;   根据自然语言提示词生成高质量图像。

&#x20; </Card>



&#x20; <Card title="图生图" icon="images">

&#x20;   根据提示词转换或优化现有图像。

&#x20; </Card>



&#x20; <Card title="高信息密度图像" icon="chart-network">

&#x20;   优化细节丰富、布局复杂、视觉元素密集的图像生成效果。

&#x20; </Card>



&#x20; <Card title="构图保留" icon="crop">

&#x20;   编辑输入图像时保留原始构图和主体布局。

&#x20; </Card>



&#x20; <Card title="灵活尺寸控制" icon="expand">

&#x20;   支持 `1024x768` 等自定义输出尺寸。

&#x20; </Card>



&#x20; <Card title="URL / Base64 输出" icon="file-code">

&#x20;   支持图像 URL 或 Base64 数据返回。

&#x20; </Card>

</CardGroup>



\## 适用场景



<CardGroup cols={2}>

&#x20; <Card title="创意设计" icon="pen-ruler">

&#x20;   概念艺术、视觉探索和海报草稿。

&#x20; </Card>



&#x20; <Card title="营销内容" icon="bullhorn">

&#x20;   活动图片、产品视觉和社交媒体创意。

&#x20; </Card>



&#x20; <Card title="高密度视觉生成" icon="mountain-sun">

&#x20;   精细场景、复杂环境和丰富构图。

&#x20; </Card>



&#x20; <Card title="图像转换" icon="paintbrush">

&#x20;   风格迁移、场景重打光和背景变换。

&#x20; </Card>



&#x20; <Card title="产品可视化" icon="box">

&#x20;   产品照片、模型图和商业视觉。

&#x20; </Card>



&#x20; <Card title="社交媒体素材" icon="share-nodes">

&#x20;   封面、横幅、缩略图和帖子图片。

&#x20; </Card>

</CardGroup>



\## API Reference



\### Endpoint



```text theme={null}

POST https://apihub.agnes-ai.com/v1/images/generations

```



\### 请求头



```bash theme={null}

\-H "Authorization: Bearer YOUR\_API\_KEY"

\-H "Content-Type: application/json"

```



\### 请求参数



| 参数                           | 类型        | 必填    | 说明                                   |

| ---------------------------- | --------- | ----- | ------------------------------------ |

| `model`                      | string    | 是     | 模型名称，使用 `agnes-image-2.1-flash`。     |

| `prompt`                     | string    | 是     | 图像生成或图像编辑的文本指令。                      |

| `size`                       | string    | 是     | 输出图像尺寸，例如 `1024x768`。                |

| `image`                      | string\\\[] | 图生图必填 | 输入图像数组，支持公共图像 URL 或 Data URI Base64。 |

| `return\_base64`              | boolean   | 否     | 文生图需要以 Base64 返回时使用。                 |

| `extra\_body`                 | object    | 否     | 高级工作流的附加参数。                          |

| `extra\_body.response\_format` | string    | 否     | 输出格式，常见值为 `url` 或 `b64\_json`。        |



\## 重要说明



<Warning>

&#x20; 请勿在请求体顶层放置 `response\_format`。需要 URL 输出时，请使用 `extra\_body.response\_format: "url"`；图生图 Base64 输出请使用 `extra\_body.response\_format: "b64\_json"`。

</Warning>



<CardGroup cols={2}>

&#x20; <Card title="文生图" icon="wand-magic-sparkles">

&#x20;   必填参数为 `model`、`prompt` 和 `size`。

&#x20; </Card>



&#x20; <Card title="图生图" icon="images">

&#x20;   需要在 `extra\_body.image` 中提供输入图像 URL 或 Data URI Base64。

&#x20; </Card>



&#x20; <Card title="Base64 输出" icon="file-code">

&#x20;   文生图可使用 `return\_base64: true`；图生图请使用 `extra\_body.response\_format: "b64\_json"`。

&#x20; </Card>



&#x20; <Card title="无需 tags" icon="ban">

&#x20;   图生图不需要传递 `tags: \["img2img"]`。

&#x20; </Card>

</CardGroup>



\## 请求示例



<Tabs>

&#x20; <Tab title="文生图：URL 输出">

&#x20;   ```bash theme={null}

&#x20;   curl https://apihub.agnes-ai.com/v1/images/generations \\

&#x20;     -H "Authorization: Bearer YOUR\_API\_KEY" \\

&#x20;     -H "Content-Type: application/json" \\

&#x20;     -d '{

&#x20;       "model": "agnes-image-2.1-flash",

&#x20;       "prompt": "A luminous floating city above a misty canyon at sunrise, cinematic realism",

&#x20;       "size": "1024x768",

&#x20;       "extra\_body": {

&#x20;         "response\_format": "url"

&#x20;       }

&#x20;     }'

&#x20;   ```



&#x20;   返回路径：`data\[0].url`

&#x20; </Tab>



&#x20; <Tab title="文生图：Base64 输出">

&#x20;   ```bash theme={null}

&#x20;   curl https://apihub.agnes-ai.com/v1/images/generations \\

&#x20;     -H "Authorization: Bearer YOUR\_API\_KEY" \\

&#x20;     -H "Content-Type: application/json" \\

&#x20;     -d '{

&#x20;       "model": "agnes-image-2.1-flash",

&#x20;       "prompt": "A clean product photo of a glass cube on a white studio background, soft shadows, high detail",

&#x20;       "size": "1024x768",

&#x20;       "return\_base64": true

&#x20;     }'

&#x20;   ```



&#x20;   返回路径：`data\[0].b64\_json`

&#x20; </Tab>



&#x20; <Tab title="图生图：URL 输出">

&#x20;   ```bash theme={null}

&#x20;   curl https://apihub.agnes-ai.com/v1/images/generations \\

&#x20;     -H "Authorization: Bearer YOUR\_API\_KEY" \\

&#x20;     -H "Content-Type: application/json" \\

&#x20;     -d '{

&#x20;       "model": "agnes-image-2.1-flash",

&#x20;       "prompt": "Transform the scene into a rain-soaked cyberpunk night with neon reflections while preserving the original composition",

&#x20;       "size": "1024x768",

&#x20;       "extra\_body": {

&#x20;         "image": \[

&#x20;           "https://example.com/input-image.png"

&#x20;         ],

&#x20;         "response\_format": "url"

&#x20;       }

&#x20;     }'

&#x20;   ```



&#x20;   返回路径：`data\[0].url`

&#x20; </Tab>



&#x20; <Tab title="图生图：Base64 输出">

&#x20;   ```bash theme={null}

&#x20;   curl https://apihub.agnes-ai.com/v1/images/generations \\

&#x20;     -H "Authorization: Bearer YOUR\_API\_KEY" \\

&#x20;     -H "Content-Type: application/json" \\

&#x20;     -d '{

&#x20;       "model": "agnes-image-2.1-flash",

&#x20;       "prompt": "Make the object orange while preserving the original composition",

&#x20;       "size": "1024x768",

&#x20;       "extra\_body": {

&#x20;         "image": \[

&#x20;           "https://example.com/input-image.png"

&#x20;         ],

&#x20;         "response\_format": "b64\_json"

&#x20;       }

&#x20;     }'

&#x20;   ```



&#x20;   返回路径：`data\[0].b64\_json`

&#x20; </Tab>



&#x20; <Tab title="Data URI 输入">

&#x20;   ```text theme={null}

&#x20;   data:image/png;base64,BASE64\_HERE

&#x20;   ```



&#x20;   ```bash theme={null}

&#x20;   curl https://apihub.agnes-ai.com/v1/images/generations \\

&#x20;     -H "Authorization: Bearer YOUR\_API\_KEY" \\

&#x20;     -H "Content-Type: application/json" \\

&#x20;     -d '{

&#x20;       "model": "agnes-image-2.1-flash",

&#x20;       "prompt": "Make the object matte black while preserving the original composition",

&#x20;       "size": "1024x768",

&#x20;       "extra\_body": {

&#x20;         "image": \[

&#x20;           "data:image/png;base64,BASE64\_HERE"

&#x20;         ],

&#x20;         "response\_format": "b64\_json"

&#x20;       }

&#x20;     }'

&#x20;   ```

&#x20; </Tab>

</Tabs>



\## 响应格式



<Tabs>

&#x20; <Tab title="URL 输出">

&#x20;   ```json theme={null}

&#x20;   {

&#x20;     "created": 1780000000,

&#x20;     "data": \[

&#x20;       {

&#x20;         "url": "https://storage.googleapis.com/agnes-aigc/xxx.png",

&#x20;         "b64\_json": null,

&#x20;         "revised\_prompt": null

&#x20;       }

&#x20;     ]

&#x20;   }

&#x20;   ```

&#x20; </Tab>



&#x20; <Tab title="Base64 输出">

&#x20;   ```json theme={null}

&#x20;   {

&#x20;     "created": 1780000000,

&#x20;     "data": \[

&#x20;       {

&#x20;         "url": null,

&#x20;         "b64\_json": "iVBORw0KGgoAAAANSUhEUgAA...",

&#x20;         "revised\_prompt": null

&#x20;       }

&#x20;     ]

&#x20;   }

&#x20;   ```

&#x20; </Tab>

</Tabs>



\## 推荐提示词结构



<AccordionGroup>

&#x20; <Accordion title="文生图结构">

&#x20;   ```text theme={null}

&#x20;   \[主体] + \[场景 / 环境] + \[风格] + \[光照] + \[构图] + \[质量要求]

&#x20;   ```



&#x20;   ```text theme={null}

&#x20;   日出时分薄雾峡谷上方的发光浮空城市，电影级写实风格，广角构图，丰富的建筑细节，柔和的金色光线，高视觉密度

&#x20;   ```

&#x20; </Accordion>



&#x20; <Accordion title="图生图结构">

&#x20;   ```text theme={null}

&#x20;   \[改变要求] + \[新风格 / 场景] + \[需要添加或移除的元素] + \[需要保留的元素]

&#x20;   ```



&#x20;   ```text theme={null}

&#x20;   将白天街道场景改为电影级赛博朋克夜景，添加霓虹招牌和湿滑路面倒影，同时保留原始街道布局、相机角度和主要建筑形状。

&#x20;   ```

&#x20; </Accordion>



&#x20; <Accordion title="高信息密度图像">

&#x20;   请清晰描述视觉层次结构，包括主要主体、背景环境、重要次要细节、风格、光照和构图约束。



&#x20;   ```text theme={null}

&#x20;   建在悬崖上的大型奇幻港口城市，数百艘小船，层叠的石桥，发光的窗户，远山，多云的日落天空，电影级奇幻写实风格，广角构图，丰富的建筑细节，高视觉密度

&#x20;   ```

&#x20; </Accordion>

</AccordionGroup>



\## 常见错误与故障排除



<AccordionGroup>

&#x20; <Accordion title="顶层放置 response\_format">

&#x20;   错误写法：



&#x20;   ```json theme={null}

&#x20;   {

&#x20;     "model": "agnes-image-2.1-flash",

&#x20;     "prompt": "A futuristic city",

&#x20;     "size": "1024x768",

&#x20;     "response\_format": "url"

&#x20;   }

&#x20;   ```



&#x20;   正确写法：



&#x20;   ```json theme={null}

&#x20;   {

&#x20;     "model": "agnes-image-2.1-flash",

&#x20;     "prompt": "A futuristic city",

&#x20;     "size": "1024x768",

&#x20;     "extra\_body": {

&#x20;       "response\_format": "url"

&#x20;     }

&#x20;   }

&#x20;   ```

&#x20; </Accordion>



&#x20; <Accordion title="图生图传递 tags">

&#x20;   图生图不需要传递 `tags: \["img2img"]`。只需在 `extra\_body.image` 中提供输入图像。

&#x20; </Accordion>



&#x20; <Accordion title="输入图像 URL 无法访问">

&#x20;   请使用公共 HTTPS 图像 URL，并确认不需要登录、cookie 或私有请求头；如果无法公开访问，请使用 Data URI Base64。

&#x20; </Accordion>



&#x20; <Accordion title="请求超时">

&#x20;   根据提示词复杂度、图像尺寸和服务器负载情况，图像生成可能需要数秒到几十秒。客户端超时时间建议设置为 `60s - 360s`。

&#x20; </Accordion>



&#x20; <Accordion title="图生图缺少 image 参数">

&#x20;   图生图生成时，`extra\_body.image` 为必填项。



&#x20;   ```json theme={null}

&#x20;   {

&#x20;     "model": "agnes-image-2.1-flash",

&#x20;     "prompt": "Make the image cyberpunk style while preserving the original composition",

&#x20;     "size": "1024x768",

&#x20;     "extra\_body": {

&#x20;       "image": \["https://example.com/input.png"],

&#x20;       "response\_format": "url"

&#x20;     }

&#x20;   }

&#x20;   ```

&#x20; </Accordion>

</AccordionGroup>



\## 定价



| 类型   | 标准价格         | 当前价格     |

| ---- | ------------ | -------- |

| 生成图像 | `$0.003 / 张` | `$0 / 张` |



\## 接入检查清单



<Check>

&#x20; 使用 `agnes-image-2.1-flash` 作为模型名称。

</Check>



<Check>

&#x20; 使用 `https://apihub.agnes-ai.com/v1/images/generations` 作为 API 端点。

</Check>



<Check>

&#x20; 文生图请求必须包含 `model`、`prompt` 和 `size`。

</Check>



<Check>

&#x20; 图生图请求需要在 `extra\_body.image` 中提供输入图像。

</Check>



<Check>

&#x20; 请勿将 `response\_format` 放在顶层，也不要传递 `tags: \["img2img"]`。

</Check>



