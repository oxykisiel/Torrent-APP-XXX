# Adapted from qBittorrent plugin by Ashalda (https://github.com/Ashalda)
import re
from datetime import datetime
from typing import List, Dict
import urllib.request

from .base import BaseScraper

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

_PATTERN = re.compile(
    r'id=(?P<id>[a-f0-9]+)".*?<br>(?P<name>.*?)</A>\s*'
    r'<br>Velkost (?P<size>[^|]+)\| Pridany (?P<date>\d{2}/\d{2}/\d{4})<br>\s*'
    r'Odosielaju : (?P<seeders>\d+)<br>\s*'
    r'Stahuju : (?P<leechers>\d+)',
    re.S
)

_TRACKERS = (
    "tr=https%3A%2F%2Fannounce1.sktorrent.eu%2Ftorrent%2Fannounce.php%3Fpid%3D1968a215113a4d87936336557ba8e800"
    "&tr=udp%3A%2F%2Ftracker.opentrackr.org%3A1337"
    "&tr=udp%3A%2F%2Fipv4announce.sktorrent.eu%3A6969%2Fannounce"
    "&tr=udp%3A%2F%2Ftracker.torrent.eu.org%3A451%2Fannounce"
    "&tr=udp%3A%2F%2Ftracker.dler.org%3A6969%2Fannounce"
    "&tr=udp%3A%2F%2Fopen.stealth.si%3A80%2Fannounce"
    "&tr=udp%3A%2F%2Fopen.demonii.com%3A1337%2Fannounce"
)


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=_HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=12)
        return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""


class SkTorrentScraper(BaseScraper):
    name = "sktorrent"
    BASE_URL = "https://sktorrent.eu"

    def search(self, query: str) -> List[Dict]:
        all_results: List[Dict] = []
        page = 0

        while True:
            url = f"{self.BASE_URL}/torrent/torrents_v2.php?search={query}&category=0&zaner=&jazyk=&active=0&page={page}"
            html = _fetch(url)
            if not html or "Nenasli ste co ste hladali" in html:
                break

            found = False
            for m in _PATTERN.finditer(html):
                tid = m.group("id")
                uploaded = None
                try:
                    dt = datetime.strptime(m.group("date"), "%d/%m/%Y")
                    uploaded = dt.strftime("%Y-%m-%d")
                except Exception:
                    pass

                all_results.append({
                    "title":    m.group("name"),
                    "magnet":   f"magnet:?xt=urn:btih:{tid}&{_TRACKERS}",
                    "size":     m.group("size").strip(),
                    "seeds":    int(m.group("seeders")),
                    "leeches":  int(m.group("leechers")),
                    "uploaded": uploaded,
                })
                found = True

            if not found:
                break
            page += 1

        return all_results
