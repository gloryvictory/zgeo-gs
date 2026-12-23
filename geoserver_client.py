"""REST-клиент GeoServer без зависимостей от QGIS.

Клиент обращается к GeoServer REST API по HTTP(S) с Basic-аутентификацией.
Используется только стандартная библиотека Python, поэтому модуль можно
тестировать обычным интерпретатором без запуска QGIS.
"""

from __future__ import annotations

import base64
import json
import math
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from urllib.request import Request, urlopen

try:
    from .i18n import format_bytes, tr_text
except ImportError:  # автономный импорт в тестах без пакета
    from i18n import format_bytes, tr_text

DEFAULT_SERVER = "http://localhost:8080/geoserver"
DEFAULT_LOGIN = "admin"
DEFAULT_PASSWORD = "geoserver"
DEFAULT_TIMEOUT = 10.0

# Сколько слоёв обогащать подробностями за один запрос и сколько HTTP-запросов
# выполнять параллельно. Ограничение защищает большие каталоги от сотен
# последовательных обращений к серверу.
MAX_LAYER_DETAILS = 200
LAYER_DETAIL_WORKERS = 8

# Сколько стилей обогащать подробностями за один запрос и сколько запросов
# выполнять параллельно (аналогично слоям).
MAX_STYLE_DETAILS = 300
STYLE_DETAIL_WORKERS = 8

# Рабочие области и их хранилища (data/coverage/WMS/WMTS).
MAX_WORKSPACE_DETAILS = 300
WORKSPACE_DETAIL_WORKERS = 8
WORKSPACE_STORE_FIELDS = (
    ("data_stores", "dataStores", "dataStore"),
    ("coverage_stores", "coverageStores", "coverageStore"),
    ("wms_stores", "wmsStores", "wmsStore"),
    ("wmts_stores", "wmtsStores", "wmtsStore"),
)

# Хранилища всех видов и ограничение на сбор подробностей.
MAX_STORE_DETAILS = 300
STORE_DETAIL_WORKERS = 8
# Группы слоёв, ресурсы (типы объектов и покрытия) и кэш GeoWebCache.
MAX_LAYER_GROUP_DETAILS = 300
LAYER_GROUP_DETAIL_WORKERS = 8
MAX_RESOURCE_DETAILS = 300
RESOURCE_DETAIL_WORKERS = 8
MAX_GWC_DETAILS = 300
GWC_DETAIL_WORKERS = 8

STORE_KINDS = (
    ("data", "datastores", "dataStores", "dataStore", "Хранилище данных"),
    (
        "coverage",
        "coveragestores",
        "coverageStores",
        "coverageStore",
        "Хранилище покрытий",
    ),
    ("wms", "wmsstores", "wmsStores", "wmsStore", "WMS-хранилище"),
    ("wmts", "wmtsstores", "wmtsStores", "wmtsStore", "WMTS-хранилище"),
)

RESOURCE_KINDS = (
    (
        "feature",
        "datastores",
        "dataStores",
        "dataStore",
        "featuretypes.json",
        "featureTypes",
        "featureType",
        "Тип объектов",
    ),
    (
        "coverage",
        "coveragestores",
        "coverageStores",
        "coverageStore",
        "coverages.json",
        "coverages",
        "coverage",
        "Покрытие",
    ),
)


class GeoServerError(Exception):
    """Базовая ошибка взаимодействия с GeoServer."""


class GeoServerConnectionError(GeoServerError):
    """Сервер недоступен: сеть, DNS, таймаут."""


class GeoServerAuthError(GeoServerError):
    """Сервер отклонил логин или пароль."""


class GeoServerResponseError(GeoServerError):
    """Сервер вернул ошибку или неожиданный ответ."""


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


_TYPE_LABELS = {
    "VECTOR": "Векторный",
    "RASTER": "Растровый",
    "WMS": "WMS",
    "WMTS": "WMTS",
    "LAYERGROUP": "Группа слоёв",
}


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
class LayerCatalog:
    """Результат загрузки слоёв через REST API."""

    layers: List[LayerInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)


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
class StyleCatalog:
    """Результат загрузки стилей через REST API."""

    styles: List[StyleInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)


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
class WorkspaceCatalog:
    """Результат загрузки рабочих областей через REST API."""

    workspaces: List[WorkspaceInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)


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
class StoreCatalog:
    """Результат загрузки хранилищ через REST API."""

    stores: List[StoreInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)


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
class ResourceCatalog:
    """Результат загрузки ресурсов GeoServer через REST API."""

    resources: List[ResourceInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)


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
class GwcGridSubset:
    """Набор сеток, назначенный слою кэша."""

    gridset_name: str
    srs: str = ""
    srs_number: Optional[int] = None
    extent_coords: List[float] = field(default_factory=list)
    bbox: str = ""
    zoom_levels: int = 0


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


def normalize_server_url(value: str) -> str:
    """Привести адрес GeoServer к виду ``http://host/context``.

    Поддерживаются адреса без схемы (``localhost:8080/geoserver``), адреса с
    завершающим слешем и полные адреса REST API (``.../geoserver/rest``).
    """

    text = (value or "").strip()
    if not text:
        raise ValueError("Укажите имя сервера GeoServer.")

    if "://" not in text:
        text = "http://" + text

    parts = urlsplit(text)
    if parts.scheme not in ("http", "https"):
        raise ValueError(
            "Адрес сервера должен начинаться с http:// или https://."
        )
    if not parts.netloc or not parts.hostname:
        raise ValueError("В адресе сервера не указан хост.")
    if any(character.isspace() for character in parts.netloc):
        raise ValueError("Адрес сервера не должен содержать пробелы.")
    if parts.username is not None or parts.password is not None:
        raise ValueError(
            "Укажите логин и пароль в отдельных полях, а не в адресе сервера."
        )
    try:
        parts.port
    except ValueError as error:
        raise ValueError("В адресе сервера указан некорректный порт.") from error

    path = parts.path.rstrip("/")
    if path.endswith("/web"):
        path = path[: -len("/web")].rstrip("/")

    # Если вставили полный путь REST API, оставляем только контекст GeoServer.
    segments = [segment for segment in path.split("/") if segment]
    if "rest" in segments:
        path = "/" + "/".join(segments[: segments.index("rest")])
        path = path.rstrip("/")

    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


