"""Вкладка «Кэш GWC»: слои, gridsets, квота и действия truncate/seed."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
)

from .geoserver_client import (
    GeoServerClient,
    GeoServerError,
    GwcCatalog,
    GwcGridSubset,
    GwcLayerInfo,
)
from .i18n import tr_format, tr_text
from .table_tab import CONNECTED_COLOR, ERROR_COLOR, TableTab
from .ui_i18n import mark_dynamic


class SeedCacheDialog(QDialog):
    """Диалог параметров seed для одного слоя кэша GWC."""

    def __init__(self, layer: GwcLayerInfo, parent=None) -> None:
        super().__init__(parent)
        self._layer = layer
        self._subsets = list(layer.grid_subsets)
        self.setWindowTitle(tr_text("Seed кэша слоя"))
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)

        layer_label = QLabel(layer.name, self)
        layer_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        form.addRow(tr_text("Слой:"), layer_label)

        self.gridset_combo = QComboBox(self)
        for subset in self._subsets:
            self.gridset_combo.addItem(subset.gridset_name)
        form.addRow(tr_text("Набор gridset:"), self.gridset_combo)

        self.srs_label = QLabel(self)
        self.bbox_label = QLabel(self)
        self.bbox_label.setWordWrap(True)
        self.srs_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.bbox_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        form.addRow(tr_text("SRS:"), self.srs_label)
        form.addRow(tr_text("BBox:"), self.bbox_label)

        self.format_combo = QComboBox(self)
        formats = list(layer.mime_formats) or ["image/png"]
        self.format_combo.addItems(formats)
        if "image/png" in formats:
            self.format_combo.setCurrentIndex(formats.index("image/png"))
        form.addRow(tr_text("Формат тайлов:"), self.format_combo)

        self.zoom_start_spin = QSpinBox(self)
        self.zoom_stop_spin = QSpinBox(self)
        self.zoom_start_spin.setRange(0, 30)
        self.zoom_stop_spin.setRange(0, 30)
        self.zoom_start_spin.setValue(0)
        form.addRow(tr_text("Начальный zoom:"), self.zoom_start_spin)
        form.addRow(tr_text("Конечный zoom:"), self.zoom_stop_spin)

        self.threads_spin = QSpinBox(self)
        self.threads_spin.setRange(1, 16)
        self.threads_spin.setValue(2)
        form.addRow(tr_text("Потоков:"), self.threads_spin)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        if ok_button is not None:
            ok_button.setText(tr_text("OK"))
        if cancel_button is not None:
            cancel_button.setText(tr_text("Отмена"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.gridset_combo.currentIndexChanged.connect(self._update_subset)
        self._update_subset()

    def _current_subset(self) -> Optional[GwcGridSubset]:
        index = self.gridset_combo.currentIndex()
        if 0 <= index < len(self._subsets):
            return self._subsets[index]
        return None

    def _update_subset(self, *_args) -> None:
        subset = self._current_subset()
        if subset is None:
            self.srs_label.setText(self._layer.crs or "—")
            self.bbox_label.setText(self._layer.bbox or "—")
            return
        self.srs_label.setText(subset.srs or self._layer.crs or "—")
        self.bbox_label.setText(subset.bbox or self._layer.bbox or "—")
        max_zoom = (
            max(0, subset.zoom_levels - 1)
            if subset.zoom_levels > 0
            else 30
        )
        self.zoom_start_spin.setRange(0, max_zoom)
        self.zoom_stop_spin.setRange(0, max_zoom)
        self.zoom_start_spin.setValue(0)
        self.zoom_stop_spin.setValue(min(8, max_zoom))

    def values(self) -> Dict[str, Any]:
        return {
            "subset": self._current_subset(),
            "tile_format": self.format_combo.currentText() or "image/png",
            "zoom_start": self.zoom_start_spin.value(),
            "zoom_stop": self.zoom_stop_spin.value(),
            "thread_count": self.threads_spin.value(),
        }


class GwcTab(TableTab):
    """Вкладка со списком слоёв кэша GeoWebCache и действиями очистки."""

    COLUMNS = (
        ("Слой кэша", 160),
        ("Рабочая область", 120),
        ("Gridsets", 180),
        ("SRS", 150),
        ("BBox", 220),
        ("MIME-форматы", 240),
        ("Включён", 85),
        ("Размер кэша", 130),
        ("Последняя очистка", 170),
    )
    SEARCH_PLACEHOLDER = "Быстрый поиск по слоям кэша…"
    SEARCH_TOOLTIP = "Скрыть строки, которые не содержат введённый текст"
    REFRESH_TOOLTIP = "Повторно запросить кэш GWC у GeoServer"
    EXPORT_TOOLTIP = (
        "Экспортировать видимые строки таблицы кэша GWC в Excel или HTML"
    )
    EXPORT_PREFIX = "gwc"
    EXPORT_SHEET = "Кэш GWC"
    EXPORT_TITLE = "Кэш GWC GeoServer"
    LOADING_MESSAGE = "Загрузка данных кэша GWC…"
    EMPTY_MESSAGE = "Кэш GWC не загружен."
    COUNT_TEMPLATE = "Слоёв кэша: {}"

    def __init__(self, parent=None) -> None:
        self._catalog: Optional[GwcCatalog] = None
        self._client: Optional[GeoServerClient] = None
        super().__init__(parent)

    def set_client(self, client: Optional[GeoServerClient]) -> None:
        self._client = client

    def _build_extra(self, layout: QVBoxLayout) -> None:
        self.summary_label = QLabel(self)
        self.summary_label.setTextFormat(Qt.TextFormat.PlainText)
        self.summary_label.setWordWrap(True)
        mark_dynamic(self.summary_label)
        layout.addWidget(self.summary_label)

    def clear(self) -> None:
        self._catalog = None
        super().clear()

    def set_loading(self, loading: bool) -> None:
        super().set_loading(loading)
        self._on_retranslate()

    def set_gwc(self, catalog: GwcCatalog) -> None:
        """Заполнить вкладку каталогом кэша GWC."""

        self._catalog = catalog
        self.set_rows(catalog.layers)
        self._on_retranslate()

    def set_gwc_cache(self, catalog: GwcCatalog) -> None:
        self.set_gwc(catalog)

    def _row_values(self, row_obj: Any) -> Sequence[str]:
        layer: GwcLayerInfo = row_obj
        return (
            layer.name,
            layer.workspace_text,
            layer.gridsets_text,
            layer.crs or "—",
            layer.bbox or "—",
            layer.mime_formats_text,
            layer.enabled_text,
            layer.cache_size_text,
            layer.last_truncate_text,
        )

    def _on_retranslate(self) -> None:
        if not hasattr(self, "summary_label"):
            return
        catalog = self._catalog
        if catalog is None:
            if self._loading:
                text = tr_text("Загрузка данных кэша GWC…")
            else:
                text = tr_text("Кэш GWC не загружен.")
        else:
            quota = catalog.quota
            status = ""
            if quota.enabled is not None:
                status = " " + tr_text(
                    "(включена)" if quota.enabled else "(выключена)"
                )
            parts = [
                tr_format("Слоёв кэша: {}", catalog.total),
                tr_format("Gridsets: {}", catalog.gridsets_count),
                tr_format("Квота диска: {}", quota.quota_text) + status,
            ]
            text = " · ".join(parts)
        self.summary_label.setText(text)

    # ------------------------------------------------------ действия GWC

    def _add_context_actions(self, menu) -> None:
        layer = self._selected_row_object()
        if not isinstance(layer, GwcLayerInfo):
            return
        truncate_action = menu.addAction("Очистить кэш слоя")
        truncate_action.triggered.connect(
            lambda _checked=False, item=layer: self._truncate_layer(item)
        )
        seed_action = menu.addAction("Seed кэша…")
        seed_action.triggered.connect(
            lambda _checked=False, item=layer: self._seed_layer(item)
        )

    def _show_error(self, text: str) -> None:
        QMessageBox.warning(
            self, tr_text("ZGeo-GS — кэш GWC"), tr_text(text)
        )

    def _truncate_layer(self, layer: GwcLayerInfo) -> None:
        if self._client is None:
            self._show_error(
                "Сначала подключитесь к GeoServer на вкладке «Соединение»."
            )
            return
        if not layer.grid_subsets:
            self._show_error("У слоя нет доступных наборов gridset.")
            return

        answer = QMessageBox.question(
            self,
            tr_text("Очистка кэша"),
            tr_format("Очистить весь кэш слоя «{}»?", layer.name)
            + "\n\n"
            + tr_text(
                "Будут удалены все закэшированные тайлы слоя. Продолжить?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        tile_format = (
            "image/png"
            if "image/png" in layer.mime_formats or not layer.mime_formats
            else layer.mime_formats[0]
        )
        errors: List[str] = []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for subset in layer.grid_subsets:
                bounds = subset.extent_coords or layer.bbox_coords
                zoom_stop = (
                    max(0, subset.zoom_levels - 1)
                    if subset.zoom_levels > 0
                    else 30
                )
                try:
                    self._client.truncate_gwc_layer(
                        layer.name,
                        srs=subset.srs or layer.crs,
                        bounds=bounds,
                        zoom_start=0,
                        zoom_stop=zoom_stop,
                        tile_format=tile_format,
                    )
                except (GeoServerError, ValueError, OSError) as error:
                    errors.append(str(error))
        finally:
            QApplication.restoreOverrideCursor()

        if errors:
            message = "Не удалось очистить кэш слоя «{}»: {}".format(
                layer.name, "; ".join(errors)
            )
            self.set_message(message, ERROR_COLOR)
            self._show_error(message)
            return

        layer.last_truncate = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._fill_table()
        self._apply_filter()
        message = "Кэш слоя «{}» очищен.".format(layer.name)
        self.set_message(message, CONNECTED_COLOR)
        QMessageBox.information(
            self, tr_text("ZGeo-GS — кэш GWC"), tr_text(message)
        )

    def _seed_layer(self, layer: GwcLayerInfo) -> None:
        if self._client is None:
            self._show_error(
                "Сначала подключитесь к GeoServer на вкладке «Соединение»."
            )
            return
        if not layer.grid_subsets:
            self._show_error("У слоя нет доступных наборов gridset.")
            return

        dialog = SeedCacheDialog(layer, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        subset: Optional[GwcGridSubset] = values["subset"]
        if subset is None:
            self._show_error("У слоя нет доступных наборов gridset.")
            return
        zoom_start = int(values["zoom_start"])
        zoom_stop = int(values["zoom_stop"])
        if zoom_start > zoom_stop:
            self._show_error(
                "Некорректный диапазон zoom: начальный уровень "
                "больше конечного."
            )
            return

        tile_format = values["tile_format"]
        thread_count = int(values["thread_count"])
        question = (
            tr_format("Запустить seed кэша слоя «{}»?", layer.name)
            + "\n\n"
            + tr_format(
                "Будут сгенерированы тайлы для gridset «{}», "
                "zoom {}–{}, формат {}. Продолжить?",
                subset.gridset_name,
                zoom_start,
                zoom_stop,
                tile_format,
            )
        )
        answer = QMessageBox.question(
            self,
            tr_text("Seed кэша слоя"),
            question,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._client.seed_gwc_layer(
                layer.name,
                srs=subset.srs or layer.crs,
                bounds=subset.extent_coords or layer.bbox_coords,
                zoom_start=zoom_start,
                zoom_stop=zoom_stop,
                tile_format=tile_format,
                thread_count=thread_count,
            )
        except (GeoServerError, ValueError, OSError) as error:
            message = "Не удалось запустить seed кэша слоя «{}»: {}".format(
                layer.name, error
            )
            QApplication.restoreOverrideCursor()
            self.set_message(message, ERROR_COLOR)
            self._show_error(message)
            return
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()

        message = "Seed кэша запущен для слоя «{}».".format(layer.name)
        self.set_message(message, CONNECTED_COLOR)
        QMessageBox.information(
            self, tr_text("ZGeo-GS — кэш GWC"), tr_text(message)
        )
