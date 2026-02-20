import logging
import re
import time
from typing import List, Dict, Optional
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from .base import BaseScraper

logger = logging.getLogger(__name__)

_TRACKERS = [
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
]

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

_MIRRORS = [
    "https://www.1337x.to",
    "https://1337x.to",
    "https://1337x.st",
    "https://x1337x.ws",
    "https://x1337x.eu",
]


def _build_magnet(info_hash: str, name: str) -> str:
    trackers = "&tr=".join(quote(t, safe="") for t in _TRACKERS)
    return f"magnet:?xt=urn:btih:{info_hash}&dn={quote(name, safe='')}&tr={trackers}"


def _get_magnet(session: requests.Session, base: str, path: str) -> Optional[str]:
    try:
        resp = session.get(f"{base}{path}", headers=_HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        a = soup.find("a", href=re.compile(r"^magnet:"))
        if a:
            return a["href"]
        # fallback: szukaj info_hash w stronie
        m = re.search(r"urn:btih:([a-fA-F0-9]{40})", resp.text)
        if m:
            title = soup.find("title")
            name = title.get_text(strip=True) if title else path
            return _build_magnet(m.group(1), name)
    except Exception as e:
        logger.debug("1337x magnet fetch failed for %s%s: %s", base, path, e)
    return None


class X1337Scraper(BaseScraper):
    name = "1337x"

    def search(self, query: str) -> List[Dict]:
        session = requests.Session()
        last_exc = None

        for base in _MIRRORS:
            try:
                results = self._search_mirror(session, base, query)
                if results is not None:
                    logger.info("1337x: %d wyników z %s", len(results), base)
                    return results
            except Exception as e:
                last_exc = e
                logger.warning("1337x mirror %s failed: %s", base, e)
                time.sleep(0.3)

        if last_exc:
            raise last_exc
        return []

    def _search_mirror(self, session, base, query) -> Optional[List[Dict]]:
        url = f"{base}/search/{quote(query, safe='')}/1/"
        try:
            resp = session.get(url, headers=_HEADERS, timeout=10)
            resp.raise_for_status()
        except Exception as e:
            logger.warning("1337x GET %s failed: %s", url, e)
            return None

        soup = BeautifulSoup(resp.text, "html.parser")
        table = soup.find("table", class_=re.compile(r"table-list"))
        if not table:
            return None

        results: List[Dict] = []
        seen: set = set()

        for tr in table.find_all("tr"):
            name_links = tr.select("td.name a")
            if len(name_links) < 2:
                continue
            title_a = name_links[1]
            title = title_a.get_text(strip=True)
            path = title_a.get("href", "")
            if not path or path in seen:
                continue
            seen.add(path)

            seeds, leeches = 0, 0
            seed_td = tr.select_one("td.seeds")
            leech_td = tr.select_one("td.leeches")
            if seed_td:
                m = re.search(r"(\d[\d,]*)", seed_td.get_text())
                if m:
                    seeds = int(m.group(1).replace(",", ""))
            if leech_td:
                m = re.search(r"(\d[\d,]*)", leech_td.get_text())
                if m:
                    leeches = int(m.group(1).replace(",", ""))

            size_str = ""
            size_td = tr.select_one("td.size")
            if size_td:
                for s in size_td.select("span"):
                    s.decompose()
                size_str = size_td.get_text(strip=True)

            # Pobierz magnet tylko dla wyników z seeds > 0
            magnet = None
            if seeds > 0 or len(results) < 3:
                magnet = _get_magnet(session, base, path)
                time.sleep(0.2)

            results.append({
                "title": title,
                "magnet": magnet,
                "size": size_str,
                "seeds": seeds,
                "leeches": leeches,
                "uploaded": None,
            })

            if len(results) >= 25:
                break

        return results if results else None
