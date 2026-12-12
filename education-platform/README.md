# 智学云教学与竞赛平台

前后端分离的教学、竞赛和统一用户管理平台。

- 后端：FastAPI + SQLite
- 前端：React + TypeScript + Vite
- 权限边界：统一用户身份，教学与竞赛关系分别授权
- 视频：本地受保护存储，通过鉴权流式接口播放

## 目录

```text
backend/   REST API、数据库、上传文件与权限校验
frontend/  React 单页应用
```

## 启动后端

项目支持 Python 3.10 及以上版本。首次运行：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
```

API 文档：`http://127.0.0.1:8765/docs`

## 启动前端

```powershell
cd frontend
npm install
npm run dev
```

访问 `http://127.0.0.1:5173`。前端默认请求 `http://127.0.0.1:8765/api`，可通过
`VITE_API_BASE_URL` 修改。

## 测试

后端端到端工作流测试：

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

前端生产构建与浏览器冒烟测试（使用本机 Chrome）：

```powershell
cd frontend
npm run build
npm run test:e2e
```

## 演示账号

所有演示账号的初始密码均为 `Demo@123456`。

| 账号 | 身份 |
|---|---|
| `admin` | 平台管理员 |
| `schooladmin` | 校管理员 |
| `teacher` | 教学教师、竞赛指导老师 |
| `expert` | 竞赛专家 |
| `student` | 学生 |

数据库首次启动时自动创建演示数据。生产环境应删除演示数据，配置 HTTPS、
受限 CORS，并把数据库迁移到 PostgreSQL 等正式数据库。

## 本地媒体

上传的视频和作品默认保存在 `backend/uploads/`，数据库仅保存元信息。媒体目录不会
作为静态目录公开，前端必须携带登录令牌访问流式播放接口。
