"""Модуль GeoServer REST-клиента: gwc"""

from __future__ import annotations

try:
    from ..i18n import format_bytes
except ImportError:  # автономный импорт в тестах
    from i18n import format_bytes

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Set
from urllib.parse import quote
import json

from .base import GWC_DETAIL_WORKERS, GeoServerError, MAX_GWC_DETAILS, _as_list, _as_optional_bool, _as_text, _bbox_coords_text, _coords_from_value, _crs_text, _decode_json, _srs_number_from_value, _srs_text_from_number

from .models import GwcCatalog, GwcDiskQuota, GwcGridSubset, GwcGridsetInfo, GwcLayerInfo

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



class _GwcMixin:
    """Методы GeoServerClient для домена «gwc»."""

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
