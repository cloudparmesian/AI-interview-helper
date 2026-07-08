# AI 模块接口对接说明

> 面向后端负责人（胡畔）与架构师（王梓航）
> 作者：AI Agent（赵思齐）
> 更新日期：2026-07-07

---

## 1. 模块位置与职责边界

```
backend/
├── ai/                    # AI 核心逻辑（本模块，可直接调用）
│   ├── match_analysis.py  # 匹配度分析
│   ├── question_gen.py    # 面试题生成
│   ├── answer_eval.py     # 回答评分优化
│   ├── service.py         # 组合调用入口
│   ├── schemas.py         # 输入输出数据结构
│   ├── prompts.py         # Prompt 模板
│   ├── client.py          # 大模型 API 调用
│   └── mock_data.py       # Mock 数据（MOCK_MODE=true 时使用）
├── config.py              # 环境变量配置
├── .env                   # API Key（不提交 Git）
└── routers/ 或同级 py 文件
    ├── analyze.py         # → 调用 ai.match_analysis
    ├── question.py        # → 调用 ai.service / ai.question_gen
    ├── answer.py          # → 调用 ai.answer_eval
    ├── interview.py       # 流程编排（可选，组合上述接口）
    ├── pdf_parser.py      # PDF 解析，输出 resume 文本
    ├── auth.py            # 登录注册（与 AI 模块无关）
    ├── db.py              # 数据库（与 AI 模块无关）
    └── history.py         # 历史记录（与 AI 模块无关）
```

**AI 模块不负责**：HTTP 路由、鉴权、数据库、历史记录、PDF 解析。  
**AI 模块负责**：接收文本参数，调用大模型，返回结构化 JSON。

---

## 2. 路由文件 ↔ AI 函数映射

| 后端文件 | 建议路径 | 调用的 AI 函数 | 说明 |
|---------|---------|---------------|------|
| `analyze.py` | `POST /analyze/` | `ai.match_analysis.analyze_match` | 仅匹配度分析 |
| `question.py` | `POST /questions/` | `ai.service.build_interview_plan` | 匹配度 + 5 道面试题 |
| `answer.py` | `POST /answer/` | `ai.answer_eval.evaluate_answer` | 回答评分与优化 |
| `interview.py` | 可选 | 组合调用上述函数 | 若需一键生成完整方案 |
| `pdf_parser.py` | — | 不调用 AI | 解析 PDF 后把文本传给上述接口的 `resume` 字段 |

> **注意**：`backend/ai_client.py`（若存在）与 `backend/ai/client.py` 是不同文件。大模型调用统一走 `ai/client.py`，避免重复封装。

---

## 3. 接口详细定义

### 3.1 匹配度分析

**路由文件**：`analyze.py`

```http
POST /analyze/
Content-Type: application/json
```

**请求体**

```json
{
  "job_target": "某互联网公司招聘市场运营实习生，岗位职责包括...",
  "resume": "用户是一名大三学生，曾参与学校社团的新生招募活动..."
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `job_target` | string | 是 | 面试目标 / 岗位要求 |
| `resume` | string | 是 | 简历 / 个人背景文本（来自文本输入或 pdf_parser 解析结果） |

**响应体**（`MatchAnalysisResult`）

```json
{
  "match_score": 72.0,
  "summary": "候选人具备基础活动执行经验，与岗位部分匹配...",
  "strengths": [
    "有社团招新活动的完整参与经历",
    "具备基础的数据整理意识"
  ],
  "weaknesses": [
    "无正式互联网运营实习经历",
    "缺少活动效果复盘和数据分析案例"
  ],
  "suggestions": [
    "将社团招新经历按 STAR 法则整理",
    "补充竞品分析的具体结论"
  ]
}
```

**后端调用示例**

```python
from ai.match_analysis import analyze_match

@router.post("/")
def analyze(req: AnalyzeRequest):
    result = analyze_match(req.job_target, req.resume)
    return result.model_dump()
