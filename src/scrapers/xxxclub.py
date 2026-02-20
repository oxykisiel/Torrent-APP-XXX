# Adapted from qBittorrent plugin by BurningMop (MIT License)
import re
import time
from html.parser import HTMLParser
from typing import List, Dict
import urllib.request

from .base import BaseScraper

_BASE_URL = "https://xxxclub.to"
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Referer": _BASE_URL,
}


def _fetch(url: str, referer: str = _BASE_URL) -> str:
    headers = dict(_HEADERS)
    headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=12)
        return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _get_magnet(detail_url: str) -> str:
    html = _fetch(detail_url, referer=detail_url)
    m = re.search(r'href="(magnet:[^"]+)"', html)
    return m.group(1) if m else ""


class _Parser(HTMLParser):
    UL, LI, SPAN, A = "ul", "li", "span", "a"

    def __init__(self):
        super().__init__()
        self.results: List[Dict] = []
        self.row: Dict = {}
        self.column = 0
        self.foundResults = False
        self.foundTable = False
        self.insideRow = False
        self.insideCell = False
        self.insideNameLink = False
        self.foundTableHeading = False
        self.foundRowCatlabe = False

    def handle_starttag(self, tag, attrs):
        params = dict(attrs)
        if "browsetableinside" in params.get("class", ""):
            self.foundResults = True
            return
        if self.foundResults and tag == self.UL:
            self.foundTable = True
            return
        if self.foundTable and tag == self.LI:
            self.insideRow = True
            return
        if self.insideRow and self.foundTableHeading and tag == self.SPAN:
            cls = params.get("class", None)
            if self.foundRowCatlabe:
                self.insideCell = True
                self.column += 1
            if cls == "catlabe":
                self.foundRowCatlabe = True
            return
        if self.insideRow and self.foundTableHeading and self.column == 1 and tag == self.A:
            self.insideNameLink = True
            href = params.get("href", "")
            link = f"{_BASE_URL}{href}"
            self.row["desc_link"] = link
            self.row["_detail_url"] = link   # resolved later
            return

    def handle_data(self, data):
        if self.insideCell and self.foundRowCatlabe:
            if self.column == 1 and self.insideNameLink:
                self.row["title"] = data
            elif self.column == 3:
                self.row["size"] = data.replace(",", "")
            elif self.column == 4:
                self.row["seeds"] = data
            elif self.column == 5:
                self.row["leeches"] = data

    def handle_endtag(self, tag):
        if self.insideCell and self.insideNameLink and tag == self.A:
            self.insideNameLink = False
        if self.insideCell and tag == self.SPAN:
            self.insideCell = False
        if self.insideRow and tag == self.LI:
            if not self.foundTableHeading:
                self.foundTableHeading = True
            else:
                if self.row.get("title"):
                    self.results.append(dict(self.row))
                self.insideRow = False
                self.foundRowCatlabe = False
                self.column = 0
                self.row = {}


_CONTAINER_RE = re.compile(r'<div.*?class=".*?browsetableinside.*?".*?>(?s:.*?)</div>')
_ITEMS_RE      = re.compile(r'<li.*?>(?s:.*?)</li>')
_NEXT_RE       = re.compile(r'<a.*?title="Next Page".*?>(?s:.*?)</a>')


class XXXClubScraper(BaseScraper):
    name = "xxxclub"
    BASE_URL = _BASE_URL

    def search(self, query: str) -> List[Dict]:
        all_results: List[Dict] = []
        page = 1

        while True:
            url = f"{self.BASE_URL}/torrents/search/All/{query}?page={page}&sort=seeders&order=asc"
            html = _fetch(url, referer=url)
            if not html:
                break

            # check if there are any items
            cont = _CONTAINER_RE.search(html)
            if not cont or len(_ITEMS_RE.findall(cont.group())) <= 1:
                break

            parser = _Parser()
            parser.feed(html)

            for row in parser.results:
                detail = row.pop("_detail_url", None)
                magnet = _get_magnet(detail) if detail else ""
                time.sleep(0.5)
                all_results.append({
                    "title":    row.get("title", ""),
                    "magnet":   magnet,
                    "size":     row.get("size", ""),
                    "seeds":    int(row.get("seeds") or 0),
                    "leeches":  int(row.get("leeches") or 0),
                    "uploaded": None,
                })

            if not _NEXT_RE.search(html):
                break
            page += 1

        return all_results
