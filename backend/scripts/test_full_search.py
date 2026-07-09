"""Full pipeline test for domestic job search."""
import re
from html import unescape
from urllib.parse import quote, urljoin

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://www.so.com/",
}

JOB_DOMAINS = ("zhaopin.com", "zhipin.com", "51job.com", "liepin.com", "lagou.com", "yingjiesheng.com", "shixiseng.com", "jobui.com")


def strip_tags(text: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", text)).strip()


def extract_redirect_url(html: str) -> str:
    for pat in (
        r'window\.location\.replace\("([^"]+)"\)',
        r"content=\"0;URL='([^']+)'\"",
        r'URL=([^\'">\s]+)',
    ):
        m = re.search(pat, html)
        if m:
            return m.group(1)
    return ""


def resolve_link(client: httpx.Client, href: str, base: str) -> str:
    url = href.replace("&amp;", "&")
    if not url.startswith("http"):
        url = urljoin(base, url)
    try:
        r = client.get(url, follow_redirects=False)
        loc = r.headers.get("location", "")
        if loc.startswith("http"):
            return loc
        js = extract_redirect_url(r.text)
        if js.startswith("http"):
            return js
    except Exception:
        pass
    return url


def search_so360(client: httpx.Client, query: str) -> list[dict]:
    html = client.get(f"https://www.so.com/s?q={quote(query)}").text
    out = []
    for block in re.findall(r'<h3[^>]*class="[^"]*res-title[^"]*"[\s\S]*?</h3>', html):
        title_m = re.search(r'<a[^>]+href="([^"]+)"[^>]*(?:data-mdurl="([^"]*)")?[^>]*>([\s\S]*?)</a>', block)
        if not title_m:
            continue
        href, mdurl, title_html = title_m.group(1), title_m.group(2) or "", title_m.group(3)
        title = strip_tags(title_html)
        url = mdurl if mdurl.startswith("http") else resolve_link(client, href, "https://www.so.com")
        snippet_m = re.search(r'<p class="res-desc"[^>]*>([\s\S]*?)</p>', html[html.find(block) : html.find(block) + 800] if block in html else block)
        snippet = strip_tags(snippet_m.group(1)) if snippet_m else ""
        if title and url.startswith("http"):
            out.append({"title": title, "url": url, "snippet": snippet})
    return out


def search_sogou(client: httpx.Client, query: str) -> list[dict]:
    html = client.get(f"https://www.sogou.com/web?query={quote(query)}").text
    out = []
    for m in re.finditer(r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', html):
        title = strip_tags(m.group(2))
        if not any(k in title for k in ("招聘", "实习", "校招", "岗位", "直聘", "智联", "前程")):
            continue
        url = resolve_link(client, m.group(1), "https://www.sogou.com")
        if title and url.startswith("http"):
            out.append({"title": title, "url": url, "snippet": ""})
    return out


def main() -> None:
    q = "市场运营 实习 招聘"
    with httpx.Client(headers=UA, timeout=12) as client:
        for name, fn in [("so360", search_so360), ("sogou", search_sogou)]:
            items = fn(client, q)
            job = [i for i in items if any(d in i["url"] for d in JOB_DOMAINS)]
            print(f"\n{name}: total={len(items)} job_domain={len(job)}")
            for i in job[:5]:
                print(f"  {i['title'][:55]}")
                print(f"    {i['url'][:90]}")


if __name__ == "__main__":
    main()
