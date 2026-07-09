from pydantic import BaseModel, Field, field_validator


class MatchAnalysisResult(BaseModel):
    """匹配度分析结果"""

    match_score: float = Field(ge=0, le=100, description="综合匹配度百分数")
    summary: str = Field(description="匹配度说明，须解释分数原因")
    strengths: list[str] = Field(description="用户优势")
    weaknesses: list[str] = Field(description="短板风险")
    suggestions: list[str] = Field(description="准备建议，含可迁移能力与优先补齐项")


class InterviewQuestion(BaseModel):
    """单道面试题"""

    question: str = Field(description="面试问题")
    focus_point: str = Field(description="考察点")


class QuestionListResult(BaseModel):
    """面试题列表"""

    questions: list[InterviewQuestion]


class InterviewPlan(BaseModel):
    """完整面试准备方案"""

    match_analysis: MatchAnalysisResult
    questions: list[InterviewQuestion]


class AnswerEvalResult(BaseModel):
    """回答评分与优化结果"""

    score: float = Field(ge=0, le=100, description="回答评分")
    diagnosis: list[str] = Field(description="回答问题诊断")
    follow_up_risks: list[str] = Field(description="容易被面试官继续追问的地方")
    optimization_suggestions: list[str] = Field(description="优化建议")
    optimized_answer: str = Field(description="优化后的回答示范，150-200字")
    details_to_add: list[str] = Field(description="需要用户补充的真实细节")

    @field_validator("optimized_answer")
    @classmethod
    def cap_optimized_answer_length(cls, value: str) -> str:
        value = value.strip()
        if len(value) <= 280:
            return value
        return value[:277].rstrip() + "…"
