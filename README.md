# AI 面试助手 Interview Copilot

面向面试准备场景的 AI 训练平台。用户输入面试目标与个人简历后，系统生成匹配度分析、推荐面试题，并对用户回答进行评分与优化建议。

## 技术栈

- **前端**：HTML / CSS / JavaScript（静态页面）
- **后端**：Python + FastAPI
- **数据库**：SQLite
- **AI**：大模型 API（OpenAI 兼容接口，默认 qwen-plus）
- **PDF 解析**：PyMuPDF

## 快速启动

### 1. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env` 并填写大模型 API 配置：

```bash
cp .env.example .env
```

关键配置项：

| 变量 | 说明 |
|------|------|
| `LLM_API_KEY` | 大模型 API 密钥 |
| `LLM_BASE_URL` | OpenAI 兼容接口地址 |
| `LLM_MODEL` | 模型名称，默认 `qwen-plus` |
| `MOCK_MODE` | 设为 `true` 时使用本地 Mock 数据，无需真实 API |

### 3. 启动服务

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

浏览器访问：http://localhost:8000

## 核心流程

1. **注册 / 登录** → 区分用户，保存历史记录
2. **上传材料** → 输入岗位要求，粘贴或上传 PDF 简历
3. **生成面试准备方案** → 匹配度分析 + 5 道推荐面试题
4. **练习回答** → 选择题目作答，获取 AI 评分与优化建议
5. **历史记录** → 查看过往练习记录与详情

## API 接口

### 前端兼容接口（`/api/*`）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/register` | 注册 |
| POST | `/api/login` | 登录 |
| POST | `/api/logout` | 登出 |
| GET | `/api/check_auth` | 检查登录状态 |
| POST | `/api/generate_plan` | 生成面试准备方案 |
| POST | `/api/submit_answer` | 提交回答并获取反馈 |
| GET | `/api/get_history` | 历史记录列表 |
| GET | `/api/history/{id}` | 历史记录详情 |
| POST | `/api/upload_pdf` | 上传并解析 PDF 简历 |
| POST | `/api/recommend_jobs` | 能力画像 + 联网推荐 3 个真实岗位（独立流程，不存库） |

### 岗位推荐接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/jobs/recommend` | 同上（原始 API） |

流程：`简历/背景 → AI 能力画像 → 搜索关键词 → DuckDuckGo 联网搜岗 → 从真实结果推荐 3 岗`

- 岗位链接**必须**来自搜索结果，后端校验 `source_url` 不可 AI 编造
- 不做爬虫、不登录招聘平台、不写入数据库
- 与「生成面试准备方案」主流程**独立**，互不影响

### AI 原始接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/analyze/` | 匹配度分析 |
| POST | `/questions/` | 面试准备方案（匹配度 + 题目） |
| POST | `/answer/` | 回答评分与优化 |

### 认证与数据接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/auth/register` | 注册 |
| POST | `/auth/login` | 登录 |
| GET | `/history/` | 历史记录列表 |
| GET | `/history/{id}` | 历史记录详情 |

## 演示案例

**岗位要求**：某互联网公司招聘市场运营实习生...

**个人背景**：大三学生，参与学校社团新生招募活动，收集 300 余份报名信息...

**用户回答**：我觉得自己比较适合运营岗位，因为我沟通能力还不错...

（完整案例见 PRD 文档）

## 项目结构

```
project1_public/
├── backend/
│   ├── main.py              # FastAPI 入口
│   ├── db.py                # SQLite 数据库
│   ├── auth.py              # 登录注册
│   ├── history.py           # 历史记录
│   ├── pdf_parser.py        # PDF 解析
│   ├── ai/                  # AI 核心逻辑（含 job_recommend / job_web_search）
│   └── routers/             # API 路由（含 job_recommend）
├── frontend/                # 静态前端页面
├── data/                    # SQLite 数据库文件（运行时生成）
└── README.md
```

## 开发说明

- 数据库文件自动创建于 `data/app.db`
- 未登录用户可使用主流程，但历史记录需登录后保存
- `MOCK_MODE=true` 适合前端联调与离线演示
- `/questions/` 与 `/api/generate_plan` 已合并为**一次**大模型调用（匹配度 + 5 道题），耗时约 15–30 秒
- `/answer/` 回答评分已限制 `optimized_answer` 输出长度（约 150–200 字），耗时约 10–20 秒
- 如需进一步提速，可在 `.env` 将 `LLM_MODEL` 改为 `qwen-turbo`
