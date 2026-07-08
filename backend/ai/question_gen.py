from .client import chat_json
from .prompts import QUESTION_GEN_PROMPT
from .schemas import InterviewQuestion, MatchAnalysisResult, QuestionListResult


def generate_questions(
    job_target: str,
    resume: str,
    match_result: MatchAnalysisResult,
) -> list[InterviewQuestion]:
    """基于匹配度分析结果，生成 5 道针对性面试题。"""
    prompt = QUESTION_GEN_PROMPT.format(
        job_target=job_target.strip(),
        resume=resume.strip(),
        match_score=match_result.match_score,
        summary=match_result.summary,
        strengths="；".join(match_result.strengths),
        weaknesses="；".join(match_result.weaknesses),
    )
    result = chat_json(prompt, QuestionListResult)
    return result.questions
