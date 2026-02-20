# Adapted from qBittorrent plugin by LightDestory & BurningMop
import re
import time
from typing import List, Dict
import urllib.request

from .base import BaseScraper

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

_ROW_RE = re.compile(
    r'<tr class=\'t-row\'><td class=\'ttable_col1\'.*?</tr>'
)
_DATA_RE = re.compile(
    r'title="(.+?)".*?href="(.+?)".*?</a>.*?'
    r'href="(magnet:.*?)".*?'
    r'([0-9,.]+ (?:TB|GB|MB|KB)).*?'
    r'<font color=\'green\'><b>([0-9,]+)</b>.*?'
    r'<font color=\'#[0-9a-zA-Z]{6}\'><b>([0-9,]+)</b>'
)


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=_HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=12)
        return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _parse(html: str, base_url: str) -> List[Dict]:
    html = re.sub(r'\s+', ' ', html).strip()
    results = []
    for tr in _ROW_RE.findall(html):
        m = _DATA_RE.search(tr)
        if m:
            results.append({
                "title":    m.group(1),
                "magnet":   m.group(3),
                "size":     m.group(4).replace(",", ""),
                "seeds":    int(m.group(5).replace(",", "")),
                "leeches":  int(m.group(6).replace(",", "")),
                "uploaded": None,
            })
    return results


class GloTorrentsScraper(BaseScraper):
    name = "glotorrents"
    BASE_URL = "https://glodls.to/"

    def search(self, query: str) -> List[Dict]:
        query = query.replace("%20", "+").replace(" ", "+")
        all_results: List[Dict] = []
        page = 0

        while True:
            url = f"{self.BASE_URL}search_results.php?search={query}&cat=0&page={page}"
            html = _fetch(url)
            if not html:
                break
            page_results = _parse(html, self.BASE_URL)
            if not page_results:
                break
            all_results.extend(page_results)
            page += 1
            time.sleep(5)   # oryginalny plugin używał 5s — szanujemy serwer

        return all_results
