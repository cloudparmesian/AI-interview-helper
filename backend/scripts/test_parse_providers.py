"""Test parsing job results from domestic search engines."""
import re
from html import unescape
from urllib.parse import parse_qs, unquote, urlparse

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

JOB_DOMAINS = ("zhaopin.com", "zhipin.com", "51job.com", "liepin.com", "lagou.com", "yingjiesheng.com", "jobui.com")


def strip_tags(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text)).strip()


def is_job_url(url: str) -> bool:
    u = url.lower()
    return any(d in u for d in JOB_DOMAINS)


def unwrap_baidu(url: str) -> str:
    if "baidu.com/link" in url:
        parsed = urlparse(url)
        real = parse_qs(parsed.query).get("url", [""])[0]
        if real.startswith("http"):
            return real
    return url


def parse_bing(html: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for block in re.findall(r'<li class="b_algo"[\s\S]*?</li>', html):
        if "b_tpcn" not in block and "b_title" not in block:
            continue
        m = re.search(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if not m:
            continue
        url, title = m.group(1), strip_tags(m.group(2))
        if title and url.startswith("http") and is_job_url(url):
            out.append((title, url))
    return out


def parse_sogou(html: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for block in re.findall(r'<div class="vrwrap[\s\S]*?</div>\s*</div>', html):
        m = re.search(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if m:
            url, title = m.group(1), strip_tags(m.group(2))
            if title and url.startswith("http") and is_job_url(url):
                out.append((title, url))
    if not out:
        for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>([\s\S]*?)</a>', html):
            url, title = m.group(1), strip_tags(m.group(2))
            if title and is_job_url(url) and len(title) > 6:
                out.append((title, url))
    return out


def parse_so360(html: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for block in re.findall(r'<li class="res-list[\s\S]*?</li>', html):
        m = re.search(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if m:
            url, title = m.group(1), strip_tags(m.group(2))
            if title and url.startswith("http") and is_job_url(url):
                out.append((title, url))
    return out


def parse_baidu(html: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for block in re.findall(r'<div class="result[\s\S]*?</div>\s*</div>', html):
        m = re.search(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if m:
            url = unwrap_baidu(m.group(1))
            title = strip_tags(m.group(2))
            if title and url.startswith("http") and is_job_url(url):
                out.append((title, url))
    if not out:
        for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>([\s\S]*?)</a>', html):
            url = unwrap_baidu(m.group(1))
            title = strip_tags(m.group(2))
            if title and is_job_url(url) and len(title) > 6:
                out.append((title, url))
    return out


def fetch(url: str) -> str:
    r = httpx.get(url, headers=UA, timeout=15, follow_redirects=True)
    return r.text


def main() -> None:
    from urllib.parse import quote

    kw = quote("市场运营 实习 招聘")
    tests = [
        ("bing_site", f"https://cn.bing.com/search?q={kw}+site%3Azhaopin.com", parse_bing),
        ("sogou", f"https://www.sogou.com/web?query={kw}", parse_sogou),
        ("so360", f"https://www.so.com/s?q={kw}", parse_so360),
        ("baidu", f"https://www.baidu.com/s?wd={kw}", parse_baidu),
    ]
    for name, url, parser in tests:
        try:
            html = fetch(url)
            items = parser(html)
            print(f"\n{name}: {len(items)} job links")
            for t, u in items[:5]:
                print(f"  - {t[:55]} | {u[:80]}")
        except Exception as exc:
            print(f"\n{name}: ERROR {exc}")


if __name__ == "__main__":
    main()
