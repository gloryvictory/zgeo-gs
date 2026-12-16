"""Вкладка «Шрифты»: список шрифтов GeoServer и быстрый поиск."""

from __future__ import annotations

from typing import List, Optional, Sequence

from qgis.PyQt.QtCore import QTimer, Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

MUTED_COLOR = "#888888"


class FontsTab(QWidget):
    """Вкладка со списком шрифтов, доступных в GeoServer."""

    refresh_requested = pyqtSignal()

    COLUMNS = (("Шрифт", 360),)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._fonts: List[str] = []
        self._loading = False
        self._message = ""
        self._message_color = ""
        self._build_ui()

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(6)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Быстрый поиск по шрифтам…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setToolTip(
            "Скрыть шрифты, названия которых не содержат введённый текст"
        )
        self.search_edit.textChanged.connect(self._on_search_changed)
        top.addWidget(self.search_edit, 1)

        self.refresh_button = QPushButton("Обновить", self)
        self.refresh_button.setToolTip(
            "Повторно запросить список шрифтов у GeoServer"
        )
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        top.addWidget(self.refresh_button)

        layout.addLayout(top)

        self.table = QTableWidget(0, len(self.COLUMNS), self)
        self.table.setHorizontalHeaderLabels(
            [title for title, _ in self.COLUMNS]
        )
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        header.sortIndicatorChanged.connect(self._on_sort_changed)
        for index, (_, width) in enumerate(self.COLUMNS):
            self.table.setColumnWidth(index, width)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setSortingEnabled(True)
        self.table.setWordWrap(False)
        layout.addWidget(self.table, 1)

        self.status_label = QLabel("Шрифты не загружены.", self)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    # --------------------------------------------------------------- данные

    def has_data(self) -> bool:
        return bool(self._fonts)

    def clear(self) -> None:
        """Очистить таблицу и состояние поиска."""

        self._fonts = []
        self._message = ""
        self._message_color = ""
        self._loading = False
        self.search_edit.clear()
        self.table.setSortingEnabled(False)
        self.table.clearContents()
        self.table.setRowCount(0)
        self.table.setSortingEnabled(True)
        self.refresh_button.setEnabled(True)
        self._update_status()

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        self.refresh_button.setEnabled(not loading)
        self._update_status()

    def set_fonts(self, fonts: Sequence[str]) -> None:
        """Заполнить таблицу названиями шрифтов."""

        self._fonts = [str(font) for font in fonts]
        self._message = ""
        self._message_color = ""

        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._fonts))
        for row, font in enumerate(self._fonts):
            item = QTableWidgetItem(font)
            item.setToolTip(font)
            self.table.setItem(row, 0, item)
        self.table.setSortingEnabled(True)

        self._apply_filter()
        self._update_status()

    def set_message(
        self, text: str, color: Optional[str] = None
    ) -> None:
        """Показать сообщение в строке состояния вкладки."""

        self._message = text
        self._message_color = color or ""
        self._update_status()

    # --------------------------------------------------------------- поиск

    def _on_search_changed(self, _text: str) -> None:
        self._apply_filter()
        self._update_status()

    def _on_sort_changed(self, *_args) -> None:
        # После сортировки строки меняют индексы — фильтр нужно применить
        # снова, иначе скрытыми окажутся не те строки.
        QTimer.singleShot(0, self._apply_filter)

    def _apply_filter(self) -> None:
        query = self.search_edit.text().strip().casefold()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            matched = not query or (
                item is not None and query in item.text().casefold()
            )
            self.table.setRowHidden(row, not matched)
        self.table.clearSelection()

    def _visible_count(self) -> int:
        return sum(
            1
            for row in range(self.table.rowCount())
            if not self.table.isRowHidden(row)
        )

    # ------------------------------------------------------------ состояние

    def _update_status(self) -> None:
        total = len(self._fonts)
        visible = self._visible_count()

        if self._loading:
            self._set_status("Загрузка шрифтов…", MUTED_COLOR)
            return
        if total == 0 and not self._message:
            self._set_status("Шрифты не загружены.", MUTED_COLOR)
            return

        text = "Шрифтов: {}".format(total)
        if visible != total:
            text += " · показано: {}".format(visible)
        color = ""
        if self._message:
            text += " · " + self._message
            color = self._message_color
        self._set_status(text, color)

    def _set_status(self, text: str, color: Optional[str] = None) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet(
            "color: {};".format(color) if color else ""
        )
