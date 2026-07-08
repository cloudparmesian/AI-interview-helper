"""API 请求体模型（与 ai/schemas.py 的响应模型对应）"""

from pydantic import BaseModel, Field


class JobResumeRequest(BaseModel):
    """匹配度分析 / 面试题生成 共用请求"""

    job_target: str = Field(..., min_length=1, description="面试目标 / 岗位要求")
    resume: str = Field(..., min_length=1, description="简历 / 个人背景文本")


class AnswerRequest(BaseModel):
    """回答评分与优化 请求"""

    job_target: str = Field(..., min_length=1, description="面试目标 / 岗位要求")
    resume: str = Field(..., min_length=1, description="简历 / 个人背景")
    question: str = Field(..., min_length=1, description="面试问题")
    focus_point: str = Field(..., min_length=1, description="考察点")
    user_answer: str = Field(..., min_length=1, description="用户原始回答")
