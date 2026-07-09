import re
from urllib.parse import quote

import httpx

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0", "Accept-Language": "zh-CN,zh;q=0.9"}
q = quote("市场运营 实习 招聘")
html = httpx.get(f"https://www.so.com/s?q={q}", headers=UA, timeout=15).text
idx = html.find("res-title")
print(html[idx:idx+800])
print("---")
for m in re.finditer(r'res-title[\s\S]{0,300}?href="([^"]+)"', html):
    print(m.group(1)[:120])
