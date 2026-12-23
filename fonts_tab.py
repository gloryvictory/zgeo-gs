"""Вкладка «Шрифты»: список шрифтов GeoServer и быстрый поиск."""

from __future__ import annotations

from typing import List, Optional, Sequence

from qgis.PyQt.QtCore import QTimer, Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr_format, tr_text
from .layer_export import suggested_filename, write_html, write_xlsx
from .ui_i18n import mark_dynamic, translate_widget_tree

CONNECTED_COLOR = "#2e9e44"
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
        self._update_status()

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
        self.table.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.table.customContextMenuRequested.connect(
            self._on_context_menu_requested
        )
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)

        self.status_label = QLabel("Шрифты не загружены.", self)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        mark_dynamic(self.status_label)
        bottom.addWidget(self.status_label, 1)

        self.export_button = QPushButton("Экспорт", self)
        self.export_button.setToolTip(
            "Экспортировать видимые строки таблицы шрифтов в Excel или HTML"
        )
        menu = QMenu(self.export_button)
        self.export_excel_action = menu.addAction("Excel")
        self.export_html_action = menu.addAction("HTML")
        self.export_excel_action.triggered.connect(self._export_excel)
        self.export_html_action.triggered.connect(self._export_html)
        self.export_button.setMenu(menu)
        bottom.addWidget(self.export_button)

        layout.addLayout(bottom)
        translate_widget_tree(self)
        self._apply_headers()

    def _apply_headers(self) -> None:
        self.table.setHorizontalHeaderLabels(
            [tr_text(title) for title, _ in self.COLUMNS]
        )

    def retranslate_ui(self) -> None:
        """Мгновенно перевести вкладку без перезагрузки плагина."""

        message = self._message
        color = self._message_color
        translate_widget_tree(self)
        self._apply_headers()
        self.set_fonts(self._fonts)
        self._message = message
        self._message_color = color
        self._update_status()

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
        self.export_button.setEnabled(True)
        self._update_status()

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        self.refresh_button.setEnabled(not loading)
        self.export_button.setEnabled(not loading)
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
        return len(self._visible_rows())

    def _visible_rows(self) -> List[int]:
        return [
            row
            for row in range(self.table.rowCount())
            if not self.table.isRowHidden(row)
        ]

    # ----------------------------------------------------- контекстное меню

    def _create_context_menu(self) -> QMenu:
        menu = QMenu(self)
        export_menu = menu.addMenu("Экспорт")
        export_menu.setEnabled(not self._loading)
        export_excel_action = export_menu.addAction("Excel")
        export_html_action = export_menu.addAction("HTML")
        export_excel_action.triggered.connect(self._export_excel)
        export_html_action.triggered.connect(self._export_html)
        translate_widget_tree(menu)
        return menu

    def _on_context_menu_requested(self, pos) -> None:
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.setCurrentCell(index.row(), 0)
        self.table.selectRow(index.row())
        menu = self._create_context_menu()
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # --------------------------------------------------------------- экспорт

    def _export_excel(self) -> None:
        self._export("xlsx")

    def _export_html(self) -> None:
        self._export("html")

    def _table_data(self):
        headers = [
            self.table.horizontalHeaderItem(column).text()
            for column in range(self.table.columnCount())
        ]
        rows = []
        for row in self._visible_rows():
            rows.append(
                [
                    (
                        self.table.item(row, column).text()
                        if self.table.item(row, column) is not None
                        else ""
                    )
                    for column in range(self.table.columnCount())
                ]
            )
        return headers, rows

    def _export(self, kind: str) -> None:
        if self._loading:
            return

        headers, rows = self._table_data()
        if not rows:
            QMessageBox.information(
                self,
                tr_text("ZGeo-GS — экспорт"),
                tr_text("В таблице нет строк для экспорта."),
            )
            return

        if kind == "xlsx":
            file_filter = "Excel (*.xlsx)"
            filename = suggested_filename("xlsx", "fonts")
            caption = tr_text("Экспорт таблицы шрифтов в Excel")
        else:
            file_filter = "HTML (*.html)"
            filename = suggested_filename("html", "fonts")
            caption = tr_text("Экспорт таблицы шрифтов в HTML")

        path, _selected = QFileDialog.getSaveFileName(
            self, caption, filename, file_filter
        )
        if not path:
            return

        lowered = path.lower()
        if kind == "xlsx" and not lowered.endswith(".xlsx"):
            path += ".xlsx"
        elif kind == "html" and not lowered.endswith((".html", ".htm")):
            path += ".html"

        try:
            if kind == "xlsx":
                write_xlsx(
                    path, headers, rows, sheet_name=tr_text("Шрифты")
                )
            else:
                write_html(
                    path, headers, rows, title=tr_text("Шрифты GeoServer")
                )
        except OSError as error:
            QMessageBox.warning(
                self,
                tr_text("ZGeo-GS — экспорт"),
                tr_format("Не удалось сохранить файл:\n{}", error),
            )
            return

        self.set_message(
            "экспортировано строк: {}".format(len(rows)), CONNECTED_COLOR
        )
        QMessageBox.information(
            self,
            tr_text("ZGeo-GS — экспорт"),
            tr_format("Файл сохранён:\n{}", path),
        )

    # ------------------------------------------------------------ состояние

    def _update_status(self) -> None:
        total = len(self._fonts)
        visible = self._visible_count()

        if self._loading:
            self._set_status(tr_text("Загрузка шрифтов…"), MUTED_COLOR)
            return
        if total == 0 and not self._message:
            self._set_status(tr_text("Шрифты не загружены."), MUTED_COLOR)
            return

        text = tr_format("Шрифтов: {}", total)
        if visible != total:
            text += tr_format(" · показано: {}", visible)
        color = ""
        if self._message:
            text += " · " + tr_text(self._message)
            color = self._message_color
        self._set_status(text, color)

    def _set_status(self, text: str, color: Optional[str] = None) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet(
            "color: {};".format(color) if color else ""
        )
