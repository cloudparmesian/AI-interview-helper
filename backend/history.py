from fastapi import APIRouter, HTTPException, Request

from auth import require_user
from db import db_session, json_dumps, json_loads, row_to_dict, utc_now

router = APIRouter(prefix="/history", tags=["History"])


def _format_record_summary(row: dict) -> dict:
    answer_eval = json_loads(row.get("answer_eval")) or {}
    match_analysis = json_loads(row.get("match_analysis")) or {}
    question = row.get("selected_question") or ""
    preview = question[:60] + ("..." if len(question) > 60 else "")
    return {
        "id": row["id"],
        "time": row["created_at"],
        "score": row.get("score") or answer_eval.get("score"),
        "match_score": match_analysis.get("match_score"),
        "question_preview": preview or "未作答",
        "title": row.get("title") or row.get("job_target", "")[:40],
    }


def save_interview_record(
    user_id: int,
    job_target: str,
    resume: str,
    match_analysis: dict,
    questions: list,
    selected_question: str | None = None,
    focus_point: str | None = None,
    user_answer: str | None = None,
    answer_eval: dict | None = None,
) -> int:
    title = job_target.strip()[:60] or "面试准备"
    score = answer_eval.get("score") if answer_eval else None
    with db_session() as conn:
        cursor = conn.execute(
            """
            INSERT INTO interview_records (
                user_id, title, job_target, resume, match_analysis, questions,
                selected_question, focus_point, user_answer, answer_eval, score, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                title,
                job_target,
                resume,
                json_dumps(match_analysis),
                json_dumps(questions),
                selected_question,
                focus_point,
                user_answer,
                json_dumps(answer_eval) if answer_eval else None,
                score,
                utc_now(),
            ),
        )
        return cursor.lastrowid


def update_interview_record(
    record_id: int,
    user_id: int,
    selected_question: str,
    focus_point: str,
    user_answer: str,
    answer_eval: dict,
) -> None:
    with db_session() as conn:
        row = conn.execute(
            "SELECT id FROM interview_records WHERE id = ? AND user_id = ?",
            (record_id, user_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")
        conn.execute(
            """
            UPDATE interview_records
            SET selected_question = ?, focus_point = ?, user_answer = ?,
                answer_eval = ?, score = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                selected_question,
                focus_point,
                user_answer,
                json_dumps(answer_eval),
                answer_eval.get("score"),
                record_id,
                user_id,
            ),
        )


@router.get("/")
def get_history(request: Request):
    user = require_user(request)
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, title, job_target, selected_question, answer_eval, score, match_analysis, created_at
            FROM interview_records
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    history = [_format_record_summary(dict(row)) for row in rows]
    return {"success": True, "history": history}


@router.get("/{session_id}")
def get_history_detail(session_id: int, request: Request):
    user = require_user(request)
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM interview_records WHERE id = ? AND user_id = ?",
            (session_id, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="记录不存在")

    data = dict(row)
    return {
        "success": True,
        "record": {
            "id": data["id"],
            "title": data["title"],
            "job_target": data["job_target"],
            "resume": data["resume"],
            "match_analysis": json_loads(data["match_analysis"]),
            "questions": json_loads(data["questions"]),
            "selected_question": data["selected_question"],
            "focus_point": data["focus_point"],
            "user_answer": data["user_answer"],
            "answer_eval": json_loads(data["answer_eval"]),
            "score": data["score"],
            "created_at": data["created_at"],
        },
    }


@router.delete("/{session_id}")
def delete_history(session_id: int, request: Request):
    user = require_user(request)
    with db_session() as conn:
        cursor = conn.execute(
            "DELETE FROM interview_records WHERE id = ? AND user_id = ?",
            (session_id, user["id"]),
        )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="记录不存在")
    return {"success": True, "message": "删除成功"}
