from .client import chat_json
from .prompts import CAPABILITY_PROFILE_PROMPT
from .schemas import CapabilityProfileResult


def extract_capability_profile(resume: str) -> CapabilityProfileResult:
    """从简历/背景文本提取能力画像与搜索关键词。"""
    prompt = CAPABILITY_PROFILE_PROMPT.format(resume=resume.strip())
    return chat_json(prompt, CapabilityProfileResult, max_tokens=800)
