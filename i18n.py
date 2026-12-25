"""Лёгкая локализация ZGeo-GS без внешних зависимостей.

Русские строки в коде являются исходными ключами. Для английского интерфейса
используется встроенный словарь и небольшой набор шаблонных правил. Модуль не
зависит от QGIS, поэтому его можно тестировать обычным Python.
"""

from __future__ import annotations

import re
from typing import Any, Optional

LANGUAGE_RU = "ru"
LANGUAGE_EN = "en"
DEFAULT_LANGUAGE = LANGUAGE_RU
LANGUAGES = (LANGUAGE_RU, LANGUAGE_EN)

_current_language = DEFAULT_LANGUAGE


def normalize_language(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in ("en", "english", "английский"):
        return LANGUAGE_EN
    return LANGUAGE_RU


def get_language() -> str:
    return _current_language


def set_language(language: str) -> str:
    global _current_language
    _current_language = normalize_language(language)
    return _current_language


def toggle_language() -> str:
    return set_language(
        LANGUAGE_EN if _current_language == LANGUAGE_RU else LANGUAGE_RU
    )


def is_english() -> bool:
    return _current_language == LANGUAGE_EN


_EN: dict[str, str] = {
    # ------------------------------------------------------------ вкладки и общие
    "Соединение": "Connection",
    "Информация": "Information",
    "Слои": "Layers",
    "Шрифты": "Fonts",
    "Стили": "Styles",
    "Рабочие Области": "Workspaces",
    "Хранилища": "Stores",
    "Группы слоёв": "Layer Groups",
    "Ресурсы": "Resources",
    "Кэш GWC": "GWC Cache",
    "Экспорт": "Export",
    "Excel": "Excel",
    "HTML": "HTML",
    "SLD": "SLD",
    "Обновить": "Refresh",
    "Найти": "Find",
    "Найти…": "Find…",
    "Выбрать": "Select",
    "Отмена": "Cancel",
    "OK": "OK",
    "Да": "Yes",
    "Нет": "No",
    "да": "yes",
    "нет": "no",
    "—": "—",
    "ZGeo-GS — экспорт": "ZGeo-GS — export",
    "ZGeo-GS — ошибка подключения": "ZGeo-GS — connection error",
    "ZGeo-GS — добавление слоя": "ZGeo-GS — add layer",
    "ZGeo-GS — импорт": "ZGeo-GS — import",
    "ZGeo-GS — экспорт SLD": "ZGeo-GS — export SLD",
    "ZGeo-GS — кэш GWC": "ZGeo-GS — GWC cache",
    "ZGeo-GS": "ZGeo-GS",
    "ZGeo-GS — подключение к GeoServer по REST API": (
        "ZGeo-GS — connect to GeoServer via REST API"
    ),
    "Открыть панель ZGeo-GS": "Open the ZGeo-GS panel",
    # ------------------------------------------------------ соединение, инфо
    "Параметры соединения": "Connection parameters",
    "Имя сервера:": "Server name:",
    "Логин:": "Login:",
    "Пароль:": "Password:",
    "Соединить": "Connect",
    "Разъединить": "Disconnect",
    "Соединение…": "Connecting…",
    "Не подключено": "Not connected",
    "Пользователь GeoServer": "GeoServer user",
    (
        "Полный адрес GeoServer, включая контекст. "
        "Например: http://localhost:8080/geoserver"
    ): (
        "Full GeoServer address including context. "
        "Example: http://localhost:8080/geoserver"
    ),
    "Пароль пользователя GeoServer. В настройках QGIS не сохраняется.": (
        "GeoServer user password. It is not saved in QGIS settings."
    ),
    (
        "Запросы идут к REST API: <адрес сервера>/rest. "
        "Для GeoServer по умолчанию это "
        "http://localhost:8080/geoserver."
    ): (
        "Requests go to the REST API: <server address>/rest. "
        "For the default GeoServer this is "
        "http://localhost:8080/geoserver."
    ),
    "Информация о сервере": "Server information",
    "Повторить REST-запросы к GeoServer": "Repeat GeoServer REST requests",
    "Подключиться к GeoServer по REST API": "Connect to GeoServer via REST API",
    "Разорвать соединение с GeoServer": "Disconnect from GeoServer",
    "Ожидание ответа сервера…": "Waiting for the server response…",
    "Обновление информации…": "Refreshing information…",
    "Менеджер задач QGIS недоступен.": "QGIS task manager is unavailable.",
    "Сервер не вернул информацию.": "The server returned no information.",
    "Запрос к GeoServer прерван.": "The GeoServer request was cancelled.",
    "Сначала подключитесь к GeoServer на вкладке «Соединение».": (
        "First connect to GeoServer on the “Connection” tab."
    ),
    "Сервер не вернул список слоёв.": "The server returned no layer list.",
    "Слои не найдены.": "No layers found.",
    "Запрос списка слоёв прерван.": "The layer list request was cancelled.",
    "Сервер не вернул список шрифтов.": "The server returned no font list.",
    "Шрифты не найдены.": "No fonts found.",
    "Запрос списка шрифтов прерван.": "The font list request was cancelled.",
    "Сервер не вернул список стилей.": "The server returned no style list.",
    "Стили не найдены.": "No styles found.",
    "Запрос списка стилей прерван.": "The style list request was cancelled.",
    "Сервер не вернул список рабочих областей.": (
        "The server returned no workspace list."
    ),
    "Рабочие области не найдены.": "No workspaces found.",
    "Запрос списка рабочих областей прерван.": (
        "The workspace list request was cancelled."
    ),
    "Сервер не вернул список хранилищ.": "The server returned no store list.",
    "Хранилища не найдены.": "No stores found.",
    "Запрос списка хранилищ прерван.": "The store list request was cancelled.",
    "Сервер не вернул список групп слоёв.": (
        "The server returned no layer group list."
    ),
    "Группы слоёв не найдены.": "No layer groups found.",
    "Запрос списка групп слоёв прерван.": (
        "The layer group list request was cancelled."
    ),
    "Сервер не вернул список ресурсов.": "The server returned no resource list.",
    "Ресурсы не найдены.": "No resources found.",
    "Запрос списка ресурсов прерван.": "The resource list request was cancelled.",
    "Сервер не вернул данные кэша GWC.": "The server returned no GWC cache data.",
    "Загрузка данных кэша GWC…": "Loading GWC cache data…",
    "Кэш GWC не загружен.": "GWC cache is not loaded.",
    "Не удалось обновить информацию: ": "Failed to refresh information: ",
    "Не удалось запустить запрос: ": "Failed to start request: ",
    "Не удалось запустить запрос слоёв: ": "Failed to start layer request: ",
    "Не удалось запустить запрос шрифтов: ": "Failed to start font request: ",
    "Не удалось запустить запрос стилей: ": "Failed to start style request: ",
    "Не удалось запустить запрос рабочих областей: ": (
        "Failed to start workspace request: "
    ),
    "Не удалось запустить запрос хранилищ: ": "Failed to start store request: ",
    "Не удалось запустить запрос групп слоёв: ": (
        "Failed to start layer group request: "
    ),
    "Не удалось запустить запрос ресурсов: ": (
        "Failed to start resource request: "
    ),
    "Не удалось запустить запрос кэша GWC: ": (
        "Failed to start GWC cache request: "
    ),
    "Информация получена: ": "Information received: ",
    "Информация обновлена: ": "Information updated: ",
    "Подключено: ": "Connected: ",
    "Подключение к ": "Connecting to ",
    # ------------------------------------------------------------ вкладка слои
    "Слой": "Layer",
    "Имя": "Name",
    "Рабочая область": "Workspace",
    "Тип": "Type",
    "Нативная SRS": "Native SRS",
    "Заголовок": "Title",
    "Нативное имя": "Native name",
    "Стиль по умолчанию": "Default style",
    "Хранилище": "Store",
    "Тип БД": "DB type",
    "Хост": "Host",
    "Порт": "Port",
    "База данных": "Database",
    "Схема": "Schema",
    "Пользователь БД": "DB user",
    "Изменён": "Modified",
    "GWC": "GWC",
    "Быстрый поиск по слоям…": "Quick search in layers…",
    "Скрыть строки, которые не содержат введённый текст": (
        "Hide rows that do not contain the entered text"
    ),
    "Перейти к следующей строке, подходящей под поиск": (
        "Go to the next row matching the search"
    ),
    "Повторно запросить слои у GeoServer": "Request layers from GeoServer again",
    "Экспортировать видимые строки таблицы в Excel или HTML": (
        "Export visible table rows to Excel or HTML"
    ),
    "Слои не загружены.": "Layers are not loaded.",
    "Загрузка слоёв…": "Loading layers…",
    "Слой есть в кэше GeoWebCache (GWC)": "Layer is cached in GeoWebCache (GWC)",
    "Слоя нет в кэше GeoWebCache (GWC)": (
        "Layer is not cached in GeoWebCache (GWC)"
    ),
    "Добавить": "Add",
    "Как WMS": "As WMS",
    "Как WFS": "As WFS",
    "Как WMTS": "As WMTS",
    "WFS поддерживается только для векторных слоёв": (
        "WFS is supported only for vector layers"
    ),
    "Добавить слой": "Add layer",
    "Введите текст для поиска.": "Enter search text.",
    "Ничего не найдено.": "Nothing found.",
    "Экспорт таблицы слоёв в Excel": "Export the layers table to Excel",
    "Экспорт таблицы слоёв в HTML": "Export the layers table to HTML",
    "Слои GeoServer": "GeoServer Layers",
    "В таблице нет строк для экспорта.": "There are no rows to export.",
    "Не удалось сохранить файл:": "Failed to save file:",
    "Файл сохранён:": "File saved:",
    "экспортировано строк:": "rows exported:",
    "Показаны первые": "Showing the first",
    " · показано: ": " · shown: ",
    # ----------------------------------------------------------- шрифты
    "Шрифт": "Font",
    "Быстрый поиск по шрифтам…": "Quick search in fonts…",
    "Скрыть шрифты, названия которых не содержат введённый текст": (
        "Hide fonts whose names do not contain the entered text"
    ),
    "Повторно запросить список шрифтов у GeoServer": (
        "Request the font list from GeoServer again"
    ),
    "Шрифты не загружены.": "Fonts are not loaded.",
    "Загрузка шрифтов…": "Loading fonts…",
    "Экспортировать видимые строки таблицы шрифтов в Excel или HTML": (
        "Export visible font table rows to Excel or HTML"
    ),
    "Экспорт таблицы шрифтов в Excel": "Export the fonts table to Excel",
    "Экспорт таблицы шрифтов в HTML": "Export the fonts table to HTML",
    "Шрифты GeoServer": "GeoServer Fonts",
    "Шрифты: {}": "Fonts: {}",
    # ----------------------------------------------------------- стили
    "Стиль": "Style",
    "Формат": "Format",
    "Версия SLD": "SLD version",
    "Файл": "File",
    "Быстрый поиск по стилям…": "Quick search in styles…",
    "Повторно запросить стили у GeoServer": (
        "Request styles from GeoServer again"
    ),
    "Стили не загружены.": "Styles are not loaded.",
    "Загрузка стилей…": "Loading styles…",
    (
        "Экспортировать видимые строки таблицы стилей в Excel или HTML, "
        "а выбранный стиль — в SLD"
    ): (
        "Export visible style table rows to Excel or HTML and the selected "
        "style to SLD"
    ),
    "Экспортировать выбранный стиль GeoServer в файл SLD": (
        "Export the selected GeoServer style to an SLD file"
    ),
    "Экспорт стиля в SLD": "Export style to SLD",
    "Выбранный стиль или единственный видимый стиль таблицы.": (
        "The selected style or the only visible table style."
    ),
    "Выберите стиль в таблице для экспорта в SLD.": (
        "Select a style in the table to export to SLD."
    ),
    "Не удалось сохранить SLD:": "Failed to save SLD:",
    "экспортирован SLD:": "SLD exported:",
    "Стили GeoServer": "GeoServer Styles",
    "Экспорт таблицы стилей в Excel": "Export the styles table to Excel",
    "Экспорт таблицы стилей в HTML": "Export the styles table to HTML",
    "Стилей: {}": "Styles: {}",
    "Глобальный стиль (без рабочей области)": (
        "Global style (no workspace)"
    ),
    # ----------------------------------------------------- рабочие области
    "Изолированная": "Isolated",
    "Создана": "Created",
    "Хранилища данных": "Data stores",
    "Хранилища покрытий": "Coverage stores",
    "WMS-хранилища": "WMS stores",
    "WMTS-хранилища": "WMTS stores",
    "Быстрый поиск по рабочим областям…": "Quick search in workspaces…",
    "Повторно запросить рабочие области у GeoServer": (
        "Request workspaces from GeoServer again"
    ),
    "Рабочие области не загружены.": "Workspaces are not loaded.",
    "Загрузка рабочих областей…": "Loading workspaces…",
    (
        "Экспортировать видимые строки таблицы рабочих областей "
        "в Excel или HTML"
    ): "Export visible workspace table rows to Excel or HTML",
    "Изолированная рабочая область": "Isolated workspace",
    "Рабочая область не изолирована": "Workspace is not isolated",
    "Экспорт таблицы рабочих областей в Excel": (
        "Export the workspaces table to Excel"
    ),
    "Экспорт таблицы рабочих областей в HTML": (
        "Export the workspaces table to HTML"
    ),
    "Рабочие Области GeoServer": "GeoServer Workspaces",
    "Рабочих областей: {}": "Workspaces: {}",
    # ----------------------------------------------------------- хранилища
    "Вид": "Kind",
    "Включено": "Enabled",
    "Описание": "Description",
    "Пользователь": "User",
    "Быстрый поиск по хранилищам…": "Quick search in stores…",
    "Повторно запросить хранилища у GeoServer": (
        "Request stores from GeoServer again"
    ),
    "Хранилища не загружены.": "Stores are not loaded.",
    "Загрузка хранилищ…": "Loading stores…",
    "Хранилище включено": "Store is enabled",
    "Хранилище отключено": "Store is disabled",
    "Экспортировать видимые строки таблицы хранилищ в Excel или HTML": (
        "Export visible store table rows to Excel or HTML"
    ),
    "Экспорт таблицы хранилищ в Excel": "Export the stores table to Excel",
    "Экспорт таблицы хранилищ в HTML": "Export the stores table to HTML",
    "Хранилища GeoServer": "GeoServer Stores",
    "Хранилищ: {}": "Stores: {}",
    "Хранилище данных": "Data store",
    "Хранилище покрытий": "Coverage store",
    "WMS-хранилище": "WMS store",
    "WMTS-хранилище": "WMTS store",
    "Векторный": "Vector",
    "Растровый": "Raster",
    "векторный": "vector",
    "растровый": "raster",
    "Группа слоёв": "Layer group",
    # ------------------------------------------------ новые вкладки: группы
    "Группа": "Group",
    "Режим": "Mode",
    "Слои группы": "Group layers",
    "Стили группы": "Group styles",
    "Опубликована": "Advertised",
    "Изменена": "Modified",
    "Быстрый поиск по группам слоёв…": "Quick search in layer groups…",
    "Повторно запросить группы слоёв у GeoServer": (
        "Request layer groups from GeoServer again"
    ),
    "Загрузка групп слоёв…": "Loading layer groups…",
    "Группы слоёв не загружены.": "Layer groups are not loaded.",
    "Экспортировать видимые строки таблицы групп слоёв в Excel или HTML": (
        "Export visible layer group table rows to Excel or HTML"
    ),
    "Экспорт таблицы групп слоёв в Excel": (
        "Export the layer groups table to Excel"
    ),
    "Экспорт таблицы групп слоёв в HTML": (
        "Export the layer groups table to HTML"
    ),
    "Группы слоёв GeoServer": "GeoServer Layer Groups",
    "Групп слоёв: {}": "Layer groups: {}",
    # --------------------------------------------------- новые вкладки: ресурсы
    "Ресурс": "Resource",
    "BBox": "BBox",
    "Атрибутов": "Attributes",
    "Размерность": "Dimensions",
    "Параметры": "Parameters",
    "Включён": "Enabled",
    "Тип объектов": "Feature type",
    "Покрытие": "Coverage",
    "Быстрый поиск по ресурсам…": "Quick search in resources…",
    "Повторно запросить ресурсы у GeoServer": (
        "Request resources from GeoServer again"
    ),
    "Загрузка ресурсов…": "Loading resources…",
    "Ресурсы не загружены.": "Resources are not loaded.",
    "Экспортировать видимые строки таблицы ресурсов в Excel или HTML": (
        "Export visible resource table rows to Excel or HTML"
    ),
    "Экспорт таблицы ресурсов в Excel": "Export the resources table to Excel",
    "Экспорт таблицы ресурсов в HTML": "Export the resources table to HTML",
    "Ресурсы GeoServer": "GeoServer Resources",
    "Ресурсов: {}": "Resources: {}",
    # ----------------------------------------------------------- GWC
    "Слой кэша": "Cache layer",
    "Gridsets": "Gridsets",
    "Набор gridset": "Gridsets",
    "MIME-форматы": "MIME formats",
    "Размер кэша": "Cache size",
    "Последняя очистка": "Last truncate",
    "Статус": "Status",
    "Быстрый поиск по слоям кэша…": "Quick search in cache layers…",
    "Повторно запросить кэш GWC у GeoServer": (
        "Request GWC cache from GeoServer again"
    ),
    "Экспортировать видимые строки таблицы кэша GWC в Excel или HTML": (
        "Export visible GWC cache table rows to Excel or HTML"
    ),
    "Экспорт таблицы кэша GWC в Excel": "Export the GWC cache table to Excel",
    "Экспорт таблицы кэша GWC в HTML": "Export the GWC cache table to HTML",
    "Кэш GWC GeoServer": "GeoServer GWC Cache",
    "Слоёв кэша: {}": "Tile layers: {}",
    "Gridsets: {}": "Gridsets: {}",
    "Квота диска: {}": "Disk quota: {}",
    "Квота диска: —": "Disk quota: —",
    "Квота диска": "Disk quota",
    "(включена)": "(enabled)",
    "(выключена)": "(disabled)",
    "Очистить кэш слоя": "Clear layer cache",
    "Seed кэша…": "Seed cache…",
    "Truncate кэша…": "Truncate cache…",
    "Очистить весь кэш слоя «{}»?": (
        "Clear the entire cache for layer “{}”?"
    ),
    "Будут удалены все закэшированные тайлы слоя. Продолжить?": (
        "All cached tiles of the layer will be deleted. Continue?"
    ),
    "Очистка кэша": "Clear cache",
    "Кэш слоя «{}» очищен.": "Cache for layer “{}” has been cleared.",
    "Не удалось очистить кэш слоя «{}»: {}": (
        "Failed to clear cache for layer “{}”: {}"
    ),
    "Seed кэша слоя": "Seed layer cache",
    "Слой:": "Layer:",
    "Набор gridset:": "Gridset:",
    "Формат тайлов:": "Tile format:",
    "Начальный zoom:": "Zoom start:",
    "Конечный zoom:": "Zoom stop:",
    "Потоков:": "Threads:",
    "BBox:": "BBox:",
    "SRS:": "SRS:",
    "Запустить seed кэша слоя «{}»?": (
        "Start seeding the cache for layer “{}”?"
    ),
    "Будут сгенерированы тайлы для gridset «{}», zoom {}–{}, формат {}. Продолжить?": (
        "Tiles will be generated for gridset “{}”, zoom {}–{}, format {}. "
        "Continue?"
    ),
    "Seed кэша запущен для слоя «{}».": (
        "Cache seeding started for layer “{}”."
    ),
    "Не удалось запустить seed кэша слоя «{}»: {}": (
        "Failed to start cache seeding for layer “{}”: {}"
    ),
    "У слоя нет доступных наборов gridset.": (
        "The layer has no available gridsets."
    ),
    "Некорректный диапазон zoom: начальный уровень больше конечного.": (
        "Invalid zoom range: zoom start is greater than zoom stop."
    ),
    "GWC не поддерживается сервером или недоступен.": (
        "GWC is not supported by the server or is unavailable."
    ),
    "Размер кэша недоступен через REST API.": (
        "Cache size is not exposed by the REST API."
    ),
    "Очистка ещё не выполнялась из плагина.": (
        "No truncate has been performed from the plugin yet."
    ),
    "Нет данных": "No data",
    # ----------------------------------------------------- сообщения клиента
    "Неожиданный формат JSON в ответе /rest/fonts.json.": (
        "Unexpected JSON format in the /rest/fonts.json response."
    ),
    "Неожиданный формат описания рабочей области.": (
        "Unexpected workspace description format."
    ),
    "Неожиданный формат описания хранилища.": (
        "Unexpected store description format."
    ),
    "Неожиданный формат описания слоя.": (
        "Unexpected layer description format."
    ),
    "Неожиданный формат описания группы слоёв.": (
        "Unexpected layer group description format."
    ),
    "Неожиданный формат описания ресурса.": (
        "Unexpected resource description format."
    ),
    "Неожиданный формат описания стиля.": (
        "Unexpected style description format."
    ),
    "Сервер вернул ответ без сведений о версии GeoServer.": (
        "The server response contains no GeoServer version information."
    ),
    "Сервер отклонил логин или пароль (HTTP 401).": (
        "The server rejected the login or password (HTTP 401)."
    ),
    "Доступ запрещён (HTTP 403). Проверьте права пользователя.": (
        "Access denied (HTTP 403). Check the user's permissions."
    ),
    "Превышено время ожидания ответа сервера.": (
        "The server response timed out."
    ),
    "Сервер вернул ошибку или неожиданный ответ.": (
        "The server returned an error or an unexpected response."
    ),
    "Сервер недоступен: сеть, DNS, таймаут.": (
        "Server is unavailable: network, DNS, timeout."
    ),
    "Сервер отклонил логин или пароль.": (
        "The server rejected the login or password."
    ),
    "Укажите имя сервера GeoServer.": "Specify the GeoServer server name.",
    "Адрес сервера должен начинаться с http:// или https://.": (
        "The server address must start with http:// or https://."
    ),
    "В адресе сервера не указан хост.": "The server address has no host.",
    "Адрес сервера не должен содержать пробелы.": (
        "The server address must not contain spaces."
    ),
    "Укажите логин и пароль в отдельных полях, а не в адресе сервера.": (
        "Enter the login and password in separate fields, not in the server "
        "address."
    ),
    "В адресе сервера указан некорректный порт.": (
        "The server address contains an invalid port."
    ),
    "Не указано имя стиля.": "Style name is not specified.",
    "WMTS не указан TileMatrixSet.": "WMTS TileMatrixSet is not specified.",
    "Для слоя WMTS не указан TileMatrixSet.": (
        "The WMTS layer has no TileMatrixSet."
    ),
    "В ответе WMTS нет раздела Contents.": (
        "The WMTS response has no Contents section."
    ),
    "WMTS недоступен: GeoWebCache не найден (HTTP 404).": (
        "WMTS is unavailable: GeoWebCache was not found (HTTP 404)."
    ),
    "Загрузка и разбор WMTS capabilities GeoServer (GeoWebCache).": (
        "Loading and parsing GeoServer (GeoWebCache) WMTS capabilities."
    ),
    "Карта": "Map",
    "Слой WMS": "WMS layer",
    "Слой WMTS": "WMTS layer",
    "Векторный слой": "Vector layer",
    "Растровый слой": "Raster layer",
    "Не удалось подключиться к серверу": "Failed to connect to the server",
    "Некорректный адрес сервера": "Invalid server address",
    "Сервер вернул ошибку": "The server returned an error",
    "Доступ запрещён": "Access denied",
    "Не найдено": "Not found",
    "GeoServer: подключено": "GeoServer: connected",
    "GeoServer: не подключено": "GeoServer: not connected",
    "Нет соединения с GeoServer": "No connection to GeoServer",
    "Подключено к GeoServer": "Connected to GeoServer",
    "Подключено к GeoServer: ": "Connected to GeoServer: ",
    "Рабочие области": "Workspaces",
    "Компоненты и состояние": "Components and status",
    "Сервер вернул список компонентов без детального статуса.": (
        "The server returned a component list without detailed status."
    ),
    "Состояние не получено.": "Status was not received.",
    "Предупреждения": "Warnings",
    "Сервер": "Server",
    "Версия GeoServer": "GeoServer version",
    "Git-ревизия": "Git revision",
    "Сборка": "Build",
    "Операционная система": "Operating system",
    "Обновлено": "Updated",
    "Сначала подключитесь к серверу GeoServer на вкладке «Соединение».": (
        "First connect to the GeoServer server on the “Connection” tab."
    ),
    "Переключить язык интерфейса": "Switch interface language",
    "Текущий язык: Русский. Нажмите для English.": (
        "Current language: Russian. Click for English."
    ),
    "Текущий язык: English. Нажмите для русского.": (
        "Current language: English. Click for Russian."
    ),
    "En/Ru": "En/Ru",
    "Строк: {}": "Rows: {}",
    "Слои: {}": "Layers: {}",
    "Лист1": "Sheet1",
    "Сформировано {} · строк: {}": "Generated {} · rows: {}",
    "Опубликован": "Advertised",
    "Загрузка данных…": "Loading data…",
    "Данные не загружены.": "Data is not loaded.",
    "Экспорт таблицы в Excel": "Export table to Excel",
    "Экспорт таблицы в HTML": "Export table to HTML",
    " · показано: {}": " · shown: {}",
    "Найдено: строка {} из {}": "Found: row {} of {}",
    "Не удалось сохранить файл:\n{}": "Failed to save file:\n{}",
    "Файл сохранён:\n{}": "File saved:\n{}",
    "Не удалось сохранить SLD:\n{}": "Failed to save SLD:\n{}",
    "… и ещё {}.": "… and {} more.",
    "Запрос кэша GWC прерван.": "The GWC cache request was cancelled.",
    "Неожиданный формат описания слоя кэша.": (
        "Unexpected cache layer description format."
    ),
    "Не указано имя слоя кэша.": "Cache layer name is not specified.",
    "Неизвестная операция кэша: {}.": "Unknown cache operation: {}.",
    "Шрифтов: {}": "Fonts: {}",
    "Слоёв: {}": "Layers: {}",
    "экспортировано строк: {}": "rows exported: {}",
    "Быстрый поиск…": "Quick search…",
    "Повторно запросить данные у GeoServer": (
        "Request data from GeoServer again"
    ),
    "Подключено к GeoServer: {}": "Connected to GeoServer: {}",
    "провайдер QGIS не смог загрузить слой.": (
        "The QGIS provider could not load the layer."
    ),
    "REST-ресурс": "REST resource",
    "GWC-ресурс": "GWC resource",
    "глобальные стили": "global styles",
    "SLD-стиль": "SLD style",
    "состояние компонентов": "component status",
    "рабочие области": "workspaces",
    "слои": "layers",
    "шрифты": "fonts",
    "стили": "styles",
    "хранилища": "stores",
    "группы слоёв": "layer groups",
    "ресурсы": "resources",
    "ZGeo-GS: запрос к GeoServer": "ZGeo-GS: GeoServer request",
    "ZGeo-GS: загрузка слоёв": "ZGeo-GS: loading layers",
    "ZGeo-GS: загрузка шрифтов": "ZGeo-GS: loading fonts",
    "ZGeo-GS: загрузка стилей": "ZGeo-GS: loading styles",
    "ZGeo-GS: загрузка рабочих областей": (
        "ZGeo-GS: loading workspaces"
    ),
    "ZGeo-GS: загрузка хранилищ": "ZGeo-GS: loading stores",
    "ZGeo-GS: загрузка групп слоёв": "ZGeo-GS: loading layer groups",
    "ZGeo-GS: загрузка ресурсов": "ZGeo-GS: loading resources",
    "ZGeo-GS: загрузка кэша GWC": "ZGeo-GS: loading GWC cache",
    "С параметрами…": "With options…",
    "Выбрать CRS, формат и версию OWS и добавить один или несколько отмеченных слоёв": (
        "Choose CRS, OWS format and version, and add one or more checked layers"
    ),
    "Предпросмотр (GetMap)": "Preview (GetMap)",
    "Открыть изображение WMS GetMap слоя в браузере": (
        "Open the layer WMS GetMap image in the browser"
    ),
    "Открыть изображение WMS GetMap группы слоёв в браузере": (
        "Open the layer group WMS GetMap image in the browser"
    ),
    "Добавление слоёв GeoServer": "Add GeoServer layers",
    "Способ добавления:": "Add method:",
    "Система координат (CRS):": "Coordinate reference system (CRS):",
    "Формат:": "Format:",
    "Версия:": "Version:",
    "Отметьте слои, которые нужно добавить в проект:": (
        "Check the layers to add to the project:"
    ),
    "Импорт, редактирование, копирование и предпросмотр стиля": (
        "Import, edit, copy and preview a style"
    ),
    "Импорт SLD…": "Import SLD…",
    "Создать стиль GeoServer из файла SLD или обновить существующий": (
        "Create a GeoServer style from an SLD file or update an existing one"
    ),
    "Редактировать SLD…": "Edit SLD…",
    "Загрузить SLD выбранного стиля, отредактировать и сохранить": (
        "Load the selected style SLD, edit it and save"
    ),
    "Копировать стиль…": "Copy style…",
    "Создать копию выбранного стиля под новым именем": (
        "Create a copy of the selected style under a new name"
    ),
    "Назначить по умолчанию…": "Set as default…",
    "Назначить выбранный стиль стилем по умолчанию для слоя": (
        "Set the selected style as the default style for a layer"
    ),
    "Предпросмотр стиля…": "Preview style…",
    "Открыть предпросмотр стиля через WMS GetMap": (
        "Open the style preview via WMS GetMap"
    ),
    "Редактирование SLD": "Edit SLD",
    "Стиль: {}": "Style: {}",
    "Сохранить": "Save",
    "Имя нового стиля": "New style name",
    "Имя стиля в GeoServer:": "GeoServer style name:",
    "Рабочая область стиля": "Style workspace",
    "Рабочая область (пусто — глобальный стиль):": (
        "Workspace (empty for a global style):"
    ),
    "Перезапись стиля": "Overwrite style",
    "Перезаписать стиль «{}», если он уже существует?": (
        "Overwrite style “{}” if it already exists?"
    ),
    "ZGeo-GS — импорт стиля": "ZGeo-GS — import style",
    "ZGeo-GS — редактирование стиля": "ZGeo-GS — edit style",
    "ZGeo-GS — копирование стиля": "ZGeo-GS — copy style",
    "ZGeo-GS — стиль": "ZGeo-GS — style",
    "ZGeo-GS — стиль по умолчанию": "ZGeo-GS — default style",
    "ZGeo-GS — предпросмотр стиля": "ZGeo-GS — style preview",
    "Импорт стиля из SLD": "Import style from SLD",
    "SLD (*.sld *.xml);;Все файлы (*)": "SLD (*.sld *.xml);;All files (*)",
    "Не удалось прочитать файл SLD": "Failed to read the SLD file",
    "Не удалось импортировать SLD": "Failed to import SLD",
    "Не удалось загрузить SLD": "Failed to load SLD",
    "Не удалось сохранить SLD": "Failed to save SLD",
    "Не удалось скопировать стиль": "Failed to copy style",
    "Выберите стиль в таблице для редактирования.": (
        "Select a style in the table to edit."
    ),
    "Выберите стиль в таблице для копирования.": (
        "Select a style in the table to copy."
    ),
    "Выберите стиль в таблице, чтобы назначить его по умолчанию.": (
        "Select a style in the table to set it as default."
    ),
    "Выберите стиль в таблице для предпросмотра.": (
        "Select a style in the table to preview."
    ),
    "Имя нового стиля:": "New style name:",
    "Рабочая область нового стиля": "New style workspace",
    "Стиль «{}» импортирован из SLD.": "Style “{}” was imported from SLD.",
    "Стиль «{}» обновлён.": "Style “{}” was updated.",
    "Стиль «{}» скопирован.": "Style “{}” was copied.",
    "Нет загруженных слоёв, использующих выбранный стиль. Обновите вкладку «Слои».": (
        "No loaded layers use the selected style. Refresh the “Layers” tab."
    ),
    "Выберите слой для предпросмотра стиля:": (
        "Choose a layer to preview the style:"
    ),
    "Список слоёв ещё не загружен. Откройте вкладку «Слои» и повторите попытку.": (
        "The layer list is not loaded yet. Open the “Layers” tab and try again."
    ),
    "Назначить стиль «{}» слою:": "Set style “{}” as default for layer:",
    "Содержимое SLD должно быть строкой или байтами.": (
        "SLD content must be a string or bytes."
    ),
    "Не удалось декодировать SLD как текст.": "Failed to decode SLD as text.",
    "Файл SLD пуст.": "The SLD file is empty.",
    "Файл SLD содержит HTML вместо XML.": (
        "The SLD file contains HTML instead of XML."
    ),
    "Файл SLD не является XML.": "The SLD file is not XML.",
    "SLD-стиль не найден (HTTP 404). Проверьте имя и рабочую область.": (
        "SLD style was not found (HTTP 404). Check the name and workspace."
    ),
    "Слой не найден (HTTP 404). Проверьте имя и рабочую область.": (
        "Layer was not found (HTTP 404). Check the name and workspace."
    ),
}


def _pattern_rules():
    rules = []

    def add(pattern: str, replacement: Any) -> None:
        rules.append((re.compile(pattern, re.MULTILINE), replacement))

    def translated(prefix: str, *groups: int, error_group: int):
        """Собрать замену и рекурсивно перевести вложенный текст ошибки."""

        def replace(match: re.Match[str]) -> str:
            pieces = [prefix]
            for group in groups:
                pieces.append(match.group(group))
            pieces.append(tr_text(match.group(error_group)))
            return "".join(pieces)

        return replace

    add(r"^Подключение к (.+)…$", r"Connecting to \1…")
    add(r"^Подключено: (.+)$", r"Connected: \1")
    add(r"^Информация получена: (.+)$", r"Information received: \1")
    add(r"^Информация обновлена: (.+)$", r"Information updated: \1")
    add(
        r"^Не удалось обновить информацию: (.+)$",
        translated("Failed to refresh information: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос: (.+)$",
        translated("Failed to start request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос слоёв: (.+)$",
        translated("Failed to start layer request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос шрифтов: (.+)$",
        translated("Failed to start font request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос стилей: (.+)$",
        translated("Failed to start style request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос рабочих областей: (.+)$",
        translated("Failed to start workspace request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос хранилищ: (.+)$",
        translated("Failed to start store request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос групп слоёв: (.+)$",
        translated("Failed to start layer group request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос ресурсов: (.+)$",
        translated("Failed to start resource request: ", error_group=1),
    )
    add(
        r"^Не удалось запустить запрос кэша GWC: (.+)$",
        translated("Failed to start GWC cache request: ", error_group=1),
    )
    add(
        r"^Непредвиденная ошибка: (.+)$",
        translated("Unexpected error: ", error_group=1),
    )

    def failed_add_layers(match: re.Match[str]) -> str:
        return "Failed to add layers: {}: {}".format(
            match.group(1), tr_text(match.group(2))
        )

    add(
        r"^не удалось добавить слои: (.+?): (.+)$",
        failed_add_layers,
    )

    def failed_add(match: re.Match[str]) -> str:
        return "failed to add {}: {}".format(
            match.group(1), tr_text(match.group(2))
        )

    def added(match: re.Match[str]) -> str:
        return "{} added: {}".format(
            tr_text(match.group(1)), match.group(2)
        )

    add(r"^не удалось добавить (.+?): (.+)$", failed_add)
    add(r"^добавлен (.+?): (.+)$", added)
    add(r"^Найдено: строка (\d+) из (\d+)$", r"Found: row \1 of \2")
    add(r"^Показано (\d+) из (\d+) строк\.?$", r"Showing \1 of \2 rows.")
    add(r"^Слои: (\d+)$", r"Layers: \1")
    add(r"^Кэш слоя «(.+?)» очищен\.$", r"Cache for layer “\1” has been cleared.")
    add(r"^Seed кэша запущен для слоя «(.+?)»\.$", r"Cache seeding started for layer “\1”.")
    add(r"^Неизвестная операция кэша: (.+)\.$", r"Unknown cache operation: \1.")
    add(r"^Подробности получены для первых (\d+) из (\d+) слоёв кэша\.$", r"Details loaded for the first \1 of \2 cache layers.")
    add(r"^ · показано: (\d+)$", r" · shown: \1")
    add(r"^Экспортировано строк: (\d+)$", r"Rows exported: \1")
    add(r"^экспортировано строк: (\d+)$", r"rows exported: \1")
    add(r"^экспортирован SLD: (.+)$", r"SLD exported: \1")
    add(r"^Не удалось сохранить файл:\n?(.*)$", r"Failed to save file:\n\1")
    add(r"^Не удалось сохранить SLD:\n?(.*)$", r"Failed to save SLD:\n\1")
    add(r"^Файл сохранён:\n?(.*)$", r"File saved:\n\1")
    add(r"^Подробности получены для первых (\d+) из (\d+) рабочих областей\.$", r"Details loaded for the first \1 of \2 workspaces.")
    add(r"^Подробности получены для первых (\d+) из (\d+) стилей\.$", r"Details loaded for the first \1 of \2 styles.")
    add(r"^Подробности получены для первых (\d+) из (\d+) хранилищ\.$", r"Details loaded for the first \1 of \2 stores.")
    add(r"^Подробности получены для первых (\d+) из (\d+) групп слоёв\.$", r"Details loaded for the first \1 of \2 layer groups.")
    add(r"^Подробности получены для первых (\d+) из (\d+) ресурсов\.$", r"Details loaded for the first \1 of \2 resources.")
    add(r"^Показаны первые (\d+) из (\d+) слоёв\.$", r"Showing the first \1 of \2 layers.")
    add(r"^Не удалось получить сведения о (\d+) рабочих областях\.$", r"Failed to load details for \1 workspaces.")
    add(r"^Не удалось получить сведения о (\d+) стилях\.$", r"Failed to load details for \1 styles.")
    add(r"^Не удалось получить сведения о (\d+) хранилищах\.$", r"Failed to load details for \1 stores.")
    add(r"^Не удалось получить сведения о (\d+) слоях\.$", r"Failed to load details for \1 layers.")
    add(r"^Не удалось получить сведения о (\d+) группах слоёв\.$", r"Failed to load details for \1 layer groups.")
    add(r"^Не удалось получить сведения о (\d+) ресурсах\.$", r"Failed to load details for \1 resources.")
    add(r"^Не удалось получить подробности для (\d+) стилей\.$", r"Failed to load details for \1 styles.")
    add(r"^Не удалось получить сведения о (\d+) слоях кэша\.$", r"Failed to load details for \1 cache layers.")

    def failed_to_get(match: re.Match[str]) -> str:
        label = tr_text(match.group(1))
        return "Failed to load {}: {}".format(
            label, tr_text(match.group(2))
        )

    def parse_response_error(match: re.Match[str]) -> str:
        return "Failed to parse /rest/{} response: {}".format(
            match.group(1), tr_text(match.group(2))
        )

    def create_layer_error(match: re.Match[str]) -> str:
        return "Failed to create layer “{}” as {}: {}".format(
            match.group(1), match.group(2), tr_text(match.group(3))
        )

    def add_layer_error(match: re.Match[str]) -> str:
        return "Failed to add layer “{}” as {}: {}".format(
            match.group(1), match.group(2), tr_text(match.group(3))
        )

    def clear_cache_error(match: re.Match[str]) -> str:
        return "Failed to clear cache for layer “{}”: {}".format(
            match.group(1), tr_text(match.group(2))
        )

    def seed_cache_error(match: re.Match[str]) -> str:
        return "Failed to start cache seeding for layer “{}”: {}".format(
            match.group(1), tr_text(match.group(2))
        )

    def not_found(match: re.Match[str]) -> str:
        return (
            "{} not found (HTTP 404). "
            "Check the GeoServer address and context."
        ).format(tr_text(match.group(1)))

    def wfs_layer_type_error(match: re.Match[str]) -> str:
        return "WFS is supported only for vector layers (“{}” — {}).".format(
            match.group(1), tr_text(match.group(2))
        )

    add(r"^Не удалось получить квоту диска GWC: (.+)$", translated("Failed to load GWC disk quota: ", error_group=1))
    add(r"^Не удалось получить список gridsets GWC: (.+)$", translated("Failed to load GWC gridsets: ", error_group=1))
    add(r"^Не удалось получить (.+?): (.+)$", failed_to_get)
    add(r"^Не удалось разобрать ответ /rest/([^:]+): (.+)$", parse_response_error)
    add(r"^(.+?) не найден \(HTTP 404\)\. Проверьте адрес и контекст GeoServer\.$", not_found)
    add(r"^Сервер вернул ошибку HTTP (\d+)\.$", r"The server returned HTTP \1 error.")
    add(r"^Сервер вернул ошибку HTTP (\d+)\. (.+)$", r"The server returned HTTP \1 error. \2")
    add(r"^Сервер вернул пустой ответ на запрос ((?:/gwc)?/rest/.+)\.$", r"The server returned an empty response for \1.")
    add(r"^Сервер вернул не JSON на запрос ((?:/gwc)?/rest/.+)\.$", r"The server returned non-JSON for \1.")
    add(r"^Неожиданный формат JSON в ответе /rest/(.+)\.$", r"Unexpected JSON format in the /rest/\1 response.")
    add(r"^Не удалось подключиться к серверу: (.+)\.$", translated("Failed to connect to the server: ", error_group=1))
    add(r"^Некорректный адрес сервера: (.+)\.$", translated("Invalid server address: ", error_group=1))
    add(r"^Сервер вернул пустой SLD для стиля «(.+?)»\.$", r"The server returned an empty SLD for style “\1”.")
    add(r"^Сервер вернул HTML вместо SLD для стиля «(.+?)»\.$", r"The server returned HTML instead of SLD for style “\1”.")
    add(r"^Сервер вернул не XML SLD для стиля «(.+?)»\.$", r"The server returned non-XML SLD for style “\1”.")
    add(r"^WFS поддерживается только для векторных слоёв \(«(.+?)» — (.+?)\)\.$", wfs_layer_type_error)
    add(r"^Неизвестный способ добавления слоя: (.+)$", r"Unknown layer add method: \1")
    add(r"^Не удалось создать слой «(.+?)» как (.+?): (.+)$", create_layer_error)
    add(r"^Не удалось добавить слой «(.+?)» как (.+?): (.+)$", add_layer_error)
    add(r"^QGIS не смог добавить слой «(.+?)» в проект\.$", r"QGIS could not add layer “\1” to the project.")
    add(r"^WMTS не предлагает растровый формат для слоя «(.+?)»\.$", r"WMTS offers no raster format for layer “\1”.")
    add(r"^Слой «(.+?)» не найден в WMTS \(GeoWebCache\)\.$", r"Layer “\1” was not found in WMTS (GeoWebCache).")
    add(r"^WMTS вернул некорректный XML: (.+)$", r"WMTS returned invalid XML: \1")
    add(r"^WMTS вернул ошибку HTTP (\d+)\.$", r"WMTS returned HTTP \1 error.")
    add(r"^WMTS \(GeoWebCache\) отклонил логин или пароль \(HTTP (\d+)\)\.$", r"WMTS (GeoWebCache) rejected the login or password (HTTP \1).")
    add(r"^Не удалось получить WMTS capabilities: (.+)$", translated("Failed to load WMTS capabilities: ", error_group=1))
    add(r"^Не удалось очистить кэш слоя «(.+?)»: (.+)$", clear_cache_error)
    add(r"^Не удалось запустить seed кэша слоя «(.+?)»: (.+)$", seed_cache_error)
    add(r"^добавлено слоёв \(([^)]+)\): (\d+)$", r"layers added (\1): \2")
    add(
        r"^стиль сохранён: (.+)$",
        lambda match: "style saved: " + match.group(1),
    )
    add(
        r"^стиль (.+) назначен слою (.+)$",
        lambda match: "style {} set as default for layer {}".format(
            match.group(1), match.group(2)
        ),
    )
    add(
        r"^не удалось назначить стиль: (.+)$",
        translated("Failed to set default style: ", error_group=1),
    )
    add(r"^открыт предпросмотр: (.+)$", r"preview opened: \1")
    add(
        r"^не удалось открыть браузер для предпросмотра: (.+)$",
        r"failed to open the browser for preview: \1",
    )
    return rules


_PATTERN_RULES = _pattern_rules()


def tr_text(text: Any) -> str:
    """Перевести строку-ключ на текущий язык."""

    source = "" if text is None else str(text)
    if not source or _current_language != LANGUAGE_EN:
        return source
    exact = _EN.get(source)
    if exact is not None:
        return exact
    result = source
    for regex, replacement in _PATTERN_RULES:
        result = regex.sub(replacement, result)
    return result


def tr_format(template: str, *args: Any, **kwargs: Any) -> str:
    """Перевести шаблон и подставить аргументы."""

    localized = tr_text(template)
    return localized.format(*args, **kwargs)


def format_bytes(value: Optional[int]) -> str:
    """Человекочитаемый размер с локализованными единицами."""

    if value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    units = (
        ("Б", "КБ", "МБ", "ГБ", "ТБ")
        if _current_language == LANGUAGE_RU
        else ("B", "KB", "MB", "GB", "TB")
    )
    if number <= 0:
        return "0 " + units[0]
    index = 0
    while number >= 1024.0 and index < len(units) - 1:
        number /= 1024.0
        index += 1
    if index == 0:
        return "{} {}".format(int(number), units[index])
    if number >= 100:
        text = "{:.0f}".format(number)
    elif number >= 10:
        text = "{:.1f}".format(number)
    else:
        text = "{:.2f}".format(number)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "{} {}".format(text, units[index])
