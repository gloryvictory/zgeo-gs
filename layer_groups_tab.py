"""Вкладка «Группы слоёв»: глобальные и workspace-группы GeoServer."""

from __future__ import annotations

from typing import Any, Sequence

from qgis.PyQt.QtCore import pyqtSignal

from .geoserver_client import LayerGroupInfo
from .table_tab import TableTab


class LayerGroupsTab(TableTab):
    """Вкладка со списком групп слоёв GeoServer и подробностями."""

    preview_requested = pyqtSignal(object)

    COLUMNS = (
        ("Группа", 150),
        ("Рабочая область", 120),
        ("Режим", 85),
        ("Заголовок", 180),
        ("Слои группы", 210),
        ("Стили группы", 150),
        ("SRS", 100),
        ("BBox", 220),
        ("Опубликована", 100),
        ("Создана", 170),
        ("Изменена", 170),
        ("Описание", 220),
    )
    SEARCH_PLACEHOLDER = "Быстрый поиск по группам слоёв…"
    SEARCH_TOOLTIP = "Скрыть строки, которые не содержат введённый текст"
    REFRESH_TOOLTIP = "Повторно запросить группы слоёв у GeoServer"
    EXPORT_TOOLTIP = (
        "Экспортировать видимые строки таблицы групп слоёв в Excel или HTML"
    )
    EXPORT_PREFIX = "layer-groups"
    EXPORT_SHEET = "Группы слоёв"
    EXPORT_TITLE = "Группы слоёв GeoServer"
    LOADING_MESSAGE = "Загрузка групп слоёв…"
    EMPTY_MESSAGE = "Группы слоёв не загружены."
    COUNT_TEMPLATE = "Групп слоёв: {}"

    def _add_context_actions(self, menu) -> None:
        group = self._selected_row_object()
        if group is not None:
            action = menu.addAction("Предпросмотр (GetMap)")
            action.setToolTip(
                "Открыть изображение WMS GetMap группы слоёв в браузере"
            )
            action.triggered.connect(
                lambda _checked=False, current=group: (
                    self.preview_requested.emit(current)
                )
            )

    def set_layer_groups(self, groups: Sequence[LayerGroupInfo]) -> None:
        self.set_rows(groups)

    def _row_values(self, row_obj: Any) -> Sequence[str]:
        group: LayerGroupInfo = row_obj
        return (
            group.name,
            group.workspace_text,
            group.mode or "—",
            group.title,
            group.layers_text,
            group.styles_text,
            group.crs or "—",
            group.bbox or "—",
            group.advertised_text,
            group.created or "—",
            group.modified or "—",
            group.description,
        )
