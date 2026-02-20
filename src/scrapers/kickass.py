# Adapted from qBittorrent plugin by LightDestory
import re
import time
from typing import List, Dict
import urllib.request

from .base import BaseScraper

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

_ROW_RE = re.compile(r'<tr class="(?:odd|even)">.*?</tr>')
_DATA_RE = re.compile(
    r'torrentname.*?href="(.+?)".*?cellMainLink">(.+?)<.*?nobr.*?>([0-9.,]+ (?:TB|GB|MB|KB)).*?'
    r'green.*?>([0-9,]+).*?red.*?>([0-9,]+)'
)


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=_HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=12)
        return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _get_magnet(detail_url: str) -> str:
    html = _fetch(detail_url)
    m = re.search(r'"(magnet:.*?)"', html)
    return m.group(1) if m else ""


class KickassScraper(BaseScraper):
    name = "kickasstorrents"
    BASE_URL = "https://katcr.to/"

    def search(self, query: str) -> List[Dict]:
        all_results: List[Dict] = []
        page = 0

        while True:
            url = f"{self.BASE_URL}search/{query}//{page}/"
            html = re.sub(r'\s+', ' ', _fetch(url)).strip()
            html = html.replace('<strong class="red">', '').replace('</strong>', '')
            if not html:
                break

            page_results = self._parse(html)
            if not page_results:
                break

            all_results.extend(page_results)
            page += 1

        return all_results

    def _parse(self, html: str) -> List[Dict]:
        results = []
        for tr in _ROW_RE.findall(html):
            m = _DATA_RE.search(tr)
            if not m:
                continue
            detail = f"{self.BASE_URL}{m.group(1)}"
            magnet = _get_magnet(detail)
            time.sleep(1)   # grzeczne opóźnienie jak w oryginale
            results.append({
                "title":   m.group(2),
                "magnet":  magnet,
                "size":    m.group(3).replace(",", ""),
                "seeds":   int(m.group(4).replace(",", "") or 0),
                "leeches": int(m.group(5).replace(",", "") or 0),
                "uploaded": None,
            })
        return results
