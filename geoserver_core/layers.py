"""Модуль GeoServer REST-клиента: layers"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

from .base import GeoServerError, LAYER_DETAIL_WORKERS, MAX_LAYER_DETAILS, _EPSG_AUTHORITY_RE, _TYPE_LABELS, _as_text, _bbox_values_from_obj, _crs_text, _names_from, _relative_rest_path, _store_from_href, _style_names, _workspace_from_href

from .models import LayerCatalog, LayerInfo

from .resources import _store_path_from_resource_path

from .stores import _apply_store_details, _connection_parameters

def _layer_type_label(value: Any) -> str:
    text = _as_text(value).strip()
    if not text:
        return ""
    return _TYPE_LABELS.get(text.upper(), text)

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

    info.native_bbox = _bbox_values_from_obj(
        resource.get("nativeBoundingBox")
    )
    info.latlon_bbox = _bbox_values_from_obj(
        resource.get("latLonBoundingBox")
    )

    store = resource.get("store")
    if isinstance(store, dict):
        return _relative_rest_path(_as_text(store.get("href")))
    return ""



class _LayersMixin:
    """Методы GeoServerClient для домена «layers»."""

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
