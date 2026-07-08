from .client import chat_json
from .prompts import MATCH_ANALYSIS_PROMPT
from .schemas import MatchAnalysisResult


def analyze_match(job_target: str, resume: str) -> MatchAnalysisResult:
    """根据面试目标和个人背景，生成匹配度分析。"""
    prompt = MATCH_ANALYSIS_PROMPT.format(
        job_target=job_target.strip(),
        resume=resume.strip(),
    )
    return chat_json(prompt, MatchAnalysisResult)
