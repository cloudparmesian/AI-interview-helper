"""前端兼容 API：将 /api/* 请求桥接到 AI 模块与数据库。"""

import re

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ai.job_recommend import recommend_jobs
from ai.service import build_interview_plan, evaluate_answer
from auth import get_session_user
from history import save_interview_record, update_interview_record
from pdf_parser import parse_pdf_upload
from routers.common import run_ai

router = APIRouter(prefix="/api", tags=["Frontend API"])


class GeneratePlanRequest(BaseModel):
    job_description: str = Field(..., min_length=1)
    resume_text: str = Field(..., min_length=1)


class RecommendJobsRequest(BaseModel):
    resume_text: str = Field(..., min_length=1)


class SubmitAnswerRequest(BaseModel):
    question_index: int = Field(..., ge=0)
    answer: str = Field(..., min_length=1)
    job_target: str | None = Field(None, min_length=1)
    resume: str | None = Field(None, min_length=1)
    questions: list[dict] | None = None
    match_analysis: dict | None = None


def _resolve_plan_context(req: SubmitAnswerRequest, request: Request) -> tuple[str, str, list, dict | None]:
    """优先使用请求体中的方案数据，避免 Session Cookie 容量不足导致上下文丢失。"""
    if req.job_target and req.resume and req.questions:
        match_analysis = req.match_analysis or request.session.get("match_analysis")
        return req.job_target, req.resume, req.questions, match_analysis

    job_target = request.session.get("job_target")
    resume = request.session.get("resume")
    questions = request.session.get("questions")
    match_analysis = request.session.get("match_analysis")
    if job_target and resume and questions:
        return job_target, resume, questions, match_analysis

    record_id = request.session.get("current_record_id")
    user = get_session_user(request)
    if record_id and user:
        from db import db_session, json_loads

        with db_session() as conn:
            row = conn.execute(
                "SELECT job_target, resume, match_analysis, questions FROM interview_records WHERE id = ? AND user_id = ?",
                (record_id, user["id"]),
            ).fetchone()
        if row:
            return (
                row["job_target"],
                row["resume"],
                json_loads(row["questions"]) or [],
                json_loads(row["match_analysis"]),
            )

    raise HTTPException(status_code=400, detail="请先生成面试准备方案，或重新选择一道题目后再提交")


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2)
    email: str | None = None
    password: str = Field(..., min_length=6)


class LoginRequest(BaseModel):
    username: str
    password: str


def _summary_body(summary: str) -> str:
    """简要说明区不再重复展示分数（分数已在「综合匹配度」一行展示）。"""
    return re.sub(r"^匹配度[\d.]+分[：:，,]\s*", "", (summary or "").strip())


def format_match_analysis(match: dict) -> str:
  parts = [
      f"<p><strong>综合匹配度：</strong><span style='color:#667eea;font-size:1.2em;'>{match['match_score']}%</span></p>",
      f"<p><strong>简要说明：</strong>{_summary_body(match.get('summary', ''))}</p>",
      "<p><strong>优势：</strong></p><ul>"
      + "".join(f"<li>{item}</li>" for item in match.get("strengths", []))
      + "</ul>",
      "<p><strong>短板风险：</strong></p><ul>"
      + "".join(f"<li>{item}</li>" for item in match.get("weaknesses", []))
      + "</ul>",
      "<p><strong>准备建议：</strong></p><ul>"
      + "".join(f"<li>{item}</li>" for item in match.get("suggestions", []))
      + "</ul>",
  ]
  return "\n".join(parts)


def format_questions_html(questions: list[dict]) -> str:
    return "".join(
        f"<p><strong>{idx}.</strong> {q['question']}"
        f"<br><small style='color:#666;'>考察点：{q['focus_point']}</small></p>"
        for idx, q in enumerate(questions, 1)
    )


def format_feedback(feedback: dict) -> tuple[str, str]:
    diagnosis = "<ul>" + "".join(f"<li>{item}</li>" for item in feedback.get("diagnosis", [])) + "</ul>"
    if feedback.get("follow_up_risks"):
        diagnosis += "<p><strong>追问风险：</strong></p><ul>" + "".join(
            f"<li>{item}</li>" for item in feedback["follow_up_risks"]
        ) + "</ul>"

    suggestion_parts = []
    if feedback.get("optimization_suggestions"):
        suggestion_parts.append(
            "<p><strong>优化建议：</strong></p><ul>"
            + "".join(f"<li>{item}</li>" for item in feedback["optimization_suggestions"])
            + "</ul>"
        )
    if feedback.get("optimized_answer"):
        suggestion_parts.append(f"<p><strong>优化后的回答：</strong></p><p>{feedback['optimized_answer']}</p>")
    if feedback.get("details_to_add"):
        suggestion_parts.append(
            "<p><strong>建议补充的真实细节：</strong></p><ul>"
            + "".join(f"<li>{item}</li>" for item in feedback["details_to_add"])
            + "</ul>"
        )
    return diagnosis, "\n".join(suggestion_parts)


