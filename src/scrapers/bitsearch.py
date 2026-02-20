# Adapted from qBittorrent plugin by BurningMop (MIT License)
import math
import re
import time
from datetime import datetime
from html.parser import HTMLParser
from typing import List, Dict
import urllib.request

from .base import BaseScraper

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _retrieve_url(url: str) -> str:
    req = urllib.request.Request(url, headers=_HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=12)
        return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


class _Parser(HTMLParser):

    MAIN, DIV, SPAN, A = "main", "div", "span", "a"

    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.results: List[Dict] = []
        self.row: Dict = {}

        self.column = 0
        self.metadata = 0

        self.insideMain = False
        self.insideSearchResultList = False
        self.insideSearchResultItemContainer = False
        self.insideSearchResultItem = False
        self.insideTorrentInfo = False
        self.insideName = False
        self.insideStats = False
        self.insideSwarm = False
        self.insideDownload = False
        self.insideMobileDownload = False
        self.shouldGetName = False
        self.shouldGetData = False

    def handle_starttag(self, tag, attrs):
        params = dict(attrs)
        css = params.get("class", "")

        if tag == self.MAIN and "mx-auto" in css:
            self.insideMain = True
            return

        if self.insideMain and tag == self.DIV and "space-y-4" in css:
            self.insideSearchResultList = True
            return

        if self.insideSearchResultList and tag == self.DIV and "bg-white" in css:
            self.insideSearchResultItemContainer = True
            return

        if self.insideSearchResultItemContainer and tag == self.DIV and "items-start" in css:
            self.insideSearchResultItem = True
            return

        if self.insideSearchResultItem and tag == self.DIV and "flex-1" in css:
            self.insideTorrentInfo = True
            return

        if self.insideSearchResultItem and tag == self.DIV and "items-center" in css:
            if self.metadata == 0:
                self.insideName = True
                self.metadata = 1
            elif self.metadata == 1:
                self.insideName = False
                self.insideStats = True
                self.column = 0
                self.metadata = 2
            elif self.metadata == 2:
                self.insideStats = False
                self.insideSwarm = True
                self.column = 0
                self.metadata = 3
            return

        if self.insideName and tag == self.A:
            self.shouldGetName = True
            href = params.get("href", "")
            self.row["desc_link"] = f"{self.base_url}{href}"
            return

        if self.insideStats and tag == self.SPAN and not css:
            self.column += 1
            self.shouldGetData = True
            return

        if self.insideSwarm and tag == self.SPAN and "font-medium" in css:
            self.column += 1
            self.shouldGetData = True
            return

        if self.insideSearchResultItem and tag == self.DIV and "space-y-2" in css:
            self.insideDownload = True
            return

        if self.insideSearchResultItemContainer and tag == self.DIV and "sm:hidden" in css:
            self.insideMobileDownload = True
            return

        if self.insideDownload and tag == self.A:
            href = params.get("href", "")
            if href.startswith("magnet"):
                self.row["link"] = href

    def handle_data(self, data):
        if self.shouldGetName:
            self.row["name"] = data.strip()
            self.shouldGetName = False
            return

        if self.insideStats and self.shouldGetData:
            if self.column == 2:
                self.row["size"] = data.replace(" ", "")
                self.shouldGetData = False
            elif self.column == 3:
                try:
                    ts = datetime.strptime(data.strip(), "%m/%d/%Y").timestamp()
                    self.row["uploaded"] = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
                except Exception:
                    self.row["uploaded"] = data.strip()
                self.shouldGetData = False
            return

        if self.insideSwarm and self.shouldGetData:
            if self.column == 1:
                self.row["seeds"] = data
                self.shouldGetData = False
            elif self.column == 2:
                self.row["leeches"] = data
                self.shouldGetData = False

    def handle_endtag(self, tag):
        if self.insideSwarm and tag == self.DIV:
            self.insideSwarm = False
            self.column = 0
            self.metadata = 0
            return

        if self.insideTorrentInfo and tag == self.DIV and not any(
            [self.insideName, self.insideStats, self.insideSwarm]
        ):
            self.insideTorrentInfo = False
            return

        if self.insideDownload and tag == self.DIV:
            self.insideDownload = False
            return

        if self.insideMobileDownload and tag == self.DIV:
            self.insideMobileDownload = False
            return

        if (tag == self.DIV
                and not self.insideDownload
                and not self.insideTorrentInfo
                and not self.insideMobileDownload
                and self.insideSearchResultItem):
            self.insideSearchResultItem = False
            return

        if tag == self.DIV and not self.insideSearchResultItem and self.insideSearchResultItemContainer:
            self.insideSearchResultItemContainer = False
            # zapisz wynik
            if self.row.get("name") or self.row.get("link"):
                self.results.append({
                    "title":    self.row.get("name", ""),
                    "magnet":   self.row.get("link"),
                    "size":     self.row.get("size", ""),
                    "seeds":    self._to_int(self.row.get("seeds", 0)),
                    "leeches":  self._to_int(self.row.get("leeches", 0)),
                    "uploaded": self.row.get("uploaded"),
                })
            self.row = {}
            self.column = 0
            self.metadata = 0
            return

        if tag == self.DIV and not self.insideSearchResultItem and self.insideSearchResultList:
            self.insideSearchResultList = False
            return

        if tag == self.MAIN and self.insideMain:
            self.insideMain = False

    @staticmethod
    def _to_int(v) -> int:
        try:
            return int(str(v).replace(",", "").strip())
        except Exception:
            return 0


class BitSearchScraper(BaseScraper):
    name = "bitsearch"
    BASE_URL = "https://bitsearch.to"
    RESULTS_RE = re.compile(r"Found\s+<span.+?>(\d+)<\/span>")

    def search(self, query: str) -> List[Dict]:
        query = query.replace("%20", "+").replace(" ", "+")
        all_results: List[Dict] = []

        page = 1
        url = f"{self.BASE_URL}/search?q={query}&page={page}"
        html = _retrieve_url(url)
        if not html:
            return []

        # Oblicz liczbę stron
        m = self.RESULTS_RE.search(html)
        if m:
            total = int(m.group(1))
            pages = min(math.ceil(total / 20), 10)
        else:
            pages = 0

        if pages == 0:
            return []

        parser = _Parser(self.BASE_URL)
        parser.feed(html)
        all_results.extend(parser.results)

        for page in range(2, pages + 1):
            url = f"{self.BASE_URL}/search?q={query}&page={page}"
            html = _retrieve_url(url)
            if html:
                p = _Parser(self.BASE_URL)
                p.feed(html)
                all_results.extend(p.results)
            time.sleep(0.75)

        return all_results
