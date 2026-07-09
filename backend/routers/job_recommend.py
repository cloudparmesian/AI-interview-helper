from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ai.job_recommend import recommend_jobs
from routers.common import run_ai

router = APIRouter(prefix="/jobs", tags=["Jobs"])


class JobRecommendRequest(BaseModel):
    resume: str = Field(..., min_length=1, description="简历 / 个人背景文本")


@router.post("/recommend")
def recommend(req: JobRecommendRequest):
    """基于简历提取能力画像，联网搜索并推荐 3 个真实岗位。"""
    try:
        result = run_ai(recommend_jobs, req.resume)
        return {"success": True, **result}
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
