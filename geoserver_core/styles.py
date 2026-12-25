"""Модуль GeoServer REST-клиента: styles"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import quote
import json

from .base import GeoServerError, GeoServerResponseError, MAX_STYLE_DETAILS, STYLE_DETAIL_WORKERS, _as_list, _as_text, _decode_json, _relative_rest_path

from .models import StyleCatalog, StyleInfo

from .workspaces import _workspace_list_items

def _workspace_styles_path(workspace: str, workspace_href: str = "") -> str:
    """Путь к списку стилей рабочей области (обычно с ``.json``)."""

    path = _relative_rest_path(workspace_href)
    if path:
        base = path.rstrip("/")
        if base.endswith(".json"):
            base = base[: -len(".json")]
        return base + "/styles.json"
    return "workspaces/{}/styles.json".format(quote(workspace, safe=""))

def _style_list_items(payload: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Разобрать ``styles.style`` из ответа GeoServer в пары имя и href."""

    container = payload.get("styles")
    if not isinstance(container, dict):
        return []
    items: List[Tuple[str, str]] = []
    for item in _as_list(container.get("style")):
        if isinstance(item, str):
            name = item.strip()
            href = ""
        elif isinstance(item, dict):
            name = _as_text(item.get("name")).strip()
            href = _as_text(item.get("href"))
        else:
            continue
        if name:
            items.append((name, href))
    return items

def _apply_style_details(info: StyleInfo, style: Dict[str, Any]) -> None:
    """Заполнить сведения о стиле из ответа ``style.json``."""

    name = _as_text(style.get("name")).strip()
    if name:
        info.name = name

    workspace = style.get("workspace")
    if isinstance(workspace, dict):
        workspace_name = _as_text(workspace.get("name")).strip()
    else:
        workspace_name = _as_text(workspace).strip()
    if workspace_name:
        info.workspace = workspace_name

    info.format = _as_text(style.get("format")).strip()
    info.filename = _as_text(style.get("filename")).strip()
    info.modified = _as_text(style.get("dateModified")).strip()

    language = style.get("languageVersion")
    if isinstance(language, dict):
        language = language.get("version") or language.get("$")
    info.language_version = _as_text(language).strip()



