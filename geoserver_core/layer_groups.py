"""Модуль GeoServer REST-клиента: layer_groups"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import quote

from .base import GeoServerError, LAYER_GROUP_DETAIL_WORKERS, MAX_LAYER_GROUP_DETAILS, _as_list, _as_optional_bool, _as_text, _bbox_text_from_obj, _crs_text, _relative_rest_path, _style_names, _unique_texts, _workspace_from_href

from .models import LayerGroupCatalog, LayerGroupInfo

from .stores import _store_list_items

from .workspaces import _workspace_list_items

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



class _LayerGroupsMixin:
    """Методы GeoServerClient для домена «layer_groups»."""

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
