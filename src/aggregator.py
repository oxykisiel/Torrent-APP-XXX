import re
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from dateutil import parser as dateparser
from .security import sanitize_result

# Wyciągnięcie info_hash z magnet linka
_INFOHASH_RE = re.compile(r'xt=urn:btih:([A-Za-z0-9]+)', re.IGNORECASE)


def _extract_infohash(magnet: str) -> Optional[str]:
    """Zwraca znormalizowany (lowercase) info_hash lub None."""
    m = _INFOHASH_RE.search(magnet or "")
    return m.group(1).lower() if m else None


def parse_relative_uploaded(text: str):
    if not text:
        return None
    text = text.lower()
    if "ago" in text:
        parts = text.split()
        try:
            num = int(parts[0])
            unit = parts[1]
            if unit.startswith("min"):
                return datetime.utcnow() - timedelta(minutes=num)
            if unit.startswith("hour"):
                return datetime.utcnow() - timedelta(hours=num)
            if unit.startswith("day"):
                return datetime.utcnow() - timedelta(days=num)
        except Exception:
            return None
    try:
        return dateparser.parse(text)
    except Exception:
        return None


def _dedup(results: List[Dict]) -> List[Dict]:
    """
    Deduplikacja po info_hash.
    Dla każdego info_hash zachowuje wynik z największą liczbą seeds,
    przy remisie seeds — z największą liczbą leeches.
    Wyniki bez info_hash (nie powinny istnieć po sanityzacji) są pomijane.
    Pole '_sources' zawiera listę wszystkich źródeł dla danego torrenta.
    """
    best: Dict[str, Dict] = {}  # infohash -> najlepszy wynik

    for r in results:
        ih = _extract_infohash(r.get("magnet", ""))
        if not ih:
            continue

        if ih not in best:
            r["_sources"] = [r.get("_source", "")]
            best[ih] = r
        else:
            prev = best[ih]
            # zbierz wszystkie źródła
            src = r.get("_source", "")
            if src and src not in prev["_sources"]:
                prev["_sources"].append(src)

            # zastąp jeśli lepsze seeds, lub równe seeds ale więcej leeches
            if (r.get("seeds", 0), r.get("leeches", 0)) > (prev.get("seeds", 0), prev.get("leeches", 0)):
                r["_sources"] = prev["_sources"]
                best[ih] = r

    # Ustaw _source jako zsumowaną listę źródeł (czytelne w GUI)
    output = []
    for r in best.values():
        sources = r.pop("_sources", [])
        r["_source"] = ", ".join(s for s in sources if s)
        output.append(r)

    return output


def aggregate_search(query: str, scrapers: List, min_seeds: int = 1, max_age_days: int = 0) -> List[Dict]:
    all_results = []
    cutoff = None if (max_age_days == 0) else (datetime.utcnow() - timedelta(days=max_age_days))

    for s in scrapers:
        try:
            items = s.search(query)
        except Exception:
            items = []

        for it in items:
            clean = sanitize_result(it)
            if clean is None:
                continue

            seeds = clean["seeds"]
            uploaded_raw = it.get("uploaded")
            uploaded_dt = parse_relative_uploaded(uploaded_raw)

            if seeds >= min_seeds:
                if cutoff is None or uploaded_dt is None or uploaded_dt >= cutoff:
                    clean["_source"] = getattr(s, "name", str(s))
                    clean["_uploaded_dt"] = uploaded_dt
                    all_results.append(clean)

    # deduplikacja przed sortowaniem
    all_results = _dedup(all_results)

    # sortuj: seeds malejąco, leeches malejąco przy remisie
    all_results.sort(key=lambda x: (x.get("seeds", 0), x.get("leeches", 0)), reverse=True)
    return all_results


def paginate_results(results: List[Dict], page: int = 1, per_page: int = 25):
    if page < 1:
        page = 1
    total = len(results)
    last_page = max(1, (total + per_page - 1) // per_page)
    start = (page - 1) * per_page
    end = start + per_page
    return results[start:end], last_page