class _StylesMixin:
    """Методы GeoServerClient для домена «styles»."""

    def fetch_styles(self, limit: int = MAX_STYLE_DETAILS) -> StyleCatalog:
        """Загрузить стили GeoServer и подробности о каждом.

        Список глобальных стилей берётся из ``/rest/styles.json``. Дополнительно
        запрашиваются стили рабочих областей
        (``/rest/workspaces/{ws}/styles.json``, при необходимости без ``.json``);
        если рабочая область не поддерживает стили или недоступна, она
        пропускается без ошибки. Если общий список глобальных стилей недоступен,
        но workspace-стили получить удалось, они всё равно попадут в каталог с
        предупреждением.

        Подробности (формат, версия SLD, файл, дата изменения) собираются
        параллельно для первых ``limit`` стилей; при ``limit <= 0``
        ограничение отключается. Ошибка подробностей не убирает стиль из
        списка — она сохраняется в :attr:`StyleInfo.error`.
        """

        global_error: Optional[GeoServerError] = None
        try:
            payload = self._get_json("styles.json")
        except GeoServerError as error:
            global_error = error
            payload = {}

        rows: List[Tuple[str, str, str]] = []
        seen: Set[Tuple[str, str]] = set()

        def add_items(items: List[Tuple[str, str]], workspace: str) -> None:
            for name, href in items:
                key = (name, workspace)
                if key in seen:
                    continue
                seen.add(key)
                rows.append((name, workspace, href))

        add_items(_style_list_items(payload), "")

        # Стили рабочих областей — необязательная часть каталога.
        try:
            workspaces_payload = self._get_json("workspaces.json")
        except GeoServerError:
            workspaces_payload = None
        workspace_entries = (
            _workspace_list_items(workspaces_payload)
            if isinstance(workspaces_payload, dict)
            else []
        )
        if workspace_entries:
            workers = min(STYLE_DETAIL_WORKERS, len(workspace_entries))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(
                        self._fetch_workspace_styles, workspace, href
                    )
                    for workspace, href in workspace_entries
                ]
                workspace_results = [future.result() for future in futures]
            for workspace, items in workspace_results:
                add_items(items, workspace)

        rows.sort(key=lambda row: (row[0].casefold(), row[1].casefold()))
        if not rows:
            if global_error is not None:
                raise global_error
            return StyleCatalog(total=0)

        catalog = StyleCatalog(total=len(rows))
        if global_error is not None:
            catalog.warnings.append(
                "Не удалось получить глобальные стили: {}".format(
                    global_error
                )
            )

        selected = rows[:limit] if limit > 0 else rows
        workers = min(STYLE_DETAIL_WORKERS, len(selected))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            catalog.styles = list(executor.map(self._fetch_style, selected))
        if len(selected) < len(rows):
            catalog.styles.extend(
                StyleInfo(name=name, workspace=workspace)
                for name, workspace, _href in rows[len(selected):]
            )
            catalog.warnings.append(
                "Подробности получены для первых {} из {} стилей.".format(
                    len(selected), len(rows)
                )
            )

        failed = sum(1 for style in catalog.styles if style.error)
        if failed:
            catalog.warnings.append(
                "Не удалось получить подробности для {} стилей.".format(
                    failed
                )
            )
        return catalog

    def fetch_style_sld(self, name: str, workspace: str = "") -> bytes:
        """Получить SLD-описание стиля через REST API GeoServer.

        Для глобального стиля запрашивается ``/rest/styles/{name}.sld``, для
        стиля рабочей области — ``/rest/workspaces/{workspace}/styles/
        {name}.sld``. Возвращается исходное содержимое XML без изменений.
        """

        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Не указано имя стиля.")
        encoded_name = quote(clean_name, safe=":")
        clean_workspace = (workspace or "").strip()
        if clean_workspace:
            path = "workspaces/{}/styles/{}.sld".format(
                quote(clean_workspace, safe=""), encoded_name
            )
        else:
            path = "styles/{}.sld".format(encoded_name)

        raw = self._get_url(self.endpoint(path), "SLD-стиль")
        if not raw.strip():
            raise GeoServerResponseError(
                "Сервер вернул пустой SLD для стиля «{}».".format(
                    clean_name
                )
            )
        try:
            text = _decode_json(raw).lstrip("\ufeff \t\r\n").lower()
        except UnicodeDecodeError:
            text = ""
        if text.startswith("<!doctype html") or text.startswith("<html"):
            raise GeoServerResponseError(
                "Сервер вернул HTML вместо SLD для стиля «{}».".format(
                    clean_name
                )
            )
        if not text.startswith("<"):
            raise GeoServerResponseError(
                "Сервер вернул не XML SLD для стиля «{}».".format(clean_name)
            )
        return raw

    @staticmethod
    def _validate_style_xml(content: Any) -> bytes:
        """Проверить, что загружаемый стиль похож на XML/SLD."""

        if isinstance(content, str):
            raw = content.encode("utf-8")
        elif isinstance(content, (bytes, bytearray)):
            raw = bytes(content)
        else:
            raise ValueError("Содержимое SLD должно быть строкой или байтами.")
        try:
            text = _decode_json(raw).lstrip("\ufeff \t\r\n").lower()
        except UnicodeDecodeError as error:
            raise ValueError("Не удалось декодировать SLD как текст.") from error
        if not text:
            raise ValueError("Файл SLD пуст.")
        if text.startswith("<!doctype html") or text.startswith("<html"):
            raise ValueError("Файл SLD содержит HTML вместо XML.")
        if not text.startswith("<"):
            raise ValueError("Файл SLD не является XML.")
        return raw

    def upload_style_sld(
        self,
        name: str,
        workspace: str,
        content: Any,
        overwrite: bool = False,
    ) -> None:
        """Создать стиль из SLD или обновить существующий стиль."""

        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Не указано имя стиля.")
        clean_workspace = (workspace or "").strip()
        raw = self._validate_style_xml(content)
        encoded_name = quote(clean_name, safe=":")
        if clean_workspace:
            encoded_workspace = quote(clean_workspace, safe="")
            collection = "workspaces/{}/styles".format(encoded_workspace)
            item_path = "{}/{}".format(collection, encoded_name)
        else:
            collection = "styles"
            item_path = "styles/{}".format(encoded_name)

        if overwrite:
            url = self.endpoint(item_path)
            method = "PUT"
        else:
            url = "{}?name={}".format(
                self.endpoint(collection), quote(clean_name, safe="")
            )
            method = "POST"
        self._request_raw(
            method,
            url,
            data=raw,
            content_type="application/vnd.ogc.sld+xml",
            resource_label="SLD-стиль",
        )

    def copy_style_sld(
        self,
        style: StyleInfo,
        new_name: str,
        target_workspace: str = "",
        overwrite: bool = False,
    ) -> None:
        """Скопировать SLD выбранного стиля под новым именем."""

        clean_name = (new_name or "").strip()
        if not clean_name:
            raise ValueError("Не указано имя нового стиля.")
        content = self.fetch_style_sld(style.name, style.workspace)
        self.upload_style_sld(
            clean_name,
            target_workspace,
            content,
            overwrite=overwrite,
        )

    def set_layer_default_style(
        self,
        layer_name: str,
        style_name: str,
        style_workspace: str = "",
    ) -> None:
        """Назначить стиль по умолчанию для слоя GeoServer."""

        clean_layer = (layer_name or "").strip()
        clean_style = (style_name or "").strip()
        if not clean_layer:
            raise ValueError("Не указано имя слоя.")
        if not clean_style:
            raise ValueError("Не указано имя стиля.")
        style_ref: Dict[str, Any] = {"name": clean_style}
        clean_workspace = (style_workspace or "").strip()
        if clean_workspace:
            style_ref["workspace"] = clean_workspace
        payload = {"layer": {"defaultStyle": style_ref}}
        self._request_raw(
            "PUT",
            self.endpoint(
                "layers/{}".format(quote(clean_layer, safe=":"))
            ),
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            content_type="application/json",
            resource_label="Слой",
        )

    def _fetch_workspace_styles(
        self, workspace: str, workspace_href: str = ""
    ) -> Tuple[str, List[Tuple[str, str]]]:
        """Список стилей рабочей области; ошибки пропускаются.

        Основной путь строится по ссылке рабочей области из
        ``/rest/workspaces.json``. Если сервер не поддерживает вариант с
        ``.json``, запрашивается путь без расширения (GeoServer REST допускает
        оба варианта).
        """

        path = _workspace_styles_path(workspace, workspace_href)
        try:
            payload = self._get_json(path)
        except GeoServerResponseError:
            if not path.endswith(".json"):
                return workspace, []
            try:
                payload = self._get_json(path[:-len(".json")])
            except GeoServerError:
                return workspace, []
        except GeoServerError:
            return workspace, []
        return workspace, _style_list_items(payload)

    def _fetch_style(self, row: Tuple[str, str, str]) -> StyleInfo:
        """Запросить подробности одного стиля (ошибка остаётся в строке)."""

        name, workspace, href = row
        info = StyleInfo(name=name, workspace=workspace)
        path = _relative_rest_path(href)
        if not path:
            if workspace:
                path = "workspaces/{}/styles/{}.json".format(
                    quote(workspace, safe=""), quote(name, safe="")
                )
            else:
                path = "styles/{}.json".format(quote(name, safe=""))
        try:
            payload = self._get_json(path)
        except GeoServerError as error:
            info.error = str(error)
            return info

        style = payload.get("style")
        if not isinstance(style, dict):
            info.error = "Неожиданный формат описания стиля."
            return info
        _apply_style_details(info, style)
        return info
