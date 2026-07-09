"""Dump HTML samples around job domain mentions."""
import re
from urllib.parse import quote

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def dump(name: str, url: str, domain: str) -> None:
    html = httpx.get(url, headers=UA, timeout=15, follow_redirects=True).text
    idx = html.lower().find(domain)
    print(f"\n=== {name} idx={idx} len={len(html)} ===")
    if idx >= 0:
        print(html[max(0, idx - 400) : idx + 600])


def main() -> None:
    kw = quote("市场运营 实习 招聘")
    dump("bing_site", f"https://cn.bing.com/search?q={kw}+site%3Azhaopin.com", "zhaopin.com")
    dump("sogou", f"https://www.sogou.com/web?query={kw}", "zhipin.com")
    dump("so360", f"https://www.so.com/s?q={kw}", "zhipin.com")
    dump("baidu", f"https://www.baidu.com/s?wd={kw}", "zhipin.com")


if __name__ == "__main__":
    main()
