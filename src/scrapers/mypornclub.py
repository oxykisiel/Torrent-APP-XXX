# Adapted from qBittorrent plugin by BurningMop (MIT License)
import re
import json
import base64
import threading
import urllib.request
from html.parser import HTMLParser
from typing import List, Dict
from datetime import datetime

import requests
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
    """Parser HTML strony myporn.club — przeportowany z pluginu qBittorrent."""

    DIV, A, SPAN, I, B = "div", "a", "span", "i", "b"

    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.results: List[Dict] = []
        self.row: Dict = {}

        self.foundResults = False
        self.insideRow = False
        self.insideTorrentData = False
        self.insideTorrentName = False
        self.insideMetaData = False
        self.insideLabelCell = False
        self.insideSizeCell = False
        self.insideSeedCell = False
        self.insideLeechCell = False
        self.shouldAddBrackets = False
        self.shouldAddName = False
        self.shouldGetDate = False

        self._magnet_re = re.compile(r'href=["\']magnet:.+?["\']')

    # ------------------------------------------------------------------
    # HTML event handlers
    # ------------------------------------------------------------------

    def handle_starttag(self, tag, attrs):
        params = dict(attrs)
        css = params.get("class", "")

        if "torrents_list" in css:
            self.foundResults = True
            return

        if self.foundResults and "torrent_element" in css and tag == self.DIV:
            self.insideRow = True

        if self.insideRow:
            if "torrent_element_text_div" in css and tag == self.DIV:
                self.insideTorrentData = True
            if "torrent_element_info" in css and tag == self.DIV:
                self.insideMetaData = True

        if self.insideTorrentData and "torrent_element_text_span" in css and tag == self.SPAN:
            self.row["name"] = ""
            self.insideTorrentName = True
            self.shouldAddName = True

        if self.insideTorrentName:
            if tag == self.B:
                self.shouldAddBrackets = True
            if tag == self.I:
                self.shouldAddBrackets = False
                self.shouldAddName = False

        if self.insideMetaData and "linkadd" in css and tag == self.A:
            self.shouldGetDate = True

        if (
            self.insideTorrentData
            and tag == self.A
            and "uploader_tel" not in css
        ):
            href = params.get("href", "")
            link = f"{self.base_url}{href}"
            self.row["desc_link"] = link
            page_html = _retrieve_url(link)
            matches = self._magnet_re.finditer(page_html)
            magnet_urls = [m.group() for m in matches]
            if magnet_urls:
                self.row["link"] = magnet_urls[0].replace("'", '"').split('"')[1]

        if self.insideMetaData and "teis" in css:
            self.insideLabelCell = True

    def handle_data(self, data):
        if self.shouldGetDate:
            self.shouldGetDate = False
            self.row["uploaded"] = self._parse_age(data)

        if not self.insideRow:
            return

        if self.insideTorrentData and self.insideTorrentName:
            if self.shouldAddBrackets:
                self.row["name"] = self.row.get("name", "") + f"[{data}]"
                self.shouldAddBrackets = False
                return
            if self.shouldAddName:
                self.row["name"] = (self.row.get("name", "") + f" {data}").strip()
                return

        if self.insideMetaData:
            if self.insideSizeCell:
                self.row["size"] = data.replace(",", ".")
                self.insideSizeCell = False
                self.insideLabelCell = False
            if self.insideSeedCell:
                self.row["seeds"] = data
                self.insideSeedCell = False
                self.insideLabelCell = False
            if self.insideLeechCell:
                self.row["leeches"] = data
                self.insideLeechCell = False
                self.insideLabelCell = False
            if self.insideLabelCell:
                if data == "[size]:":
                    self.insideSizeCell = True
                if data == "[seeders]:":
                    self.insideSeedCell = True
                if data == "[leechers]:":
                    self.insideLeechCell = True

    def handle_endtag(self, tag):
        if not self.insideRow or tag != self.DIV:
            return

        if self.insideTorrentData:
            self.insideTorrentData = False
            self.insideTorrentName = False
            return

        if self.insideMetaData:
            self.insideMetaData = False
            return

        # koniec wiersza — zapisz wynik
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
        self.insideRow = False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_int(v) -> int:
        try:
            return int(v)
        except Exception:
            return 0

    @staticmethod
    def _parse_age(text: str):
        """'2 days ago' -> ISO string daty."""
        parts = text.strip().split()
        if len(parts) == 3 and parts[2] == "ago":
            try:
                n = int(parts[0])
                unit = parts[1]
                secs = {"minutes": 60, "hours": 3600, "days": 86400,
                        "months": 2592000, "years": 31536000}.get(unit, 0)
                ts = datetime.now().timestamp() - n * secs
                return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
            except Exception:
                pass
        return text


class MyPornClubScraper(BaseScraper):
    name = "mypornclub"
    BASE_URL = "https://myporn.club"
    PAGINATION_RE = re.compile(r"<div>Page\s\d\sof\s(\d+)</div>")

    def search(self, query: str) -> List[Dict]:
        query = query.replace("%20", "-").replace(" ", "-")
        results: List[Dict] = []
        lock = threading.Lock()

        def fetch_page(page: int):
            url = f"{self.BASE_URL}/s/{query}/seeders/{page}"
            html = _retrieve_url(url)
            if not html:
                return
            parser = _Parser(self.BASE_URL)
            parser.feed(html)
            parser.close()
            with lock:
                results.extend(parser.results)

        # Pobierz stronę 1 i sprawdź ile jest stron
        url1 = f"{self.BASE_URL}/s/{query}/seeders/1"
        html1 = _retrieve_url(url1)
        if not html1:
            return []

        parser1 = _Parser(self.BASE_URL)
        parser1.feed(html1)
        parser1.close()
        results.extend(parser1.results)

        m = self.PAGINATION_RE.search(html1)
        last_page = int(m.group(1)) if m else 1

        # Pozostałe strony równolegle (max 5 wątków)
        threads = []
        for page in range(2, min(last_page + 1, 6)):
            t = threading.Thread(target=fetch_page, args=(page,), daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join(timeout=30)

        return results
