"""Quick test for Bing CN job search parsing."""
import re
from pathlib import Path
from urllib.parse import quote, unquote

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def parse_bing(html: str) -> list[tuple[str, str, str]]:
    items: list[tuple[str, str, str]] = []
    for block in re.findall(r'<li class="b_algo"[^>]*>([\s\S]*?)</li>', html):
        link = re.search(r'<h2>\s*<a href="([^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if not link:
            link = re.search(r'<a href="(https?://[^"]+)"[^>]*>([\s\S]*?)</a>', block)
        if not link:
            continue
        url = link.group(1)
        if url.startswith("/"):
            continue
        title = re.sub(r"<[^>]+>", "", link.group(2)).strip()
        snippet_m = re.search(r'<p[^>]*>([\s\S]*?)</p>', block)
        snippet = re.sub(r"<[^>]+>", "", snippet_m.group(1)).strip() if snippet_m else ""
        if title and url.startswith("http"):
            items.append((title, url, snippet))
    return items


def main() -> None:
    q = quote("市场运营 实习 招聘")
    url = f"https://cn.bing.com/search?q={q}&setlang=zh-hans"
    r = httpx.get(url, headers=UA, timeout=15, follow_redirects=True)
    html = r.text
    print("status", r.status_code, "len", len(html))
    print("b_algo count", html.count("b_algo"))
    print("li b_algo", html.count('<li class="b_algo"'))
    idx = html.find('<li class="b_algo"')
    if idx >= 0:
        snippet = html[idx : idx + 2500]
        Path("bing_snippet.html").write_text(snippet, encoding="utf-8")
        print("saved bing_snippet.html")
    items = parse_bing(html)
    print("parsed", len(items))
    for t, u, s in items[:8]:
        print("-", t[:50], u[:70], s[:40])
    links = re.findall(r'href="(https?://[^"]+)"', html)
    job = [u for u in links if any(x in u for x in ("zhaopin", "zhipin", "51job", "liepin"))]
    print("job links in raw html", len(job))
    for u in job[:5]:
        print(" ", u[:90])


if __name__ == "__main__":
    main()
