"""Модуль GeoServer REST-клиента: base"""

from __future__ import annotations

try:
    from ..i18n import tr_text
except ImportError:  # автономный импорт в тестах
    from i18n import tr_text

from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlsplit, urlunsplit
import json
import math
import re

DEFAULT_SERVER = "http://localhost:8080/geoserver"


DEFAULT_LOGIN = "admin"


DEFAULT_PASSWORD = "geoserver"


DEFAULT_TIMEOUT = 10.0


MAX_LAYER_DETAILS = 200


LAYER_DETAIL_WORKERS = 8


MAX_STYLE_DETAILS = 300


STYLE_DETAIL_WORKERS = 8


MAX_WORKSPACE_DETAILS = 300


WORKSPACE_DETAIL_WORKERS = 8


WORKSPACE_STORE_FIELDS = (
    ("data_stores", "dataStores", "dataStore"),
    ("coverage_stores", "coverageStores", "coverageStore"),
    ("wms_stores", "wmsStores", "wmsStore"),
    ("wmts_stores", "wmtsStores", "wmtsStore"),
)


MAX_STORE_DETAILS = 300


STORE_DETAIL_WORKERS = 8


MAX_LAYER_GROUP_DETAILS = 300


LAYER_GROUP_DETAIL_WORKERS = 8


MAX_RESOURCE_DETAILS = 300


RESOURCE_DETAIL_WORKERS = 8


MAX_GWC_DETAILS = 300


GWC_DETAIL_WORKERS = 8


STORE_KINDS = (
    ("data", "datastores", "dataStores", "dataStore", "Хранилище данных"),
    (
        "coverage",
        "coveragestores",
        "coverageStores",
        "coverageStore",
        "Хранилище покрытий",
    ),
    ("wms", "wmsstores", "wmsStores", "wmsStore", "WMS-хранилище"),
    ("wmts", "wmtsstores", "wmtsStores", "wmtsStore", "WMTS-хранилище"),
)


RESOURCE_KINDS = (
    (
        "feature",
        "datastores",
        "dataStores",
        "dataStore",
        "featuretypes.json",
        "featureTypes",
        "featureType",
        "Тип объектов",
    ),
    (
        "coverage",
        "coveragestores",
        "coverageStores",
        "coverageStore",
        "coverages.json",
        "coverages",
        "coverage",
        "Покрытие",
    ),
)


_TYPE_LABELS = {
    "VECTOR": "Векторный",
    "RASTER": "Растровый",
    "WMS": "WMS",
    "WMTS": "WMTS",
    "LAYERGROUP": "Группа слоёв",
}


_HREF_WORKSPACE_RE = re.compile(r"/workspaces/([^/]+)/")


_HREF_STORE_RE = re.compile(r"/(?:datastores|coveragestores)/([^/]+)/")


_EPSG_AUTHORITY_RE = re.compile(
    r'AUTHORITY\s*\[\s*"EPSG"\s*,\s*"(\d+)"\s*\]', re.IGNORECASE
)


class GeoServerError(Exception):
    """Базовая ошибка взаимодействия с GeoServer."""


class GeoServerConnectionError(GeoServerError):
    """Сервер недоступен: сеть, DNS, таймаут."""


class GeoServerAuthError(GeoServerError):
    """Сервер отклонил логин или пароль."""


class GeoServerResponseError(GeoServerError):
    """Сервер вернул ошибку или неожиданный ответ."""