```

---

### 3.2 面试准备方案（匹配度 + 面试题）

**路由文件**：`question.py`

```http
POST /questions/
Content-Type: application/json
```

**请求体**

```json
{
  "job_target": "某互联网公司招聘市场运营实习生...",
  "resume": "用户是一名大三学生，曾参与学校社团..."
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `job_target` | string | 是 | 面试目标 / 岗位要求 |
| `resume` | string | 是 | 简历 / 个人背景文本 |

**响应体**（`InterviewPlan`）

```json
{
  "match_analysis": {
    "match_score": 72.0,
    "summary": "...",
    "strengths": ["..."],
    "weaknesses": ["..."],
    "suggestions": ["..."]
  },
  "questions": [
    {
      "question": "请详细介绍你在社团新生招募活动中负责的具体工作",
      "focus_point": "项目经历真实性、个人贡献清晰度"
    },
    {
      "question": "活动中收集到 300 余份报名信息后，你们是如何跟进和转化的？",
      "focus_point": "数据意识、活动复盘能力"
    }
  ]
}
```

- `questions` 固定生成 **5 道题**
- 每道题包含 `question`（面试问题）和 `focus_point`（考察点）
- 追问不作为独立答题环节，仅在回答反馈中作为风险提示

**后端调用示例**

```python
from ai.service import build_interview_plan

@router.post("/")
def generate_questions(req: QuestionRequest):
    result = build_interview_plan(req.job_target, req.resume)
    return result.model_dump()
```

> **性能提示**：此接口会连续调用两次大模型（匹配度分析 + 题生成），耗时约 30–60 秒，建议前端展示 loading 状态。若产品改为分步展示，可先调 `/analyze/`，再单独调用 `ai.question_gen.generate_questions`（需额外传入 `match_result`）。

---

### 3.3 回答评分与优化

**路由文件**：`answer.py`

```http
POST /answer/
Content-Type: application/json
```

**请求体**

```json
{
  "job_target": "某互联网公司招聘市场运营实习生...",
  "resume": "用户是一名大三学生，曾参与学校社团...",
  "question": "请详细介绍你在社团新生招募活动中负责的具体工作",
  "focus_point": "项目经历真实性、个人贡献清晰度",
  "user_answer": "我觉得自己比较适合运营岗位，因为我沟通能力还不错..."
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `job_target` | string | 是 | 面试目标 / 岗位要求 |
| `resume` | string | 是 | 简历 / 个人背景 |
| `question` | string | 是 | 用户选择的面试题 |
| `focus_point` | string | 是 | 该题的考察点（来自 `/questions/` 响应） |
| `user_answer` | string | 是 | 用户的原始回答 |

**响应体**（`AnswerEvalResult`）

```json
{
  "score": 42.0,
  "diagnosis": [
    "回答过于笼统，未展开任何具体项目细节",
    "只提到'沟通能力不错'，缺乏事实支撑"
  ],
  "follow_up_risks": [
    "面试官很可能追问：你在社团活动中具体做了什么？",
    "可能被问：300 份报名数据的后续转化情况如何？"
  ],
  "optimization_suggestions": [
    "用 STAR 结构重组回答",
    "至少展开一个社团招新项目的具体案例"
  ],
  "optimized_answer": "我想应聘市场运营实习，主要有两方面原因：一是我在学校社团新生招募活动中...",
  "details_to_add": [
    "社团招新活动中你个人最关键的贡献是什么？",
    "300 份报名信息的后续转化率"
  ]
}
```

**后端调用示例**

```python
from ai.answer_eval import evaluate_answer

@router.post("/")
def evaluate(req: AnswerRequest):
    result = evaluate_answer(
        req.job_target,
        req.resume,
        req.question,
        req.focus_point,
        req.user_answer,
    )
    return result.model_dump()
```

> **重要**：AI 只优化表达结构和逻辑，**不编造**用户未提供的经历。信息不足时会在 `details_to_add` 中提示补充。

---

## 4. 完整用户流程与接口调用顺序

```
前端上传材料
    │
    ├─ pdf_parser.py 解析 PDF → 得到 resume 文本
    │
    ▼
POST /questions/          ← 生成面试准备方案（匹配度 + 5 道题）
    │
    ▼
前端展示方案，用户选择一道题
    │
    ▼
POST /answer/             ← 用户提交回答，获取评分与优化
    │
    ▼
history.py 保存记录       ← 后端负责，AI 模块不参与
```

**可选拆分方案**（若前端分步展示）：

```
POST /analyze/    → 先展示匹配度
POST /questions/  → 再展示面试题（或单独暴露题生成接口）
POST /answer/     → 回答练习
```

---

## 5. 环境配置

`backend/.env`（参考 `.env_example`）：

```env
LLM_API_KEY=<阿里云 MaaS apiKey>
LLM_BASE_URL=<openAiCompatible 地址，如 https://xxx.cn-beijing.maas.aliyuncs.com/compatible-mode/v1>
LLM_MODEL=qwen-plus
MOCK_MODE=false
```

| 变量 | 说明 |
|------|------|
| `LLM_API_KEY` | 大模型 API 密钥 |
| `LLM_BASE_URL` | OpenAI 兼容接口地址 |
| `LLM_MODEL` | 模型名称，默认 `qwen-plus` |
| `MOCK_MODE` | `true` 时返回本地 Mock 数据，不调用真实 API，适合前端先联调 UI |

---

## 6. 依赖

AI 模块需要的 Python 包（`backend/requirements.txt` 中应包含）：

```txt
openai>=1.30.0
pydantic>=2.7.0
python-dotenv>=1.0.0
httpx>=0.27.0
```

---

## 7. 错误处理建议

| 场景 | AI 层异常 | 建议 HTTP 状态码 |
|------|-----------|-----------------|
| 请求字段为空 | — | 400（router 层校验） |
| API Key 未配置 | `ValueError` | 500 |
| 大模型 API 调用失败 | `RuntimeError` | 502 |
| 模型输出 JSON 解析失败 | `RuntimeError`（已自动重试 2 次） | 502 |

**推荐 router 层写法**：

```python
from fastapi import HTTPException

@router.post("/")
def analyze(req: AnalyzeRequest):
    if not req.job_target.strip() or not req.resume.strip():
        raise HTTPException(status_code=400, detail="job_target 和 resume 不能为空")
    try:
        return analyze_match(req.job_target, req.resume).model_dump()
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
```

---

## 8. 数据结构复用

所有响应模型定义在 `backend/ai/schemas.py`，后端 Request 模型可直接 import：

```python
from ai.schemas import (
    MatchAnalysisResult,   # /analyze/ 响应
    InterviewPlan,         # /questions/ 响应
    InterviewQuestion,     # 单道面试题
    AnswerEvalResult,      # /answer/ 响应
)
```

如需定义 Request 模型，建议字段名与上表保持一致（`job_target`、`resume`、`question`、`focus_point`、`user_answer`），方便前后端统一。

---

## 9. 联调测试用例

使用 PRD 内置演示案例进行端到端测试：

**job_target**
```
某互联网公司招聘市场运营实习生，岗位职责包括协助完成线上活动策划、用户增长活动执行、社群运营、活动数据整理和竞品信息收集。要求候选人具备良好的沟通能力、执行力、内容敏感度和基础数据分析能力，能够配合团队完成活动落地和效果复盘。
```

**resume**
```
用户是一名大三学生，曾参与学校社团的新生招募活动，负责活动宣传文案、微信群答疑、报名表整理和现场签到。活动期间共收集 300 余份报名信息，协助社团完成两场线下宣讲。用户也参与过一次课程小组项目，负责竞品资料整理和汇报 PPT 制作，但没有正式互联网运营实习经历。
```

**user_answer**（用于 `/answer/` 测试）
```
我觉得自己比较适合运营岗位，因为我沟通能力还不错，也参与过学校社团活动，所以想尝试市场运营实习。
```

**联调步骤**

1. 设置 `MOCK_MODE=true`，验证三个接口能正常返回 JSON
2. 设置 `MOCK_MODE=false`，用上述案例测试真实大模型调用
3. 确认前端能正确解析响应并展示

---

## 10. 待确认事项

请后端同学在对接前确认：

- [ ] 三个接口的路径是否为 `/analyze/`、`/questions/`、`/answer/`
- [ ] 请求字段名是否统一用 `job_target` / `resume` / `user_answer`
- [ ] `/questions/` 是一次返回匹配度+题目，还是拆成 `/analyze/` + 单独题生成
- [ ] `pdf_parser.py` 解析后的文本字段名是否为 `resume`
- [ ] `history.py` 保存时是否直接存 AI 返回的 JSON（`model_dump()` 结果）
- [ ] 大模型调用超时时间（建议设置 120 秒）

确认后请回复，如有字段命名差异可协商，AI 模块内部逻辑无需改动，在 router 层做映射即可。
