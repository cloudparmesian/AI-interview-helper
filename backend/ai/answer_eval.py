from .client import chat_json
from .prompts import ANSWER_EVAL_PROMPT
from .schemas import AnswerEvalResult


def evaluate_answer(
    job_target: str,
    resume: str,
    question: str,
    focus_point: str,
    user_answer: str,
) -> AnswerEvalResult:
    """对用户回答进行评分、诊断和优化。"""
    prompt = ANSWER_EVAL_PROMPT.format(
        job_target=job_target.strip(),
        resume=resume.strip(),
        question=question.strip(),
        focus_point=focus_point.strip(),
        user_answer=user_answer.strip(),
    )
    return chat_json(prompt, AnswerEvalResult, max_tokens=900)
