"""Построение URL предпросмотра слоёв и групп GeoServer.

Модуль не зависит от QGIS: ссылки можно проверять обычным интерпретатором.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional, Sequence, Tuple
from urllib.parse import urlencode

WORLD_BBOX: Tuple[float, float, float, float] = (-180.0, -90.0, 180.0, 90.0)
DEFAULT_SRS = "EPSG:4326"


def _four_numbers(values: Any) -> Optional[Tuple[float, float, float, float]]:
    if isinstance(values, str):
        parts = [part.strip() for part in values.split(",")]
    elif isinstance(values, (list, tuple)):
        parts = list(values)
    else:
        return None
    if len(parts) < 4:
        return None
    try:
        numbers = tuple(float(value) for value in parts[:4])
    except (TypeError, ValueError):
        return None
    return (numbers[0], numbers[1], numbers[2], numbers[3])


def preview_bbox_srs(
    layer: Any,
) -> Tuple[Tuple[float, float, float, float], str]:
    """Подобрать рамку и CRS для WMS GetMap слоя."""

    latlon = _four_numbers(getattr(layer, "latlon_bbox", None))
    if latlon is not None:
        return latlon, DEFAULT_SRS
    native = _four_numbers(getattr(layer, "native_bbox", None))
    if native is not None:
        srs = str(getattr(layer, "native_srs", "") or "").strip()
        return native, srs or DEFAULT_SRS
    return WORLD_BBOX, DEFAULT_SRS


def getmap_url(
    server_url: str,
    layer_name: str,
    bbox: Optional[Sequence[float]] = None,
    srs: str = DEFAULT_SRS,
    width: int = 512,
    height: int = 512,
    style: str = "",
    version: str = "1.1.1",
    format: str = "image/png",
) -> str:
    """Собрать URL WMS GetMap для предпросмотра слоя или группы."""

    numbers = _four_numbers(bbox) if bbox is not None else WORLD_BBOX
    if numbers is None:
        numbers = WORLD_BBOX
    params = [
        ("SERVICE", "WMS"),
        ("VERSION", version),
        ("REQUEST", "GetMap"),
        ("LAYERS", layer_name),
        ("STYLES", style or ""),
        ("CRS" if version.startswith("1.3") else "SRS", srs or DEFAULT_SRS),
        ("BBOX", ",".join("{:.12g}".format(value) for value in numbers)),
        ("WIDTH", str(max(1, int(width)))),
        ("HEIGHT", str(max(1, int(height)))),
        ("FORMAT", format or "image/png"),
        ("TRANSPARENT", "TRUE"),
    ]
    return server_url.rstrip("/") + "/wms?" + urlencode(params)


def layer_preview_url(
    server_url: str,
    layer: Any,
    style: Optional[str] = None,
    width: int = 512,
    height: int = 512,
) -> str:
    """URL GetMap для слоя :class:`LayerInfo` или произвольного объекта."""

    bbox, srs = preview_bbox_srs(layer)
    chosen_style = style
    if chosen_style is None:
        chosen_style = str(getattr(layer, "default_style", "") or "")
    name = str(getattr(layer, "name", "") or "").strip()
    return getmap_url(
        server_url,
        name,
        bbox=bbox,
        srs=srs,
        width=width,
        height=height,
        style=chosen_style,
    )


def layer_group_preview_url(
    server_url: str,
    group: Any,
    width: int = 512,
    height: int = 512,
) -> str:
    """URL GetMap для группы слоёв :class:`LayerGroupInfo`."""

    bbox = _four_numbers(getattr(group, "bbox", "")) or WORLD_BBOX
    srs = str(getattr(group, "crs", "") or "").strip() or DEFAULT_SRS
    name = str(getattr(group, "name", "") or "").strip()
    return getmap_url(
        server_url, name, bbox=bbox, srs=srs, width=width, height=height
    )


def openlayers_preview_url(server_url: str, layer_name: str) -> str:
    """Ссылка на страницу предпросмотра GeoServer (OpenLayers)."""

    base = server_url.rstrip("/")
    return (
        base
        + "/web/wicket/bookmarkable/org.geoserver.web.demo.MapPreviewPage"
        + "?0&layer="
        + urlencode({"layer": layer_name}).split("layer=", 1)[-1]
    )


def available_preview_layers(
    layers: Iterable[Any], style: Any
) -> list:
    """Слои, для которых можно показать предпросмотр выбранного стиля."""

    style_name = str(getattr(style, "name", "") or "")
    style_workspace = str(getattr(style, "workspace", "") or "")
    matched = []
    for layer in layers:
        names = list(getattr(layer, "styles", []) or [])
        if getattr(layer, "default_style", ""):
            names.append(layer.default_style)
        if style_name not in names:
            continue
        layer_workspace = str(getattr(layer, "workspace", "") or "")
        if style_workspace and layer_workspace != style_workspace:
            continue
        matched.append(layer)
    return matched
