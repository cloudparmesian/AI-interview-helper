"""联网搜索真实岗位（国内可访问：360 搜索 + 搜狗，不登录、不做爬虫）。"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from html import unescape
from urllib.parse import quote, urljoin

import httpx

import config

# 招聘相关 URL / 标题特征
_JOB_HINTS = (
    "zhipin.com",
    "zhaopin.com",
    "51job.com",
    "liepin.com",
    "lagou.com",
    "yingjiesheng.com",
    "shixiseng.com",
    "jobui.com",
    "linkedin.com/jobs",
    "campus",
    "招聘",
    "实习",
    "校招",
)

_JOB_DOMAINS = _JOB_HINTS[:8]

_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


@dataclass
class JobSearchCandidate:
    index: int
    title: str
    url: str
    snippet: str


def _strip_tags(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _is_job_like(title: str, url: str, snippet: str) -> bool:
    blob = f"{title} {url} {snippet}".lower()
    if any(d in blob for d in _JOB_DOMAINS):
        return True
    return any(h in blob for h in ("招聘", "实习", "校招", "岗位"))


def _dedupe_by_url(candidates: list[JobSearchCandidate]) -> list[JobSearchCandidate]:
    seen: set[str] = set()
    out: list[JobSearchCandidate] = []
    for item in candidates:
        key = item.url.split("?")[0].rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _search_query(keywords: list[str]) -> str:
    base = " ".join(keywords[:4])
    return f"{base} 招聘 实习"


def _build_queries(keywords: list[str]) -> list[str]:
    primary = _search_query(keywords)
    queries = [primary]
    if keywords:
        queries.append(f"{' '.join(keywords[:2])} 实习 招聘")
        queries.append(f"{keywords[0]} 校招 实习")
    return queries


def _extract_redirect_url(html: str) -> str:
    for pat in (
        r'window\.location\.replace\("([^"]+)"\)',
        r"content=\"0;URL='([^']+)'\"",
    ):
        m = re.search(pat, html)
        if m and m.group(1).startswith("http"):
            return m.group(1)
    return ""


def _resolve_link(client: httpx.Client, href: str, base: str) -> str:
    url = href.replace("&amp;", "&")
    if not url.startswith("http"):
        url = urljoin(base, url)
    try:
        resp = client.get(url, follow_redirects=False)
        location = resp.headers.get("location", "")
        if location.startswith("http"):
            return location
        js_url = _extract_redirect_url(resp.text)
        if js_url:
            return js_url
    except Exception:
        pass
    return url


def _search_so360(client: httpx.Client, query: str, max_results: int) -> list[JobSearchCandidate]:
    html = client.get(f"https://www.so.com/s?q={quote(query)}").text
    out: list[JobSearchCandidate] = []
    for block in re.findall(r'<h3[^>]*class="[^"]*res-title[^"]*"[\s\S]*?</h3>', html):
        link = re.search(
            r'<a[^>]+href="([^"]+)"[^>]*(?:data-mdurl="([^"]*)")?[^>]*>([\s\S]*?)</a>',
            block,
        )
        if not link:
            continue
        href, mdurl, title_html = link.group(1), link.group(2) or "", link.group(3)
        title = _strip_tags(title_html)
        url = mdurl if mdurl.startswith("http") else _resolve_link(client, href, "https://www.so.com")
        pos = html.find(block)
        snippet = ""
        if pos >= 0:
            tail = html[pos : pos + 900]
            snippet_m = re.search(r'<p class="res-desc"[^>]*>([\s\S]*?)</p>', tail)
            if snippet_m:
                snippet = _strip_tags(snippet_m.group(1))
        if title and url.startswith("http") and _is_job_like(title, url, snippet):
            out.append(JobSearchCandidate(index=0, title=title, url=url, snippet=snippet))
        if len(out) >= max_results:
            break
    return out


def _search_sogou(client: httpx.Client, query: str, max_results: int) -> list[JobSearchCandidate]:
    html = client.get(
        f"https://www.sogou.com/web?query={quote(query)}",
        headers={**_HTTP_HEADERS, "Referer": "https://www.sogou.com/"},
    ).text
    out: list[JobSearchCandidate] = []
    for match in re.finditer(r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html):
        title = _strip_tags(match.group(2))
        if not _is_job_like(title, "", ""):
            continue
        url = _resolve_link(client, match.group(1), "https://www.sogou.com")
        if title and url.startswith("http") and _is_job_like(title, url, ""):
            out.append(JobSearchCandidate(index=0, title=title, url=url, snippet=""))
        if len(out) >= max_results:
            break
    return out


def _search_with_providers(query: str, max_results: int) -> list[JobSearchCandidate]:
    timeout = config.JOB_SEARCH_TIMEOUT
    collected: list[JobSearchCandidate] = []

    with httpx.Client(headers=_HTTP_HEADERS, timeout=timeout, follow_redirects=True) as client:
        for provider in (_search_so360, _search_sogou):
            if len(collected) >= max_results:
                break
            try:
                batch = provider(client, query, max_results=max_results)
                collected.extend(batch)
            except Exception:
                continue

    return collected


def search_real_jobs(keywords: list[str], max_results: int | None = None) -> list[JobSearchCandidate]:
    """使用国内可访问的搜索引擎检索公开索引中的招聘页面。"""
    if config.MOCK_MODE:
        return _mock_candidates()

    limit = max_results or config.JOB_SEARCH_MAX_RESULTS
    raw: list[JobSearchCandidate] = []

    for query in _build_queries(keywords):
        if len(raw) >= limit:
            break
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(_search_with_providers, query, limit)
                batch = future.result(timeout=config.JOB_SEARCH_TIMEOUT + 2)
        except FuturesTimeoutError:
            continue
        except Exception:
            continue
        raw.extend(batch)

    deduped = _dedupe_by_url(raw)
    for i, item in enumerate(deduped):
        item.index = i
    return deduped[:limit]


def _mock_candidates() -> list[JobSearchCandidate]:
    """Mock 模式：模拟搜索 API 返回结构（链接为示例招聘站格式）。"""
    samples = [
        (
            "市场运营实习生招聘-某互联网科技",
            "https://www.zhaopin.com/jobdetail/CC000000.htm",
            "负责活动策划、社群运营、数据整理；要求大三及以上，有社团活动经验优先。",
        ),
        (
            "活动运营实习生（校招）-某新媒体公司",
            "https://www.zhipin.com/job_detail/000000.html",
            "协助线上活动执行与用户增长；具备文案与执行力。",
        ),
        (
            "用户运营实习生-某电商平台",
            "https://www.liepin.com/job/000000.shtml",
            "社群维护、活动复盘、竞品收集；欢迎有项目经历的同学。",
        ),
        (
            "内容运营实习生-某教育科技",
            "https://www.51job.com/jobs/000000.html",
            "内容策划与活动支持；要求沟通能力强。",
        ),
    ]
    return [
        JobSearchCandidate(index=i, title=t, url=u, snippet=s)
        for i, (t, u, s) in enumerate(samples)
    ]
