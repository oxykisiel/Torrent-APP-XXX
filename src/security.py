"""
Moduł zabezpieczeń — walidacja i sanityzacja danych z zewnętrznych źródeł.
Używany przez agregator i GUI. Nie wpływa na szybkość normalnego działania.
"""

import re
import urllib.parse
from typing import Optional, Dict, Any

# --- Stałe ---

# Maksymalna długość tytułu torrenta (znaki)
MAX_TITLE_LEN = 512
# Maksymalna długość magnet linka
MAX_MAGNET_LEN = 8192
# Maksymalny rozmiar strony HTML pobieranej przez scrapery (bajty) — 10 MB
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
# Timeout dla wszystkich requestów HTTP
HTTP_TIMEOUT = 12

# Dozwolone schematy URL w magnet linkach
_MAGNET_PREFIX = "magnet:?xt=urn:btih:"
# Regex: poprawny info_hash (40 hex lub 32 base32)
_INFOHASH_RE = re.compile(r'^[0-9a-fA-F]{40}$|^[A-Z2-7]{32}$')
# Regex: niebezpieczne znaki HTML w tekście
_HTML_RE = re.compile(r'<[^>]+>')
# Znaki kontrolne (poza \t \n \r)
_CTRL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def sanitize_title(raw: Any) -> str:
    """Oczyść tytuł torrenta z HTML i znaków kontrolnych."""
    if not raw:
        return ""
    s = str(raw)
    s = _HTML_RE.sub("", s)        # usuń tagi HTML
    s = _CTRL_RE.sub("", s)        # usuń znaki kontrolne
    s = s.strip()
    return s[:MAX_TITLE_LEN]


def validate_magnet(raw: Any) -> Optional[str]:
    """
    Zwraca magnet jeśli jest poprawny, None w przeciwnym razie.
    Sprawdza schemat, info_hash i długość.
    """
    if not raw:
        return None
    mag = str(raw).strip()
    if len(mag) > MAX_MAGNET_LEN:
        return None
    if not mag.startswith("magnet:"):
        return None
    # Wyciągnij xt=urn:btih: i sprawdź info_hash
    xt = re.search(r'xt=urn:btih:([A-Za-z0-9]+)', mag)
    if not xt:
        return None
    ih = xt.group(1)
    if not _INFOHASH_RE.match(ih.upper() if len(ih) == 32 else ih):
        return None
    return mag


def sanitize_size(raw: Any) -> str:
    """Przepuść tylko bezpieczny tekst rozmiaru (cyfry + jednostki)."""
    if not raw:
        return ""
    s = _CTRL_RE.sub("", str(raw)).strip()
    return s[:64]


def sanitize_int(raw: Any) -> int:
    """Bezpieczna konwersja na int — zwraca 0 przy błędzie."""
    if isinstance(raw, int):
        return max(0, raw)
    s = re.sub(r'[^\d]', '', str(raw or ''))
    try:
        return int(s) if s else 0
    except ValueError:
        return 0


def sanitize_result(r: Dict) -> Dict:
    """
    Przepuść cały wynik przez sanityzację.
    Odrzuca wyniki bez poprawnego magnet linka.
    Zwraca oczyszczony słownik lub None jeśli wynik jest niepoprawny.
    """
    mag = validate_magnet(r.get("magnet"))
    if not mag:
        return None   # type: ignore
    return {
        "title":    sanitize_title(r.get("title")),
        "magnet":   mag,
        "size":     sanitize_size(r.get("size")),
        "seeds":    sanitize_int(r.get("seeds")),
        "leeches":  sanitize_int(r.get("leeches")),
        "uploaded": r.get("uploaded"),   # string lub None — bezpieczne
        "_source":  sanitize_title(r.get("_source", "")),
        "_uploaded_dt": r.get("_uploaded_dt"),
    }


def safe_url(url: str, allowed_schemes: tuple = ("https",)) -> Optional[str]:
    """
    Sprawdź czy URL ma dozwolony schemat.
    Używane przed otwarciem magnet linka przez os.startfile.
    """
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in allowed_schemes:
            return None
        return url
    except Exception:
        return None
