from fastapi import APIRouter

from ai.service import build_interview_plan

from .common import run_ai
from .requests import JobResumeRequest

router = APIRouter(prefix="/questions", tags=["Questions"])


@router.post("/")
def generate_questions(req: JobResumeRequest):
    """面试准备方案：返回匹配度分析 + 5 道推荐面试题。"""
    return run_ai(build_interview_plan, req.job_target, req.resume)
