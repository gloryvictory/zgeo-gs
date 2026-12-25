"""Модуль GeoServer REST-клиента: core"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import base64
import json
import re
import socket

from .base import GeoServerAuthError, GeoServerConnectionError, GeoServerError, GeoServerResponseError, _as_list, _as_text, _decode_json, _names_from

from .models import GeoServerInfo

def _about_resources(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    about = payload.get("about")
    if not isinstance(about, dict):
        return []
    return [
        item for item in _as_list(about.get("resource")) if isinstance(item, dict)
    ]

def _parse_version(payload: Dict[str, Any]) -> Dict[str, str]:
    resources = _about_resources(payload)
    target: Optional[Dict[str, Any]] = None
    for item in resources:
        name = _as_text(item.get("@name") or item.get("name")).lower()
        if name == "geoserver":
            target = item
            break
    if target is None and resources:
        target = resources[0]
    if target is None:
        return {}

    aliases = {
        "version": "Version",
        "git-revision": "Git-Revision",
        "build-timestamp": "Build-Timestamp",
        "java-version": "Java-Version",
        "operating-system": "Operating-System",
    }
    result: Dict[str, str] = {}
    for key, value in target.items():
        if str(key).startswith("@"):
            continue
        text = _as_text(value)
        if text:
            canonical = aliases.get(str(key).lower(), str(key))
            result[canonical] = text
    return result

def _parse_status(payload: Dict[str, Any]) -> List[Tuple[str, str]]:
    result: List[Tuple[str, str]] = []
    seen = set()

    def add(name: str, status: str) -> None:
        if not name or name in seen:
            return
        seen.add(name)
        result.append((name, status or "—"))

    # Старый формат: about.resource с полем Status.
    for item in _about_resources(payload):
        name = _as_text(item.get("@name") or item.get("name"))
        status = _as_text(item.get("Status") or item.get("status"))
        if name and status:
            add(name, status)

    # GeoServer 2.2x/2.3x: statuss.status — список компонентов с href.
    statuss = payload.get("statuss")
    if isinstance(statuss, dict):
        for item in _as_list(statuss.get("status")):
            if isinstance(item, str):
                add(item, "")
                continue
            if not isinstance(item, dict):
                continue
            name = _as_text(item.get("name") or item.get("@name"))
            status = _as_text(
                item.get("Status")
                or item.get("status")
                or item.get("statusText")
            )
            add(name, status)

    return result

def _parse_fonts(payload: Dict[str, Any]) -> List[str]:
    """Разобрать список шрифтов из ответа GeoServer ``/rest/fonts.json``."""

    if not isinstance(payload, dict):
        raise GeoServerResponseError(
            "Неожиданный формат JSON в ответе /rest/fonts.json."
        )
    raw_fonts = payload.get("fonts")
    if isinstance(raw_fonts, dict):
        if "entry" in raw_fonts:
            raw_fonts = raw_fonts["entry"]
        elif "font" in raw_fonts:
            raw_fonts = raw_fonts["font"]
        else:
            raise GeoServerResponseError(
                "Неожиданный формат JSON в ответе /rest/fonts.json."
            )
    if not isinstance(raw_fonts, list):
        raise GeoServerResponseError(
            "Неожиданный формат JSON в ответе /rest/fonts.json."
        )

    names: List[str] = []
    for item in raw_fonts:
        if isinstance(item, dict):
            name = _as_text(
                item.get("name") or item.get("entry") or item.get("$")
            )
        else:
            name = _as_text(item)
        name = name.strip()
        if name:
            names.append(name)
    return sorted(set(names), key=str.casefold)



class _CoreMixin:
    """Методы GeoServerClient для домена «core»."""

    def endpoint(self, path: str) -> str:
        """Полный адрес REST-ресурса."""

        return "{}/{}".format(self.rest_url, path.lstrip("/"))

    def gwc_endpoint(self, path: str) -> str:
        """Полный адрес REST-ресурса GeoWebCache (GWC)."""

        return "{}/gwc/rest/{}".format(
            self.server_url, path.lstrip("/")
        )

    def _headers(self, accept: str = "application/json") -> Dict[str, str]:
        headers = {
            "Accept": accept,
            "User-Agent": "ZGeo-GS/QGIS",
        }
        if self.login:
            credentials = "{}:{}".format(self.login, self.password)
            token = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
            headers["Authorization"] = "Basic " + token
        return headers

    @staticmethod
    def _http_error_detail(error: HTTPError) -> str:
        try:
            body = error.read(2048)
        except OSError:
            return ""
        if not body:
            return ""
        text = body.decode("utf-8", errors="replace")
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > 300:
            text = text[:300].rstrip() + "…"
        return text

    def _get(self, path: str) -> bytes:
        return self._get_url(self.endpoint(path), "REST-ресурс")

    def _get_url(
        self,
        url: str,
        resource_label: str = "REST-ресурс",
        accept: str = "application/json",
    ) -> bytes:
        request = Request(
            url,
            headers=self._headers(accept),
            method="GET",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except HTTPError as error:
            detail = self._http_error_detail(error)
            if error.code == 401:
                raise GeoServerAuthError(
                    "Сервер отклонил логин или пароль (HTTP 401)."
                ) from error
            if error.code == 403:
                raise GeoServerAuthError(
                    "Доступ запрещён (HTTP 403). Проверьте права пользователя."
                ) from error
            if error.code == 404:
                raise GeoServerResponseError(
                    "{} не найден (HTTP 404). "
                    "Проверьте адрес и контекст GeoServer.".format(
                        resource_label
                    )
                ) from error
            message = "Сервер вернул ошибку HTTP {}.".format(error.code)
            if detail:
                message += " " + detail
            raise GeoServerResponseError(message) from error
        except (URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, (socket.timeout, TimeoutError)) or isinstance(
                error, (socket.timeout, TimeoutError)
            ):
                raise GeoServerConnectionError(
                    "Превышено время ожидания ответа сервера."
                ) from error
            raise GeoServerConnectionError(
                "Не удалось подключиться к серверу: {}.".format(reason)
            ) from error
        except ValueError as error:
            raise GeoServerConnectionError(
                "Некорректный адрес сервера: {}.".format(error)
            ) from error

    def _request_raw(
        self,
        method: str,
        url: str,
        data: Optional[bytes] = None,
        content_type: str = "application/json",
        resource_label: str = "REST-ресурс",
        accept: str = "application/json",
    ) -> bytes:
        """Выполнить изменяющий запрос к REST API и вернуть тело ответа."""

        headers = self._headers(accept)
        if data is not None:
            headers["Content-Type"] = content_type
        request = Request(
            url,
            data=data,
            headers=headers,
            method=method.upper(),
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except HTTPError as error:
            detail = self._http_error_detail(error)
            if error.code == 401:
                raise GeoServerAuthError(
                    "Сервер отклонил логин или пароль (HTTP 401)."
                ) from error
            if error.code == 403:
                raise GeoServerAuthError(
                    "Доступ запрещён (HTTP 403). Проверьте права пользователя."
                ) from error
            if error.code == 404:
                raise GeoServerResponseError(
                    "{} не найден (HTTP 404). "
                    "Проверьте имя и рабочую область.".format(resource_label)
                ) from error
            message = "Сервер вернул ошибку HTTP {}.".format(error.code)
            if detail:
                message += " " + detail
            raise GeoServerResponseError(message) from error
        except (URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, (socket.timeout, TimeoutError)) or isinstance(
                error, (socket.timeout, TimeoutError)
            ):
                raise GeoServerConnectionError(
                    "Превышено время ожидания ответа сервера."
                ) from error
            raise GeoServerConnectionError(
                "Не удалось подключиться к серверу: {}.".format(reason)
            ) from error
        except ValueError as error:
            raise GeoServerConnectionError(
                "Некорректный адрес сервера: {}.".format(error)
            ) from error

    def _get_json(self, path: str) -> Dict[str, Any]:
        raw = self._get(path)
        if not raw.strip():
            raise GeoServerResponseError(
                "Сервер вернул пустой ответ на запрос /rest/{}.".format(path)
            )
        try:
            payload = json.loads(_decode_json(raw))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise GeoServerResponseError(
                "Сервер вернул не JSON на запрос /rest/{}.".format(path)
            ) from error
        if not isinstance(payload, dict):
            raise GeoServerResponseError(
                "Неожиданный формат JSON в ответе /rest/{}.".format(path)
            )
        return payload

    def _get_json_url_any(
        self, url: str, resource_label: str, path_label: str
    ) -> Any:
        raw = self._get_url(url, resource_label)
        if not raw.strip():
            raise GeoServerResponseError(
                "Сервер вернул пустой ответ на запрос {}.".format(path_label)
            )
        try:
            return json.loads(_decode_json(raw))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise GeoServerResponseError(
                "Сервер вернул не JSON на запрос {}.".format(path_label)
            ) from error

    def _get_gwc_json(self, path: str) -> Any:
        return self._get_json_url_any(
            self.gwc_endpoint(path),
            "GWC-ресурс",
            "/gwc/rest/" + path,
        )

    def _post_gwc_json(self, path: str, payload: Any) -> Any:
        url = self.gwc_endpoint(path)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = self._headers()
        headers["Content-Type"] = "application/json"
        request = Request(url, data=body, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
        except HTTPError as error:
            detail = self._http_error_detail(error)
            if error.code == 401:
                raise GeoServerAuthError(
                    "Сервер отклонил логин или пароль (HTTP 401)."
                ) from error
            if error.code == 403:
                raise GeoServerAuthError(
                    "Доступ запрещён (HTTP 403). Проверьте права пользователя."
                ) from error
            if error.code == 404:
                raise GeoServerResponseError(
                    "GWC-ресурс не найден (HTTP 404). "
                    "Проверьте адрес и контекст GeoServer."
                ) from error
            message = "Сервер вернул ошибку HTTP {}.".format(error.code)
            if detail:
                message += " " + detail
            raise GeoServerResponseError(message) from error
        except (URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, (socket.timeout, TimeoutError)) or isinstance(
                error, (socket.timeout, TimeoutError)
            ):
                raise GeoServerConnectionError(
                    "Превышено время ожидания ответа сервера."
                ) from error
            raise GeoServerConnectionError(
                "Не удалось подключиться к серверу: {}.".format(reason)
            ) from error
        except ValueError as error:
            raise GeoServerConnectionError(
                "Некорректный адрес сервера: {}.".format(error)
            ) from error
        if not raw.strip():
            return None
        try:
            return json.loads(_decode_json(raw))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return raw.decode("utf-8", errors="replace")

    def fetch_info(self) -> GeoServerInfo:
        """Получить версию, состояние, рабочие области и слои.

        Ответ ``about/version.json`` обязателен: он подтверждает соединение и
        правильность логина с паролем. Остальные запросы необязательны — если
        пользователю не хватает прав, информация по ним пропускается с
        предупреждением.
        """

        version_payload = self._get_json("about/version.json")
        version = _parse_version(version_payload)
        info = GeoServerInfo(
            server_url=self.server_url,
            version=version,
            fetched_at=datetime.now(),
        )
        info.raw["about/version.json"] = version_payload
        if not version:
            info.warnings.append(
                "Сервер вернул ответ без сведений о версии GeoServer."
            )

        optional_requests = (
            (
                "about/status.json",
                "состояние компонентов",
                lambda payload: _parse_status(payload),
                "status",
            ),
            (
                "workspaces.json",
                "рабочие области",
                lambda payload: _names_from(payload, "workspaces", "workspace"),
                "workspaces",
            ),
            (
                "layers.json",
                "слои",
                lambda payload: _names_from(payload, "layers", "layer"),
                "layers",
            ),
        )

        for path, label, parser, attribute in optional_requests:
            try:
                payload = self._get_json(path)
            except GeoServerError as error:
                info.warnings.append(
                    "Не удалось получить {}: {}".format(label, error)
                )
                continue
            info.raw[path] = payload
            try:
                setattr(info, attribute, parser(payload))
            except (TypeError, ValueError, KeyError) as error:
                info.warnings.append(
                    "Не удалось разобрать ответ /rest/{}: {}".format(path, error)
                )

        return info

    def fetch_fonts(self) -> List[str]:
        """Получить список шрифтов, доступных в GeoServer.

        Запрашивается ``/rest/fonts.json``. Возвращаются уникальные имена
        шрифтов в алфавитном порядке без учёта регистра.
        """

        payload = self._get_json("fonts.json")
        return _parse_fonts(payload)
