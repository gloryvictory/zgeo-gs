"""Модуль GeoServer REST-клиента: models"""

from __future__ import annotations

try:
    from ..i18n import format_bytes, tr_text
except ImportError:  # автономный импорт в тестах
    from i18n import format_bytes, tr_text

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

@dataclass
class GwcLayerInfo:
    """Сведения о слое кэша GeoWebCache."""

    name: str
    workspace: str = ""
    enabled: Optional[bool] = None
    in_memory: Optional[bool] = None
    grid_subsets: List[GwcGridSubset] = field(default_factory=list)
    crs: str = ""
    bbox: str = ""
    bbox_coords: List[float] = field(default_factory=list)
    srs_number: Optional[int] = None
    mime_formats: List[str] = field(default_factory=list)
    cache_size: str = ""
    last_truncate: str = ""
    error: str = ""

    @property
    def workspace_text(self) -> str:
        return self.workspace or "—"

    @property
    def gridsets(self) -> List[str]:
        return [subset.gridset_name for subset in self.grid_subsets]

    @property
    def gridsets_text(self) -> str:
        names = [name for name in self.gridsets if name]
        return ", ".join(names) if names else "—"

    @property
    def mime_formats_text(self) -> str:
        return ", ".join(self.mime_formats) if self.mime_formats else "—"

    @property
    def enabled_text(self) -> str:
        if self.enabled is None:
            return "—"
        return tr_text("Да" if self.enabled else "Нет")

    @property
    def cache_size_text(self) -> str:
        return self.cache_size or "—"

    @property
    def last_truncate_text(self) -> str:
        return self.last_truncate or "—"

@dataclass
class StyleInfo:
    """Сведения об одном стиле GeoServer."""

    name: str
    workspace: str = ""
    format: str = ""
    language_version: str = ""
    filename: str = ""
    modified: str = ""
    error: str = ""

    @property
    def workspace_text(self) -> str:
        """Рабочая область стиля или «—» для глобального стиля."""

        return self.workspace or "—"

@dataclass
class LayerInfo:
    """Подробные сведения об одном слое GeoServer."""

    name: str
    resource_name: str = ""
    workspace: str = ""
    type: str = ""
    srs: str = ""
    native_srs: str = ""
    native_name: str = ""
    title: str = ""
    default_style: str = ""
    styles: List[str] = field(default_factory=list)
    store: str = ""
    db_type: str = ""
    host: str = ""
    port: str = ""
    database: str = ""
    schema: str = ""
    db_user: str = ""
    modified: str = ""
    error: str = ""
    in_gwc: bool = False
    native_bbox: List[float] = field(default_factory=list)
    latlon_bbox: List[float] = field(default_factory=list)

    @property
    def styles_text(self) -> str:
        """Список стилей одной строкой для таблицы."""

        return ", ".join(self.styles)

    @property
    def is_vector(self) -> bool:
        """Является ли слой векторным (по типу GeoServer)."""

        return self.type == "Векторный"

    @property
    def gwc_text(self) -> str:
        """Наличие слоя в кэше GeoWebCache: «Да» или «Нет»."""

        return tr_text("Да" if self.in_gwc else "Нет")

@dataclass
class StoreInfo:
    """Сведения об одном хранилище GeoServer."""

    name: str
    workspace: str = ""
    kind: str = ""
    type: str = ""
    enabled: Optional[bool] = None
    description: str = ""
    host: str = ""
    port: str = ""
    database: str = ""
    schema: str = ""
    user: str = ""
    url: str = ""
    modified: str = ""
    error: str = ""

    @property
    def enabled_text(self) -> str:
        """Включено ли хранилище: «Да», «Нет» или «—»."""

        if self.enabled is None:
            return "—"
        return tr_text("Да" if self.enabled else "Нет")

    @property
    def workspace_text(self) -> str:
        return self.workspace or "—"

@dataclass
class WorkspaceInfo:
    """Сведения об одной рабочей области GeoServer."""

    name: str
    isolated: Optional[bool] = None
    created: str = ""
    data_stores: List[str] = field(default_factory=list)
    coverage_stores: List[str] = field(default_factory=list)
    wms_stores: List[str] = field(default_factory=list)
    wmts_stores: List[str] = field(default_factory=list)
    error: str = ""

    @property
    def isolated_text(self) -> str:
        """Изолированность рабочей области: «Да», «Нет» или «—»."""

        if self.isolated is None:
            return "—"
        return tr_text("Да" if self.isolated else "Нет")

    @staticmethod
    def _stores_text(names: List[str]) -> str:
        return ", ".join(names) if names else "—"

    @property
    def data_stores_text(self) -> str:
        return self._stores_text(self.data_stores)

    @property
    def coverage_stores_text(self) -> str:
        return self._stores_text(self.coverage_stores)

    @property
    def wms_stores_text(self) -> str:
        return self._stores_text(self.wms_stores)

    @property
    def wmts_stores_text(self) -> str:
        return self._stores_text(self.wmts_stores)

@dataclass
class ResourceCatalog:
    """Результат загрузки ресурсов GeoServer через REST API."""

    resources: List[ResourceInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)

