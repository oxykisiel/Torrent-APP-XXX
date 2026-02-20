import re
import time
import requests
from bs4 import BeautifulSoup
from typing import List, Dict
from urllib.parse import quote
from .base import BaseScraper

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_MIRRORS = [
    "https://torrentgalaxy.to",
    "https://torrentgalaxy.mx",
    "https://tgx.rs",
]


def _extract_int(text: str) -> int:
    m = re.search(r"(\d[\d,]*)", text or "")
    return int(m.group(1).replace(",", "")) if m else 0


class TorrentGalaxyScraper(BaseScraper):
    name = "torrentgalaxy"

    def search(self, query: str) -> List[Dict]:
        last_exc = None
        for base in _MIRRORS:
            try:
                results = self._search_mirror(base, query)
                if results is not None:
                    return results
            except Exception as e:
                last_exc = e
                time.sleep(0.3)
        if last_exc:
            raise last_exc
        return []

    def _search_mirror(self, base: str, query: str) -> List[Dict]:
        url = f"{base}/torrents.php?search={quote(query)}"
        resp = requests.get(url, headers=_HEADERS, timeout=12)
        resp.raise_for_status()

        # Sprawdź czy strona nie zwróciła blokady / captchy
        if len(resp.text) < 500:
            return None

        soup = BeautifulSoup(resp.text, "html.parser")

        # TorrentGalaxy używa divów, nie tabeli <tr>
        rows = soup.find_all("div", class_=re.compile(r"tgxtablerow"))

        # Fallback: jeśli z jakiegoś powodu układ się zmienił — spróbuj <tr>
        if not rows:
            rows = [tr for tr in soup.find_all("tr")
                    if tr.find("a", href=re.compile(r"^magnet:"))]

        results: List[Dict] = []
        for row in rows:
            # --- tytuł ---
            title = ""
            name_div = row.find("div", class_="t_name")
            if name_div:
                title_a = name_div.find("a", href=re.compile(r"/torrent/"))
                if title_a:
                    # tekst może być w <b> wewnątrz <a>
                    b = title_a.find("b")
                    title = b.get_text(strip=True) if b else title_a.get_text(strip=True)
            if not title:
                # ogólny fallback
                a = row.find("a", href=re.compile(r"/torrent/"))
                if a:
                    title = a.get_text(strip=True)

            # --- magnet ---
            mag_a = row.find("a", href=re.compile(r"^magnet:"))
            magnet = mag_a["href"] if mag_a else None

            if not title and not magnet:
                continue

            # --- seeds / leeches z dedykowanych kolumn ---
            seed_div  = row.find("div", class_="t_seed")
            leech_div = row.find("div", class_="t_leech")
            seeds   = _extract_int(seed_div.get_text())  if seed_div  else 0
            leeches = _extract_int(leech_div.get_text()) if leech_div else 0

            # --- rozmiar ---
            size_div = row.find("div", class_="t_size")
            size = size_div.get_text(strip=True) if size_div else ""

            # --- data dodania ---
            date_div = row.find("div", class_="t_upload_date") or \
                       row.find("div", class_="t_age")
            uploaded = date_div.get_text(strip=True) if date_div else None

            results.append({
                "title": title,
                "magnet": magnet,
                "size": size,
                "seeds": seeds,
                "leeches": leeches,
                "uploaded": uploaded,
            })

        return results if results else None
