import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import List, Dict
from urllib.parse import quote
from .base import BaseScraper


class PirateBayScraper(BaseScraper):
    """Używa apibay.org JSON API — zero scrapowania HTML, zero blokad Cloudflare."""

    name = "thepiratebay"
    logger = logging.getLogger(__name__)

    API_MIRRORS = [
        "https://apibay.org",
    ]

    TRACKERS = [
        "udp://tracker.openbittorrent.com:6969/announce",
        "udp://tracker.opentrackr.org:1337/announce",
        "udp://open.stealth.si:80/announce",
        "udp://tracker.torrent.eu.org:451/announce",
    ]

    def _build_magnet(self, info_hash: str, name: str) -> str:
        trackers = "&tr=".join(quote(t, safe="") for t in self.TRACKERS)
        return f"magnet:?xt=urn:btih:{info_hash}&dn={quote(name, safe='')}&tr={trackers}"

    def _session(self) -> requests.Session:
        session = requests.Session()
        retries = Retry(total=3, backoff_factor=0.5, status_forcelist=(429, 500, 502, 503, 504))
        session.mount("https://", HTTPAdapter(max_retries=retries))
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        })
        return session

    def search(self, query: str) -> List[Dict]:
        session = self._session()
        last_exc = None

        for base in self.API_MIRRORS:
            try:
                url = f"{base}/q.php?q={quote(query)}&cat=0"
                resp = session.get(url, timeout=10)
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                last_exc = e
                self.logger.warning("apibay %s failed: %s", base, e)
                continue

            if not data or (len(data) == 1 and data[0].get("name") == "No results returned"):
                return []

            results: List[Dict] = []
            for item in data:
                info_hash = item.get("info_hash", "")
                name = item.get("name", "")
                if not info_hash or not name:
                    continue

                size_bytes = int(item.get("size", 0) or 0)

                uploaded_str = None
                raw_ts = item.get("added", "")
                if raw_ts:
                    try:
                        from datetime import datetime, timezone
                        dt = datetime.fromtimestamp(int(raw_ts), tz=timezone.utc)
                        uploaded_str = dt.strftime("%Y-%m-%d %H:%M UTC")
                    except Exception:
                        uploaded_str = str(raw_ts)

                results.append({
                    "title": name,
                    "magnet": self._build_magnet(info_hash, name),
                    "size": self._human_size(size_bytes),
                    "size_bytes": size_bytes,
                    "seeds": int(item.get("seeders", 0) or 0),
                    "leeches": int(item.get("leechers", 0) or 0),
                    "uploaded": uploaded_str,
                })

            self.logger.info("apibay: %d wyników dla '%s'", len(results), query)
            return results

        if last_exc:
            raise last_exc
        return []

    @staticmethod
    def _human_size(b: int) -> str:
        for unit, div in [("TiB", 1024**4), ("GiB", 1024**3), ("MiB", 1024**2), ("KiB", 1024)]:
            if b >= div:
                return f"{b/div:.2f} {unit}"
        return f"{b} B"
