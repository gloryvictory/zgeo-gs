"""Вкладка «Стили»: стили GeoServer, быстрый поиск и обновление."""

from __future__ import annotations

from typing import List, Optional, Sequence

from qgis.PyQt.QtCore import QTimer, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QApplication,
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

from .geoserver_client import GeoServerError, StyleInfo
from .i18n import tr_format, tr_text
from .layer_export import suggested_filename, write_html, write_xlsx
from .style_export import save_style_sld, suggested_sld_filename
from .ui_i18n import mark_dynamic, translate_widget_tree

CONNECTED_COLOR = "#2e9e44"
ERROR_COLOR = "#d9534f"
MUTED_COLOR = "#888888"


class StylesTab(QWidget):
    """Вкладка со списком стилей, доступных в GeoServer."""

    refresh_requested = pyqtSignal()

    COLUMNS = (
        ("Стиль", 190),
        ("Рабочая область", 135),
        ("Формат", 85),
        ("Версия SLD", 100),
        ("Файл", 180),
        ("Изменён", 165),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._styles: List[StyleInfo] = []
        self._loading = False
        self._message = ""
        self._message_color = ""
        self._client = None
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
        self.search_edit.setPlaceholderText("Быстрый поиск по стилям…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setToolTip(
            "Скрыть строки, которые не содержат введённый текст"
        )
        self.search_edit.textChanged.connect(self._on_search_changed)
        top.addWidget(self.search_edit, 1)

        self.find_button = QPushButton("Найти", self)
        self.find_button.setToolTip(
            "Перейти к следующей строке, подходящей под поиск"
        )
        self.find_button.clicked.connect(self._on_find_clicked)
        top.addWidget(self.find_button)

        self.refresh_button = QPushButton("Обновить", self)
        self.refresh_button.setToolTip(
            "Повторно запросить стили у GeoServer"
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

        self.status_label = QLabel("Стили не загружены.", self)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        mark_dynamic(self.status_label)
        bottom.addWidget(self.status_label, 1)

        self.export_button = QPushButton("Экспорт", self)
        self.export_button.setToolTip(
            "Экспортировать видимые строки таблицы стилей в Excel или HTML, "
            "а выбранный стиль — в SLD"
        )
        menu = QMenu(self.export_button)
        self.export_excel_action = menu.addAction("Excel")
        self.export_html_action = menu.addAction("HTML")
        self.export_sld_action = menu.addAction("SLD")
        self.export_sld_action.setToolTip(
            "Экспортировать выбранный стиль GeoServer в файл SLD"
        )
        self.export_excel_action.triggered.connect(self._export_excel)
        self.export_html_action.triggered.connect(self._export_html)
        self.export_sld_action.triggered.connect(self._export_sld)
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
        self.set_styles(self._styles)
        self._message = message
        self._message_color = color
        self._update_status()

    # --------------------------------------------------------------- данные

    def has_data(self) -> bool:
        return bool(self._styles)

    def set_client(self, client) -> None:
        """Запомнить REST-клиент для экспорта стилей в SLD."""

        self._client = client

    def clear(self) -> None:
        """Очистить таблицу и состояние поиска."""

        self._styles = []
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

    def set_styles(self, styles: Sequence[StyleInfo]) -> None:
        """Заполнить таблицу сведениями о стилях."""

        self._styles = list(styles)
        self._message = ""
        self._message_color = ""

        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._styles))
        for row, style in enumerate(self._styles):
            values = (
                style.name,
                style.workspace_text,
                style.format,
                style.language_version,
                style.filename,
                style.modified,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, style)
                    if style.error:
                        item.setToolTip(tr_text(style.error))
                        item.setForeground(QColor(ERROR_COLOR))
                elif column == 1 and not style.workspace:
                    item.setToolTip(
                        tr_text("Глобальный стиль (без рабочей области)")
                    )
                self.table.setItem(row, column, item)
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
                "Найдено: строка {} из {}", row + 1, self.table.rowCount()
            ),
            MUTED_COLOR,
        )

    # ------------------------------------------------------------ состояние

    def _update_status(self) -> None:
        total = len(self._styles)
        visible = len(self._visible_rows())

        if self._loading:
            self._set_status(tr_text("Загрузка стилей…"), MUTED_COLOR)
            return
        if total == 0 and not self._message:
            self._set_status(tr_text("Стили не загружены."), MUTED_COLOR)
            return

        text = tr_format("Стилей: {}", total)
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

    # ----------------------------------------------------- контекстное меню

    def _create_context_menu(self) -> QMenu:
        menu = QMenu(self)
        export_menu = menu.addMenu("Экспорт")
        export_menu.setEnabled(not self._loading)
        export_excel_action = export_menu.addAction("Excel")
        export_html_action = export_menu.addAction("HTML")
        export_sld_action = export_menu.addAction("SLD")
        export_excel_action.triggered.connect(self._export_excel)
        export_html_action.triggered.connect(self._export_html)
        export_sld_action.triggered.connect(self._export_sld)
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

    def _selected_style(self) -> Optional[StyleInfo]:
        """Выбранный стиль или единственный видимый стиль таблицы."""

        visible = self._visible_rows()
        if not visible:
            return None
        current = self.table.currentRow()
        if current in visible:
            row = current
        elif len(visible) == 1:
            row = visible[0]
        else:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        style = item.data(Qt.ItemDataRole.UserRole)
        return style if isinstance(style, StyleInfo) else None

    def _export_sld(self) -> None:
        if self._loading:
            return

        if not self._visible_rows():
            QMessageBox.information(
                self,
                tr_text("ZGeo-GS — экспорт"),
                tr_text("В таблице нет строк для экспорта."),
            )
            return

        style = self._selected_style()
        if style is None:
            QMessageBox.information(
                self,
                tr_text("ZGeo-GS — экспорт"),
                tr_text("Выберите стиль в таблице для экспорта в SLD."),
            )
            return

        client = self._client
        if client is None:
            QMessageBox.warning(
                self,
                tr_text("ZGeo-GS — экспорт"),
                tr_text(
                    "Сначала подключитесь к GeoServer на вкладке «Соединение»."
                ),
            )
            return

        path, _selected = QFileDialog.getSaveFileName(
            self,
            tr_text("Экспорт стиля в SLD"),
            suggested_sld_filename(style),
            "SLD (*.sld)",
        )
        if not path:
            return
        if not path.lower().endswith(".sld"):
            path += ".sld"

        set_cursor = getattr(QApplication, "setOverrideCursor", None)
        restore_cursor = getattr(QApplication, "restoreOverrideCursor", None)
        if callable(set_cursor):
            set_cursor(Qt.CursorShape.WaitCursor)
        error_text = ""
        try:
            save_style_sld(client, style, path)
        except (GeoServerError, OSError) as error:
            error_text = str(error)
        finally:
            if callable(restore_cursor):
                restore_cursor()

        if error_text:
            QMessageBox.warning(
                self,
                tr_text("ZGeo-GS — экспорт"),
                tr_format("Не удалось сохранить SLD:\n{}", tr_text(error_text)),
            )
            return

        self.set_message(
            "экспортирован SLD: {}".format(style.name), CONNECTED_COLOR
        )
        QMessageBox.information(
            self,
            tr_text("ZGeo-GS — экспорт"),
            tr_format("Файл сохранён:\n{}", path),
        )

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
            filename = suggested_filename("xlsx", "styles")
            caption = tr_text("Экспорт таблицы стилей в Excel")
        else:
            file_filter = "HTML (*.html)"
            filename = suggested_filename("html", "styles")
            caption = tr_text("Экспорт таблицы стилей в HTML")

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
                    path, headers, rows, sheet_name=tr_text("Стили")
                )
            else:
                write_html(
                    path,
                    headers,
                    rows,
                    title=tr_text("Стили GeoServer"),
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
