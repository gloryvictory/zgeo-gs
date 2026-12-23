"""Общая табличная вкладка ZGeo-GS: поиск, фильтр, экспорт и локализация."""

from __future__ import annotations

from typing import Any, List, Optional, Sequence, Tuple

from qgis.PyQt.QtCore import QTimer, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor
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
ERROR_COLOR = "#d9534f"
MUTED_COLOR = "#888888"


class TableTab(QWidget):
    """Базовая вкладка с таблицей, быстрым поиском и экспортом."""

    refresh_requested = pyqtSignal()

    COLUMNS: Sequence[Tuple[str, int]] = ()
    SEARCH_PLACEHOLDER = "Быстрый поиск…"
    SEARCH_TOOLTIP = "Скрыть строки, которые не содержат введённый текст"
    REFRESH_TOOLTIP = "Повторно запросить данные у GeoServer"
    EXPORT_TOOLTIP = "Экспортировать видимые строки таблицы в Excel или HTML"
    EXPORT_PREFIX = "table"
    EXPORT_SHEET = "Лист1"
    EXPORT_TITLE = "ZGeo-GS"
    LOADING_MESSAGE = "Загрузка данных…"
    EMPTY_MESSAGE = "Данные не загружены."
    COUNT_TEMPLATE = "Строк: {}"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows_data: List[Any] = []
        self._loading = False
        self._message = ""
        self._message_color = ""
        self._build_ui()
        translate_widget_tree(self)
        self._apply_headers()
        self._on_retranslate()
        self._update_status()

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(6)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText(self.SEARCH_PLACEHOLDER)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setToolTip(self.SEARCH_TOOLTIP)
        self.search_edit.textChanged.connect(self._on_search_changed)
        self.search_edit.returnPressed.connect(self._on_find_clicked)
        top.addWidget(self.search_edit, 1)

        self.find_button = QPushButton("Найти", self)
        self.find_button.setToolTip(
            "Перейти к следующей строке, подходящей под поиск"
        )
        self.find_button.clicked.connect(self._on_find_clicked)
        top.addWidget(self.find_button)

        self.refresh_button = QPushButton("Обновить", self)
        self.refresh_button.setToolTip(self.REFRESH_TOOLTIP)
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        top.addWidget(self.refresh_button)

        self._add_top_buttons(top)
        layout.addLayout(top)
        self._build_extra(layout)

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

        self.status_label = QLabel(self.EMPTY_MESSAGE, self)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        mark_dynamic(self.status_label)
        bottom.addWidget(self.status_label, 1)

        self.export_button = QPushButton("Экспорт", self)
        self.export_button.setToolTip(self.EXPORT_TOOLTIP)
        menu = QMenu(self.export_button)
        self.export_excel_action = menu.addAction("Excel")
        self.export_html_action = menu.addAction("HTML")
        self.export_excel_action.triggered.connect(self._export_excel)
        self.export_html_action.triggered.connect(self._export_html)
        self.export_button.setMenu(menu)
        bottom.addWidget(self.export_button)

        layout.addLayout(bottom)
        self._after_build_ui(layout)

    def _add_top_buttons(self, top: QHBoxLayout) -> None:
        """Переопределяется вкладками с дополнительными кнопками."""

    def _build_extra(self, layout: QVBoxLayout) -> None:
        """Переопределяется вкладками со сводкой над таблицей."""

    def _after_build_ui(self, layout: QVBoxLayout) -> None:
        """Завершающая настройка UI вкладки."""

    # ---------------------------------------------------------------- данные

    def has_data(self) -> bool:
        return bool(self._rows_data)

    def clear(self) -> None:
        """Очистить таблицу, поиск и сообщение."""

        self._rows_data = []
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
        self._on_retranslate()
        self._update_status()

    def set_loading(self, loading: bool) -> None:
        self._loading = bool(loading)
        self.refresh_button.setEnabled(not self._loading)
        self.export_button.setEnabled(not self._loading)
        self._update_status()

    def set_rows(self, rows: Sequence[Any]) -> None:
        """Заполнить таблицу объектами строк."""

        self._rows_data = list(rows)
        self._loading = False
        self._message = ""
        self._message_color = ""
        self.refresh_button.setEnabled(True)
        self.export_button.setEnabled(True)
        self._fill_table()
        self._apply_filter()
        self._update_status()

    def set_message(
        self, text: str, color: Optional[str] = None
    ) -> None:
        """Показать сообщение в строке состояния вкладки."""

        self._message = text or ""
        self._message_color = color or ""
        self._update_status()

    def _row_values(self, row_obj: Any) -> Sequence[str]:
        raise NotImplementedError

    def _cell_tooltip(
        self, column: int, value: str, row_obj: Any
    ) -> str:
        if column == 0:
            error = getattr(row_obj, "error", "")
            if error:
                return "{}:\n{}".format(value, tr_text(error))
        return value

    def _requires_error_color(self, row_obj: Any) -> bool:
        return bool(getattr(row_obj, "error", ""))

    def _apply_headers(self) -> None:
        self.table.setHorizontalHeaderLabels(
            [tr_text(title) for title, _ in self.COLUMNS]
        )

    def _fill_table(self) -> None:
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._rows_data))
        for row, row_obj in enumerate(self._rows_data):
            values = list(self._row_values(row_obj))
            has_error = self._requires_error_color(row_obj)
            for column, value in enumerate(values):
                text = "" if value is None else str(value)
                item = QTableWidgetItem(text)
                item.setToolTip(
                    self._cell_tooltip(column, text, row_obj)
                )
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row_obj)
                if has_error and column == 0:
                    item.setForeground(QColor(ERROR_COLOR))
                self.table.setItem(row, column, item)
        self.table.setSortingEnabled(True)

    # --------------------------------------------------------------- поиск

    def _on_search_changed(self, _text: str) -> None:
        self._apply_filter()
        self._update_status()

    def _on_sort_changed(self, *_args) -> None:
        QTimer.singleShot(0, self._apply_filter)

    def _apply_filter(self) -> None:
        query = self.search_edit.text().strip().casefold()
        for row in range(self.table.rowCount()):
            matched = not query
            if query:
                for column in range(self.table.columnCount()):
                    item = self.table.item(row, column)
                    if item is not None and query in item.text().casefold():
                        matched = True
                        break
            self.table.setRowHidden(row, not matched)
        self.table.clearSelection()

    def _visible_rows(self) -> List[int]:
        return [
            row
            for row in range(self.table.rowCount())
            if not self.table.isRowHidden(row)
        ]

    def _on_find_clicked(self) -> None:
        if not self.search_edit.text().strip():
            self.search_edit.setFocus()
            self._set_status(tr_text("Введите текст для поиска."), MUTED_COLOR)
            return

        rows = self._visible_rows()
        if not rows:
            self._set_status(tr_text("Ничего не найдено."), ERROR_COLOR)
            return

        current = self.table.currentRow()
        position = 0
        if current in rows:
            position = (rows.index(current) + 1) % len(rows)
        row = rows[position]
        self.table.selectRow(row)
        item = self.table.item(row, 0)
        if item is not None:
            self.table.scrollToItem(
                item, QAbstractItemView.ScrollHint.PositionAtCenter
            )
        self._set_status(
            tr_format(
                "Найдено: строка {} из {}",
                row + 1,
                self.table.rowCount(),
            ),
            MUTED_COLOR,
        )

    # ---------------------------------------------------------- локализация

    def retranslate_ui(self) -> None:
        """Мгновенно обновить подписи, заголовки, строки и статус."""

        translate_widget_tree(self)
        self._apply_headers()
        self._fill_table()
        self._apply_filter()
        self._on_retranslate()
        self._update_status()

    def _on_retranslate(self) -> None:
        """Переопределяется вкладками с динамическими сводками."""

    # ----------------------------------------------------- контекстное меню

    def _selected_row_object(self) -> Optional[Any]:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _add_context_actions(self, menu: QMenu) -> None:
        """Переопределяется вкладками с собственными действиями."""

    def _create_context_menu(self) -> QMenu:
        menu = QMenu(self)
        self._add_context_actions(menu)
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

    # ------------------------------------------------------------- экспорт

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
            filename = suggested_filename("xlsx", self.EXPORT_PREFIX)
            caption = tr_text("Экспорт таблицы в Excel")
        else:
            file_filter = "HTML (*.html)"
            filename = suggested_filename("html", self.EXPORT_PREFIX)
            caption = tr_text("Экспорт таблицы в HTML")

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
                    path,
                    headers,
                    rows,
                    sheet_name=tr_text(self.EXPORT_SHEET),
                )
            else:
                write_html(
                    path,
                    headers,
                    rows,
                    title=tr_text(self.EXPORT_TITLE),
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
        total = len(self._rows_data)
        visible = len(self._visible_rows())

        if self._loading:
            self._set_status(tr_text(self.LOADING_MESSAGE), MUTED_COLOR)
            return
        if total == 0 and not self._message:
            self._set_status(tr_text(self.EMPTY_MESSAGE), MUTED_COLOR)
            return

        text = tr_format(self.COUNT_TEMPLATE, total)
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
