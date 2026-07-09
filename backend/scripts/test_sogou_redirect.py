"""Inspect sogou redirect behavior."""
from urllib.parse import quote, urljoin

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.sogou.com/",
}


def main() -> None:
    q = quote("市场运营 实习 招聘")
    with httpx.Client(headers=UA, timeout=12) as client:
        html = client.get(f"https://www.sogou.com/web?query={q}").text
        import re

        m = re.search(r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"', html)
        href = m.group(1)
        url = urljoin("https://www.sogou.com", href)
        print("href", url[:120])
        r = client.get(url, follow_redirects=False)
        print("status", r.status_code)
        print("location", r.headers.get("location", "")[:120])
        print("body head", r.text[:500])
        r2 = client.get(url, follow_redirects=True)
        print("final", str(r2.url)[:120])


if __name__ == "__main__":
    main()
