"""ZGeo-GS — подключение к GeoServer по REST API для QGIS."""


def classFactory(iface):
    """Точка входа QGIS-плагина."""

    from .plugin import ZGeoGsPlugin

    return ZGeoGsPlugin(iface)