def normalize_server_url(value: str) -> str:
    """Привести адрес GeoServer к виду ``http://host/context``.

    Поддерживаются адреса без схемы (``localhost:8080/geoserver``), адреса с
    завершающим слешем и полные адреса REST API (``.../geoserver/rest``).
    """

    text = (value or "").strip()
    if not text:
        raise ValueError("Укажите имя сервера GeoServer.")

    if "://" not in text:
        text = "http://" + text

    parts = urlsplit(text)
    if parts.scheme not in ("http", "https"):
        raise ValueError(
            "Адрес сервера должен начинаться с http:// или https://."
        )
    if not parts.netloc or not parts.hostname:
        raise ValueError("В адресе сервера не указан хост.")
    if any(character.isspace() for character in parts.netloc):
        raise ValueError("Адрес сервера не должен содержать пробелы.")
    if parts.username is not None or parts.password is not None:
        raise ValueError(
            "Укажите логин и пароль в отдельных полях, а не в адресе сервера."
        )
    try:
        parts.port
    except ValueError as error:
        raise ValueError("В адресе сервера указан некорректный порт.") from error

    path = parts.path.rstrip("/")
    if path.endswith("/web"):
        path = path[: -len("/web")].rstrip("/")

    # Если вставили полный путь REST API, оставляем только контекст GeoServer.
    segments = [segment for segment in path.split("/") if segment]
    if "rest" in segments:
        path = "/" + "/".join(segments[: segments.index("rest")])
        path = path.rstrip("/")

    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _as_list(value: Any) -> List[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _decode_json(raw: bytes) -> str:
    """Декодировать JSON GeoServer.

    Обычно ответ приходит в UTF-8, но GeoServer на Windows может отдавать
    JSON в системной кодировке (например, cp1251), не указывая charset в
    заголовке Content-Type. Поэтому при ошибке UTF-8 пробуем однобайтовые
    кодировки.
    """

    for encoding in ("utf-8-sig", "cp1251", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return tr_text("да" if value else "нет")
    if isinstance(value, (str, int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def _as_optional_bool(value: Any) -> Optional[bool]:
    """Преобразовать значение GeoServer в bool или None, если оно не задано."""

    if isinstance(value, bool):
        return value
    text = _as_text(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    return None


def _names_from(payload: Dict[str, Any], section: str, child: str) -> List[str]:
    container = payload.get(section)
    if not isinstance(container, dict):
        return []
    names: List[str] = []
    for item in _as_list(container.get(child)):
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = _as_text(
                item.get("name") or item.get("Name") or item.get("@name")
            )
        else:
            name = ""
        if name:
            names.append(name)
    return sorted(set(names), key=str.casefold)


def _format_number(value: Any) -> str:
    """Аккуратно отформатировать число координаты или размера."""

    if value is None or value == "":
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _as_text(value).strip()
    if not math.isfinite(number):
        return ""
    if number == 0:
        return "0"
    if number.is_integer() and abs(number) < 1e15:
        return str(int(number))
    text = "{:.6f}".format(number).rstrip("0").rstrip(".")
    return text or "0"


def _coords_from_value(value: Any) -> List[float]:
    """Достать четыре координаты из списка, объекта coords или bounds."""

    if isinstance(value, dict):
        if "coords" in value:
            value = value.get("coords")
        if isinstance(value, dict):
            if "double" in value:
                value = value.get("double")
            else:
                lower = {str(k).lower(): v for k, v in value.items()}
                if all(
                    key in lower
                    for key in ("minx", "miny", "maxx", "maxy")
                ):
                    value = [
                        lower["minx"],
                        lower["miny"],
                        lower["maxx"],
                        lower["maxy"],
                    ]
    if isinstance(value, (list, tuple)):
        result: List[float] = []
        for item in value:
            try:
                result.append(float(item))
            except (TypeError, ValueError):
                return []
        return result
    return []


def _bbox_coords_text(coords: Any) -> str:
    values = _coords_from_value(coords)
    if len(values) < 4:
        return ""
    return ", ".join(_format_number(value) for value in values[:4])


def _bbox_values_from_obj(value: Any) -> List[float]:
    """Четыре координаты рамки из объекта ``minx/miny/maxx/maxy``."""

    if not isinstance(value, dict):
        return []
    lower = {str(key).lower(): item for key, item in value.items()}
    if all(key in lower for key in ("minx", "miny", "maxx", "maxy")):
        try:
            return [
                float(lower[key])
                for key in ("minx", "miny", "maxx", "maxy")
            ]
        except (TypeError, ValueError):
            return []
    if "coords" in value:
        return _coords_from_value(value.get("coords"))[:4]
    return []


def _bbox_text_from_obj(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    if "coords" in value:
        return _bbox_coords_text(value)
    lower = {str(k).lower(): v for k, v in value.items()}
    if all(key in lower for key in ("minx", "miny", "maxx", "maxy")):
        return ", ".join(
            _format_number(lower[key]) for key in ("minx", "miny", "maxx", "maxy")
        )
    return ""


def _unique_texts(values: List[str]) -> List[str]:
    result: List[str] = []
    for value in values:
        if value and value not in result:
            result.append(value)
    return result


def _srs_number_from_value(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, dict):
        for key in ("number", "code", "$"):
            if key in value:
                return _srs_number_from_value(value[key])
        return None
    text = _as_text(value).strip()
    if not text:
        return None
    match = re.search(r"(\d+)\s*$", text)
    return int(match.group(1)) if match else None


def _srs_text_from_number(number: Optional[int]) -> str:
    return "EPSG:{}".format(number) if number is not None else ""


def _style_names(styles: Any) -> List[str]:
    if not isinstance(styles, dict):
        return []
    names: List[str] = []
    for item in _as_list(styles.get("style")):
        if isinstance(item, dict):
            name = _as_text(item.get("name") or item.get("@name"))
        else:
            name = _as_text(item)
        if name:
            names.append(name)
    return names


def _workspace_from_href(href: str) -> str:
    match = _HREF_WORKSPACE_RE.search(unquote(href or ""))
    return match.group(1) if match else ""


def _store_from_href(href: str) -> str:
    match = _HREF_STORE_RE.search(unquote(href or ""))
    return match.group(1) if match else ""


def _relative_rest_path(href: str) -> str:
    """Вырезать из ссылки GeoServer путь относительно ``/rest/``.

    Путь возвращается в исходном процентном кодировании, чтобы его можно было
    безопасно запросить повторно.
    """

    if not href:
        return ""
    path = urlsplit(href).path
    marker = "/rest/"
    index = path.find(marker)
    if index < 0:
        return ""
    return path[index + len(marker):]


def _crs_text(value: Any) -> str:
    if isinstance(value, dict):
        return _as_text(value.get("$") or value.get("crs") or "")
    return _as_text(value)
