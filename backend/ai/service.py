from .answer_eval import evaluate_answer
from .match_analysis import analyze_match
from .question_gen import generate_questions
from .schemas import AnswerEvalResult, InterviewPlan, InterviewQuestion


def build_interview_plan(job_target: str, resume: str) -> InterviewPlan:
    """生成完整面试准备方案：匹配度分析 + 面试题。"""
    match_analysis = analyze_match(job_target, resume)
    questions = generate_questions(job_target, resume, match_analysis)
    return InterviewPlan(match_analysis=match_analysis, questions=questions)


__all__ = [
    "analyze_match",
    "generate_questions",
    "evaluate_answer",
    "build_interview_plan",
    "InterviewPlan",
    "InterviewQuestion",
    "AnswerEvalResult",
]
