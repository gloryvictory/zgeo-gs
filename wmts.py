"""Загрузка и разбор WMTS capabilities GeoServer (GeoWebCache).

Модуль использует только стандартную библиотеку и не зависит от QGIS.
По WMTS capabilities подбираются стиль, растровый формат, TileMatrixSet и
система координат, подходящие для добавления слоя в QGIS как WMTS.
"""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

DEFAULT_WMTS_TIMEOUT = 10.0
WMTS_PATH = "/gwc/service/wmts"


class WmtsError(Exception):
    """Не удалось получить или разобрать WMTS capabilities."""


@dataclass(frozen=True)
class WmtsLayerSettings:
    """Параметры слоя для URI провайдера WMS/WMTS в QGIS."""

    layer: str
    style: str
    format: str
    tile_matrix_set: str
    crs: str


def capabilities_url(server_url: str) -> str:
    """Адрес GetCapabilities GeoWebCache WMTS для GeoServer."""

    return (
        server_url.rstrip("/")
        + WMTS_PATH
        + "?SERVICE=WMTS&REQUEST=GetCapabilities&VERSION=1.0.0"
    )


def normalize_crs(value: str) -> str:
    """Привести CRS из WMTS capabilities к виду ``EPSG:3857``."""

    text = (value or "").strip()
    if not text:
        return ""
    upper = text.upper()
    match = re.match(r"^EPSG\s*:\s*(\d+)$", upper)
    if match:
        code = match.group(1)
    else:
        tokens = [token for token in re.split(r"[:/]+", upper) if token]
        if not tokens or "EPSG" not in tokens:
            return ""
        if not tokens[-1].isdigit():
            return ""
        code = tokens[-1]
    # 900913 — старое имя того же Web Mercator в GeoServer/GeoWebCache.
    if code == "900913":
        code = "3857"
    return "EPSG:" + code


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(element: ElementTree.Element, name: str) -> List[ElementTree.Element]:
    return [child for child in element if _local(child.tag) == name]


def _child(
    element: ElementTree.Element, name: str
) -> Optional[ElementTree.Element]:
    for child in element:
        if _local(child.tag) == name:
            return child
    return None


def _child_text(element: ElementTree.Element, name: str) -> str:
    child = _child(element, name)
    if child is None:
        return ""
    return (child.text or "").strip()


def _select_style(layer_element: ElementTree.Element) -> str:
    first_style = ""
    for style in _children(layer_element, "Style"):
        identifier = _child_text(style, "Identifier")
        if not identifier:
            continue
        if not first_style:
            first_style = identifier
        is_default = (style.get("isDefault") or "").strip().lower()
        if is_default == "true":
            return identifier
    return first_style


def _select_format(
    layer_element: ElementTree.Element,
    layer_name: str,
    preferred: str = "",
) -> str:
    formats = [
        (child.text or "").strip()
        for child in _children(layer_element, "Format")
        if (child.text or "").strip()
    ]
    image_formats = [
        fmt for fmt in formats if fmt.lower().startswith("image/")
    ]
    if not image_formats:
        raise WmtsError(
            "WMTS не предлагает растровый формат для слоя «{}».".format(
                layer_name
            )
        )
    wanted_format = (preferred or "").strip().lower()
    if wanted_format:
        for fmt in image_formats:
            if fmt.lower() == wanted_format:
                return fmt
    preferred = ("image/png", "image/jpeg", "image/webp", "image/gif")
    for wanted in preferred:
        for fmt in image_formats:
            if fmt.lower() == wanted:
                return fmt
    return image_formats[0]


def _select_tile_matrix_set(
    layer_element: ElementTree.Element,
    tms_crs: Dict[str, str],
    preferred_srs: str,
) -> Tuple[str, str]:
    links: List[str] = []
    for link in _children(layer_element, "TileMatrixSetLink"):
        identifier = _child_text(link, "TileMatrixSet")
        if identifier and identifier not in links:
            links.append(identifier)
    if not links:
        raise WmtsError("Для слоя WMTS не указан TileMatrixSet.")

    preferred = normalize_crs(preferred_srs)
    for identifier in links:
        if preferred and tms_crs.get(identifier) == preferred:
            return identifier, tms_crs[identifier]
    for identifier in links:
        crs = tms_crs.get(identifier, "")
        if crs == "EPSG:3857":
            return identifier, crs

    identifier = links[0]
    crs = tms_crs.get(identifier, "") or preferred or "EPSG:3857"
    return identifier, crs


def parse_wmts_capabilities(
    xml_data,
    layer_name: str,
    preferred_srs: str = "",
    preferred_format: str = "",
) -> WmtsLayerSettings:
    """Выбрать параметры слоя из XML WMTS capabilities."""

    if isinstance(xml_data, str):
        xml_data = xml_data.encode("utf-8")
    try:
        root = ElementTree.fromstring(xml_data)
    except ElementTree.ParseError as error:
        raise WmtsError(
            "WMTS вернул некорректный XML: {}".format(error)
        ) from error

    contents = _child(root, "Contents")
    if contents is None:
        raise WmtsError("В ответе WMTS нет раздела Contents.")

    tms_crs: Dict[str, str] = {}
    for matrix_set in _children(contents, "TileMatrixSet"):
        identifier = _child_text(matrix_set, "Identifier")
        if identifier:
            tms_crs[identifier] = normalize_crs(
                _child_text(matrix_set, "SupportedCRS")
            )

    layer_element = None
    for candidate in _children(contents, "Layer"):
        if _child_text(candidate, "Identifier") == layer_name:
            layer_element = candidate
            break
    if layer_element is None:
        raise WmtsError(
            "Слой «{}» не найден в WMTS (GeoWebCache).".format(layer_name)
        )

    style = _select_style(layer_element)
    image_format = _select_format(layer_element, layer_name, preferred_format)
    tile_matrix_set, crs = _select_tile_matrix_set(
        layer_element, tms_crs, preferred_srs
    )
    return WmtsLayerSettings(
        layer=layer_name,
        style=style,
        format=image_format,
        tile_matrix_set=tile_matrix_set,
        crs=crs,
    )


def fetch_wmts_layer(
    server_url: str,
    layer_name: str,
    login: str = "",
    password: str = "",
    preferred_srs: str = "",
    timeout: float = DEFAULT_WMTS_TIMEOUT,
    preferred_format: str = "",
) -> WmtsLayerSettings:
    """Запросить WMTS capabilities GeoWebCache и выбрать параметры слоя."""

    url = capabilities_url(server_url)
    request = Request(
        url,
        headers={
            "User-Agent": "ZGeo-GS",
            "Accept": "application/xml, text/xml, */*",
        },
    )
    if login:
        credentials = "{}:{}".format(login, password).encode("utf-8")
        request.add_header(
            "Authorization",
            "Basic " + base64.b64encode(credentials).decode("ascii"),
        )

    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read()
    except HTTPError as error:
        if error.code in (401, 403):
            raise WmtsError(
                "WMTS (GeoWebCache) отклонил логин или пароль "
                "(HTTP {}).".format(error.code)
            ) from error
        if error.code == 404:
            raise WmtsError(
                "WMTS недоступен: GeoWebCache не найден (HTTP 404)."
            ) from error
        raise WmtsError(
            "WMTS вернул ошибку HTTP {}.".format(error.code)
        ) from error
    except (URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise WmtsError(
            "Не удалось получить WMTS capabilities: {}".format(reason)
        ) from error

    return parse_wmts_capabilities(
        data, layer_name, preferred_srs, preferred_format
    )
