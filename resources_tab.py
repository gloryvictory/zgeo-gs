"""Вкладка «Ресурсы»: типы объектов и покрытия GeoServer."""

from __future__ import annotations

from typing import Any, Sequence

from .geoserver_client import ResourceInfo
from .table_tab import TableTab


class ResourcesTab(TableTab):
    """Вкладка с подробными сведениями о ресурсах GeoServer."""

    COLUMNS = (
        ("Ресурс", 150),
        ("Рабочая область", 120),
        ("Хранилище", 140),
        ("Вид", 120),
        ("Нативное имя", 140),
        ("Заголовок", 180),
        ("Тип", 110),
        ("SRS", 95),
        ("BBox", 210),
        ("Атрибутов", 90),
        ("Размерность", 160),
        ("Параметры", 180),
        ("Включён", 85),
        ("Опубликован", 100),
        ("Изменён", 170),
    )
    SEARCH_PLACEHOLDER = "Быстрый поиск по ресурсам…"
    SEARCH_TOOLTIP = "Скрыть строки, которые не содержат введённый текст"
    REFRESH_TOOLTIP = "Повторно запросить ресурсы у GeoServer"
    EXPORT_TOOLTIP = (
        "Экспортировать видимые строки таблицы ресурсов в Excel или HTML"
    )
    EXPORT_PREFIX = "resources"
    EXPORT_SHEET = "Ресурсы"
    EXPORT_TITLE = "Ресурсы GeoServer"
    LOADING_MESSAGE = "Загрузка ресурсов…"
    EMPTY_MESSAGE = "Ресурсы не загружены."
    COUNT_TEMPLATE = "Ресурсов: {}"

    def set_resources(self, resources: Sequence[ResourceInfo]) -> None:
        self.set_rows(resources)

    def _row_values(self, row_obj: Any) -> Sequence[str]:
        resource: ResourceInfo = row_obj
        return (
            resource.name,
            resource.workspace or "—",
            resource.store or "—",
            resource.kind_text,
            resource.native_name or "—",
            resource.title,
            resource.type or "—",
            resource.srs or "—",
            resource.bbox or "—",
            resource.attributes_text,
            resource.dimensions_text,
            resource.parameters_text,
            resource.enabled_text,
            resource.advertised_text,
            resource.modified or "—",
        )
