"""Модуль GeoServer REST-клиента: stores"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Set, Tuple
from urllib.parse import quote

from .base import GeoServerError, MAX_STORE_DETAILS, STORE_DETAIL_WORKERS, STORE_KINDS, _as_list, _as_optional_bool, _as_text, _relative_rest_path, _workspace_from_href

from .models import LayerInfo, StoreCatalog, StoreInfo

from .workspaces import _workspace_list_items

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



class _StoresMixin:
    """Методы GeoServerClient для домена «stores»."""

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
