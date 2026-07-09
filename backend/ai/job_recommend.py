"""岗位推荐编排：能力画像 → 搜索 → 从真实结果中推荐 3 岗。"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError

import config

from .capability_profile import extract_capability_profile
from .client import chat_json
from .job_web_search import JobSearchCandidate, search_real_jobs
from .prompts import JOB_RECOMMEND_PROMPT
from .schemas import (
    CapabilityProfileResult,
    JobRecommendResponse,
    JobSelectionResult,
    RecommendedJob,
)


def _format_candidates(candidates: list[JobSearchCandidate]) -> str:
    lines = []
    for c in candidates:
        lines.append(
            f"[index={c.index}] 标题：{c.title}\n"
            f"链接：{c.url}\n"
            f"摘要：{c.snippet[:200]}"
        )
    return "\n\n".join(lines)


def _bind_recommendations(
    profile: CapabilityProfileResult,
    candidates: list[JobSearchCandidate],
    selection: JobSelectionResult,
) -> list[RecommendedJob]:
    by_index = {c.index: c for c in candidates}
    jobs: list[RecommendedJob] = []
    used: set[int] = set()

    for item in selection.jobs:
        if item.source_index in used:
            continue
        cand = by_index.get(item.source_index)
        if not cand:
            continue
        used.add(item.source_index)
        jobs.append(
            RecommendedJob(
                job_title=item.job_title or cand.title,
                company_name=item.company_name or "见来源链接",
                source_url=cand.url,
                match_score=item.match_score,
                recommendation_reason=item.recommendation_reason,
                match_points=item.match_points,
                gaps=item.gaps,
            )
        )
        if len(jobs) >= 3:
            break
    return jobs


def _recommend_jobs_impl(resume: str) -> JobRecommendResponse:
    profile = extract_capability_profile(resume)
    keywords = [k.strip() for k in profile.search_keywords if k.strip()]
    if not keywords:
        keywords = profile.target_job_types[:3] or ["实习 招聘"]

    candidates = search_real_jobs(keywords)
    if not candidates:
        raise RuntimeError("未搜索到真实岗位，请稍后重试或调整简历关键词")

    prompt = JOB_RECOMMEND_PROMPT.format(
        profile_summary=profile.summary,
        core_skills="；".join(profile.core_skills),
        experience_highlights="；".join(profile.experience_highlights),
        target_job_types="；".join(profile.target_job_types),
        candidates_text=_format_candidates(candidates),
    )
    selection = chat_json(prompt, JobSelectionResult, max_tokens=1200)
    jobs = _bind_recommendations(profile, candidates, selection)

    if not jobs:
        raise RuntimeError("未能从搜索结果中匹配到有效岗位，请重试")

    # 不足 3 个时按匹配度补充候选（仅使用真实链接）
    if len(jobs) < 3:
        picked_urls = {j.source_url for j in jobs}
        for cand in candidates:
            if cand.url in picked_urls:
                continue
            jobs.append(
                RecommendedJob(
                    job_title=cand.title,
                    company_name="见来源链接",
                    source_url=cand.url,
                    match_score=50.0,
                    recommendation_reason="搜索到的相关岗位，建议点击查看详情确认匹配度。",
                    match_points=["与用户目标岗位类型相关"],
                    gaps=["需进一步查看岗位要求详情"],
                )
            )
            picked_urls.add(cand.url)
            if len(jobs) >= 3:
                break

    return JobRecommendResponse(
        capability_profile=profile,
        search_keywords=keywords,
        jobs=jobs[:3],
    )


def recommend_jobs(resume: str) -> JobRecommendResponse:
    """带总超时的岗位推荐，避免前端长时间无响应。"""
    timeout = config.JOB_RECOMMEND_TIMEOUT
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_recommend_jobs_impl, resume)
        try:
            return future.result(timeout=timeout)
        except FuturesTimeoutError as exc:
            raise RuntimeError("岗位推荐超时，请稍后重试（网络或模型响应较慢）") from exc
