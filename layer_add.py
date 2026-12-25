"""Добавление слоёв GeoServer в проект QGIS как WMS, WFS или WMTS."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from qgis.core import (
    QgsDataSourceUri,
    QgsMapLayer,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
)

from .geoserver_client import GeoServerClient, LayerInfo
from .wmts import WmtsError, WmtsLayerSettings, fetch_wmts_layer

WMS_KIND = "wms"
WFS_KIND = "wfs"
WMTS_KIND = "wmts"

KIND_LABELS = {
    WMS_KIND: "WMS",
    WFS_KIND: "WFS",
    WMTS_KIND: "WMTS",
}


class LayerAddError(Exception):
    """Не удалось добавить слой в QGIS."""


@dataclass(frozen=True)
class LayerAddOptions:
    """Параметры подключения OWS, выбранные пользователем."""

    crs: str = ""
    format: str = ""
    version: str = ""


def _clean_option(value: Optional[str]) -> str:
    return (value or "").strip()


def _encoded_uri(uri: QgsDataSourceUri) -> str:
    value = uri.encodedUri()
    if isinstance(value, str):
        return value
    return bytes(value).decode("utf-8")


def _plain_uri(uri: QgsDataSourceUri) -> str:
    try:
        value = uri.uri(False)
    except TypeError:  # QGIS 3.x
        value = uri.uri()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8")
    return str(value)


def _display_name(layer: LayerInfo) -> str:
    return (layer.title or layer.name).strip() or layer.name


def _set_auth(uri: QgsDataSourceUri, client: GeoServerClient) -> None:
    if client.login:
        uri.setUsername(client.login)
        uri.setPassword(client.password)


def build_wms_uri(
    client: GeoServerClient,
    layer: LayerInfo,
    options: Optional[LayerAddOptions] = None,
) -> str:
    """URI провайдера ``wms`` для слоя GeoServer."""

    options = options or LayerAddOptions()
    uri = QgsDataSourceUri()
    uri.setParam("url", client.server_url + "/wms")
    uri.setParam("layers", layer.name)
    uri.setParam("styles", layer.default_style or "")
    uri.setParam("format", _clean_option(options.format) or "image/png")
    uri.setParam("version", _clean_option(options.version) or "1.1.1")
    crs = _clean_option(options.crs) or layer.srs
    if crs:
        uri.setParam("crs", crs)
    _set_auth(uri, client)
    return _encoded_uri(uri)


def build_wfs_uri(
    client: GeoServerClient,
    layer: LayerInfo,
    options: Optional[LayerAddOptions] = None,
) -> str:
    """URI провайдера ``WFS`` для слоя GeoServer."""

    options = options or LayerAddOptions()
    uri = QgsDataSourceUri()
    uri.setParam("url", client.server_url + "/wfs")
    uri.setParam("typename", layer.name)
    crs = _clean_option(options.crs) or layer.srs
    if crs:
        uri.setParam("srsname", crs)
    uri.setParam("version", _clean_option(options.version) or "1.1.0")
    output_format = _clean_option(options.format)
    if output_format:
        uri.setParam("outputFormat", output_format)
    _set_auth(uri, client)
    return _plain_uri(uri)


def build_wmts_uri(
    client: GeoServerClient,
    layer: LayerInfo,
    settings: WmtsLayerSettings,
    options: Optional[LayerAddOptions] = None,
) -> str:
    """URI провайдера ``wms`` (режим WMTS) для слоя GeoWebCache."""

    options = options or LayerAddOptions()
    uri = QgsDataSourceUri()
    uri.setParam("url", client.server_url + "/gwc/service/wmts")
    uri.setParam("layers", layer.name)
    uri.setParam("styles", settings.style)
    uri.setParam("format", _clean_option(options.format) or settings.format)
    uri.setParam("crs", settings.crs)
    uri.setParam("tileMatrixSet", settings.tile_matrix_set)
    _set_auth(uri, client)
    return _encoded_uri(uri)


def create_ows_layer(
    client: GeoServerClient,
    layer: LayerInfo,
    kind: str,
    options: Optional[LayerAddOptions] = None,
) -> QgsMapLayer:
    """Создать слой QGIS, ещё не добавляя его в проект."""

    options = options or LayerAddOptions()
    name = _display_name(layer)
    if kind == WMS_KIND:
        source = build_wms_uri(client, layer, options)
        return QgsRasterLayer(source, name, "wms")

    if kind == WFS_KIND:
        if layer.type and not layer.is_vector:
            raise LayerAddError(
                "WFS поддерживается только для векторных слоёв "
                "(«{}» — {}).".format(layer.name, layer.type.lower())
            )
        source = build_wfs_uri(client, layer, options)
        return QgsVectorLayer(source, name, "WFS")

    if kind == WMTS_KIND:
        try:
            settings = fetch_wmts_layer(
                client.server_url,
                layer.name,
                client.login,
                client.password,
                preferred_srs=_clean_option(options.crs) or layer.srs,
                preferred_format=_clean_option(options.format),
            )
        except WmtsError as error:
            raise LayerAddError(str(error)) from error
        source = build_wmts_uri(client, layer, settings, options)
        return QgsRasterLayer(source, name, "wms")

    raise LayerAddError(
        "Неизвестный способ добавления слоя: {}".format(kind)
    )


def _layer_error_text(layer: QgsMapLayer) -> str:
    try:
        error = layer.error()
    except (AttributeError, RuntimeError):
        error = None
    if error is not None:
        for method in ("summary", "message"):
            getter = getattr(error, method, None)
            if getter is None:
                continue
            try:
                text = (getter() or "").strip()
            except (RuntimeError, TypeError):
                text = ""
            if text:
                return text
    return "провайдер QGIS не смог загрузить слой."


def add_layer_to_project(
    client: GeoServerClient,
    layer: LayerInfo,
    kind: str,
    iface=None,
    options: Optional[LayerAddOptions] = None,
) -> str:
    """Создать слой и добавить его в текущий проект QGIS.

    Возвращает имя добавленного слоя. При ошибке выбрасывает
    :class:`LayerAddError` с понятным пользователю сообщением.
    """

    label = KIND_LABELS.get(kind, kind.upper())
    try:
        map_layer = create_ows_layer(client, layer, kind, options)
    except LayerAddError:
        raise
    except Exception as error:  # noqa: BLE001 - ошибка провайдера QGIS
        raise LayerAddError(
            "Не удалось создать слой «{}» как {}: {}".format(
                layer.name, label, error
            )
        ) from error

    if not map_layer.isValid():
        detail = _layer_error_text(map_layer)
        raise LayerAddError(
            "Не удалось добавить слой «{}» как {}: {}".format(
                layer.name, label, detail
            )
        )

    added: Optional[QgsMapLayer] = QgsProject.instance().addMapLayer(
        map_layer
    )
    if added is None:
        raise LayerAddError(
            "QGIS не смог добавить слой «{}» в проект.".format(layer.name)
        )

    if iface is not None:
        get_canvas = getattr(iface, "mapCanvas", None)
        if callable(get_canvas):
            canvas = get_canvas()
            refresh = getattr(canvas, "refresh", None)
            if callable(refresh):
                refresh()

    return map_layer.name()