@dataclass
class StyleCatalog:
    """Результат загрузки стилей через REST API."""

    styles: List[StyleInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)

@dataclass
class WorkspaceCatalog:
    """Результат загрузки рабочих областей через REST API."""

    workspaces: List[WorkspaceInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)

@dataclass
class GeoServerInfo:
    """Информация, полученная из REST API GeoServer."""

    server_url: str
    version: Dict[str, str] = field(default_factory=dict)
    status: List[Tuple[str, str]] = field(default_factory=list)
    workspaces: List[str] = field(default_factory=list)
    layers: List[str] = field(default_factory=list)
    fetched_at: datetime = field(default_factory=datetime.now)
    warnings: List[str] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def version_number(self) -> str:
        """Версия GeoServer или пустая строка."""

        return self.version.get("Version", "")

@dataclass
class GwcGridSubset:
    """Набор сеток, назначенный слою кэша."""

    gridset_name: str
    srs: str = ""
    srs_number: Optional[int] = None
    extent_coords: List[float] = field(default_factory=list)
    bbox: str = ""
    zoom_levels: int = 0

@dataclass
class GwcDiskQuota:
    """Глобальная конфигурация квоты диска GWC."""

    enabled: Optional[bool] = None
    quota_bytes: Optional[int] = None
    used_bytes: Optional[int] = None
    cleanup_frequency: str = ""
    cleanup_units: str = ""
    policy: str = ""
    max_concurrent_cleanups: str = ""

    @property
    def enabled_text(self) -> str:
        if self.enabled is None:
            return "—"
        return tr_text("Да" if self.enabled else "Нет")

    @property
    def quota_text(self) -> str:
        return format_bytes(self.quota_bytes) or "—"

@dataclass
class LayerGroupCatalog:
    """Результат загрузки групп слоёв через REST API."""

    groups: List[LayerGroupInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)

@dataclass
class ResourceInfo:
    """Сведения о типе объектов или покрытии GeoServer."""

    name: str
    workspace: str = ""
    store: str = ""
    kind: str = ""
    native_name: str = ""
    title: str = ""
    type: str = ""
    srs: str = ""
    bbox: str = ""
    attributes_count: Optional[int] = None
    dimension_names: List[str] = field(default_factory=list)
    parameters: List[str] = field(default_factory=list)
    enabled: Optional[bool] = None
    advertised: Optional[bool] = None
    modified: str = ""
    error: str = ""

    @property
    def kind_text(self) -> str:
        return tr_text(self.kind)

    @property
    def enabled_text(self) -> str:
        if self.enabled is None:
            return "—"
        return tr_text("Да" if self.enabled else "Нет")

    @property
    def advertised_text(self) -> str:
        if self.advertised is None:
            return "—"
        return tr_text("Да" if self.advertised else "Нет")

    @property
    def attributes_text(self) -> str:
        if self.attributes_count is None:
            return "—"
        return str(self.attributes_count)

    @property
    def dimensions_text(self) -> str:
        if not self.dimension_names:
            return "—"
        return "{}: {}".format(
            len(self.dimension_names), ", ".join(self.dimension_names)
        )

    @property
    def parameters_text(self) -> str:
        return ", ".join(self.parameters) if self.parameters else "—"

@dataclass
class GwcGridsetInfo:
    """Сведения о наборе сеток GeoWebCache."""

    name: str
    srs: str = ""
    srs_number: Optional[int] = None
    extent_coords: List[float] = field(default_factory=list)
    bbox: str = ""
    zoom_levels: int = 0

@dataclass
class LayerCatalog:
    """Результат загрузки слоёв через REST API."""

    layers: List[LayerInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)

@dataclass
class StoreCatalog:
    """Результат загрузки хранилищ через REST API."""

    stores: List[StoreInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)

@dataclass
class GwcCatalog:
    """Результат загрузки кэша GeoWebCache через REST API."""

    layers: List[GwcLayerInfo] = field(default_factory=list)
    gridsets: List[str] = field(default_factory=list)
    quota: GwcDiskQuota = field(default_factory=GwcDiskQuota)
    warnings: List[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.layers)

    @property
    def gridsets_count(self) -> int:
        return len(self.gridsets)

@dataclass
class LayerGroupInfo:
    """Сведения об одной группе слоёв GeoServer."""

    name: str
    workspace: str = ""
    mode: str = ""
    title: str = ""
    description: str = ""
    layers: List[str] = field(default_factory=list)
    styles: List[str] = field(default_factory=list)
    crs: str = ""
    bbox: str = ""
    advertised: Optional[bool] = None
    created: str = ""
    modified: str = ""
    error: str = ""

    @property
    def workspace_text(self) -> str:
        return self.workspace or "—"

    @property
    def layers_text(self) -> str:
        return ", ".join(self.layers) if self.layers else "—"

    @property
    def styles_text(self) -> str:
        return ", ".join(self.styles) if self.styles else "—"

    @property
    def advertised_text(self) -> str:
        if self.advertised is None:
            return "—"
        return tr_text("Да" if self.advertised else "Нет")
