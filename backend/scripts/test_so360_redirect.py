"""Inspect so360 redirect behavior."""
import re
from html import unescape
from urllib.parse import quote, urljoin

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def strip_tags(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text)).strip()


def extract_js_redirect(html: str) -> str:
    m = re.search(r'window\.location\.replace\("([^"]+)"\)', html)
    if m:
        return m.group(1)
    m = re.search(r"content=\"0;URL='([^']+)'\"", html)
    if m:
        return m.group(1)
    return ""


def main() -> None:
    q = quote("市场运营 实习 招聘")
    with httpx.Client(headers=UA, timeout=12) as client:
        html = client.get(f"https://www.so.com/s?q={q}").text
        print("res-title count", html.count("res-title"))
        for pat in [
            r'<h3[^>]*class="res-title"[^>]*>\s*<a[^>]+href="([^"]+)"',
            r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"',
            r'class="res-title"[^>]*>\s*<a[^>]+href="([^"]+)"',
        ]:
            ms = re.findall(pat, html)
            print(pat[:40], len(ms))
        m = re.search(r'class="res-title"[\s\S]{0,200}href="([^"]+)"', html)
        if m:
            url = m.group(1).replace("&amp;", "&")
            if not url.startswith("http"):
                url = urljoin("https://www.so.com", url)
            print("first link", url[:120])
            body = client.get(url).text
            print("redirect", extract_js_redirect(body)[:120])
            print("body head", body[:300])


if __name__ == "__main__":
    main()