class GeoServerClient:
    """Минимальный клиент GeoServer REST API."""

    def __init__(
        self,
        server: str,
        login: str = DEFAULT_LOGIN,
        password: str = DEFAULT_PASSWORD,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.server_url = normalize_server_url(server)
        self.login = (login or "").strip()
        self.password = password or ""
        self.timeout = timeout
        self.rest_url = self.server_url + "/rest"

    def endpoint(self, path: str) -> str:
        """Полный адрес REST-ресурса."""

        return "{}/{}".format(self.rest_url, path.lstrip("/"))

    def gwc_endpoint(self, path: str) -> str:
        """Полный адрес REST-ресурса GeoWebCache (GWC)."""

        return "{}/gwc/rest/{}".format(
            self.server_url, path.lstrip("/")
        )

    def _headers(self, accept: str = "application/json") -> Dict[str, str]:
        headers = {
            "Accept": accept,
            "User-Agent": "ZGeo-GS/QGIS",
        }
        if self.login:
            credentials = "{}:{}".format(self.login, self.password)
            token = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
            headers["Authorization"] = "Basic " + token
        return headers

    @staticmethod
    def _http_error_detail(error: HTTPError) -> str:
        try:
            body = error.read(2048)
        except OSError:
            return ""
        if not body:
            return ""
        text = body.decode("utf-8", errors="replace")
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > 300:
            text = text[:300].rstrip() + "…"
        return text

    def _get(self, path: str) -> bytes:
        return self._get_url(self.endpoint(path), "REST-ресурс")

    def _get_url(
        self,
        url: str,
        resource_label: str = "REST-ресурс",
        accept: str = "application/json",
    ) -> bytes:
        request = Request(
            url,
            headers=self._headers(accept),
            method="GET",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except HTTPError as error:
            detail = self._http_error_detail(error)
            if error.code == 401:
                raise GeoServerAuthError(
                    "Сервер отклонил логин или пароль (HTTP 401)."
                ) from error
            if error.code == 403:
                raise GeoServerAuthError(
                    "Доступ запрещён (HTTP 403). Проверьте права пользователя."
                ) from error
            if error.code == 404:
                raise GeoServerResponseError(
                    "{} не найден (HTTP 404). "
                    "Проверьте адрес и контекст GeoServer.".format(
                        resource_label
                    )
                ) from error
            message = "Сервер вернул ошибку HTTP {}.".format(error.code)
            if detail:
                message += " " + detail
            raise GeoServerResponseError(message) from error
        except (URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, (socket.timeout, TimeoutError)) or isinstance(
                error, (socket.timeout, TimeoutError)
            ):
                raise GeoServerConnectionError(
                    "Превышено время ожидания ответа сервера."
                ) from error
            raise GeoServerConnectionError(
                "Не удалось подключиться к серверу: {}.".format(reason)
            ) from error
        except ValueError as error:
            raise GeoServerConnectionError(
                "Некорректный адрес сервера: {}.".format(error)
            ) from error

    def _get_json(self, path: str) -> Dict[str, Any]:
        raw = self._get(path)
        if not raw.strip():
            raise GeoServerResponseError(
                "Сервер вернул пустой ответ на запрос /rest/{}.".format(path)
            )
        try:
            payload = json.loads(_decode_json(raw))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise GeoServerResponseError(
                "Сервер вернул не JSON на запрос /rest/{}.".format(path)
            ) from error
        if not isinstance(payload, dict):
            raise GeoServerResponseError(
                "Неожиданный формат JSON в ответе /rest/{}.".format(path)
            )
        return payload

    def _get_json_url_any(
        self, url: str, resource_label: str, path_label: str
    ) -> Any:
        raw = self._get_url(url, resource_label)
        if not raw.strip():
            raise GeoServerResponseError(
                "Сервер вернул пустой ответ на запрос {}.".format(path_label)
            )
        try:
            return json.loads(_decode_json(raw))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise GeoServerResponseError(
                "Сервер вернул не JSON на запрос {}.".format(path_label)
            ) from error

    def _get_gwc_json(self, path: str) -> Any:
        return self._get_json_url_any(
            self.gwc_endpoint(path),
            "GWC-ресурс",
            "/gwc/rest/" + path,
        )

    def _post_gwc_json(self, path: str, payload: Any) -> Any:
        url = self.gwc_endpoint(path)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = self._headers()
        headers["Content-Type"] = "application/json"
        request = Request(url, data=body, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except HTTPError as error:
            detail = self._http_error_detail(error)
            if error.code == 401:
                raise GeoServerAuthError(
                    "Сервер отклонил логин или пароль (HTTP 401)."
                ) from error
            if error.code == 403:
                raise GeoServerAuthError(
                    "Доступ запрещён (HTTP 403). Проверьте права пользователя."
                ) from error
            if error.code == 404:
                raise GeoServerResponseError(
                    "GWC-ресурс не найден (HTTP 404). "
                    "Проверьте адрес и контекст GeoServer."
                ) from error
            message = "Сервер вернул ошибку HTTP {}.".format(error.code)
            if detail:
                message += " " + detail
            raise GeoServerResponseError(message) from error
        except (URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, (socket.timeout, TimeoutError)) or isinstance(
                error, (socket.timeout, TimeoutError)
            ):
                raise GeoServerConnectionError(
                    "Превышено время ожидания ответа сервера."
                ) from error
            raise GeoServerConnectionError(
                "Не удалось подключиться к серверу: {}.".format(reason)
            ) from error
        except ValueError as error:
            raise GeoServerConnectionError(
                "Некорректный адрес сервера: {}.".format(error)
            ) from error
        if not raw.strip():
            return None
        try:
            return json.loads(_decode_json(raw))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return raw.decode("utf-8", errors="replace")

    def fetch_info(self) -> GeoServerInfo:
        """Получить версию, состояние, рабочие области и слои.

        Ответ ``about/version.json`` обязателен: он подтверждает соединение и
        правильность логина с паролем. Остальные запросы необязательны — если
        пользователю не хватает прав, информация по ним пропускается с
        предупреждением.
        """

        version_payload = self._get_json("about/version.json")
        version = _parse_version(version_payload)
        info = GeoServerInfo(
            server_url=self.server_url,
            version=version,
            fetched_at=datetime.now(),
        )
        info.raw["about/version.json"] = version_payload
        if not version:
            info.warnings.append(
                "Сервер вернул ответ без сведений о версии GeoServer."
            )

        optional_requests = (
            (
                "about/status.json",
                "состояние компонентов",
                lambda payload: _parse_status(payload),
                "status",
            ),
            (
                "workspaces.json",
                "рабочие области",
                lambda payload: _names_from(payload, "workspaces", "workspace"),
                "workspaces",
            ),
            (
                "layers.json",
                "слои",
                lambda payload: _names_from(payload, "layers", "layer"),
                "layers",
            ),
        )

        for path, label, parser, attribute in optional_requests:
            try:
                payload = self._get_json(path)
            except GeoServerError as error:
                info.warnings.append(
                    "Не удалось получить {}: {}".format(label, error)
                )
                continue
            info.raw[path] = payload
            try:
                setattr(info, attribute, parser(payload))
            except (TypeError, ValueError, KeyError) as error:
                info.warnings.append(
                    "Не удалось разобрать ответ /rest/{}: {}".format(path, error)
                )

        return info

    def fetch_workspaces(
        self, limit: int = MAX_WORKSPACE_DETAILS
    ) -> WorkspaceCatalog:
        """Загрузить рабочие области GeoServer и сведения о них.

        Список берётся из ``/rest/workspaces.json``. Для каждой рабочей области
        запрашивается описание (изолированность, дата создания, ссылки на
        хранилища), затем — списки хранилищ данных, покрытий, WMS и WMTS.
        Подробности собираются для первых ``limit`` рабочих областей; при
        ``limit <= 0`` ограничение отключается. Ошибка описания не убирает
        строку из списка: она сохраняется в :attr:`WorkspaceInfo.error`.
        """

        payload = self._get_json("workspaces.json")
        entries = _workspace_list_items(payload)
        catalog = WorkspaceCatalog(total=len(entries))
        if not entries:
            return catalog

        selected = entries[:limit] if limit > 0 else entries
        if len(selected) < len(entries):
            catalog.warnings.append(
                "Подробности получены для первых {} из {} "
                "рабочих областей.".format(len(selected), len(entries))
            )

        workers = min(WORKSPACE_DETAIL_WORKERS, len(selected))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(self._fetch_workspace, selected))

        store_requests: List[Tuple[str, str, str]] = []
        seen_paths: Set[str] = set()
        for _info, links in results:
            for field_name, section, child in WORKSPACE_STORE_FIELDS:
                path = links.get(field_name, "")
                if path and path not in seen_paths:
                    seen_paths.add(path)
                    store_requests.append((path, section, child))

        store_names: Dict[str, List[str]] = {}
        if store_requests:
            workers = min(WORKSPACE_DETAIL_WORKERS, len(store_requests))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                values = list(
                    executor.map(self._fetch_store_names, store_requests)
                )
            for request, value in zip(store_requests, values):
                store_names[request[0]] = value

        for info, links in results:
            for field_name, _section, _child in WORKSPACE_STORE_FIELDS:
                path = links.get(field_name, "")
                setattr(info, field_name, list(store_names.get(path, [])))
            catalog.workspaces.append(info)

        if len(selected) < len(entries):
            catalog.workspaces.extend(
                WorkspaceInfo(name=name)
                for name, _href in entries[len(selected):]
            )

        failed = sum(1 for workspace in catalog.workspaces if workspace.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить сведения о {} рабочих областях.".format(
                    failed
                )
            )
        return catalog

    def _fetch_workspace(
        self, row: Tuple[str, str]
    ) -> Tuple[WorkspaceInfo, Dict[str, str]]:
        """Запросить описание рабочей области и ссылки на её хранилища."""

        name, href = row
        info = WorkspaceInfo(name=name)
        path = _relative_rest_path(href)
        if not path:
            path = "workspaces/{}.json".format(quote(name, safe=""))
        try:
            payload = self._get_json(path)
        except GeoServerError as error:
            info.error = str(error)
            return info, {}

        workspace = payload.get("workspace")
        if not isinstance(workspace, dict):
            info.error = "Неожиданный формат описания рабочей области."
            return info, {}

        _apply_workspace_details(info, workspace)
        encoded = quote(info.name or name, safe="")
        links = {
            "data_stores": _relative_rest_path(
                _as_text(workspace.get("dataStores"))
            ),
            "coverage_stores": _relative_rest_path(
                _as_text(workspace.get("coverageStores"))
            ),
            "wms_stores": _relative_rest_path(
                _as_text(workspace.get("wmsStores"))
            ),
            "wmts_stores": _relative_rest_path(
                _as_text(workspace.get("wmtsStores"))
            ),
        }
        fallbacks = {
            "data_stores": "workspaces/{}/datastores.json".format(encoded),
            "coverage_stores": "workspaces/{}/coveragestores.json".format(
                encoded
            ),
            "wms_stores": "workspaces/{}/wmsstores.json".format(encoded),
            "wmts_stores": "workspaces/{}/wmtsstores.json".format(encoded),
        }
        for field_name, fallback in fallbacks.items():
            if not links[field_name]:
                links[field_name] = fallback
        return info, links

    def _fetch_store_names(
        self, request: Tuple[str, str, str]
    ) -> List[str]:
        """Имена хранилищ рабочей области; при ошибке — пустой список."""

        path, section, child = request
        try:
            payload = self._get_json(path)
        except GeoServerError:
            return []
        return _names_from(payload, section, child)

    def fetch_stores(self, limit: int = MAX_STORE_DETAILS) -> StoreCatalog:
        """Загрузить хранилища всех рабочих областей GeoServer.

        Для каждой рабочей области запрашиваются списки хранилищ данных,
        покрытий, WMS и WMTS. Затем для каждого хранилища загружается описание:
        тип, включённость, дата изменения, параметры подключения и URL. Списки
        и описания запрашиваются параллельно. Подробности собираются для первых
        ``limit`` хранилищ; при ``limit <= 0`` ограничение отключается.
        Ошибка описания не убирает строку: она сохраняется в
        :attr:`StoreInfo.error`.
        """

        payload = self._get_json("workspaces.json")
        workspaces = _workspace_list_items(payload)
        if not workspaces:
            return StoreCatalog()

        list_requests = [
            (workspace, spec)
            for workspace, _href in workspaces
            for spec in STORE_KINDS
        ]
        workers = min(STORE_DETAIL_WORKERS, len(list_requests))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            lists = list(executor.map(self._fetch_store_list, list_requests))

        refs = []
        seen: Set[Tuple[str, str, str]] = set()
        for workspace, spec, entries in lists:
            for name, href in entries:
                key = (workspace, spec[0], name)
                if key in seen:
                    continue
                seen.add(key)
                refs.append((workspace, spec, name, href))
        refs.sort(
            key=lambda ref: (
                ref[0].casefold(),
                STORE_KINDS.index(ref[1]),
                ref[2].casefold(),
            )
        )

        catalog = StoreCatalog(total=len(refs))
        if not refs:
            return catalog

        selected = refs[:limit] if limit > 0 else refs
        if len(selected) < len(refs):
            catalog.warnings.append(
                "Подробности получены для первых {} из {} хранилищ.".format(
                    len(selected), len(refs)
                )
            )

        workers = min(STORE_DETAIL_WORKERS, len(selected))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            catalog.stores = list(
                executor.map(self._fetch_store_info, selected)
            )

        if len(selected) < len(refs):
            catalog.stores.extend(
                StoreInfo(
                    name=name,
                    workspace=workspace,
                    kind=spec[4],
                )
                for workspace, spec, name, _href in refs[len(selected):]
            )

        failed = sum(1 for store in catalog.stores if store.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить сведения о {} хранилищах.".format(failed)
            )
        return catalog

    def _fetch_store_list(
        self, request: Tuple[str, Tuple[str, str, str, str, str]]
    ) -> Tuple[str, Tuple[str, str, str, str, str], List[Tuple[str, str]]]:
        """Запросить список одного вида хранилищ рабочей области."""

        workspace, spec = request
        segment = spec[1]
        section = spec[2]
        child = spec[3]
        path = "workspaces/{}/{}.json".format(
            quote(workspace, safe=""), segment
        )
        try:
            payload = self._get_json(path)
        except GeoServerError:
            return workspace, spec, []
        return workspace, spec, _store_list_items(payload, section, child)

    def _fetch_store_info(
        self, ref: Tuple[str, Tuple[str, str, str, str, str], str, str]
    ) -> StoreInfo:
        """Запросить подробности одного хранилища."""

        workspace, spec, name, href = ref
        kind_key = spec[0]
        segment = spec[1]
        container_key = spec[3]
        info = StoreInfo(name=name, workspace=workspace, kind=spec[4])

        path = _relative_rest_path(href)
        if not path:
            path = "workspaces/{}/{}/{}.json".format(
                quote(workspace, safe=""),
                segment,
                quote(name, safe=""),
            )
        try:
            payload = self._get_json(path)
        except GeoServerError as error:
            info.error = str(error)
            return info

        store = payload.get(container_key)
        if not isinstance(store, dict):
            info.error = "Неожиданный формат описания хранилища."
            return info
        _apply_store_info(info, store, kind_key)
        return info

    def fetch_layer_groups(
        self, limit: int = MAX_LAYER_GROUP_DETAILS
    ) -> LayerGroupCatalog:
        """Загрузить глобальные и workspace-группы слоёв GeoServer."""

        global_error: Optional[GeoServerError] = None
        entries: List[Tuple[str, str, str]] = []
        try:
            global_payload = self._get_json("layergroups.json")
        except GeoServerError as error:
            global_error = error
        else:
            for name, href in _store_list_items(
                global_payload, "layerGroups", "layerGroup"
            ):
                entries.append(("", name, href))

        try:
            workspaces_payload = self._get_json("workspaces.json")
            workspaces = _workspace_list_items(workspaces_payload)
        except GeoServerError:
            workspaces = []

        if workspaces:
            workers = min(
                LAYER_GROUP_DETAIL_WORKERS, max(1, len(workspaces))
            )
            with ThreadPoolExecutor(max_workers=workers) as executor:
                workspace_groups = list(
                    executor.map(self._fetch_workspace_layer_groups, workspaces)
                )
            for workspace, items in workspace_groups:
                for name, href in items:
                    entries.append((workspace, name, href))

        seen: Set[Tuple[str, str]] = set()
        unique_entries: List[Tuple[str, str, str]] = []
        for workspace, name, href in entries:
            key = (workspace, name)
            if key in seen:
                continue
            seen.add(key)
            unique_entries.append((workspace, name, href))
        unique_entries.sort(
            key=lambda item: (item[0].casefold(), item[1].casefold())
        )

        if not unique_entries and global_error is not None:
            raise global_error

        catalog = LayerGroupCatalog(total=len(unique_entries))
        if not unique_entries:
            return catalog

        selected = (
            unique_entries[:limit] if limit > 0 else unique_entries
        )
        if len(selected) < len(unique_entries):
            catalog.warnings.append(
                "Подробности получены для первых {} из {} "
                "групп слоёв.".format(len(selected), len(unique_entries))
            )

        workers = min(LAYER_GROUP_DETAIL_WORKERS, len(selected))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            catalog.groups = list(
                executor.map(self._fetch_layer_group, selected)
            )

        if len(selected) < len(unique_entries):
            catalog.groups.extend(
                LayerGroupInfo(name=name, workspace=workspace)
                for workspace, name, _href in unique_entries[len(selected):]
            )

        failed = sum(1 for group in catalog.groups if group.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить сведения о {} группах слоёв.".format(
                    failed
                )
            )
        return catalog

    def _fetch_workspace_layer_groups(
        self, workspace_row: Tuple[str, str]
    ) -> Tuple[str, List[Tuple[str, str]]]:
        workspace = workspace_row[0]
        path = "workspaces/{}/layergroups.json".format(
            quote(workspace, safe="")
        )
        try:
            payload = self._get_json(path)
        except GeoServerError:
            return workspace, []
        return workspace, _store_list_items(
            payload, "layerGroups", "layerGroup"
        )

    def _fetch_layer_group(
        self, ref: Tuple[str, str, str]
    ) -> LayerGroupInfo:
        workspace, name, href = ref
        info = LayerGroupInfo(name=name, workspace=workspace)
        path = _relative_rest_path(href)
        if not path:
            if workspace:
                path = "workspaces/{}/layergroups/{}.json".format(
                    quote(workspace, safe=""),
                    quote(name, safe=""),
                )
            else:
                path = "layergroups/{}.json".format(quote(name, safe=""))
        try:
            payload = self._get_json(path)
        except GeoServerError as error:
            info.error = str(error)
            return info
        group = payload.get("layerGroup")
        if not isinstance(group, dict):
            info.error = "Неожиданный формат описания группы слоёв."
            return info
        _apply_layer_group_info(info, group)
        return info

    def fetch_resources(
        self, limit: int = MAX_RESOURCE_DETAILS
    ) -> ResourceCatalog:
        """Загрузить типы объектов и покрытия всех рабочих областей."""

        workspaces_payload = self._get_json("workspaces.json")
        workspaces = _workspace_list_items(workspaces_payload)
        catalog = ResourceCatalog()
        if not workspaces:
            return catalog

        store_requests = [
            (workspace, spec)
            for workspace, _href in workspaces
            for spec in RESOURCE_KINDS
        ]
        workers = min(RESOURCE_DETAIL_WORKERS, max(1, len(store_requests)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            store_lists = list(
                executor.map(self._fetch_resource_stores, store_requests)
            )

        resource_requests: List[
            Tuple[str, Tuple[str, ...], str, str]
        ] = []
        for workspace, spec, stores in store_lists:
            for store_name, _href in stores:
                resource_requests.append((workspace, spec, store_name, ""))

        refs: List[Tuple[str, str, str, str, str, str]] = []
        if resource_requests:
            workers = min(
                RESOURCE_DETAIL_WORKERS, max(1, len(resource_requests))
            )
            with ThreadPoolExecutor(max_workers=workers) as executor:
                listed = list(
                    executor.map(self._fetch_resource_list, resource_requests)
                )
            seen: Set[Tuple[str, str, str, str, str]] = set()
            for workspace, spec, store_name, entries in listed:
                for name, href in entries:
                    key = (workspace, spec[0], store_name, name, href)
                    if key in seen:
                        continue
                    seen.add(key)
                    refs.append(
                        (
                            spec[0],
                            spec[7],
                            workspace,
                            store_name,
                            name,
                            href,
                        )
                    )
        kind_order = {"feature": 0, "coverage": 1}
        refs.sort(
            key=lambda item: (
                item[2].casefold(),
                kind_order.get(item[0], 9),
                item[3].casefold(),
                item[4].casefold(),
            )
        )

        catalog.total = len(refs)
        if not refs:
            return catalog

        selected = refs[:limit] if limit > 0 else refs
        if len(selected) < len(refs):
            catalog.warnings.append(
                "Подробности получены для первых {} из {} "
                "ресурсов.".format(len(selected), len(refs))
            )

        workers = min(RESOURCE_DETAIL_WORKERS, len(selected))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            catalog.resources = list(
                executor.map(self._fetch_resource, selected)
            )

        if len(selected) < len(refs):
            catalog.resources.extend(
                ResourceInfo(
                    name=name,
                    workspace=workspace,
                    store=store,
                    kind=kind_source,
                )
                for _kind, kind_source, workspace, store, name, _href in refs[
                    len(selected):
                ]
            )

        failed = sum(1 for resource in catalog.resources if resource.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить сведения о {} ресурсах.".format(failed)
            )
        return catalog

    def _fetch_resource_stores(
        self, request: Tuple[str, Tuple[str, ...]]
    ) -> Tuple[str, Tuple[str, ...], List[Tuple[str, str]]]:
        workspace, spec = request
        store_segment = spec[1]
        store_section = spec[2]
        store_child = spec[3]
        path = "workspaces/{}/{}.json".format(
            quote(workspace, safe=""), store_segment
        )
        try:
            payload = self._get_json(path)
        except GeoServerError:
            return workspace, spec, []
        return (
            workspace,
            spec,
            _store_list_items(payload, store_section, store_child),
        )

    def _fetch_resource_list(
        self, request: Tuple[str, Tuple[str, ...], str, str]
    ) -> Tuple[str, Tuple[str, ...], str, List[Tuple[str, str]]]:
        workspace, spec, store_name, _unused = request
        path = "workspaces/{}/{}/{}/{}".format(
            quote(workspace, safe=""),
            spec[1],
            quote(store_name, safe=""),
            spec[4],
        )
        try:
            payload = self._get_json(path)
        except GeoServerError:
            return workspace, spec, store_name, []
        return (
            workspace,
            spec,
            store_name,
            _store_list_items(payload, spec[5], spec[6]),
        )

    def _fetch_resource(
        self,
        ref: Tuple[str, str, str, str, str, str],
    ) -> ResourceInfo:
        kind_key, kind_source, workspace, store, name, href = ref
        info = ResourceInfo(
            name=name,
            workspace=workspace,
            store=store,
            kind=kind_source,
        )
        path = _relative_rest_path(href)
        if not path:
            if kind_key == "feature":
                path = (
                    "workspaces/{}/datastores/{}/featuretypes/{}.json".format(
                        quote(workspace, safe=""),
                        quote(store, safe=""),
                        quote(name, safe=""),
                    )
                )
            else:
                path = (
                    "workspaces/{}/coveragestores/{}/coverages/{}.json".format(
                        quote(workspace, safe=""),
                        quote(store, safe=""),
                        quote(name, safe=""),
                    )
                )
        try:
            payload = self._get_json(path)
        except GeoServerError as error:
            info.error = str(error)
            return info
        container_key = "featureType" if kind_key == "feature" else "coverage"
        resource = payload.get(container_key)
        if not isinstance(resource, dict):
            info.error = "Неожиданный формат описания ресурса."
            return info
        _apply_resource_info(info, resource, kind_key)
        return info

    def fetch_gwc_cache(
        self, limit: int = MAX_GWC_DETAILS
    ) -> GwcCatalog:
        """Загрузить слои кэша, наборы сеток и квоту GeoWebCache."""

        layers_payload = self._get_gwc_json("layers.json")
        layer_names = sorted(
            _parse_gwc_layers(layers_payload), key=str.casefold
        )
        catalog = GwcCatalog()

        try:
            gridsets_payload = self._get_gwc_json("gridsets.json")
            catalog.gridsets = sorted(
                _parse_gwc_layers(gridsets_payload), key=str.casefold
            )
        except GeoServerError as error:
            catalog.warnings.append(
                "Не удалось получить список gridsets GWC: {}".format(error)
            )

        try:
            quota_payload = self._get_gwc_json("diskquota.json")
            catalog.quota = _parse_gwc_disk_quota(quota_payload)
        except GeoServerError as error:
            catalog.warnings.append(
                "Не удалось получить квоту диска GWC: {}".format(error)
            )

        if not layer_names:
            return catalog

        selected = layer_names[:limit] if limit > 0 else layer_names
        if len(selected) < len(layer_names):
            catalog.warnings.append(
                "Подробности получены для первых {} из {} "
                "слоёв кэша.".format(len(selected), len(layer_names))
            )

        workers = min(GWC_DETAIL_WORKERS, max(1, len(selected)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            catalog.layers = list(
                executor.map(self._fetch_gwc_layer, selected)
            )
        if len(selected) < len(layer_names):
            catalog.layers.extend(
                GwcLayerInfo(
                    name=name,
                    workspace=name.split(":", 1)[0] if ":" in name else "",
                )
                for name in layer_names[len(selected):]
            )

        needed_gridsets: List[str] = []
        for layer in catalog.layers:
            for subset in layer.grid_subsets:
                if (
                    subset.gridset_name
                    and subset.gridset_name not in needed_gridsets
                ):
                    needed_gridsets.append(subset.gridset_name)
        gridset_details: Dict[str, GwcGridsetInfo] = {}
        if needed_gridsets:
            workers = min(GWC_DETAIL_WORKERS, len(needed_gridsets))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                values = list(
                    executor.map(self._fetch_gwc_gridset, needed_gridsets)
                )
            for gridset_name, gridset in zip(needed_gridsets, values):
                if gridset is not None:
                    gridset_details[gridset_name] = gridset

        for layer in catalog.layers:
            crs_values: List[str] = []
            for subset in layer.grid_subsets:
                gridset = gridset_details.get(subset.gridset_name)
                if gridset is not None:
                    if not subset.srs:
                        subset.srs = gridset.srs
                    if subset.srs_number is None:
                        subset.srs_number = gridset.srs_number
                    if not subset.extent_coords:
                        subset.extent_coords = list(gridset.extent_coords)
                    subset.zoom_levels = gridset.zoom_levels
                if not subset.srs and subset.gridset_name.upper().startswith(
                    "EPSG:"
                ):
                    subset.srs = subset.gridset_name
                    subset.srs_number = _srs_number_from_value(subset.srs)
                if not subset.extent_coords and gridset is not None:
                    subset.extent_coords = list(gridset.extent_coords)
                subset.bbox = _bbox_coords_text(subset.extent_coords)
                if subset.srs and subset.srs not in crs_values:
                    crs_values.append(subset.srs)
                if not layer.bbox and subset.extent_coords:
                    layer.bbox = subset.bbox
                    layer.bbox_coords = list(subset.extent_coords)
                    layer.srs_number = subset.srs_number
            layer.crs = ", ".join(crs_values)

        failed = sum(1 for layer in catalog.layers if layer.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить сведения о {} слоях кэша.".format(failed)
            )
        return catalog

    def _fetch_gwc_layer(self, name: str) -> GwcLayerInfo:
        info = GwcLayerInfo(
            name=name,
            workspace=name.split(":", 1)[0] if ":" in name else "",
        )
        path = "layers/{}.json".format(quote(name, safe=":"))
        try:
            payload = self._get_gwc_json(path)
        except GeoServerError as error:
            info.error = str(error)
            return info
        if not isinstance(payload, dict):
            info.error = "Неожиданный формат описания слоя кэша."
            return info
        layer = payload.get("GeoServerLayer")
        if not isinstance(layer, dict):
            layer = next(
                (
                    value
                    for value in payload.values()
                    if isinstance(value, dict)
                ),
                None,
            )
        if not isinstance(layer, dict):
            info.error = "Неожиданный формат описания слоя кэша."
            return info
        _apply_gwc_layer_info(info, layer)
        return info

    def _fetch_gwc_gridset(
        self, name: str
    ) -> Optional[GwcGridsetInfo]:
        path = "gridsets/{}.json".format(quote(name, safe=":"))
        try:
            payload = self._get_gwc_json(path)
        except GeoServerError:
            return None
        return _parse_gwc_gridset(name, payload)

    def send_gwc_seed_request(
        self,
        layer_name: str,
        operation: str = "seed",
        srs: str = "",
        bounds: Optional[List[float]] = None,
        zoom_start: int = 0,
        zoom_stop: int = 0,
        tile_format: str = "image/png",
        thread_count: int = 1,
    ) -> Any:
        """Отправить GWC seed/reseed/truncate и вернуть ответ сервера."""

        name = (layer_name or "").strip()
        if not name:
            raise ValueError("Не указано имя слоя кэша.")
        op = (operation or "").strip().lower()
        if op not in ("seed", "reseed", "truncate"):
            raise ValueError("Неизвестная операция кэша: {}.".format(op))
        request_payload: Dict[str, Any] = {
            "name": name,
            "type": op,
            "format": (tile_format or "image/png").strip(),
            "zoomStart": max(0, int(zoom_start)),
            "zoomStop": max(0, int(zoom_stop)),
            "threadCount": max(1, int(thread_count)),
        }
        srs_number = _srs_number_from_value(srs)
        if srs_number is not None:
            request_payload["srs"] = {"number": srs_number}
        coords = _coords_from_value(bounds)
        if len(coords) >= 4:
            request_payload["bounds"] = {
                "coords": {"double": coords[:4]}
            }
        return self._post_gwc_json(
            "seed/{}.json".format(quote(name, safe=":")),
            {"seedRequest": request_payload},
        )

    def truncate_gwc_layer(
        self,
        layer_name: str,
        srs: str = "",
        bounds: Optional[List[float]] = None,
        zoom_start: int = 0,
        zoom_stop: int = 0,
        tile_format: str = "image/png",
    ) -> Any:
        return self.send_gwc_seed_request(
            layer_name,
            operation="truncate",
            srs=srs,
            bounds=bounds,
            zoom_start=zoom_start,
            zoom_stop=zoom_stop,
            tile_format=tile_format,
            thread_count=1,
        )

    def seed_gwc_layer(
        self,
        layer_name: str,
        srs: str = "",
        bounds: Optional[List[float]] = None,
        zoom_start: int = 0,
        zoom_stop: int = 0,
        tile_format: str = "image/png",
        thread_count: int = 1,
    ) -> Any:
        return self.send_gwc_seed_request(
            layer_name,
            operation="seed",
            srs=srs,
            bounds=bounds,
            zoom_start=zoom_start,
            zoom_stop=zoom_stop,
            tile_format=tile_format,
            thread_count=thread_count,
        )

    def fetch_gwc_layers(self) -> Set[str]:
        """Имена слоёв, зарегистрированных в кэше GeoWebCache (GWC).

        Запрашивается ``/gwc/rest/layers``. При любой ошибке (GeoWebCache не
        установлен, нет прав, некорректный ответ) возвращается пустое
        множество — в колонке GWC для всех слоёв будет «Нет».
        """

        try:
            raw = self._get_url(self.gwc_endpoint("layers"), "GWC-ресурс")
            payload = json.loads(_decode_json(raw))
        except (GeoServerError, UnicodeDecodeError, json.JSONDecodeError):
            return set()
        return _parse_gwc_layers(payload)

    def fetch_fonts(self) -> List[str]:
        """Получить список шрифтов, доступных в GeoServer.

        Запрашивается ``/rest/fonts.json``. Возвращаются уникальные имена
        шрифтов в алфавитном порядке без учёта регистра.
        """

        payload = self._get_json("fonts.json")
        return _parse_fonts(payload)

    def fetch_styles(self, limit: int = MAX_STYLE_DETAILS) -> StyleCatalog:
        """Загрузить стили GeoServer и подробности о каждом.

        Список глобальных стилей берётся из ``/rest/styles.json``. Дополнительно
        запрашиваются стили рабочих областей
        (``/rest/workspaces/{ws}/styles.json``, при необходимости без ``.json``);
        если рабочая область не поддерживает стили или недоступна, она
        пропускается без ошибки. Если общий список глобальных стилей недоступен,
        но workspace-стили получить удалось, они всё равно попадут в каталог с
        предупреждением.

        Подробности (формат, версия SLD, файл, дата изменения) собираются
        параллельно для первых ``limit`` стилей; при ``limit <= 0``
        ограничение отключается. Ошибка подробностей не убирает стиль из
        списка — она сохраняется в :attr:`StyleInfo.error`.
        """

        global_error: Optional[GeoServerError] = None
        try:
            payload = self._get_json("styles.json")
        except GeoServerError as error:
            global_error = error
            payload = {}

        rows: List[Tuple[str, str, str]] = []
        seen: Set[Tuple[str, str]] = set()

        def add_items(items: List[Tuple[str, str]], workspace: str) -> None:
            for name, href in items:
                key = (name, workspace)
                if key in seen:
                    continue
                seen.add(key)
                rows.append((name, workspace, href))

        add_items(_style_list_items(payload), "")

        # Стили рабочих областей — необязательная часть каталога.
        try:
            workspaces_payload = self._get_json("workspaces.json")
        except GeoServerError:
            workspaces_payload = None
        workspace_entries = (
            _workspace_list_items(workspaces_payload)
            if isinstance(workspaces_payload, dict)
            else []
        )
        if workspace_entries:
            workers = min(STYLE_DETAIL_WORKERS, len(workspace_entries))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(
                        self._fetch_workspace_styles, workspace, href
                    )
                    for workspace, href in workspace_entries
                ]
                workspace_results = [future.result() for future in futures]
            for workspace, items in workspace_results:
                add_items(items, workspace)

        rows.sort(key=lambda row: (row[0].casefold(), row[1].casefold()))
        if not rows:
            if global_error is not None:
                raise global_error
            return StyleCatalog(total=0)

        catalog = StyleCatalog(total=len(rows))
        if global_error is not None:
            catalog.warnings.append(
                "Не удалось получить глобальные стили: {}".format(
                    global_error
                )
            )

        selected = rows[:limit] if limit > 0 else rows
        workers = min(STYLE_DETAIL_WORKERS, len(selected))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            catalog.styles = list(executor.map(self._fetch_style, selected))
        if len(selected) < len(rows):
            catalog.styles.extend(
                StyleInfo(name=name, workspace=workspace)
                for name, workspace, _href in rows[len(selected):]
            )
            catalog.warnings.append(
                "Подробности получены для первых {} из {} стилей.".format(
                    len(selected), len(rows)
                )
            )

        failed = sum(1 for style in catalog.styles if style.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить подробности для {} стилей.".format(
                    failed
                )
            )
        return catalog

    def fetch_style_sld(self, name: str, workspace: str = "") -> bytes:
        """Получить SLD-описание стиля через REST API GeoServer.

        Для глобального стиля запрашивается ``/rest/styles/{name}.sld``, для
        стиля рабочей области — ``/rest/workspaces/{workspace}/styles/
        {name}.sld``. Возвращается исходное содержимое XML без изменений.
        """

        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Не указано имя стиля.")
        encoded_name = quote(clean_name, safe=":")
        clean_workspace = (workspace or "").strip()
        if clean_workspace:
            path = "workspaces/{}/styles/{}.sld".format(
                quote(clean_workspace, safe=""), encoded_name
            )
        else:
            path = "styles/{}.sld".format(encoded_name)

        raw = self._get_url(self.endpoint(path), "SLD-стиль")
        if not raw.strip():
            raise GeoServerResponseError(
                "Сервер вернул пустой SLD для стиля «{}».".format(
                    clean_name
                )
            )
        try:
            text = _decode_json(raw).lstrip("\ufeff \t\r\n").lower()
        except UnicodeDecodeError:
            text = ""
        if text.startswith("<!doctype html") or text.startswith("<html"):
            raise GeoServerResponseError(
                "Сервер вернул HTML вместо SLD для стиля «{}».".format(
                    clean_name
                )
            )
        if not text.startswith("<"):
            raise GeoServerResponseError(
                "Сервер вернул не XML SLD для стиля «{}».".format(clean_name)
            )
        return raw

    def _fetch_workspace_styles(
        self, workspace: str, workspace_href: str = ""
    ) -> Tuple[str, List[Tuple[str, str]]]:
        """Список стилей рабочей области; ошибки пропускаются.

        Основной путь строится по ссылке рабочей области из
        ``/rest/workspaces.json``. Если сервер не поддерживает вариант с
        ``.json``, запрашивается путь без расширения (GeoServer REST допускает
        оба варианта).
        """

        path = _workspace_styles_path(workspace, workspace_href)
        try:
            payload = self._get_json(path)
        except GeoServerResponseError:
            if not path.endswith(".json"):
                return workspace, []
            try:
                payload = self._get_json(path[:-len(".json")])
            except GeoServerError:
                return workspace, []
        except GeoServerError:
            return workspace, []
        return workspace, _style_list_items(payload)

    def _fetch_style(self, row: Tuple[str, str, str]) -> StyleInfo:
        """Запросить подробности одного стиля (ошибка остаётся в строке)."""

        name, workspace, href = row
        info = StyleInfo(name=name, workspace=workspace)
        path = _relative_rest_path(href)
        if not path:
            if workspace:
                path = "workspaces/{}/styles/{}.json".format(
                    quote(workspace, safe=""), quote(name, safe="")
                )
            else:
                path = "styles/{}.json".format(quote(name, safe=""))
        try:
            payload = self._get_json(path)
        except GeoServerError as error:
            info.error = str(error)
            return info

        style = payload.get("style")
        if not isinstance(style, dict):
            info.error = "Неожиданный формат описания стиля."
            return info
        _apply_style_details(info, style)
        return info

    def fetch_layers(self, limit: int = MAX_LAYER_DETAILS) -> LayerCatalog:
        """Загрузить слои и подробности о каждом.

        Сначала запрашивается ``/rest/layers.json``, затем для каждого слоя —
        его описание и описание ресурса (feature type или coverage). Запросы
        выполняются параллельно. Чтобы не перегружать сервер, подробности
        собираются только для первых ``limit`` слоёв; при ``limit <= 0``
        ограничение отключается.
        """

        payload = self._get_json("layers.json")
        names = _names_from(payload, "layers", "layer")
        catalog = LayerCatalog(total=len(names))
        if not names:
            return catalog

        gwc_layers = self.fetch_gwc_layers()
        selected = names[:limit] if limit > 0 else names
        if len(selected) < len(names):
            catalog.warnings.append(
                "Показаны первые {} из {} слоёв.".format(
                    len(selected), len(names)
                )
            )

        workers = min(LAYER_DETAIL_WORKERS, len(selected))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(self._fetch_layer, selected))

            # Параметры подключения запрашиваются один раз на хранилище,
            # даже если из него опубликовано много слоёв.
            store_paths = sorted(
                {store_path for _, store_path in results if store_path}
            )
            stores = dict(
                zip(store_paths, executor.map(self._fetch_store, store_paths))
            )

        catalog.layers = []
        for info, store_path in results:
            _apply_store_details(info, stores.get(store_path) or {})
            info.in_gwc = info.name in gwc_layers
            catalog.layers.append(info)

        failed = sum(1 for layer in catalog.layers if layer.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить сведения о {} слоях.".format(failed)
            )
        return catalog

    def _fetch_layer(self, name: str) -> Tuple[LayerInfo, str]:
        """Запросить подробности одного слоя.

        Возвращает сведения о слое и путь к описанию его хранилища (или
        пустую строку). Ошибки не прерывают загрузку каталога: они сохраняются
        в :attr:`LayerInfo.error`, а строка остаётся в таблице.
        """

        info = LayerInfo(
            name=name,
            resource_name=name.split(":", 1)[-1],
            workspace=name.split(":", 1)[0] if ":" in name else "",
        )
        try:
            payload = self._get_json(
                "layers/{}.json".format(quote(name, safe=":"))
            )
        except GeoServerError as error:
            info.error = str(error)
            return info, ""

        layer = payload.get("layer")
        if not isinstance(layer, dict):
            info.error = "Неожиданный формат описания слоя."
            return info, ""

        info.type = _layer_type_label(layer.get("type"))
        info.modified = _as_text(layer.get("dateModified"))

        default_style = layer.get("defaultStyle")
        if isinstance(default_style, dict):
            info.default_style = _as_text(default_style.get("name"))
        info.styles = _style_names(layer.get("styles"))

        resource = layer.get("resource")
        if not isinstance(resource, dict):
            return info, ""

        href = _as_text(resource.get("href"))
        info.store = _store_from_href(href)
        if not info.workspace:
            info.workspace = _workspace_from_href(href)

        path = _relative_rest_path(href)
        if not path:
            return info, ""
        try:
            resource_payload = self._get_json(path)
        except GeoServerError:
            return info, _store_path_from_resource_path(path)

        store_path = _apply_resource_details(info, resource_payload)
        if not store_path:
            store_path = _store_path_from_resource_path(path)
        return info, store_path

    def _fetch_store(self, path: str) -> Dict[str, str]:
        """Параметры подключения хранилища (datastore / coveragestore)."""

        try:
            payload = self._get_json(path)
        except GeoServerError:
            return {}
        return _connection_parameters(payload)


def _as_list(value: Any) -> List[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _decode_json(raw: bytes) -> str:
    """Декодировать JSON GeoServer.

    Обычно ответ приходит в UTF-8, но GeoServer на Windows может отдавать
    JSON в системной кодировке (например, cp1251), не указывая charset в
    заголовке Content-Type. Поэтому при ошибке UTF-8 пробуем однобайтовые
    кодировки.
    """

    for encoding in ("utf-8-sig", "cp1251", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return tr_text("да" if value else "нет")
    if isinstance(value, (str, int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def _as_optional_bool(value: Any) -> Optional[bool]:
    """Преобразовать значение GeoServer в bool или None, если оно не задано."""

    if isinstance(value, bool):
        return value
    text = _as_text(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    return None


def _about_resources(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    about = payload.get("about")
    if not isinstance(about, dict):
        return []
    return [
        item for item in _as_list(about.get("resource")) if isinstance(item, dict)
    ]


def _parse_version(payload: Dict[str, Any]) -> Dict[str, str]:
    resources = _about_resources(payload)
    target: Optional[Dict[str, Any]] = None
    for item in resources:
        name = _as_text(item.get("@name") or item.get("name")).lower()
        if name == "geoserver":
            target = item
            break
    if target is None and resources:
        target = resources[0]
    if target is None:
        return {}

    aliases = {
        "version": "Version",
        "git-revision": "Git-Revision",
        "build-timestamp": "Build-Timestamp",
        "java-version": "Java-Version",
        "operating-system": "Operating-System",
    }
    result: Dict[str, str] = {}
    for key, value in target.items():
        if str(key).startswith("@"):
            continue
        text = _as_text(value)
        if text:
            canonical = aliases.get(str(key).lower(), str(key))
            result[canonical] = text
    return result


def _parse_status(payload: Dict[str, Any]) -> List[Tuple[str, str]]:
    result: List[Tuple[str, str]] = []
    seen = set()

    def add(name: str, status: str) -> None:
        if not name or name in seen:
            return
        seen.add(name)
        result.append((name, status or "—"))

    # Старый формат: about.resource с полем Status.
    for item in _about_resources(payload):
        name = _as_text(item.get("@name") or item.get("name"))
        status = _as_text(item.get("Status") or item.get("status"))
        if name and status:
            add(name, status)

    # GeoServer 2.2x/2.3x: statuss.status — список компонентов с href.
    statuss = payload.get("statuss")
    if isinstance(statuss, dict):
        for item in _as_list(statuss.get("status")):
            if isinstance(item, str):
                add(item, "")
                continue
            if not isinstance(item, dict):
                continue
            name = _as_text(item.get("name") or item.get("@name"))
            status = _as_text(
                item.get("Status")
                or item.get("status")
                or item.get("statusText")
            )
            add(name, status)

    return result


def _names_from(payload: Dict[str, Any], section: str, child: str) -> List[str]:
    container = payload.get(section)
    if not isinstance(container, dict):
        return []
    names: List[str] = []
    for item in _as_list(container.get(child)):
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = _as_text(
                item.get("name") or item.get("Name") or item.get("@name")
            )
        else:
            name = ""
        if name:
            names.append(name)
    return sorted(set(names), key=str.casefold)


def _layer_type_label(value: Any) -> str:
    text = _as_text(value).strip()
    if not text:
        return ""
    return _TYPE_LABELS.get(text.upper(), text)


def _workspace_list_items(payload: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Разобрать ``workspaces.workspace`` в пары имя и href."""

    container = payload.get("workspaces")
    if not isinstance(container, dict):
        return []
    entries: List[Tuple[str, str]] = []
    seen: Set[str] = set()
    for item in _as_list(container.get("workspace")):
        if isinstance(item, str):
            name = item.strip()
            href = ""
        elif isinstance(item, dict):
            name = _as_text(
                item.get("name") or item.get("Name") or item.get("@name")
            ).strip()
            href = _as_text(item.get("href"))
        else:
            continue
        if name and name not in seen:
            seen.add(name)
            entries.append((name, href))
    return sorted(entries, key=lambda entry: entry[0].casefold())


def _store_list_items(
    payload: Dict[str, Any], section: str, child: str
) -> List[Tuple[str, str]]:
    """Разобрать список хранилищ GeoServer в пары имя и href."""

    container = payload.get(section)
    if isinstance(container, dict):
        items = _as_list(container.get(child))
    elif isinstance(container, list):
        items = container
    else:
        return []
    entries: List[Tuple[str, str]] = []
    seen: Set[str] = set()
    for item in items:
        if isinstance(item, str):
            name = item.strip()
            href = ""
        elif isinstance(item, dict):
            name = _as_text(
                item.get("name") or item.get("Name") or item.get("@name")
            ).strip()
            href = _as_text(item.get("href"))
        else:
            continue
        if name and name not in seen:
            seen.add(name)
            entries.append((name, href))
    return sorted(entries, key=lambda entry: entry[0].casefold())


def _workspace_styles_path(workspace: str, workspace_href: str = "") -> str:
    """Путь к списку стилей рабочей области (обычно с ``.json``)."""

    path = _relative_rest_path(workspace_href)
    if path:
        base = path.rstrip("/")
        if base.endswith(".json"):
            base = base[: -len(".json")]
        return base + "/styles.json"
    return "workspaces/{}/styles.json".format(quote(workspace, safe=""))


def _style_list_items(payload: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Разобрать ``styles.style`` из ответа GeoServer в пары имя и href."""

    container = payload.get("styles")
    if not isinstance(container, dict):
        return []
    items: List[Tuple[str, str]] = []
    for item in _as_list(container.get("style")):
        if isinstance(item, str):
            name = item.strip()
            href = ""
        elif isinstance(item, dict):
            name = _as_text(item.get("name")).strip()
            href = _as_text(item.get("href"))
        else:
            continue
        if name:
            items.append((name, href))
    return items


def _apply_style_details(info: StyleInfo, style: Dict[str, Any]) -> None:
    """Заполнить сведения о стиле из ответа ``style.json``."""

    name = _as_text(style.get("name")).strip()
    if name:
        info.name = name

    workspace = style.get("workspace")
    if isinstance(workspace, dict):
        workspace_name = _as_text(workspace.get("name")).strip()
    else:
        workspace_name = _as_text(workspace).strip()
    if workspace_name:
        info.workspace = workspace_name

    info.format = _as_text(style.get("format")).strip()
    info.filename = _as_text(style.get("filename")).strip()
    info.modified = _as_text(style.get("dateModified")).strip()

    language = style.get("languageVersion")
    if isinstance(language, dict):
        language = language.get("version") or language.get("$")
    info.language_version = _as_text(language).strip()


def _apply_workspace_details(
    info: WorkspaceInfo, workspace: Dict[str, Any]
) -> None:
    """Заполнить сведения о рабочей области из ответа ``workspace.json``."""

    name = _as_text(workspace.get("name")).strip()
    if name:
        info.name = name
    if "isolated" in workspace:
        info.isolated = _as_optional_bool(workspace.get("isolated"))
    info.created = _as_text(workspace.get("dateCreated")).strip()


def _apply_store_info(
    info: StoreInfo, store: Dict[str, Any], kind_key: str
) -> None:
    """Заполнить сведения о хранилище из ответа описания хранилища."""

    name = _as_text(store.get("name")).strip()
    if name:
        info.name = name

    workspace = store.get("workspace")
    workspace_name = ""
    if isinstance(workspace, dict):
        workspace_name = _as_text(workspace.get("name")).strip()
        if not workspace_name:
            workspace_name = _workspace_from_href(
                _as_text(workspace.get("href"))
            )
    else:
        workspace_name = _as_text(workspace).strip()
        if not workspace_name:
            workspace_name = _workspace_from_href(
                _as_text(workspace)
            )
    if workspace_name:
        info.workspace = workspace_name

    params = _connection_parameters_from_store(store)
    info.type = _as_text(store.get("type")).strip()
    if not info.type:
        info.type = params.get("dbtype", "")
    if not info.type and kind_key in ("wms", "wmts"):
        info.type = kind_key.upper()
    if "enabled" in store:
        info.enabled = _as_optional_bool(store.get("enabled"))
    info.description = _as_text(store.get("description")).strip()
    info.modified = _as_text(store.get("dateModified")).strip()
    info.host = params.get("host", "")
    info.port = params.get("port", "")
    info.database = params.get("database", "")
    info.schema = params.get("schema", "")
    info.user = params.get("user", "") or _as_text(
        store.get("user") or store.get("username")
    ).strip()

    url = _as_text(store.get("url")).strip()
    if kind_key in ("wms", "wmts"):
        url = (
            _as_text(
                store.get("capabilitiesURL")
                or store.get("capabilitiesUrl")
                or store.get("url")
            ).strip()
            or url
        )
    info.url = url or params.get("url", "")


def _format_number(value: Any) -> str:
    """Аккуратно отформатировать число координаты или размера."""

    if value is None or value == "":
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _as_text(value).strip()
    if not math.isfinite(number):
        return ""
    if number == 0:
        return "0"
    if number.is_integer() and abs(number) < 1e15:
        return str(int(number))
    text = "{:.6f}".format(number).rstrip("0").rstrip(".")
    return text or "0"


def _coords_from_value(value: Any) -> List[float]:
    """Достать четыре координаты из списка, объекта coords или bounds."""

    if isinstance(value, dict):
        if "coords" in value:
            value = value.get("coords")
        if isinstance(value, dict):
            if "double" in value:
                value = value.get("double")
            else:
                lower = {str(k).lower(): v for k, v in value.items()}
                if all(
                    key in lower
                    for key in ("minx", "miny", "maxx", "maxy")
                ):
                    value = [
                        lower["minx"],
                        lower["miny"],
                        lower["maxx"],
                        lower["maxy"],
                    ]
    if isinstance(value, (list, tuple)):
        result: List[float] = []
        for item in value:
            try:
                result.append(float(item))
            except (TypeError, ValueError):
                return []
        return result
    return []


def _bbox_coords_text(coords: Any) -> str:
    values = _coords_from_value(coords)
    if len(values) < 4:
        return ""
    return ", ".join(_format_number(value) for value in values[:4])


def _bbox_text_from_obj(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    if "coords" in value:
        return _bbox_coords_text(value)
    lower = {str(k).lower(): v for k, v in value.items()}
    if all(key in lower for key in ("minx", "miny", "maxx", "maxy")):
        return ", ".join(
            _format_number(lower[key]) for key in ("minx", "miny", "maxx", "maxy")
        )
    return ""


def _publishable_names(value: Any) -> List[str]:
    names: List[str] = []
    if not isinstance(value, dict):
        return names
    raw = value.get("published")
    if raw is None:
        raw = value.get("layer")
    if raw is None:
        raw = value.get("layerGroup")
    for item in _as_list(raw):
        if isinstance(item, dict):
            name = _as_text(item.get("name") or item.get("@name")).strip()
        else:
            name = _as_text(item).strip()
        if name:
            names.append(name)
    return names


def _unique_texts(values: List[str]) -> List[str]:
    result: List[str] = []
    for value in values:
        if value and value not in result:
            result.append(value)
    return result


def _apply_layer_group_info(
    info: LayerGroupInfo, group: Dict[str, Any]
) -> None:
    name = _as_text(group.get("name")).strip()
    if name:
        info.name = name
    workspace = group.get("workspace")
    if isinstance(workspace, dict):
        workspace_name = _as_text(workspace.get("name")).strip()
        if not workspace_name:
            workspace_name = _workspace_from_href(
                _as_text(workspace.get("href"))
            )
    else:
        workspace_name = _as_text(workspace).strip()
    if workspace_name:
        info.workspace = workspace_name
    info.mode = _as_text(group.get("mode")).strip()
    info.title = _as_text(group.get("title")).strip()
    info.description = _as_text(
        group.get("abstractTxt") or group.get("description")
    ).strip()
    layers = _publishable_names(group.get("publishables"))
    if not layers:
        layers = _publishable_names(group.get("layers"))
    info.layers = _unique_texts(layers)
    info.styles = _unique_texts(_style_names(group.get("styles")))
    bounds = group.get("bounds")
    if isinstance(bounds, dict):
        info.bbox = _bbox_text_from_obj(bounds)
        info.crs = _crs_text(bounds.get("crs")).strip()
    if "advertised" in group:
        info.advertised = _as_optional_bool(group.get("advertised"))
    info.created = _as_text(group.get("dateCreated")).strip()
    info.modified = _as_text(group.get("dateModified")).strip()


def _attribute_entries(attributes: Any) -> List[Dict[str, Any]]:
    if isinstance(attributes, dict):
        raw = attributes.get("attribute")
        if raw is None:
            raw = attributes.get("attributes")
    elif isinstance(attributes, list):
        raw = attributes
    else:
        return []
    return [item for item in _as_list(raw) if isinstance(item, dict)]


def _geometry_type_from_attributes(attributes: Any) -> str:
    for item in _attribute_entries(attributes):
        binding = _as_text(
            item.get("binding") or item.get("type")
        ).strip()
        if not binding:
            continue
        leaf = binding.rsplit(".", 1)[-1]
        lower = leaf.lower()
        if lower in (
            "point",
            "multipoint",
            "linestring",
            "multilinestring",
            "polygon",
            "multipolygon",
            "geometry",
            "geometrycollection",
        ):
            return leaf
    return ""


def _dimension_names(resource: Dict[str, Any]) -> List[str]:
    raw = resource.get("dimensions")
    if isinstance(raw, dict):
        if "coverageDimension" in raw:
            raw = raw.get("coverageDimension")
        elif "dimension" in raw:
            raw = raw.get("dimension")
        elif "name" in raw:
            raw = [raw]
        else:
            return []
    names: List[str] = []
    for item in _as_list(raw):
        if isinstance(item, dict):
            name = _as_text(
                item.get("name")
                or item.get("description")
                or item.get("@name")
            ).strip()
        else:
            name = _as_text(item).strip()
        if name and name not in names:
            names.append(name)
    return names


def _coverage_parameters(resource: Dict[str, Any]) -> List[str]:
    raw = resource.get("parameters")
    entries: Any = None
    if isinstance(raw, dict):
        if "entry" in raw:
            entries = raw.get("entry")
        elif "@key" in raw:
            entries = [raw]
        else:
            entries = [
                {"@key": key, "$": value}
                for key, value in raw.items()
            ]
    elif isinstance(raw, list):
        entries = raw
    else:
        return []
    values: List[str] = []
    for item in _as_list(entries):
        if isinstance(item, dict):
            key = _as_text(
                item.get("@key") or item.get("key") or item.get("name")
            ).strip()
            if not key or any(
                secret in key.lower() for secret in ("pass", "secret")
            ):
                continue
            value = item.get("$")
            if value is None:
                value = item.get("value")
            text_value = _as_text(value).strip()
            values.append(
                "{}={}".format(key, text_value) if text_value else key
            )
        elif item is not None:
            text_value = _as_text(item).strip()
            if text_value:
                values.append(text_value)
    return values


def _apply_resource_info(
    info: ResourceInfo,
    resource: Dict[str, Any],
    kind_key: str,
) -> None:
    name = _as_text(resource.get("name")).strip()
    if name:
        info.name = name

    namespace = resource.get("namespace")
    if isinstance(namespace, dict):
        workspace_name = _as_text(namespace.get("name")).strip()
        if not workspace_name:
            workspace_name = _workspace_from_href(
                _as_text(namespace.get("href"))
            )
    else:
        workspace_name = _workspace_from_href(_as_text(namespace))
        if not workspace_name:
            workspace_name = _as_text(namespace).strip()
    if workspace_name:
        info.workspace = workspace_name

    store = resource.get("store")
    if isinstance(store, dict):
        store_name = _as_text(store.get("name")).strip()
        if store_name and info.workspace and store_name.startswith(
            info.workspace + ":"
        ):
            store_name = store_name.split(":", 1)[1]
        if store_name:
            info.store = store_name

    info.native_name = _as_text(resource.get("nativeName")).strip()
    info.title = _as_text(resource.get("title")).strip()

    attributes = resource.get("attributes")
    if kind_key == "feature":
        entries = _attribute_entries(attributes)
        if isinstance(attributes, dict) and (
            "attribute" in attributes or "attributes" in attributes
        ):
            info.attributes_count = len(entries)
        elif isinstance(attributes, list):
            info.attributes_count = len(
                [item for item in attributes if isinstance(item, dict)]
            )
        elif entries:
            info.attributes_count = len(entries)
        info.type = _geometry_type_from_attributes(attributes) or _as_text(
            resource.get("geometryType")
        ).strip()
    else:
        info.type = _as_text(resource.get("type")).strip()
        info.dimension_names = _dimension_names(resource)
        info.parameters = _coverage_parameters(resource)

    srs_value = resource.get("srs") or resource.get("nativeSRS") or ""
    if isinstance(srs_value, dict):
        info.srs = _crs_text(srs_value).strip()
    else:
        info.srs = _as_text(srs_value).strip()

    bbox = resource.get("nativeBoundingBox")
    if not isinstance(bbox, dict):
        bbox = resource.get("latLonBoundingBox")
    info.bbox = _bbox_text_from_obj(bbox)

    if "enabled" in resource:
        info.enabled = _as_optional_bool(resource.get("enabled"))
    if "advertised" in resource:
        info.advertised = _as_optional_bool(resource.get("advertised"))
    info.modified = _as_text(resource.get("dateModified")).strip()


def _srs_number_from_value(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, dict):
        for key in ("number", "code", "$"):
            if key in value:
                return _srs_number_from_value(value[key])
        return None
    text = _as_text(value).strip()
    if not text:
        return None
    match = re.search(r"(\d+)\s*$", text)
    return int(match.group(1)) if match else None


def _srs_text_from_number(number: Optional[int]) -> str:
    return "EPSG:{}".format(number) if number is not None else ""


def _apply_gwc_layer_info(
    info: GwcLayerInfo, layer: Dict[str, Any]
) -> None:
    name = _as_text(layer.get("name")).strip()
    if name:
        info.name = name
        if ":" in name:
            info.workspace = name.split(":", 1)[0]
    if "enabled" in layer:
        info.enabled = _as_optional_bool(layer.get("enabled"))
    if "inMemoryCached" in layer:
        info.in_memory = _as_optional_bool(layer.get("inMemoryCached"))
    info.mime_formats = [
        _as_text(item).strip()
        for item in _as_list(layer.get("mimeFormats"))
        if _as_text(item).strip()
    ]
    raw_subsets = layer.get("gridSubsets")
    if isinstance(raw_subsets, dict):
        if "gridSubset" in raw_subsets:
            raw_subsets = raw_subsets.get("gridSubset")
        elif "gridSetName" in raw_subsets or "gridSetId" in raw_subsets:
            raw_subsets = [raw_subsets]
        else:
            raw_subsets = _as_list(raw_subsets)
    subsets: List[GwcGridSubset] = []
    for item in _as_list(raw_subsets):
        if not isinstance(item, dict):
            continue
        gridset_name = _as_text(
            item.get("gridSetName")
            or item.get("gridSetId")
            or item.get("name")
        ).strip()
        if not gridset_name:
            continue
        coords = _coords_from_value(
            item.get("extent") or item.get("bounds")
        )
        subsets.append(
            GwcGridSubset(
                gridset_name=gridset_name,
                extent_coords=coords,
                bbox=_bbox_coords_text(coords),
            )
        )
    info.grid_subsets = subsets
    for key in ("cacheSize", "diskUsage", "diskQuota", "size"):
        if key in layer and layer.get(key) is not None:
            value = layer.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                info.cache_size = format_bytes(int(value))
            else:
                info.cache_size = _as_text(value).strip()
            if info.cache_size:
                break
    for key in ("lastTruncate", "lastCleanup", "lastTruncateTime"):
        if key in layer and layer.get(key) is not None:
            info.last_truncate = _as_text(layer.get(key)).strip()
            if info.last_truncate:
                break


def _parse_gwc_gridset(
    fallback_name: str, payload: Any
) -> Optional[GwcGridsetInfo]:
    if not isinstance(payload, dict):
        return None
    data = payload.get("gridSet")
    if not isinstance(data, dict):
        data = payload
    srs_value = data.get("srs")
    srs_number = _srs_number_from_value(srs_value)
    srs = _srs_text_from_number(srs_number) or _crs_text(srs_value)
    coords = _coords_from_value(data.get("extent"))
    zoom_levels = 0
    for key in (
        "zoomLevels",
        "scaleDenominators",
        "resolutions",
        "scaleNames",
    ):
        value = data.get(key)
        if isinstance(value, list) and value:
            zoom_levels = len(value)
            break
    return GwcGridsetInfo(
        name=_as_text(data.get("name")).strip() or fallback_name,
        srs=srs.strip(),
        srs_number=srs_number,
        extent_coords=coords,
        bbox=_bbox_coords_text(coords),
        zoom_levels=zoom_levels,
    )


def _parse_gwc_disk_quota(payload: Any) -> GwcDiskQuota:
    if not isinstance(payload, dict):
        return GwcDiskQuota()
    data: Optional[Dict[str, Any]] = None
    for key in (
        "org.geowebcache.diskquota.DiskQuotaConfig",
        "DiskQuotaConfig",
        "diskQuota",
        "DiskQuota",
    ):
        candidate = payload.get(key)
        if isinstance(candidate, dict):
            data = candidate
            break
    if data is None:
        data = payload

    quota_bytes: Optional[int] = None
    used_bytes: Optional[int] = None
    global_quota = data.get("globalQuota") or data.get("quota")
    if isinstance(global_quota, dict):
        raw_bytes = global_quota.get("bytes")
        if raw_bytes is None:
            raw_bytes = global_quota.get("value")
        try:
            if raw_bytes is not None:
                quota_bytes = int(raw_bytes)
        except (TypeError, ValueError):
            quota_bytes = None
        raw_used = global_quota.get("used") or global_quota.get("usedBytes")
        try:
            if raw_used is not None:
                used_bytes = int(raw_used)
        except (TypeError, ValueError):
            used_bytes = None
    for key in ("usedBytes", "usedSpace", "usage"):
        if used_bytes is None and data.get(key) is not None:
            try:
                used_bytes = int(data.get(key))
            except (TypeError, ValueError):
                pass

    enabled = (
        _as_optional_bool(data.get("enabled")) if "enabled" in data else None
    )
    return GwcDiskQuota(
        enabled=enabled,
        quota_bytes=quota_bytes,
        used_bytes=used_bytes,
        cleanup_frequency=_as_text(
            data.get("cacheCleanUpFrequency")
            or data.get("cacheCleanupFrequency")
        ).strip(),
        cleanup_units=_as_text(
            data.get("cacheCleanUpUnits") or data.get("cacheCleanupUnits")
        ).strip(),
        policy=_as_text(
            data.get("globalExpirationPolicyName")
            or data.get("expirationPolicyName")
        ).strip(),
        max_concurrent_cleanups=_as_text(
            data.get("maxConcurrentCleanUps")
        ).strip(),
    )


def _parse_fonts(payload: Dict[str, Any]) -> List[str]:
    """Разобрать список шрифтов из ответа GeoServer ``/rest/fonts.json``."""

    if not isinstance(payload, dict):
        raise GeoServerResponseError(
            "Неожиданный формат JSON в ответе /rest/fonts.json."
        )
    raw_fonts = payload.get("fonts")
    if isinstance(raw_fonts, dict):
        if "entry" in raw_fonts:
            raw_fonts = raw_fonts["entry"]
        elif "font" in raw_fonts:
            raw_fonts = raw_fonts["font"]
        else:
            raise GeoServerResponseError(
                "Неожиданный формат JSON в ответе /rest/fonts.json."
            )
    if not isinstance(raw_fonts, list):
        raise GeoServerResponseError(
            "Неожиданный формат JSON в ответе /rest/fonts.json."
        )

    names: List[str] = []
    for item in raw_fonts:
        if isinstance(item, dict):
            name = _as_text(
                item.get("name") or item.get("entry") or item.get("$")
            )
        else:
            name = _as_text(item)
        name = name.strip()
        if name:
            names.append(name)
    return sorted(set(names), key=str.casefold)


def _parse_gwc_layers(payload: Any) -> Set[str]:
    """Разобрать ответ GeoWebCache ``/gwc/rest/layers`` в имена слоёв."""

    if isinstance(payload, dict):
        payload = payload.get("layers") or []
    if not isinstance(payload, list):
        return set()
    names: Set[str] = set()
    for item in payload:
        if isinstance(item, dict):
            name = _as_text(
                item.get("name")
                or item.get("layer")
                or item.get("identifier")
            ).strip()
        else:
            name = _as_text(item).strip()
        if name:
            names.add(name)
    return names


def _style_names(styles: Any) -> List[str]:
    if not isinstance(styles, dict):
        return []
    names: List[str] = []
    for item in _as_list(styles.get("style")):
        if isinstance(item, dict):
            name = _as_text(item.get("name") or item.get("@name"))
        else:
            name = _as_text(item)
        if name:
            names.append(name)
    return names


_HREF_WORKSPACE_RE = re.compile(r"/workspaces/([^/]+)/")
_HREF_STORE_RE = re.compile(r"/(?:datastores|coveragestores)/([^/]+)/")


def _workspace_from_href(href: str) -> str:
    match = _HREF_WORKSPACE_RE.search(unquote(href or ""))
    return match.group(1) if match else ""


def _store_from_href(href: str) -> str:
    match = _HREF_STORE_RE.search(unquote(href or ""))
    return match.group(1) if match else ""


def _relative_rest_path(href: str) -> str:
    """Вырезать из ссылки GeoServer путь относительно ``/rest/``.

    Путь возвращается в исходном процентном кодировании, чтобы его можно было
    безопасно запросить повторно.
    """

    if not href:
        return ""
    path = urlsplit(href).path
    marker = "/rest/"
    index = path.find(marker)
    if index < 0:
        return ""
    return path[index + len(marker):]


def _store_path_from_resource_path(path: str) -> str:
    """Путь к хранилищу по пути ресурса (запасной вариант)."""

    match = re.match(
        r"(workspaces/[^/]+/(?:datastores|coveragestores)/[^/]+)/",
        path or "",
    )
    if not match:
        return ""
    return match.group(1) + ".json"


def _crs_text(value: Any) -> str:
    if isinstance(value, dict):
        return _as_text(value.get("$") or value.get("crs") or "")
    return _as_text(value)


_EPSG_AUTHORITY_RE = re.compile(
    r'AUTHORITY\s*\[\s*"EPSG"\s*,\s*"(\d+)"\s*\]', re.IGNORECASE
)


def _native_srs(resource: Dict[str, Any]) -> str:
    """Нативная система координат ресурса.

    В JSON GeoServer она лежит в ``nativeBoundingBox.crs`` (строкой или
    объектом ``{"$": "EPSG:..."}``). Если поля нет, код EPSG извлекается из
    WKT в ``nativeCRS``.
    """

    bbox = resource.get("nativeBoundingBox")
    if isinstance(bbox, dict):
        text = _crs_text(bbox.get("crs")).strip()
        if text:
            return text

    native = resource.get("nativeCRS")
    if isinstance(native, dict):
        text = _as_text(native.get("$")).strip()
    else:
        text = _as_text(native).strip()
    if not text:
        return ""
    if text.upper().startswith("EPSG:") or text.startswith("urn:"):
        return text
    matches = _EPSG_AUTHORITY_RE.findall(text)
    if matches:
        return "EPSG:" + matches[-1]
    return ""


def _apply_resource_details(
    info: LayerInfo, payload: Dict[str, Any]
) -> str:
    """Заполнить поля из описания ресурса; вернуть путь к хранилищу."""

    resource: Optional[Dict[str, Any]] = None
    for key in ("featureType", "coverage", "wmsLayer", "wmtsLayer"):
        candidate = payload.get(key)
        if isinstance(candidate, dict):
            resource = candidate
            break
    if resource is None:
        return ""

    short_name = _as_text(resource.get("name"))
    if short_name:
        info.resource_name = short_name
    info.title = _as_text(resource.get("title") or resource.get("name"))
    info.srs = _as_text(resource.get("srs") or resource.get("nativeSRS"))
    info.native_name = _as_text(
        resource.get("nativeName") or resource.get("name")
    )
    info.native_srs = _native_srs(resource)

    store = resource.get("store")
    if isinstance(store, dict):
        return _relative_rest_path(_as_text(store.get("href")))
    return ""


def _connection_parameters(payload: Dict[str, Any]) -> Dict[str, str]:
    """Разобрать ``connectionParameters`` из описания хранилища.

    GeoServer возвращает их списком ``entry`` из ``{"@key": ..., "$": ...}``
    либо словарём (в старых версиях). Пароль в результат не включается.
    """

    store = payload.get("dataStore") or payload.get("coverageStore")
    if not isinstance(store, dict):
        return {}
    return _connection_parameters_from_store(store)


def _connection_parameters_from_store(
    store: Dict[str, Any]
) -> Dict[str, str]:
    """Параметры подключения из объекта dataStore/coverageStore и др."""

    raw = store.get("connectionParameters")
    if not isinstance(raw, dict):
        return {}

    entries = raw.get("entry", raw)
    if isinstance(entries, dict):
        if "@key" in entries:
            entries = [entries]
        else:
            entries = [
                {"@key": key, "$": value}
                for key, value in entries.items()
            ]

    params: Dict[str, str] = {}
    allowed = ("host", "port", "database", "schema", "user", "dbtype", "url")
    for item in _as_list(entries):
        if not isinstance(item, dict):
            continue
        key = _as_text(
            item.get("@key") or item.get("key") or item.get("name")
        ).lower()
        if key not in allowed:
            continue
        value = item.get("$")
        if value is None:
            value = item.get("value")
        params[key] = _as_text(value)
    return params


def _apply_store_details(info: LayerInfo, params: Dict[str, str]) -> None:
    info.host = params.get("host", "")
    info.port = params.get("port", "")
    info.database = params.get("database", "")
    info.schema = params.get("schema", "")
    info.db_user = params.get("user", "")
    info.db_type = params.get("dbtype", "")

