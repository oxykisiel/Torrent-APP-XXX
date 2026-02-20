# Torrent Aggregator

Desktopowa aplikacja GUI (PyQt5) do przeszukiwania wielu indeksów torrentów jednocześnie. Wyniki są agregowane, filtrowane i sortowane w jednym miejscu.

---

## Wymagania

- Python 3.8+
- pip

---

## Instalacja

### 1. Sklonuj lub wypakuj projekt

```
torrent_app/
├── run_gui.py
├── requirements.txt
├── README.md
└── src/
    ├── gui.py
    ├── aggregator.py
    └── scrapers/
        ├── piratebay.py
        ├── mypornclub.py
        ├── bitsearch.py
        ├── btdig.py
        ├── glotorrents.py
        ├── kickass.py
        ├── sktorrent.py
        └── xxxclub.py
```

### 2. Utwórz i aktywuj virtualenv

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\activate
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Zainstaluj zależności

```bash
pip install -r requirements.txt
```

---

## Uruchomienie

```bash
python run_gui.py
```

---

## Źródła (scrapery)

| Nazwa | URL | Magnet | Seeds/Leeches | Szybkość | Uwagi |
|---|---|---|---|---|---|
| **The Pirate Bay** | apibay.org | ✅ z info_hash | ✅ | ⚡ błyskawiczny | oficjalne JSON API |
| **MyPorn Club** | myporn.club | ✅ z podstrony | ✅ | 🐢 wolny | wymaga wejścia na podstrony |
| **BitSearch** | bitsearch.to | ✅ bezpośrednio | ✅ | 🚀 szybki | maks. 10 stron |
| **btdig** | btdig.com | ✅ bezpośrednio | ❌ (zawsze 0) | 🚶 1s/strona | DHT search engine |
| **GloTorrents** | glodls.to | ✅ bezpośrednio | ✅ | 🐢 5s/strona | opóźnienie anti-ban |
| **KickAss** | katcr.to | ✅ z podstrony | ✅ | 🐢 wolny | 1s opóźnienie na rekord |
| **SkTorrent** | sktorrent.eu | ✅ z info_hash | ✅ | 🚀 szybki | słowacki serwis |
| **XXXClub** | xxxclub.to | ✅ z podstrony | ✅ | 🐢 wolny | 0.5s opóźnienie na rekord |

> **Uwaga:** btdig nie publikuje danych o seeds/leeches — wyniki zawsze mają wartość 0. Przy domyślnym filtrze `Min seeds: 1` wyniki z btdig będą ukryte. Ustaw filtr na `0` jeśli chcesz je widzieć.

---

## Interfejs

### Pasek wyszukiwania
Wpisz frazę i naciśnij **Enter** lub kliknij **Szukaj**.

### Filtry
| Filtr | Opis | Domyślnie |
|---|---|---|
| **Min seeds** | Minimalna liczba seedów | 1 |
| **Max age (dni)** | Maksymalny wiek torrenta w dniach (`0` = wszystkie) | 0 |
| **Źródło** | Wybór konkretnego źródła lub `Wszystkie` | Wszystkie |

### Tabela wyników
Kolumny: **Title**, **Seeds**, **Leeches**, **Source**, **Size**

- Kliknij nagłówek kolumny aby posortować (▼ malejąco, ▲ rosnąco)
- Domyślne sortowanie: Seeds malejąco

### Akcje na wynikach
| Akcja | Opis |
|---|---|
| Dwuklik na wierszu | Kopiuje magnet link do schowka |
| Przycisk **Kopiuj magnet** | Kopiuje magnet wybranego wiersza |
| Przycisk **Otwórz magnet** | Otwiera magnet w domyślnym kliencie torrent |
| Prawy przycisk myszy | Menu kontekstowe (kopiuj / otwórz) |

### Paginacja
Ustaw liczbę wyników na stronę w polu **Per page** i nawiguj przyciskami **Poprzednia** / **Następna**.

---

## Dodawanie nowych scraperów

1. Utwórz plik `src/scrapers/nazwa.py` dziedziczący po `BaseScraper`:

```python
from .base import BaseScraper
from typing import List, Dict

class MojScraper(BaseScraper):
    name = "moj_scraper"

    def search(self, query: str) -> List[Dict]:
        # zwróć listę słowników:
        return [{
            "title":    "Nazwa torrenta",
            "magnet":   "magnet:?xt=urn:btih:...",
            "size":     "1.5 GiB",
            "seeds":    42,
            "leeches":  10,
            "uploaded": "2024-01-15",  # opcjonalne
        }]
```

2. Dodaj import do `src/scrapers/__init__.py`

3. Dodaj do listy w `gui.py`:
   - import na górze
   - nową pozycję w `QComboBox` w `__init__`
   - nowy `elif` w metodzie `_build_scrapers`

---

## Struktura projektu

```
torrent_app/
├── run_gui.py              # entry point — uruchamia GUI
├── requirements.txt        # zależności pip
├── README.md
└── src/
    ├── __init__.py
    ├── gui.py              # PyQt5 — MainWindow, SearchWorker (QThread)
    ├── aggregator.py       # aggregate_search(), paginate_results()
    └── scrapers/
        ├── __init__.py
        ├── base.py         # BaseScraper — interfejs
        ├── piratebay.py    # apibay.org JSON API
        ├── mypornclub.py   # HTML parser
        ├── bitsearch.py    # HTML parser (HTMLParser)
        ├── btdig.py        # regex parser
        ├── glotorrents.py  # regex parser
        ├── kickass.py      # regex + podstrony
        ├── sktorrent.py    # regex, magnet z info_hash
        └── xxxclub.py      # HTMLParser + podstrony
```

---

## Zależności (`requirements.txt`)

```
requests
beautifulsoup4
python-dateutil
PyQt5
pytest
```

---

## Uwagi prawne

Projekt jest narzędziem technicznym. Użytkownik ponosi pełną odpowiedzialność za to, do jakich treści go używa. Upewnij się, że korzystasz wyłącznie z legalnych treści zgodnie z obowiązującym prawem lokalnym.

