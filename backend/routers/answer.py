from fastapi import APIRouter

from ai.service import evaluate_answer

from .common import run_ai
from .requests import AnswerRequest

router = APIRouter(prefix="/answer", tags=["Answer"])


@router.post("/")
def evaluate(req: AnswerRequest):
    """回答评分与优化：返回评分、诊断、追问风险、优化回答。"""
    return run_ai(
        evaluate_answer,
        req.job_target,
        req.resume,
        req.question,
        req.focus_point,
        req.user_answer,
    )
