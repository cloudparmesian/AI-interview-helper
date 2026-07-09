from .client import chat_json
from .match_score_guard import enforce_interview_plan
from .prompts import INTERVIEW_PLAN_PROMPT
from .question_gen import generate_questions
from .schemas import InterviewPlan, InterviewQuestion

TARGET_QUESTION_COUNT = 9


def _top_up_questions(
    plan: InterviewPlan,
    job_target: str,
    resume: str,
) -> InterviewPlan:
    """模型若未生成够 9 道题，则追加生成直至达标。"""
    if len(plan.questions) >= TARGET_QUESTION_COUNT:
        return plan

    seen = {q.question.strip() for q in plan.questions if q.question.strip()}
    merged: list[InterviewQuestion] = list(plan.questions)

    try:
        extra = generate_questions(job_target, resume, plan.match_analysis)
        for item in extra:
            text = item.question.strip()
            if not text or text in seen:
                continue
            merged.append(item)
            seen.add(text)
            if len(merged) >= TARGET_QUESTION_COUNT:
                break
    except Exception:
        pass

    return plan.model_copy(update={"questions": merged[:TARGET_QUESTION_COUNT]})


def build_interview_plan(job_target: str, resume: str) -> InterviewPlan:
    """一次调用生成完整面试准备方案：匹配度分析 + 9 道面试题。"""
    prompt = INTERVIEW_PLAN_PROMPT.format(
        job_target=job_target.strip(),
        resume=resume.strip(),
    )
    plan = chat_json(prompt, InterviewPlan, max_tokens=3200)
    plan = _top_up_questions(plan, job_target, resume)
    return enforce_interview_plan(job_target, resume, plan)
