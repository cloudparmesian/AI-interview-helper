"""匹配度分数后置校验：防止模型未严格遵循评分量表而给出过高分数（适用于任意岗位类型）。"""

import re

from .schemas import InterviewPlan, MatchAnalysisResult

# 从岗位/简历文本中提取关键词时过滤的泛化词
_STOPWORDS = frozenset(
    {
        "要求",
        "具备",
        "负责",
        "岗位",
        "工作",
        "职责",
        "相关",
        "包括",
        "以及",
        "能够",
        "良好",
        "以上",
        "优先",
        "候选人",
        "招聘",
        "公司",
        "团队",
        "完成",
        "协助",
        "进行",
        "提供",
        "其他",
        "等",
        "及",
        "的",
        "与",
        "或",
        "有",
        "为",
        "在",
        "等能力",
        "等工作",
    }
)

# 否定表述：关键词出现在这些语境下不计为相关经历
_NEGATION_PREFIXES = ("无", "没有", "未有", "缺乏", "缺少", "未参与", "未参加", "不具备", "尚无")

# 偏学术/课程导向的简历信号（需结合「无实质经历」一起判断）
_ACADEMIC_MARKERS = ("专业", "课程", "论文", "毕业论文", "课程项目", "学部", "学院", "在读")

# 实质经历信号（任意岗位通用）
_EXPERIENCE_MARKERS = (
    "实习",
    "项目",
    "社团",
    "负责",
    "参与",
    "工作经历",
    "实践",
    "竞赛",
    "证书",
    "成果",
)


def _has_positive_marker(text: str, marker: str) -> bool:
    if marker not in text:
        return False
    for prefix in _NEGATION_PREFIXES:
        if prefix + marker in text:
            return False
    return True


def _tokenize(text: str) -> set[str]:
    """提取中文词（2-6字）与技术关键词（如 Python、Flask）。"""
    chinese = {t for t in re.findall(r"[\u4e00-\u9fff]{2,6}", text) if t not in _STOPWORDS}
    ascii_tokens = {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9+#.]{1,15}", text)}
    return chinese | ascii_tokens


def _token_matches_resume(token: str, resume: str) -> bool:
    """岗位关键词是否在简历中正向出现（含大小写不敏感的技术词）。"""
    if _has_positive_marker(resume, token):
        return True
    if token.isascii() and token.lower() in resume.lower():
        return True
    return False


def _count_job_resume_overlap(job: str, resume: str) -> int:
    job_tokens = _tokenize(job)
    if not job_tokens:
        return 0
    return sum(1 for token in job_tokens if _token_matches_resume(token, resume))


def _has_substantive_experience(resume: str) -> bool:
    if any(_has_positive_marker(resume, m) for m in _EXPERIENCE_MARKERS):
        return True
    action_markers = ("负责", "参与", "完成", "主导", "实现", "开发", "设计", "维护", "编写", "带领")
    return sum(1 for m in action_markers if m in resume) >= 2


def _is_academic_only_profile(resume: str) -> bool:
    """简历以专业/课程/论文为主，且缺乏可计分的实质经历。"""
    has_academic = any(m in resume for m in _ACADEMIC_MARKERS)
    return has_academic and not _has_substantive_experience(resume)


def _cap_score(score: float, ceiling: float) -> float:
    return min(score, ceiling)


def _normalize_summary_score(summary: str, score: float) -> str:
    """仅保留一处分数前缀，清除正文中所有重复的「匹配度X分」表述。"""
    text = re.sub(r"（校正：.*?）", "", summary.strip())
    # 移除全文所有「匹配度数字分」及后接标点（模型常用逗号或冒号）
    text = re.sub(r"匹配度[\d.]+分\s*[：:，,]?\s*", "", text)
    text = text.strip("，,。：: \n")
    score_text = int(score) if score == int(score) else score
    return f"匹配度{score_text}分：{text}" if text else f"匹配度{score_text}分"


def enforce_match_score(
    job_target: str,
    resume: str,
    analysis: MatchAnalysisResult,
) -> MatchAnalysisResult:
    """按量表规则对模型输出的 match_score 做保守封顶校正（岗位类型无关）。"""
    job = job_target.strip()
    res = resume.strip()
    score = analysis.match_score
    original = score

    overlap = _count_job_resume_overlap(job, res)
    academic_only = _is_academic_only_profile(res)
    has_experience = _has_substantive_experience(res)

    # 规则 A：简历几乎无有效信息
    if len(res) < 30:
        score = _cap_score(score, 15)

    # 规则 B：岗位关键词零重叠 + 学术型背景 + 无实质经历 → 完全不对口，最高 15
    elif overlap == 0 and academic_only:
        score = _cap_score(score, 15)

    # 规则 C：岗位关键词零重叠 + 无实质经历 → 最高 35
    elif overlap == 0 and not has_experience:
        score = _cap_score(score, 35)

    # 规则 D：重叠极少 + 无实质经历 + 分数偏高 → 最高 49
    elif overlap <= 1 and not has_experience and score > 49:
        score = _cap_score(score, 49)

    # 规则 E：分数≥70 但缺乏具体经历动词描述 → 最高 69
    elif score >= 70:
        action_markers = ("负责", "参与", "完成", "收集", "协助", "主导", "实现", "开发", "设计")
        if sum(1 for m in action_markers if m in res) < 2:
            score = _cap_score(score, 69)

    if score != original:
        analysis = analysis.model_copy(update={"match_score": score})

    analysis = analysis.model_copy(
        update={"summary": _normalize_summary_score(analysis.summary, analysis.match_score)}
    )
    return analysis


def enforce_interview_plan(job_target: str, resume: str, plan: InterviewPlan) -> InterviewPlan:
    corrected = enforce_match_score(job_target, resume, plan.match_analysis)
    if corrected.match_score == plan.match_analysis.match_score:
        return plan
    return plan.model_copy(update={"match_analysis": corrected})
