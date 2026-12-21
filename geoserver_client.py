"""REST-клиент GeoServer без зависимостей от QGIS.

Клиент обращается к GeoServer REST API по HTTP(S) с Basic-аутентификацией.
Используется только стандартная библиотека Python, поэтому модуль можно
тестировать обычным интерпретатором без запуска QGIS.
"""

from __future__ import annotations

import base64
import json
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from urllib.request import Request, urlopen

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

        return "Да" if self.in_gwc else "Нет"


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
        return "Да" if self.isolated else "Нет"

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
        return "Да" if self.enabled else "Нет"

    @property
    def workspace_text(self) -> str:
        return self.workspace or "—"


@dataclass
class StoreCatalog:
    """Результат загрузки хранилищ через REST API."""

    stores: List[StoreInfo] = field(default_factory=list)
    total: int = 0
    warnings: List[str] = field(default_factory=list)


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

    def _headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/json",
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
        self, url: str, resource_label: str = "REST-ресурс"
    ) -> bytes:
        request = Request(
            url,
            headers=self._headers(),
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
        return "да" if value else "нет"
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

