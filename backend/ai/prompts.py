"""Prompt 模板：匹配度分析、面试题生成、回答评分与优化"""

SYSTEM_JSON = (
    "你是专业的面试辅导 AI。请严格根据用户提供的材料进行分析，"
    "输出必须是合法 JSON，不要包含 markdown 代码块或额外说明文字。"
    "禁止编造用户未提供的经历、项目或数据。"
)

MATCH_ANALYSIS_PROMPT = """请根据以下面试目标/岗位要求和个人背景，分析候选人与目标的匹配情况。

## 面试目标 / 岗位要求
{job_target}

## 个人背景 / 简历
{resume}

请输出 JSON，字段如下：
{{
  "match_score": <0-100 的数字，表示综合匹配度百分数>,
  "summary": "<1-2 句匹配度简要说明>",
  "strengths": ["<优势1>", "<优势2>", ...],
  "weaknesses": ["<短板风险1>", "<短板风险2>", ...],
  "suggestions": ["<准备建议1>", "<准备建议2>", ...]
}}

要求：
1. match_score 仅基于文本材料分析，不代表录取概率
2. 优势、短板、建议各 2-4 条，具体可执行
3. 结合用户真实背景，避免空泛表述
"""

QUESTION_GEN_PROMPT = """请根据面试目标、个人背景和匹配度分析，生成 5 道针对性面试题。

## 面试目标 / 岗位要求
{job_target}

## 个人背景 / 简历
{resume}

## 匹配度分析
- 综合匹配度：{match_score}%
- 简要说明：{summary}
- 优势：{strengths}
- 短板：{weaknesses}

请输出 JSON：
{{
  "questions": [
    {{
      "question": "<面试问题>",
      "focus_point": "<该题考察点>"
    }}
  ]
}}

要求：
1. 恰好生成 5 道题
2. 至少 3 道题要结合用户简历中的具体项目/经历提问
3. 问题应覆盖岗位要求的核心能力
4. 考察点要简洁明确
"""

ANSWER_EVAL_PROMPT = """请对候选人的面试回答进行评分、诊断和优化。

## 面试目标 / 岗位要求
{job_target}

## 个人背景 / 简历
{resume}

## 面试问题
{question}

## 考察点
{focus_point}

## 用户原始回答
{user_answer}

请输出 JSON：
{{
  "score": <0-100 的回答评分>,
  "diagnosis": ["<回答中的具体问题1>", ...],
  "follow_up_risks": ["<容易被面试官继续追问的地方1>", ...],
  "optimization_suggestions": ["<优化建议1>", ...],
  "optimized_answer": "<优化后的完整回答>",
  "details_to_add": ["<需要用户补充的真实细节1>", ...]
}}

重要约束：
1. 只优化表达结构和逻辑，严禁编造用户没有的经历、项目或数据
2. 若信息不足，在 details_to_add 中明确列出需补充的真实细节
3. follow_up_risks 指出回答中可能被追问的漏洞（如贡献不清、缺数据、细节不足）
4. optimized_answer 基于用户已有信息重组，缺失处用 [待补充：xxx] 标注
5. diagnosis、follow_up_risks、optimization_suggestions、details_to_add 各 2-5 条
"""
