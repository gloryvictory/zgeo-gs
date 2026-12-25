"""Вкладка «Слои»: таблица, быстрый поиск и экспорт."""

from __future__ import annotations

from typing import List, Optional, Sequence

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

from .geoserver_client import LayerInfo
from .i18n import tr_format, tr_text
from .layer_export import suggested_filename, write_html, write_xlsx
from .ui_i18n import mark_dynamic, translate_widget_tree

CONNECTED_COLOR = "#2e9e44"
ERROR_COLOR = "#d9534f"
MUTED_COLOR = "#888888"


class LayersTab(QWidget):
    """Вкладка со таблицей слоёв GeoServer."""

    refresh_requested = pyqtSignal()
    add_layer_requested = pyqtSignal(object, str)
    layer_add_options_requested = pyqtSignal(object, str)
    preview_requested = pyqtSignal(object)

    COLUMNS = (
        ("Слой", 170),
        ("Имя", 130),
        ("Рабочая область", 120),
        ("Тип", 95),
        ("SRS", 95),
        ("Нативная SRS", 105),
        ("Заголовок", 170),
        ("Нативное имя", 130),
        ("Стиль по умолчанию", 140),
        ("Стили", 130),
        ("Хранилище", 130),
        ("Тип БД", 85),
        ("Хост", 150),
        ("Порт", 65),
        ("База данных", 120),
        ("Схема", 100),
        ("Пользователь БД", 110),
        ("Изменён", 150),
        ("GWC", 60),
    )

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._layers: List[LayerInfo] = []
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
        self.search_edit.setPlaceholderText("Быстрый поиск по слоям…")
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
        self.refresh_button.setToolTip("Повторно запросить слои у GeoServer")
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
            QAbstractItemView.SelectionMode.ExtendedSelection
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

        self.status_label = QLabel("Слои не загружены.", self)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        mark_dynamic(self.status_label)
        bottom.addWidget(self.status_label, 1)

        self.export_button = QPushButton("Экспорт", self)
        self.export_button.setToolTip(
            "Экспортировать видимые строки таблицы в Excel или HTML"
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
        self.set_layers(self._layers)
        self._message = message
        self._message_color = color
        self._update_status()

    # --------------------------------------------------------------- данные

    def has_data(self) -> bool:
        return bool(self._layers)

    def clear(self) -> None:
        """Очистить таблицу и состояние поиска."""

        self._layers = []
        self._message = ""
        self._message_color = ""
        self._loading = False
        self.search_edit.clear()
        self.table.setSortingEnabled(False)
        self.table.clearContents()
        self.table.setRowCount(0)
        self.table.setSortingEnabled(True)
        self._update_status()

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        self.refresh_button.setEnabled(not loading)
        self.export_button.setEnabled(not loading)
        self._update_status()

    def set_layers(self, layers: Sequence[LayerInfo]) -> None:
        """Заполнить таблицу сведениями о слоях."""

        self._layers = list(layers)
        self._message = ""
        self._message_color = ""

        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._layers))
        for row, layer in enumerate(self._layers):
            values = (
                layer.name,
                layer.resource_name,
                layer.workspace,
                tr_text(layer.type),
                layer.srs,
                layer.native_srs,
                layer.title,
                layer.native_name,
                layer.default_style,
                layer.styles_text,
                layer.store,
                layer.db_type,
                layer.host,
                layer.port,
                layer.database,
                layer.schema,
                layer.db_user,
                layer.modified,
                layer.gwc_text,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, layer)
                    if layer.error:
                        item.setToolTip(tr_text(layer.error))
                        item.setForeground(QColor(ERROR_COLOR))
                elif column == len(values) - 1:
                    item.setToolTip(
                        tr_text(
                            "Слой есть в кэше GeoWebCache (GWC)"
                            if layer.in_gwc
                            else "Слоя нет в кэше GeoWebCache (GWC)"
                        )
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

    # ----------------------------------------------------- контекстное меню

    def layers(self) -> List[LayerInfo]:
        """Загруженные слои GeoServer (для предпросмотра и действий)."""

        return list(self._layers)

    def selected_layers(self) -> List[LayerInfo]:
        """Все выбранные пользователем слои в порядке строк таблицы."""

        selected = []
        seen = set()
        for index in self.table.selectionModel().selectedRows():
            layer = self._layer_at_row(index.row())
            if layer is not None and id(layer) not in seen:
                seen.add(id(layer))
                selected.append(layer)
        return selected

    def _layer_at_row(self, row: int) -> Optional[LayerInfo]:
        if row < 0 or row >= self.table.rowCount():
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        layer = item.data(Qt.ItemDataRole.UserRole)
        return layer if isinstance(layer, LayerInfo) else None

    def _create_context_menu(self, layer: LayerInfo) -> QMenu:
        """Собрать меню «Добавить» для строки слоя."""

        menu = QMenu(self)
        add_menu = menu.addMenu("Добавить")
        add_menu.setToolTipsVisible(True)
        actions = {}
        for kind, title in (
            ("wms", "Как WMS"),
            ("wfs", "Как WFS"),
            ("wmts", "Как WMTS"),
        ):
            action = add_menu.addAction(title)
            action.triggered.connect(
                lambda _checked=False, k=kind, current=layer: (
                    self.add_layer_requested.emit(current, k)
                )
            )
            if kind == "wfs" and layer.type and not layer.is_vector:
                action.setEnabled(False)
                action.setToolTip(
                    "WFS поддерживается только для векторных слоёв"
                )
            actions[kind] = action
        self.add_wms_action = actions["wms"]
        self.add_wfs_action = actions["wfs"]
        self.add_wmts_action = actions["wmts"]

        options_action = add_menu.addAction("С параметрами…")
        options_action.setToolTip(
            "Выбрать CRS, формат и версию OWS и добавить один или "
            "несколько отмеченных слоёв"
        )
        options_action.triggered.connect(
            lambda _checked=False, current=layer, k="wms": (
                self.layer_add_options_requested.emit(
                    self.selected_layers() or [current], k
                )
            )
        )
        preview_action = menu.addAction("Предпросмотр (GetMap)")
        preview_action.setToolTip(
            "Открыть изображение WMS GetMap слоя в браузере"
        )
        preview_action.triggered.connect(
            lambda _checked=False, current=layer: (
                self.preview_requested.emit(current)
            )
        )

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
        layer = self._layer_at_row(index.row())
        if layer is None:
            return
        self.table.setCurrentCell(index.row(), 0)
        selected_rows = self.table.selectionModel().selectedRows()
        if index.row() not in {row.row() for row in selected_rows}:
            self.table.selectRow(index.row())
        menu = self._create_context_menu(layer)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # --------------------------------------------------------------- поиск

    def _on_search_changed(self, _text: str) -> None:
        self._apply_filter()
        self._update_status()

    def _on_sort_changed(self, *_args) -> None:
        # После сортировки строки меняют индексы — фильтр нужно применить снова,
        # иначе скрытыми окажутся не те строки.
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

    # ------------------------------------------------------------- состояние

    def _update_status(self) -> None:
        total = len(self._layers)
        visible = len(self._visible_rows())

        if self._loading:
            self._set_status(tr_text("Загрузка слоёв…"), MUTED_COLOR)
            return
        if total == 0 and not self._message:
            self._set_status(tr_text("Слои не загружены."), MUTED_COLOR)
            return

        text = tr_format("Слоёв: {}", total)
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
            filename = suggested_filename("xlsx")
            caption = tr_text("Экспорт таблицы слоёв в Excel")
        else:
            file_filter = "HTML (*.html)"
            filename = suggested_filename("html")
            caption = tr_text("Экспорт таблицы слоёв в HTML")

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
                    path, headers, rows, sheet_name=tr_text("Слои")
                )
            else:
                write_html(
                    path,
                    headers,
                    rows,
                    title=tr_text("Слои GeoServer"),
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
