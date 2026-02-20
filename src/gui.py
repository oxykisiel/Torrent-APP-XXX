"""
Torrent Aggregator – GUI (PyQt5)
Uruchomienie:  python -m src.gui   (z katalogu projektu)
               lub: python run_gui.py
"""
import re
import sys

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QMessageBox, QLabel, QMenu, QSpinBox, QComboBox,
    QHeaderView,
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QGuiApplication

from .aggregator import aggregate_search
from .scrapers import PirateBayScraper, MyPornClubScraper, BitSearchScraper, BtdigScraper, GloTorrentsScraper, KickassScraper, SkTorrentScraper, XXXClubScraper


# ---------------------------------------------------------------------------
# Worker wątku – wyszukiwanie w tle
# ---------------------------------------------------------------------------

class SearchWorker(QThread):
    results_ready = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, query: str, scrapers, min_seeds: int = 1,
                 max_age_days: int = 0, parent=None):
        super().__init__(parent)
        self.query = query
        self.scrapers = scrapers
        self.min_seeds = min_seeds
        self.max_age_days = max_age_days

    def run(self):
        try:
            results = aggregate_search(
                self.query, self.scrapers,
                min_seeds=self.min_seeds,
                max_age_days=self.max_age_days,
            )
            self.results_ready.emit(results)
        except Exception as e:
            self.error.emit(str(e))
            self.results_ready.emit([])


# ---------------------------------------------------------------------------
# Główne okno
# ---------------------------------------------------------------------------

