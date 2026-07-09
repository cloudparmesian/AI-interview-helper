"""Follow sogou/so360 redirect links to final job URLs."""
import re
from html import unescape
from urllib.parse import quote, urljoin

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}
JOB_DOMAINS = ("zhaopin.com", "zhipin.com", "51job.com", "liepin.com", "lagou.com", "yingjiesheng.com", "shixiseng.com")


def strip_tags(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text)).strip()


def resolve_url(client: httpx.Client, base: str, href: str) -> str:
    url = urljoin(base, href.replace("&amp;", "&"))
    try:
        r = client.get(url, follow_redirects=True)
        return str(r.url)
    except Exception:
        return url


def sogou_search(client: httpx.Client, query: str) -> list[tuple[str, str, str]]:
    url = f"https://www.sogou.com/web?query={quote(query)}"
    html = client.get(url).text
    out = []
    for m in re.finditer(r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html):
        title = strip_tags(m.group(2))
        if not any(k in title for k in ("招聘", "实习", "校招", "岗位", "BOSS")):
            continue
        final = resolve_url(client, "https://www.sogou.com", m.group(1))
        out.append((title, final, ""))
    return out


def so360_search(client: httpx.Client, query: str) -> list[tuple[str, str, str]]:
    url = f"https://www.so.com/s?q={quote(query)}"
    html = client.get(url).text
    out = []
    for m in re.finditer(r'<h3[^>]*class="res-title"[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html):
        title = strip_tags(m.group(2))
        if not any(k in title for k in ("招聘", "实习", "校招", "岗位", "BOSS", "直聘", "智联")):
            continue
        final = resolve_url(client, "https://www.so.com", m.group(1))
        out.append((title, final, ""))
    return out


def main() -> None:
    q = "市场运营 实习 招聘"
    with httpx.Client(headers=UA, timeout=12, follow_redirects=True) as client:
        for name, fn in [("sogou", sogou_search), ("so360", so360_search)]:
            items = fn(client, q)
            print(f"\n{name}: {len(items)}")
            for t, u, _ in items[:6]:
                print(f"  {t[:55]}")
                print(f"    -> {u[:100]}")


if __name__ == "__main__":
    main()