@router.post("/generate_plan")
def generate_plan(req: GeneratePlanRequest, request: Request):
    plan = run_ai(build_interview_plan, req.job_description, req.resume_text)
    questions = plan["questions"]
    match = plan["match_analysis"]

    request.session["job_target"] = req.job_description
    request.session["resume"] = req.resume_text
    request.session["match_analysis"] = match
    # 完整方案数据改由前端持有并在提交时回传，Session 仅保留 record_id 等轻量字段
    request.session.pop("questions", None)
    request.session.pop("match_analysis", None)
    request.session.pop("current_record_id", None)

    user = get_session_user(request)
    if user:
        record_id = save_interview_record(
            user_id=user["id"],
            job_target=req.job_description,
            resume=req.resume_text,
            match_analysis=match,
            questions=questions,
        )
        request.session["current_record_id"] = record_id

    return {
        "success": True,
        "plan": {
            "match_analysis": format_match_analysis(match),
            "match_analysis_data": match,
            "predicted_questions": [q["question"] for q in questions],
            "questions_detail": questions,
            "question_count": len(questions),
        },
        "record_id": request.session.get("current_record_id"),
    }


@router.post("/submit_answer")
def submit_answer(req: SubmitAnswerRequest, request: Request):
    job_target, resume, questions, match_analysis = _resolve_plan_context(req, request)

    if req.question_index >= len(questions):
        raise HTTPException(status_code=400, detail="无效的问题索引")

    selected = questions[req.question_index]
    if isinstance(selected, str):
        selected = {"question": selected, "focus_point": ""}

    feedback = run_ai(
        evaluate_answer,
        job_target,
        resume,
        selected["question"],
        selected.get("focus_point") or "",
        req.answer,
    )

    diagnosis, suggestion = format_feedback(feedback)
    record_summary = f"评分 {feedback['score']} 分，问题：{selected['question'][:40]}..."

    user = get_session_user(request)
    record_id = request.session.get("current_record_id")
    if user and record_id:
        update_interview_record(
            record_id=record_id,
            user_id=user["id"],
            selected_question=selected["question"],
            focus_point=selected["focus_point"],
            user_answer=req.answer,
            answer_eval=feedback,
        )
    elif user:
        save_interview_record(
            user_id=user["id"],
            job_target=job_target,
            resume=resume,
            match_analysis=match_analysis or request.session.get("match_analysis", {}),
            questions=questions,
            selected_question=selected["question"],
            focus_point=selected["focus_point"],
            user_answer=req.answer,
            answer_eval=feedback,
        )

    return {
        "success": True,
        "feedback": {
            "score": feedback["score"],
            "diagnosis": diagnosis,
            "suggestion": suggestion,
        },
        "record_summary": record_summary,
    }


@router.get("/get_history")
def get_history_compat(request: Request):
    user = get_session_user(request)
    if not user:
        return {"success": True, "history": []}

    from history import get_history as history_list

    return history_list(request)


@router.get("/history/{record_id}")
def get_history_detail_compat(record_id: int, request: Request):
    from history import get_history_detail

    return get_history_detail(record_id, request)


@router.post("/register")
def register_compat(req: RegisterRequest, request: Request):
    from auth import UserRegister, register

    return register(
        UserRegister(username=req.username, password=req.password, email=req.email),
        request,
    )


@router.post("/login")
def login_compat(req: LoginRequest, request: Request):
    from auth import UserLogin, login

    return login(UserLogin(username=req.username, password=req.password), request)


@router.post("/logout")
def logout_compat(request: Request):
    from auth import logout

    return logout(request)


@router.get("/check_auth")
def check_auth(request: Request):
    user = get_session_user(request)
    if user:
        return {"logged_in": True, "username": user["username"], "user_id": user["id"]}
    return {"logged_in": False}


@router.post("/upload_pdf")
async def upload_pdf(request: Request, file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="请上传 PDF 文件")

    try:
        text = parse_pdf_upload(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"success": True, "resume_text": text}


@router.post("/recommend_jobs")
def recommend_jobs_compat(req: RecommendJobsRequest):
    """独立流程：简历 → 能力画像 → 联网搜岗 → 推荐 3 个真实岗位（不写入数据库）。"""
    try:
        data = run_ai(recommend_jobs, req.resume_text)
        return {"success": True, **data}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"岗位推荐失败：{exc}") from exc
