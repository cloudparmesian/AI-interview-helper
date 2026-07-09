"""Find extractable links from sogou/so360 HTML."""
import re
from html import unescape
from urllib.parse import quote, unquote

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def strip_tags(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text)).strip()


def sogou_links(html: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html):
        href, title = m.group(1), strip_tags(m.group(2))
        if title and len(title) > 4:
            out.append((title, href))
    return out


def so360_links(html: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r'<h3[^>]*class="res-title"[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html):
        href, title = m.group(1), strip_tags(m.group(2))
        if title:
            out.append((title, href))
    if not out:
        for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>([\s\S]*?)</a>', html):
            title = strip_tags(m.group(2))
            if any(k in title for k in ("招聘", "实习", "校招", "岗位")) and len(title) > 6:
                out.append((title, m.group(1)))
    return out


def main() -> None:
    kw = quote("市场运营 实习 招聘")
    for name, url, parser in [
        ("sogou", f"https://www.sogou.com/web?query={kw}", sogou_links),
        ("so360", f"https://www.so.com/s?q={kw}", so360_links),
    ]:
        html = httpx.get(url, headers=UA, timeout=15, follow_redirects=True).text
        items = parser(html)
        print(f"\n{name}: {len(items)} links")
        for t, u in items[:8]:
            print(f"  {t[:60]}")
            print(f"    {u[:100]}")


if __name__ == "__main__":
    main()
