from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from auth import require_user
from db import db_session, json_loads, row_to_dict

router = APIRouter(prefix="/interview", tags=["Interview"])


class CreateInterviewRequest(BaseModel):
    job_target: str = Field(..., min_length=1)
    resume: str = Field(..., min_length=1)
    match_analysis: dict
    questions: list


@router.post("/create")
def create_interview(req: CreateInterviewRequest, request: Request):
    user = require_user(request)
    from history import save_interview_record

    record_id = save_interview_record(
        user_id=user["id"],
        job_target=req.job_target,
        resume=req.resume,
        match_analysis=req.match_analysis,
        questions=req.questions,
    )
    return {"success": True, "session_id": record_id}


@router.get("/{session_id}")
def get_interview(session_id: int, request: Request):
    user = require_user(request)
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM interview_records WHERE id = ? AND user_id = ?",
            (session_id, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="记录不存在")

    data = row_to_dict(row)
    return {
        "success": True,
        "session": {
            **data,
            "match_analysis": json_loads(data["match_analysis"]),
            "questions": json_loads(data["questions"]),
            "answer_eval": json_loads(data.get("answer_eval")),
        },
    }


@router.get("/")
def get_all_interviews(request: Request):
    user = require_user(request)
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, title, job_target, score, created_at
            FROM interview_records
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return {"success": True, "sessions": [dict(row) for row in rows]}
