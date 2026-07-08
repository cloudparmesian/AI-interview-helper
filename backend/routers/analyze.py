from fastapi import APIRouter

from ai.service import analyze_match

from .common import run_ai
from .requests import JobResumeRequest

router = APIRouter(prefix="/analyze", tags=["Analyze"])


@router.post("/")
def analyze(req: JobResumeRequest):
    """匹配度分析：返回综合匹配度、优势、短板、准备建议。"""
    return run_ai(analyze_match, req.job_target, req.resume)
