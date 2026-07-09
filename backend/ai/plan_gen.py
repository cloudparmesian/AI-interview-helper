from .client import chat_json
from .prompts import INTERVIEW_PLAN_PROMPT
from .schemas import InterviewPlan


def build_interview_plan(job_target: str, resume: str) -> InterviewPlan:
    """一次调用生成完整面试准备方案：匹配度分析 + 5 道面试题。"""
    prompt = INTERVIEW_PLAN_PROMPT.format(
        job_target=job_target.strip(),
        resume=resume.strip(),
    )
    return chat_json(prompt, InterviewPlan, max_tokens=1800)
