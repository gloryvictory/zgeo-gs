"""Модуль GeoServer REST-клиента: workspaces"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Set, Tuple
from urllib.parse import quote

from .base import GeoServerError, MAX_WORKSPACE_DETAILS, WORKSPACE_DETAIL_WORKERS, WORKSPACE_STORE_FIELDS, _as_list, _as_optional_bool, _as_text, _names_from, _relative_rest_path

from .models import WorkspaceCatalog, WorkspaceInfo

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



class _WorkspacesMixin:
    """Методы GeoServerClient для домена «workspaces»."""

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
