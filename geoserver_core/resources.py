"""Модуль GeoServer REST-клиента: resources"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Set, Tuple
from urllib.parse import quote
import re

from .base import GeoServerError, MAX_RESOURCE_DETAILS, RESOURCE_DETAIL_WORKERS, RESOURCE_KINDS, _as_list, _as_optional_bool, _as_text, _bbox_text_from_obj, _crs_text, _relative_rest_path, _workspace_from_href

from .models import ResourceCatalog, ResourceInfo

from .stores import _store_list_items

from .workspaces import _workspace_list_items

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

def _store_path_from_resource_path(path: str) -> str:
    """Путь к хранилищу по пути ресурса (запасной вариант)."""

    match = re.match(
        r"(workspaces/[^/]+/(?:datastores|coveragestores)/[^/]+)/",
        path or "",
    )
    if not match:
        return ""
    return match.group(1) + ".json"



class _ResourcesMixin:
    """Методы GeoServerClient для домена «resources»."""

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