class MainWindow(QWidget):
    # nazwy bazowe nagłówków (bez markerów sortowania)
    _BASE_HEADERS = ["Tytuł", "Seeds", "Leeches", "Źródło", "Rozmiar"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Torrent Aggregator")
        self.resize(1050, 650)

        self.last_results: list = []
        self.current_page: int = 1
        self.sort_col: int = 1               # domyślnie sortuj po Seeds
        self.sort_order: Qt.SortOrder = Qt.DescendingOrder

        self._build_ui()

    # ------------------------------------------------------------------
    # Budowanie interfejsu
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(6)
        root.setContentsMargins(10, 10, 10, 10)

        # --- pasek wyszukiwania ---
        search_row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Wpisz zapytanie i naciśnij Enter lub Szukaj…")
        self.input.returnPressed.connect(self.on_search)
        search_row.addWidget(self.input)
        self.btn = QPushButton("🔍  Szukaj")
        self.btn.setFixedWidth(130)
        self.btn.clicked.connect(self.on_search)
        search_row.addWidget(self.btn)
        root.addLayout(search_row)

        # --- filtry ---
        filter_row = QHBoxLayout()

        filter_row.addWidget(QLabel("Min seeds:"))
        self.min_seeds_sb = QSpinBox()
        self.min_seeds_sb.setRange(0, 1_000_000)
        self.min_seeds_sb.setValue(1)
        self.min_seeds_sb.setFixedWidth(75)
        filter_row.addWidget(self.min_seeds_sb)

        filter_row.addWidget(QLabel("Max wiek (dni, 0=wszystkie):"))
        self.max_age_sb = QSpinBox()
        self.max_age_sb.setRange(0, 3650)
        self.max_age_sb.setValue(0)
        self.max_age_sb.setFixedWidth(75)
        filter_row.addWidget(self.max_age_sb)

        filter_row.addWidget(QLabel("Źródło:"))
        self.source_cb = QComboBox()
        for src in ("Wszystkie", "The Pirate Bay", "MyPorn Club", "BitSearch", "btdig", "GloTorrents", "KickAss", "SkTorrent", "XXXClub"):
            self.source_cb.addItem(src)
        filter_row.addWidget(self.source_cb)
        filter_row.addStretch()

        self.status_label = QLabel("")
        filter_row.addWidget(self.status_label)
        root.addLayout(filter_row)

        # --- tabela wyników ---
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(self._BASE_HEADERS)
        self.table.setSortingEnabled(False)           # sortujemy ręcznie
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)     # Tytuł – rozciąga się
        for col in (1, 2, 3, 4):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        hdr.setSortIndicatorShown(True)
        hdr.setSortIndicator(self.sort_col, self.sort_order)
        hdr.sectionClicked.connect(self._on_header_clicked)

        self.table.cellDoubleClicked.connect(self._on_double_click)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_context_menu)
        root.addWidget(self.table)

        # --- przyciski akcji + paginacja ---
        bottom_row = QHBoxLayout()

        self.copy_btn = QPushButton("📋  Kopiuj magnet")
        self.open_btn = QPushButton("🧲  Otwórz magnet")
        for b in (self.copy_btn, self.open_btn):
            b.setMinimumHeight(34)
        self.copy_btn.clicked.connect(self.copy_selected)
        self.open_btn.clicked.connect(self.open_selected)
        bottom_row.addWidget(self.copy_btn)
        bottom_row.addWidget(self.open_btn)

        bottom_row.addStretch()

        bottom_row.addWidget(QLabel("Na stronie:"))
        self.per_page_sb = QSpinBox()
        self.per_page_sb.setRange(5, 500)
        self.per_page_sb.setValue(25)
        self.per_page_sb.setFixedWidth(65)
        self.per_page_sb.valueChanged.connect(lambda _: self._refresh_page())
        bottom_row.addWidget(self.per_page_sb)

        self.prev_btn = QPushButton("◀")
        self.page_label = QLabel("Strona 1/1")
        self.page_label.setAlignment(Qt.AlignCenter)
        self.next_btn = QPushButton("▶")
        for b in (self.prev_btn, self.next_btn):
            b.setFixedWidth(36)
            b.setMinimumHeight(34)
        self.prev_btn.clicked.connect(self._on_prev)
        self.next_btn.clicked.connect(self._on_next)
        bottom_row.addWidget(self.prev_btn)
        bottom_row.addWidget(self.page_label)
        bottom_row.addWidget(self.next_btn)

        root.addLayout(bottom_row)

        self._update_sort_markers()

    # ------------------------------------------------------------------
    # Wyszukiwanie
    # ------------------------------------------------------------------

    def on_search(self):
        query = self.input.text().strip()
        if not query:
            QMessageBox.warning(self, "Uwaga", "Wpisz zapytanie")
            return

        self.btn.setEnabled(False)
        self.status_label.setText("Szukam…")
        self.table.setRowCount(0)
        self.last_results = []
        self.current_page = 1

        scrapers = self._build_scrapers()
        self.worker = SearchWorker(
            query, scrapers,
            min_seeds=self.min_seeds_sb.value(),
            max_age_days=self.max_age_sb.value(),
        )
        self.worker.results_ready.connect(self._on_results)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    def _build_scrapers(self):
        src = self.source_cb.currentText()
        if src == "The Pirate Bay":
            return [PirateBayScraper()]
        elif src == "MyPorn Club":
            return [MyPornClubScraper()]
        elif src == "BitSearch":
            return [BitSearchScraper()]
        elif src == "btdig":
            return [BtdigScraper()]
        elif src == "GloTorrents":
            return [GloTorrentsScraper()]
        elif src == "KickAss":
            return [KickassScraper()]
        elif src == "SkTorrent":
            return [SkTorrentScraper()]
        elif src == "XXXClub":
            return [XXXClubScraper()]
        return [PirateBayScraper(), MyPornClubScraper(), BitSearchScraper(), BtdigScraper(), GloTorrentsScraper(), KickassScraper(), SkTorrentScraper(), XXXClubScraper()]

    def _on_results(self, results: list):
        self.btn.setEnabled(True)
        self.last_results = results
        self.current_page = 1
        self.status_label.setText(f"Znaleziono: {len(results)}")
        # posortuj domyślnie po seeds malejąco
        self.sort_col = 1
        self.sort_order = Qt.DescendingOrder
        self.table.horizontalHeader().setSortIndicator(self.sort_col, self.sort_order)
        self._sort_results()
        self._update_sort_markers()
        self._refresh_page()

    def _on_error(self, msg: str):
        self.btn.setEnabled(True)
        self.status_label.setText(f"Błąd: {msg}")
        QMessageBox.warning(self, "Błąd wyszukiwania", msg)

    # ------------------------------------------------------------------
    # Wyświetlanie tabeli
    # ------------------------------------------------------------------

    def _refresh_page(self):
        per = self.per_page_sb.value()
        total = len(self.last_results)
        last_page = max(1, (total + per - 1) // per)
        if self.current_page > last_page:
            self.current_page = last_page

        start = (self.current_page - 1) * per
        items = self.last_results[start: start + per]

        self.table.setRowCount(0)
        for r in items:
            row = self.table.rowCount()
            self.table.insertRow(row)

            # 0: Tytuł
            self.table.setItem(row, 0, QTableWidgetItem(r.get("title") or ""))

            # 1: Seeds
            sv = self._to_int(r.get("seeds"))
            si = QTableWidgetItem(str(sv))
            si.setData(Qt.EditRole, sv)
            self.table.setItem(row, 1, si)

            # 2: Leeches
            lv = self._to_int(r.get("leeches"))
            li = QTableWidgetItem(str(lv))
            li.setData(Qt.EditRole, lv)
            self.table.setItem(row, 2, li)

            # 3: Źródło
            self.table.setItem(row, 3, QTableWidgetItem(r.get("_source") or ""))

            # 4: Rozmiar
            size = r.get("size") or r.get("size_str") or ""
            if not size and r.get("size_bytes"):
                size = str(r["size_bytes"])
            self.table.setItem(row, 4, QTableWidgetItem(size))

        self.page_label.setText(f"Strona {self.current_page}/{last_page}")
        self.prev_btn.setEnabled(self.current_page > 1)
        self.next_btn.setEnabled(self.current_page < last_page)

    # ------------------------------------------------------------------
    # Sortowanie
    # ------------------------------------------------------------------

    def _on_header_clicked(self, col: int):
        if col == self.sort_col:
            self.sort_order = (
                Qt.AscendingOrder if self.sort_order == Qt.DescendingOrder
                else Qt.DescendingOrder
            )
        else:
            self.sort_col = col
            self.sort_order = Qt.DescendingOrder
        self.table.horizontalHeader().setSortIndicator(self.sort_col, self.sort_order)
        self._sort_results()
        self._update_sort_markers()
        self._refresh_page()

    def _sort_results(self):
        rev = self.sort_order == Qt.DescendingOrder

        def key_fn(r):
            col = self.sort_col
            if col == 0:
                return (r.get("title") or "").lower()
            if col == 1:
                return self._to_int(r.get("seeds"))
            if col == 2:
                return self._to_int(r.get("leeches"))
            if col == 3:
                return (r.get("_source") or "").lower()
            if col == 4:
                return r.get("size_bytes") or self._parse_size(r.get("size") or "")
            return 0

        try:
            self.last_results.sort(key=key_fn, reverse=rev)
        except Exception:
            pass

    def _update_sort_markers(self):
        labels = []
        for i, base in enumerate(self._BASE_HEADERS):
            if i == self.sort_col:
                arrow = " ▼" if self.sort_order == Qt.DescendingOrder else " ▲"
                labels.append(base + arrow)
            else:
                labels.append(base)
        self.table.setHorizontalHeaderLabels(labels)

    # ------------------------------------------------------------------
    # Paginacja
    # ------------------------------------------------------------------

    def _on_prev(self):
        if self.current_page > 1:
            self.current_page -= 1
            self._refresh_page()

    def _on_next(self):
        per = self.per_page_sb.value()
        last = max(1, (len(self.last_results) + per - 1) // per)
        if self.current_page < last:
            self.current_page += 1
            self._refresh_page()

    # ------------------------------------------------------------------
    # Magnet – akcje
    # ------------------------------------------------------------------

    def _result_for_row(self, row: int):
        per = self.per_page_sb.value()
        idx = (self.current_page - 1) * per + row
        if 0 <= idx < len(self.last_results):
            return self.last_results[idx]
        return None

    def _selected_magnet(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        r = self._result_for_row(row)
        return r.get("magnet") if r else None

    def copy_selected(self):
        mag = self._selected_magnet()
        if not mag:
            QMessageBox.warning(self, "Uwaga", "Zaznacz wiersz z magnetem")
            return
        QGuiApplication.clipboard().setText(mag)
        self.status_label.setText("Magnet skopiowany ✓")

    def open_selected(self):
        import os
        from .security import validate_magnet
        mag = self._selected_magnet()
        if not mag:
            QMessageBox.warning(self, "Uwaga", "Zaznacz wiersz z magnetem")
            return
        if not validate_magnet(mag):
            QMessageBox.warning(self, "Błąd bezpieczeństwa", "Niepoprawny magnet link — nie otwarto.")
            return
        try:
            os.startfile(mag)
        except Exception as e:
            QMessageBox.warning(self, "Błąd", f"Nie można otworzyć: {e}")

    def _on_double_click(self, row, _col):
        r = self._result_for_row(row)
        if r:
            mag = r.get("magnet")
            if mag:
                QGuiApplication.clipboard().setText(mag)
                self.status_label.setText("Magnet skopiowany ✓")

    def _on_context_menu(self, pos):
        menu = QMenu(self)
        a_copy = menu.addAction("📋  Kopiuj magnet")
        a_open = menu.addAction("🧲  Otwórz magnet")
        action = menu.exec_(self.table.viewport().mapToGlobal(pos))
        if action == a_copy:
            self.copy_selected()
        elif action == a_open:
            self.open_selected()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_int(v) -> int:
        if v is None:
            return 0
        if isinstance(v, (int, float)):
            return int(v)
        s = str(v).strip().replace("\u00A0", "").replace(" ", "").replace(",", "")
        m = re.match(r"^-?\d+", s)
        if m:
            try:
                return int(m.group(0))
            except Exception:
                pass
        digits = "".join(c for c in s if c.isdigit())
        return int(digits) if digits else 0

    @staticmethod
    def _parse_size(s: str) -> int:
        """Zamienia '1.25 GiB' itp. na bajty (do sortowania)."""
        s = s.strip().replace("\u00A0", "").replace(" ", "").replace(",", ".")
        m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KMGT]?i?B)?", s, re.IGNORECASE)
        if not m:
            return 0
        num = float(m.group(1))
        unit = (m.group(2) or "B").lower()
        mults = {"kb": 1024, "kib": 1024, "mb": 1024**2, "mib": 1024**2,
                 "gb": 1024**3, "gib": 1024**3, "tb": 1024**4, "tib": 1024**4}
        return int(num * mults.get(unit, 1))


# ---------------------------------------------------------------------------
# Uruchomienie
# ---------------------------------------------------------------------------

_STYLE = """
QWidget {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0e1a2b,stop:1 #06111f);
    color: #d8e8f8;
    font-family: Segoe UI, Arial, sans-serif;
    font-size: 12px;
}
QLineEdit, QSpinBox, QComboBox {
    background: #0d2035;
    color: #d8e8f8;
    border: 1px solid #1e5080;
    padding: 4px 6px;
    border-radius: 4px;
}
QLineEdit:focus, QSpinBox:focus { border: 1px solid #3a8fd4; }
QPushButton {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #1a4f80,stop:1 #0f3358);
    color: #ffffff;
    border: 1px solid #2060a0;
    padding: 5px 12px;
    border-radius: 5px;
}
QPushButton:hover  { background: #2060a0; }
QPushButton:pressed{ background: #0d2e50; }
QPushButton:disabled { color: #556677; background: #0a1a28; }
QTableWidget {
    background: #060f1a;
    alternate-background-color: #0b1e30;
    gridline-color: #0f3050;
    color: #d8e8f8;
    selection-background-color: #1a5080;
}
QHeaderView::section {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0e3a6e,stop:1 #082544);
    color: #a8d0f0;
    padding: 5px;
    border: 1px solid #0f3050;
    font-weight: bold;
}
QScrollBar:vertical { background: #060f1a; width: 10px; }
QScrollBar::handle:vertical { background: #1e5080; border-radius: 5px; }
QLabel { color: #a8c8e8; }
QMenu { background: #0d2035; color: #d8e8f8; border: 1px solid #1e5080; }
QMenu::item:selected { background: #1a5080; }
QSpinBox::up-button, QSpinBox::down-button { width: 18px; }
"""


def run_app():
    app = QApplication(sys.argv)
    app.setStyleSheet(_STYLE)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    run_app()
