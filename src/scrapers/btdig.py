# Adapted from qBittorrent plugin (public domain / Unlicense)
import re
import math
import time
import gzip
from io import BytesIO
from typing import List, Dict
import urllib.request

from .base import BaseScraper

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
}


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            if resp.info().get("Content-Encoding") == "gzip":
                return gzip.GzipFile(fileobj=BytesIO(resp.read())).read().decode("utf-8", errors="ignore")
            return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _parse_page(html: str) -> List[Dict]:
    results = []
    for block in re.finditer(r'<div class="one_result".*?(?=<div class="one_result"|$)', html, re.DOTALL):
        b = block.group(0)
        mag   = re.search(r'<a href="(magnet:\?xt=urn:btih:[^"]+)"', b)
        name  = re.search(r'<div class="torrent_name".*?><a.*?>(.*?)</a>', b, re.DOTALL)
        size  = re.search(r'<span class="torrent_size"[^>]*>(.*?)</span>', b)
        dlink = re.search(r'<div class="torrent_name".*?><a href="([^"]+)"', b, re.DOTALL)
        if mag and name and size and dlink:
            results.append({
                "title":   re.sub(r"<.*?>", "", name.group(1)).strip(),
                "magnet":  mag.group(1),
                "size":    size.group(1).strip().replace("&nbsp;", " "),
                "seeds":   0,   # btdig nie podaje seeds
                "leeches": 0,
                "uploaded": None,
            })
    return results


class BtdigScraper(BaseScraper):
    name = "btdig"
    BASE_URL = "https://www.btdig.com"
    TOTAL_RE = re.compile(r'<span style="color:rgb\(100, 100, 100\)[^>]*>(\d+) results found')

    def search(self, query: str) -> List[Dict]:
        q = query.replace(" ", "+")
        all_results: List[Dict] = []

        url = f"{self.BASE_URL}/search?q={q}&order=0"
        html = _fetch(url)
        if not html:
            return []

        m = self.TOTAL_RE.search(html)
        total_pages = math.ceil(int(m.group(1)) / 10) if m else 1
        total_pages = min(total_pages, 10)  # max 10 stron

        all_results.extend(_parse_page(html))

        for page in range(1, total_pages):
            time.sleep(1)
            html = _fetch(f"{self.BASE_URL}/search?q={q}&p={page}&order=0")
            if html:
                all_results.extend(_parse_page(html))

        return all_results
