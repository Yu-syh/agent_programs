# Refact AI 模型体验

这是一个可直接运行的模型体验 MVP，覆盖文本、语音、视觉和全模态四条链路，并通过统一后端适配阿里云百炼、讯飞开放平台和阿里云 OSS。

## 仓库模块

- 根目录：Refact AI 模型体验。
- `education-platform/`：统一用户、课堂与竞赛平台，使用独立后端 `8765` 端口和前端 `5173` 端口。

## 已实现

- 文本模型：模型选择、系统提示词、temperature/top_p/max_tokens/seed、流式回答、调用详情。
- 视觉模型：图片上传、预览、视觉问答和模型流式输出。
- 全模态：文本、图片、音频、视频和文本附件统一进入同一会话协议。
- 讯飞语音：浏览器录音转 16 kHz WAV、ASR 转写、TTS 合成、音色目录和参数调节。
- 音色库：展示已授权音色，可逐音色试听；合成结果支持在线播放和下载。
- OSS：浏览器使用短期预签名 URL 直传私有 Bucket，后端只保存对象元数据。
- 持久化：SQLite 保存文件、会话、消息和模型运行记录。
- 演示模式：未配置云端密钥时仍可启动和验证上传、对话与页面链路。

## 启动

使用项目自己的 Python 环境：

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

访问 `http://127.0.0.1:8000`。

运行测试：

```powershell
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

## 功能测试

页面右上角的“功能测试”会显示百炼、讯飞和 OSS 连接状态，并提供四条引导流程：

1. 文本：选择 `qwen-plus`，发送“请只回复：文本模型测试正常”，检查流式输出和调用详情。
2. 视觉：选择 `qwen3-vl-plus`，上传图片后询问主要颜色或内容。
3. 语音：录音并停止识别；再修改 TTS 文本，选择音色、试听和下载。
4. 全模态：选择 `qwen3.5-omni-plus`，上传 WAV 音频并让它转写或总结。

上传成功时附件状态会显示 `OSS`；如果浏览器 CORS 未配置，应用会自动切换为
FastAPI 中转，但对象仍保存在 OSS。

## 配置云端能力

编辑 `.env`：

```dotenv
# 阿里云百炼
DASHSCOPE_API_KEY=sk-...
QWEN_TEXT_MODEL=qwen-plus
QWEN_VISION_MODEL=qwen3-vl-plus
QWEN_OMNI_MODEL=qwen3.5-omni-plus

# 讯飞语音
IFLYTEK_APP_ID=...
IFLYTEK_API_KEY=...
IFLYTEK_API_SECRET=...

# 阿里云 OSS
OSS_ENDPOINT=https://oss-cn-beijing.aliyuncs.com
OSS_BUCKET=...
OSS_ACCESS_KEY_ID=...
OSS_ACCESS_KEY_SECRET=...
PUBLIC_BASE_URL=https://你的应用域名
APP_SECRET=随机长字符串
```

如果改过模型名称，直接修改 `QWEN_*_MODEL`。音色目录可通过 `IFLYTEK_VOICES_JSON` 覆盖：

页面还会读取百炼 `/models` 目录，并把当前账户可调用的 Qwen 文本、视觉和全模态模型自动补充到选择器中，缓存时间为 5 分钟。

```dotenv
IFLYTEK_VOICES_JSON=[{"id":"xiaoyan","name":"讯飞小燕","language":"zh-CN","gender":"female","tags":["通用"]},{"id":"你的授权音色ID","name":"机构专属音色","language":"zh-CN","gender":"female","tags":["定制"]}]
```

讯飞控制台已授权的音色只填 `vcn` 音色 ID 即可调用。若音色资源需要下载到本地，应由有权限的管理员从讯飞控制台下载并登记授权范围；应用不会绕过讯飞的账号权限直接抓取资源。

## OSS 配置

建议把 Bucket 保持为私有，并配置以下 CORS，让浏览器可以直传：

```json
[
  {
    "allowedOrigin": [
      "http://127.0.0.1:8000",
      "https://你的应用域名"
    ],
    "allowedMethod": ["PUT", "GET", "HEAD"],
    "allowedHeader": ["*"],
    "exposeHeader": ["ETag", "x-oss-request-id"],
    "maxAgeSeconds": 3600
  }
]
```

上传链路：

```text
浏览器选择文件
  -> FastAPI 创建文件记录并签发短期 PUT URL
  -> 浏览器直传私有 OSS Bucket
  -> FastAPI HEAD 校验对象大小
  -> 调用模型时生成短期 GET URL
```

如果 Bucket 还没有配置浏览器 CORS，前端会在直传失败后自动切到 FastAPI
中转上传；中转完成后对象仍在 OSS，应用服务器不会把文件当作长期存储。

如果上传返回 `InvalidAccessKeyId`，说明 OSS 请求已经到达阿里云，但当前
AccessKey 不存在、已禁用或已经轮换。请在访问控制台确认密钥状态，并至少授予
目标 Bucket 的 `oss:PutObject`、`oss:GetObject` 和 `oss:HeadObject` 权限。

当前使用“每对象预签名 URL”，其安全边界与 STS 直传类似，但权限更窄：一个 URL 只允许在限定时间内操作指定对象。后续接入统一账号体系时，可把预签名升级为 STS，并把 `X-Owner-ID` 替换为登录会话中的用户 ID。

## 目录

```text
app/
  main.py             API、SSE、静态页面
  config.py           环境配置和音色目录
  registry.py         模型注册表
  storage.py          OSS/本地存储与预签名
  store.py            SQLite 会话与调用记录
  providers/
    dashscope.py      Qwen OpenAI 兼容适配器
    iflytek.py        讯飞 ASR/TTS WebSocket 适配器
    demo.py           无密钥演示适配器
web/
  index.html
  styles.css
  app.js
tests/
  test_app.py
```

## 还需要接入主工程的部分

当前目录原本为空，因此这是一个独立可运行模块。迁入 `refact_ai` 时还需要：

1. 把 `X-Owner-ID` 替换为现有登录用户和租户上下文。
2. 把 SQLite 模型运行记录映射到现有任务/日志表。
3. 把静态工作台挂载到现有前端路由和权限入口。
4. 用主工程的模型注册配置替换 `app/registry.py` 中的本地目录。
5. 根据部署域名更新 `PUBLIC_BASE_URL`、CORS 和 OSS Bucket CORS。

