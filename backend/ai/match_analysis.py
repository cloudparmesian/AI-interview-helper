from .client import chat_json
from .match_score_guard import enforce_match_score
from .prompts import MATCH_ANALYSIS_PROMPT
from .schemas import MatchAnalysisResult


def analyze_match(job_target: str, resume: str) -> MatchAnalysisResult:
    """根据面试目标和个人背景，生成匹配度分析。"""
    prompt = MATCH_ANALYSIS_PROMPT.format(
        job_target=job_target.strip(),
        resume=resume.strip(),
    )
    result = chat_json(prompt, MatchAnalysisResult)
    return enforce_match_score(job_target, resume, result)
