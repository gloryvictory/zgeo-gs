"""REST-клиент GeoServer без зависимостей от QGIS.

Публичный фасад сохранён для совместимости импортов; реализация разделена
на доменные модули пакета :mod:`geoserver_core`.
"""

from __future__ import annotations

try:
    from .geoserver_core import *  # noqa: F403
except ImportError:  # автономный импорт в тестах без пакета
    from geoserver_core import *  # noqa: F403
