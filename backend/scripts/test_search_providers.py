"""Test domestic search providers for job listings."""
import re
from urllib.parse import quote

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

QUERIES = [
    ("bing", "https://cn.bing.com/search?q={q}&setlang=zh-hans"),
    ("bing_site", "https://cn.bing.com/search?q={q}+site%3Azhaopin.com&setlang=zh-hans"),
    ("sogou", "https://www.sogou.com/web?query={q}"),
    ("so360", "https://www.so.com/s?q={q}"),
    ("baidu", "https://www.baidu.com/s?wd={q}"),
]

KEYWORD = quote("市场运营 实习 招聘")


def count_hints(html: str) -> dict[str, int]:
    hints = ["zhaopin.com", "zhipin.com", "51job.com", "liepin.com", "招聘", "实习"]
    return {h: html.lower().count(h.lower()) for h in hints}


def main() -> None:
    for name, tpl in QUERIES:
        url = tpl.format(q=KEYWORD)
        try:
            r = httpx.get(url, headers=UA, timeout=12, follow_redirects=True)
            hints = count_hints(r.text)
            total = sum(hints.values())
            print(f"{name:10} status={r.status_code} len={len(r.text):6} hints={total} {hints}")
        except Exception as exc:
            print(f"{name:10} ERROR {exc}")


if __name__ == "__main__":
    main()
