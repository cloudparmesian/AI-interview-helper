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


class CapabilityProfileResult(BaseModel):
    """能力画像与搜索关键词"""

    summary: str = Field(description="能力画像摘要")
    core_skills: list[str] = Field(description="核心技能")
    experience_highlights: list[str] = Field(description="经历亮点")
    target_job_types: list[str] = Field(description="适合岗位类型")
    search_keywords: list[str] = Field(description="岗位搜索关键词")


class JobSelectionItem(BaseModel):
    """从搜索结果中选取的单条岗位"""

    source_index: int = Field(ge=0, description="候选列表 index")
    job_title: str
    company_name: str
    match_score: float = Field(ge=0, le=100)
    recommendation_reason: str
    match_points: list[str]
    gaps: list[str]


class JobSelectionResult(BaseModel):
    jobs: list[JobSelectionItem]


class RecommendedJob(BaseModel):
    """推荐给用户的岗位（含真实来源链接）"""

    job_title: str
    company_name: str
    source_url: str
    match_score: float = Field(ge=0, le=100)
    recommendation_reason: str
    match_points: list[str]
    gaps: list[str]


class JobRecommendResponse(BaseModel):
    """岗位推荐完整响应"""

    capability_profile: CapabilityProfileResult
    search_keywords: list[str]
    jobs: list[RecommendedJob]
