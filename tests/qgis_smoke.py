"""Offscreen smoke-тест панели и индикатора в Python из QGIS.

Запуск из корня репозитория:

    $env:QT_QPA_PLATFORM = "offscreen"
    & 'C:\\Program Files\\QGIS 4.2.3\\bin\\python-qgis.bat' .\\zgeo-gs\\tests\\qgis_smoke.py
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "zgeo_gs",
    ROOT / "__init__.py",
    submodule_search_locations=[str(ROOT)],
)
if spec is None or spec.loader is None:
    raise RuntimeError("Cannot load zgeo_gs package")
package = importlib.util.module_from_spec(spec)
sys.modules["zgeo_gs"] = package
spec.loader.exec_module(package)

from qgis.core import QgsApplication, QgsDataSourceUri  # noqa: E402
from qgis.gui import QgsStatusBar  # noqa: E402
from qgis.PyQt.QtCore import QSettings, Qt  # noqa: E402
from qgis.PyQt.QtWidgets import (  # noqa: E402
    QDialog,
    QMainWindow,
    QMessageBox,
    QStatusBar,
)

app = QgsApplication([], False)
app.initQgis()

from zgeo_gs.panel import (  # noqa: E402
    FontsTask,
    StoresTask,
    StylesTask,
    WorkspacesTask,
    ZGeoGsPanel,
)
from zgeo_gs.geoserver_client import (  # noqa: E402
    GeoServerClient,
    GeoServerError,
    GwcCatalog,
    GwcDiskQuota,
    GwcGridSubset,
    GwcLayerInfo,
    LayerGroupInfo,
    LayerInfo,
    ResourceInfo,
    StoreCatalog,
    StoreInfo,
    StyleCatalog,
    StyleInfo,
    WorkspaceCatalog,
    WorkspaceInfo,
)
from zgeo_gs import gwc_tab as gwc_tab_module  # noqa: E402
from zgeo_gs.i18n import set_language as set_ui_language  # noqa: E402
from zgeo_gs.layer_add import (  # noqa: E402
    LayerAddError,
    LayerAddOptions,
    build_wfs_uri,
    build_wms_uri,
    build_wmts_uri,
    create_ows_layer,
)
from zgeo_gs.layer_add_dialog import (  # noqa: E402
    LayerAddDialog,
    load_layer_add_options,
)
from zgeo_gs.style_dialogs import SldEditorDialog  # noqa: E402
from zgeo_gs.layers_tab import LayersTab  # noqa: E402
from zgeo_gs.plugin import ZGeoGsPlugin  # noqa: E402
from zgeo_gs.status_indicator import StatusIndicator  # noqa: E402
from zgeo_gs.version import read_plugin_version  # noqa: E402
from zgeo_gs.wmts import WmtsLayerSettings  # noqa: E402


class FakeIface:
    def __init__(self, window):
        self._window = window

    def mainWindow(self):
        return self._window

    def addPluginToMenu(self, _menu, _action):
        pass

    def removePluginMenu(self, _menu, _action):
        pass


window = QMainWindow()
status = QStatusBar(window)
window.setStatusBar(status)
status_bar = QgsStatusBar(window)
status.addPermanentWidget(status_bar)

indicator = StatusIndicator(window)
anchor = getattr(
    getattr(QgsStatusBar, "Anchor", QgsStatusBar),
    "AnchorLeft",
    0,
)
status_bar.addPermanentWidget(indicator, 0, anchor)
indicator.set_state(False)
indicator.set_state(True, "http://localhost:8080/geoserver")
assert indicator.sizeHint().width() > 0
indicator.show()

settings = QSettings()
old_server = settings.value("zgeogs/server", None)
old_login = settings.value("zgeogs/login", None)
old_language = settings.value("zgeogs/language", None)
settings.setValue("zgeogs/server", "http://localhost:8080/geoserver")
settings.setValue("zgeogs/login", "admin")
settings.setValue("zgeogs/language", "ru")

plugin_version = read_plugin_version()
assert plugin_version, "версия плагина не прочитана из metadata.txt"
panel = ZGeoGsPanel(FakeIface(window), window)
assert panel.windowTitle() == "ZGeo-GS — GeoServer {}".format(
    plugin_version
), panel.windowTitle()
assert panel._tabs.count() == 10
assert panel._tabs.tabText(0) == "Соединение"
assert panel._tabs.tabText(1) == "Информация"
assert panel._tabs.tabText(2) == "Слои"
assert panel._tabs.tabText(3) == "Шрифты"
assert panel._tabs.tabText(4) == "Стили"
assert panel._tabs.tabText(5) == "Рабочие Области"
assert panel._tabs.tabText(6) == "Хранилища"
assert panel._tabs.tabText(7) == "Группы слоёв"
assert panel._tabs.tabText(8) == "Ресурсы"
assert panel._tabs.tabText(9) == "Кэш GWC"
assert panel.language_button.text() == "En"
assert panel.server_edit.text() == "http://localhost:8080/geoserver"
assert panel.login_edit.text() == "admin"
assert panel.password_edit.text() == "geoserver"
assert panel.connect_button.text() == "Соединить"
assert not panel.refresh_button.isEnabled()

layers_tab = panel.layers_tab
assert layers_tab.find_button.text() == "Найти"
assert layers_tab.export_button.text() == "Экспорт"
assert [action.text() for action in layers_tab.export_button.menu().actions()] == [
    "Excel",
    "HTML",
]
assert layers_tab.table.columnCount() == 19
assert layers_tab.table.rowCount() == 0
headers = [
    layers_tab.table.horizontalHeaderItem(column).text()
    for column in range(layers_tab.table.columnCount())
]
for expected in (
    "Слой",
    "Имя",
    "Нативная SRS",
    "Нативное имя",
    "Тип БД",
    "Хост",
    "Порт",
    "База данных",
    "Схема",
    "Пользователь БД",
    "GWC",
):
    assert expected in headers, (expected, headers)
gwc_column = headers.index("GWC")

layers_tab.set_layers(
    [
        LayerInfo(
            name="gdx2:field",
            resource_name="field",
            workspace="gdx2",
            type="Векторный",
            srs="EPSG:3857",
            native_srs="EPSG:3857",
            native_name="field",
            store="gdx2db",
            db_type="postgis",
            host="db.example.org",
            port="5432",
            database="gdx2",
            schema="gdx2",
            db_user="gdx2",
            in_gwc=True,
        ),
        LayerInfo(
            name="topp:states",
            resource_name="states",
            workspace="topp",
            type="Векторный",
            srs="EPSG:4326",
        ),
    ]
)
assert layers_tab.table.rowCount() == 2
gwc_values = {
    layers_tab.table.item(row, 0).text(): layers_tab.table.item(
        row, gwc_column
    ).text()
    for row in range(layers_tab.table.rowCount())
}
assert gwc_values == {"gdx2:field": "Да", "topp:states": "Нет"}, gwc_values
layers_tab.search_edit.setText("db.example.org")
visible = [
    row
    for row in range(layers_tab.table.rowCount())
    if not layers_tab.table.isRowHidden(row)
]
assert len(visible) == 1, visible
layers_tab.search_edit.clear()
layers_tab.search_edit.setText("states")
visible = [
    row
    for row in range(layers_tab.table.rowCount())
    if not layers_tab.table.isRowHidden(row)
]
assert len(visible) == 1, visible
layers_tab._on_find_clicked()
assert layers_tab.table.currentRow() == visible[0]
layers_tab.search_edit.clear()
assert not any(
    layers_tab.table.isRowHidden(row)
    for row in range(layers_tab.table.rowCount())
)

# Вкладка «Шрифты»
fonts_tab = panel.fonts_tab
assert fonts_tab.refresh_button.text() == "Обновить"
assert fonts_tab.search_edit.placeholderText() == "Быстрый поиск по шрифтам…"
assert fonts_tab.table.columnCount() == 1
assert fonts_tab.table.horizontalHeaderItem(0).text() == "Шрифт"
assert fonts_tab.table.rowCount() == 0
assert (
    fonts_tab.table.contextMenuPolicy()
    == Qt.ContextMenuPolicy.CustomContextMenu
)
assert fonts_tab.status_label.text() == "Шрифты не загружены."
assert fonts_tab.export_button.text() == "Экспорт"
assert [
    action.text()
    for action in fonts_tab.export_button.menu().actions()
] == ["Excel", "HTML"]

fonts_tab.set_loading(True)
assert not fonts_tab.refresh_button.isEnabled()
assert not fonts_tab.export_button.isEnabled()
assert fonts_tab.status_label.text() == "Загрузка шрифтов…"
fonts_tab.set_loading(False)
assert fonts_tab.refresh_button.isEnabled()
assert fonts_tab.export_button.isEnabled()

fonts_tab.set_fonts(["Times New Roman", "Arial", "Arial Bold"])
assert fonts_tab.table.rowCount() == 3
assert "Шрифтов: 3" in fonts_tab.status_label.text()
fonts_tab.search_edit.setText("arial")
visible = [
    row
    for row in range(fonts_tab.table.rowCount())
    if not fonts_tab.table.isRowHidden(row)
]
assert len(visible) == 2, visible
assert "показано: 2" in fonts_tab.status_label.text(), (
    fonts_tab.status_label.text()
)
font_headers, font_rows = fonts_tab._table_data()
assert font_headers == ["Шрифт"], font_headers
assert {row[0] for row in font_rows} == {"Arial", "Arial Bold"}, font_rows
captured_font_exports = []
original_font_export = fonts_tab._export
fonts_tab._export = lambda kind: captured_font_exports.append(kind)
try:
    fonts_context = fonts_tab._create_context_menu()
    font_top_actions = fonts_context.actions()
    assert [action.text() for action in font_top_actions] == ["Экспорт"]
    font_export_actions = font_top_actions[0].menu().actions()
    assert [action.text() for action in font_export_actions] == [
        "Excel",
        "HTML",
    ]
    for action in font_export_actions:
        action.trigger()
finally:
    fonts_tab._export = original_font_export
assert captured_font_exports == ["xlsx", "html"], captured_font_exports
fonts_tab.search_edit.clear()
assert not any(
    fonts_tab.table.isRowHidden(row)
    for row in range(fonts_tab.table.rowCount())
)

refresh_events = []
fonts_tab.refresh_requested.connect(lambda: refresh_events.append(True))
fonts_tab.refresh_button.click()
assert refresh_events == [True], refresh_events

fonts_tab.set_message("Шрифты не найдены.", "#b8860b")
assert "Шрифты не найдены." in fonts_tab.status_label.text()
fonts_tab.clear()
assert fonts_tab.table.rowCount() == 0
assert fonts_tab.status_label.text() == "Шрифты не загружены."


class FakeFontsClient:
    def __init__(self, fonts=None, error=None):
        self._fonts = fonts or []
        self._error = error

    def fetch_fonts(self):
        if self._error is not None:
            raise self._error
        return list(self._fonts)


fonts_task = FontsTask(FakeFontsClient(["Arial", "Arial Bold"]))
assert fonts_task.run() is True
assert fonts_task.fonts == ["Arial", "Arial Bold"]
fonts_error_task = FontsTask(
    FakeFontsClient(error=GeoServerError("нет доступа к шрифтам"))
)
assert fonts_error_task.run() is False
assert "нет доступа" in fonts_error_task.error

# Вкладка «Стили»
styles_tab = panel.styles_tab
assert styles_tab.refresh_button.text() == "Обновить"
assert styles_tab.find_button.text() == "Найти"
assert styles_tab.search_edit.placeholderText() == "Быстрый поиск по стилям…"
assert styles_tab.table.columnCount() == 6
styles_headers = [
    styles_tab.table.horizontalHeaderItem(column).text()
    for column in range(styles_tab.table.columnCount())
]
assert styles_headers == [
    "Стиль",
    "Рабочая область",
    "Формат",
    "Версия SLD",
    "Файл",
    "Изменён",
], styles_headers
assert styles_tab.table.rowCount() == 0
assert styles_tab.status_label.text() == "Стили не загружены."
assert (
    styles_tab.table.contextMenuPolicy()
    == Qt.ContextMenuPolicy.CustomContextMenu
)
assert styles_tab.export_button.text() == "Экспорт"
assert [
    action.text()
    for action in styles_tab.export_button.menu().actions()
] == ["Excel", "HTML", "SLD"]

styles_tab.set_loading(True)
assert not styles_tab.refresh_button.isEnabled()
assert not styles_tab.export_button.isEnabled()
assert styles_tab.status_label.text() == "Загрузка стилей…"
styles_tab.set_loading(False)
assert styles_tab.refresh_button.isEnabled()
assert styles_tab.export_button.isEnabled()

styles_tab.set_styles(
    [
        StyleInfo(
            name="burg",
            format="sld",
            language_version="1.0.0",
            filename="burg.sld",
            modified="2024-03-01 12:00:00.000 UTC",
        ),
        StyleInfo(
            name="roads",
            workspace="cite",
            format="sld",
            language_version="1.1.0",
            filename="roads.sld",
        ),
        StyleInfo(name="broken", error="HTTP 500"),
    ]
)
assert styles_tab.table.rowCount() == 3
style_rows = {
    styles_tab.table.item(row, 0).text(): [
        styles_tab.table.item(row, column).text()
        for column in range(styles_tab.table.columnCount())
    ]
    for row in range(styles_tab.table.rowCount())
}
assert style_rows["burg"] == [
    "burg",
    "—",
    "sld",
    "1.0.0",
    "burg.sld",
    "2024-03-01 12:00:00.000 UTC",
], style_rows["burg"]
assert style_rows["roads"][:4] == ["roads", "cite", "sld", "1.1.0"]
assert "Стилей: 3" in styles_tab.status_label.text()
broken_row = next(
    row
    for row in range(styles_tab.table.rowCount())
    if styles_tab.table.item(row, 0).text() == "broken"
)
assert styles_tab.table.item(broken_row, 0).toolTip() == "HTTP 500"

styles_tab.search_edit.setText("roads")
visible = [
    row
    for row in range(styles_tab.table.rowCount())
    if not styles_tab.table.isRowHidden(row)
]
assert len(visible) == 1, visible
assert "показано: 1" in styles_tab.status_label.text(), (
    styles_tab.status_label.text()
)
export_headers, export_rows = styles_tab._table_data()
assert export_headers == styles_headers, export_headers
assert len(export_rows) == 1, export_rows
assert export_rows[0][:4] == ["roads", "cite", "sld", "1.1.0"], export_rows
styles_tab._on_find_clicked()
assert styles_tab.table.currentRow() == visible[0]
assert styles_tab._selected_style().name == "roads"
assert styles_tab._selected_style().workspace == "cite"
styles_tab.set_client(object())
assert styles_tab._client is not None
styles_tab.set_client(None)
assert styles_tab._client is None
captured_style_exports = []
original_style_export = styles_tab._export
original_style_export_sld = styles_tab._export_sld
styles_tab._export = lambda kind: captured_style_exports.append(kind)
styles_tab._export_sld = lambda: captured_style_exports.append("sld")
try:
    styles_context = styles_tab._create_context_menu()
    style_top_actions = styles_context.actions()
    assert [action.text() for action in style_top_actions] == [
        "Импорт SLD…",
        "Редактировать SLD…",
        "Копировать стиль…",
        "Назначить по умолчанию…",
        "Предпросмотр стиля…",
        "",
        "Экспорт",
    ]
    assert style_top_actions[0].isEnabled()
    assert not style_top_actions[1].isEnabled()
    style_export_actions = style_top_actions[6].menu().actions()
    assert [action.text() for action in style_export_actions] == [
        "Excel",
        "HTML",
        "SLD",
    ]
    for action in style_export_actions:
        action.trigger()
finally:
    styles_tab._export = original_style_export
    styles_tab._export_sld = original_style_export_sld
assert captured_style_exports == ["xlsx", "html", "sld"], (
    captured_style_exports
)
styles_tab.search_edit.clear()
assert not any(
    styles_tab.table.isRowHidden(row)
    for row in range(styles_tab.table.rowCount())
)
assert len(styles_tab._table_data()[1]) == 3

style_refresh_events = []
styles_tab.refresh_requested.connect(
    lambda: style_refresh_events.append(True)
)
styles_tab.refresh_button.click()
assert style_refresh_events == [True], style_refresh_events

styles_tab.set_message("Стили не найдены.", "#b8860b")
assert "Стили не найдены." in styles_tab.status_label.text()
styles_tab.clear()
assert styles_tab.table.rowCount() == 0
assert styles_tab.status_label.text() == "Стили не загружены."


class FakeStylesClient:
    def __init__(self, catalog=None, error=None):
        self._catalog = catalog
        self._error = error

    def fetch_styles(self):
        if self._error is not None:
            raise self._error
        return self._catalog


styles_task = StylesTask(
    FakeStylesClient(
        StyleCatalog(
            styles=[StyleInfo(name="burg", format="sld")], total=1
        )
    )
)
assert styles_task.run() is True
assert styles_task.catalog.total == 1
assert styles_task.catalog.styles[0].name == "burg"
styles_error_task = StylesTask(
    FakeStylesClient(error=GeoServerError("нет доступа к стилям"))
)
assert styles_error_task.run() is False
assert "нет доступа" in styles_error_task.error

# Вкладка «Рабочие Области»
workspaces_tab = panel.workspaces_tab
assert workspaces_tab.refresh_button.text() == "Обновить"
assert workspaces_tab.find_button.text() == "Найти"
assert (
    workspaces_tab.search_edit.placeholderText()
    == "Быстрый поиск по рабочим областям…"
)
assert workspaces_tab.table.columnCount() == 7
workspaces_headers = [
    workspaces_tab.table.horizontalHeaderItem(column).text()
    for column in range(workspaces_tab.table.columnCount())
]
assert workspaces_headers == [
    "Рабочая область",
    "Изолированная",
    "Создана",
    "Хранилища данных",
    "Хранилища покрытий",
    "WMS-хранилища",
    "WMTS-хранилища",
], workspaces_headers
assert workspaces_tab.table.rowCount() == 0
assert (
    workspaces_tab.status_label.text()
    == "Рабочие области не загружены."
)
assert (
    workspaces_tab.table.contextMenuPolicy()
    == Qt.ContextMenuPolicy.CustomContextMenu
)
assert workspaces_tab.export_button.text() == "Экспорт"
assert [
    action.text()
    for action in workspaces_tab.export_button.menu().actions()
] == ["Excel", "HTML"]

workspaces_tab.set_loading(True)
assert not workspaces_tab.refresh_button.isEnabled()
assert not workspaces_tab.export_button.isEnabled()
assert (
    workspaces_tab.status_label.text() == "Загрузка рабочих областей…"
)
workspaces_tab.set_loading(False)
assert workspaces_tab.refresh_button.isEnabled()
assert workspaces_tab.export_button.isEnabled()

workspaces_tab.set_workspaces(
    [
        WorkspaceInfo(
            name="cite",
            isolated=True,
            created="2024-01-15 10:00:00.000 UTC",
            data_stores=["buildings", "roads"],
            coverage_stores=["dem"],
            wmts_stores=["cache"],
        ),
        WorkspaceInfo(
            name="topp",
            isolated=False,
            created="2024-01-16 11:00:00.000 UTC",
            data_stores=["states_shapefile"],
        ),
        WorkspaceInfo(name="broken", error="HTTP 500"),
    ]
)
assert workspaces_tab.table.rowCount() == 3
workspace_rows = {
    workspaces_tab.table.item(row, 0).text(): [
        workspaces_tab.table.item(row, column).text()
        for column in range(workspaces_tab.table.columnCount())
    ]
    for row in range(workspaces_tab.table.rowCount())
}
assert workspace_rows["cite"] == [
    "cite",
    "Да",
    "2024-01-15 10:00:00.000 UTC",
    "buildings, roads",
    "dem",
    "—",
    "cache",
], workspace_rows["cite"]
assert workspace_rows["topp"] == [
    "topp",
    "Нет",
    "2024-01-16 11:00:00.000 UTC",
    "states_shapefile",
    "—",
    "—",
    "—",
], workspace_rows["topp"]
assert workspace_rows["broken"] == [
    "broken",
    "—",
    "",
    "—",
    "—",
    "—",
    "—",
], workspace_rows["broken"]
assert "Рабочих областей: 3" in workspaces_tab.status_label.text()
broken_workspace_row = next(
    row
    for row in range(workspaces_tab.table.rowCount())
    if workspaces_tab.table.item(row, 0).text() == "broken"
)
assert (
    workspaces_tab.table.item(broken_workspace_row, 0).toolTip() == "HTTP 500"
)

workspaces_tab.search_edit.setText("dem")
visible_workspaces = [
    row
    for row in range(workspaces_tab.table.rowCount())
    if not workspaces_tab.table.isRowHidden(row)
]
assert len(visible_workspaces) == 1, visible_workspaces
assert "показано: 1" in workspaces_tab.status_label.text(), (
    workspaces_tab.status_label.text()
)
workspaces_tab._on_find_clicked()
assert workspaces_tab.table.currentRow() == visible_workspaces[0]
workspace_export_headers, workspace_export_rows = (
    workspaces_tab._table_data()
)
assert workspace_export_headers == workspaces_headers
assert len(workspace_export_rows) == 1, workspace_export_rows
assert workspace_export_rows[0][0] == "cite", workspace_export_rows
workspaces_tab.search_edit.clear()
assert len(workspaces_tab._table_data()[1]) == 3

captured_workspace_exports = []
original_workspace_export = workspaces_tab._export
workspaces_tab._export = lambda kind: captured_workspace_exports.append(kind)
try:
    workspaces_context = workspaces_tab._create_context_menu()
    workspace_top_actions = workspaces_context.actions()
    assert [action.text() for action in workspace_top_actions] == ["Экспорт"]
    workspace_export_actions = workspace_top_actions[0].menu().actions()
    assert [action.text() for action in workspace_export_actions] == [
        "Excel",
        "HTML",
    ]
    for action in workspace_export_actions:
        action.trigger()
finally:
    workspaces_tab._export = original_workspace_export
assert captured_workspace_exports == ["xlsx", "html"], (
    captured_workspace_exports
)

workspace_refresh_events = []
workspaces_tab.refresh_requested.connect(
    lambda: workspace_refresh_events.append(True)
)
workspaces_tab.refresh_button.click()
assert workspace_refresh_events == [True], workspace_refresh_events

workspaces_tab.set_message("Рабочие области не найдены.", "#b8860b")
assert "Рабочие области не найдены." in workspaces_tab.status_label.text()
workspaces_tab.clear()
assert workspaces_tab.table.rowCount() == 0
assert (
    workspaces_tab.status_label.text()
    == "Рабочие области не загружены."
)


class FakeWorkspacesClient:
    def __init__(self, catalog=None, error=None):
        self._catalog = catalog
        self._error = error

    def fetch_workspaces(self):
        if self._error is not None:
            raise self._error
        return self._catalog


workspaces_task = WorkspacesTask(
    FakeWorkspacesClient(
        WorkspaceCatalog(
            workspaces=[WorkspaceInfo(name="cite")],
            total=1,
        )
    )
)
assert workspaces_task.run() is True
assert workspaces_task.catalog.total == 1
assert workspaces_task.catalog.workspaces[0].name == "cite"
workspaces_error_task = WorkspacesTask(
    FakeWorkspacesClient(
        error=GeoServerError("нет доступа к рабочим областям")
    )
)
assert workspaces_error_task.run() is False
assert "нет доступа" in workspaces_error_task.error

# Вкладка «Хранилища»
stores_tab = panel.stores_tab
assert stores_tab.refresh_button.text() == "Обновить"
assert stores_tab.find_button.text() == "Найти"
assert (
    stores_tab.search_edit.placeholderText()
    == "Быстрый поиск по хранилищам…"
)
assert stores_tab.table.columnCount() == 13
stores_headers = [
    stores_tab.table.horizontalHeaderItem(column).text()
    for column in range(stores_tab.table.columnCount())
]
assert stores_headers == [
    "Хранилище",
    "Рабочая область",
    "Вид",
    "Тип",
    "Включено",
    "Описание",
    "Хост",
    "Порт",
    "База данных",
    "Схема",
    "Пользователь",
    "URL",
    "Изменён",
], stores_headers
assert stores_tab.table.rowCount() == 0
assert stores_tab.status_label.text() == "Хранилища не загружены."
assert (
    stores_tab.table.contextMenuPolicy()
    == Qt.ContextMenuPolicy.CustomContextMenu
)
assert stores_tab.export_button.text() == "Экспорт"
assert [
    action.text() for action in stores_tab.export_button.menu().actions()
] == ["Excel", "HTML"]

stores_tab.set_loading(True)
assert not stores_tab.refresh_button.isEnabled()
assert not stores_tab.export_button.isEnabled()
assert stores_tab.status_label.text() == "Загрузка хранилищ…"
stores_tab.set_loading(False)
assert stores_tab.refresh_button.isEnabled()
assert stores_tab.export_button.isEnabled()

stores_tab.set_stores(
    [
        StoreInfo(
            name="roads",
            workspace="cite",
            kind="Хранилище данных",
            type="PostGIS",
            enabled=True,
            description="Дороги региона",
            host="db.example.org",
            port="5432",
            database="catalog",
            schema="public",
            user="gis_reader",
            modified="2024-03-01 12:00:00.000 UTC",
        ),
        StoreInfo(
            name="dem",
            workspace="cite",
            kind="Хранилище покрытий",
            type="GeoTIFF",
            enabled=False,
            description="ЦМР",
            url="file:dem.tif",
        ),
        StoreInfo(
            name="broken",
            workspace="topp",
            kind="WMS-хранилище",
            error="HTTP 500",
        ),
    ]
)
assert stores_tab.table.rowCount() == 3
store_rows = {
    stores_tab.table.item(row, 0).text(): [
        stores_tab.table.item(row, column).text()
        for column in range(stores_tab.table.columnCount())
    ]
    for row in range(stores_tab.table.rowCount())
}
assert store_rows["roads"] == [
    "roads",
    "cite",
    "Хранилище данных",
    "PostGIS",
    "Да",
    "Дороги региона",
    "db.example.org",
    "5432",
    "catalog",
    "public",
    "gis_reader",
    "",
    "2024-03-01 12:00:00.000 UTC",
], store_rows["roads"]
assert store_rows["dem"] == [
    "dem",
    "cite",
    "Хранилище покрытий",
    "GeoTIFF",
    "Нет",
    "ЦМР",
    "",
    "",
    "",
    "",
    "",
    "file:dem.tif",
    "",
], store_rows["dem"]
assert store_rows["broken"] == [
    "broken",
    "topp",
    "WMS-хранилище",
    "",
    "—",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
], store_rows["broken"]
assert "Хранилищ: 3" in stores_tab.status_label.text()
broken_store_row = next(
    row
    for row in range(stores_tab.table.rowCount())
    if stores_tab.table.item(row, 0).text() == "broken"
)
assert stores_tab.table.item(broken_store_row, 0).toolTip() == "HTTP 500"

stores_tab.search_edit.setText("PostGIS")
visible_stores = [
    row
    for row in range(stores_tab.table.rowCount())
    if not stores_tab.table.isRowHidden(row)
]
assert len(visible_stores) == 1, visible_stores
assert "показано: 1" in stores_tab.status_label.text(), (
    stores_tab.status_label.text()
)
stores_tab._on_find_clicked()
assert stores_tab.table.currentRow() == visible_stores[0]
store_export_headers, store_export_rows = stores_tab._table_data()
assert store_export_headers == stores_headers
assert len(store_export_rows) == 1, store_export_rows
assert store_export_rows[0][0] == "roads", store_export_rows
stores_tab.search_edit.clear()
assert len(stores_tab._table_data()[1]) == 3

captured_store_exports = []
original_store_export = stores_tab._export
stores_tab._export = lambda kind: captured_store_exports.append(kind)
try:
    stores_context = stores_tab._create_context_menu()
    store_top_actions = stores_context.actions()
    assert [action.text() for action in store_top_actions] == ["Экспорт"]
    store_export_actions = store_top_actions[0].menu().actions()
    assert [action.text() for action in store_export_actions] == [
        "Excel",
        "HTML",
    ]
    for action in store_export_actions:
        action.trigger()
finally:
    stores_tab._export = original_store_export
assert captured_store_exports == ["xlsx", "html"], captured_store_exports

store_refresh_events = []
stores_tab.refresh_requested.connect(
    lambda: store_refresh_events.append(True)
)
stores_tab.refresh_button.click()
assert store_refresh_events == [True], store_refresh_events

stores_tab.set_message("Хранилища не найдены.", "#b8860b")
assert "Хранилища не найдены." in stores_tab.status_label.text()
stores_tab.clear()
assert stores_tab.table.rowCount() == 0
assert stores_tab.status_label.text() == "Хранилища не загружены."


class FakeStoresClient:
    def __init__(self, catalog=None, error=None):
        self._catalog = catalog
        self._error = error

    def fetch_stores(self):
        if self._error is not None:
            raise self._error
        return self._catalog


stores_task = StoresTask(
    FakeStoresClient(
        StoreCatalog(
            stores=[StoreInfo(name="roads", workspace="cite")],
            total=1,
        )
    )
)
assert stores_task.run() is True
assert stores_task.catalog.total == 1
assert stores_task.catalog.stores[0].name == "roads"
stores_error_task = StoresTask(
    FakeStoresClient(
        error=GeoServerError("нет доступа к хранилищам")
    )
)
assert stores_error_task.run() is False
assert "нет доступа" in stores_error_task.error

# Новые вкладки: «Группы слоёв», «Ресурсы», «Кэш GWC»
layer_groups_tab = panel.layer_groups_tab
assert layer_groups_tab.table.columnCount() == 12
assert layer_groups_tab.search_edit.placeholderText() == (
    "Быстрый поиск по группам слоёв…"
)
layer_group_headers = [
    layer_groups_tab.table.horizontalHeaderItem(column).text()
    for column in range(layer_groups_tab.table.columnCount())
]
assert layer_group_headers == [
    "Группа",
    "Рабочая область",
    "Режим",
    "Заголовок",
    "Слои группы",
    "Стили группы",
    "SRS",
    "BBox",
    "Опубликована",
    "Создана",
    "Изменена",
    "Описание",
], layer_group_headers
assert layer_groups_tab.status_label.text() == "Группы слоёв не загружены."
assert [
    action.text()
    for action in layer_groups_tab.export_button.menu().actions()
] == ["Excel", "HTML"]
layer_groups_tab.set_loading(True)
assert not layer_groups_tab.refresh_button.isEnabled()
assert not layer_groups_tab.export_button.isEnabled()
assert layer_groups_tab.status_label.text() == "Загрузка групп слоёв…"
layer_groups_tab.set_loading(False)
layer_groups_tab.set_layer_groups(
    [
        LayerGroupInfo(
            name="MyGroup1",
            workspace="gdx2",
            mode="SINGLE",
            title="Group 1",
            description="About group",
            layers=["gdx2:field", "gdx2:lu"],
            styles=["polygon"],
            crs="EPSG:3857",
            bbox="-1, -2, 3, 4",
            advertised=True,
            created="2024-02-01",
            modified="2024-02-02",
        ),
        LayerGroupInfo(
            name="MyGroup2",
            workspace="gdx2",
            error=(
                "REST-ресурс не найден (HTTP 404). "
                "Проверьте адрес и контекст GeoServer."
            ),
        ),
    ]
)
assert layer_groups_tab.table.rowCount() == 2
layer_group_rows = {
    layer_groups_tab.table.item(row, 0).text(): [
        layer_groups_tab.table.item(row, column).text()
        for column in range(layer_groups_tab.table.columnCount())
    ]
    for row in range(layer_groups_tab.table.rowCount())
}
assert layer_group_rows["MyGroup1"] == [
    "MyGroup1",
    "gdx2",
    "SINGLE",
    "Group 1",
    "gdx2:field, gdx2:lu",
    "polygon",
    "EPSG:3857",
    "-1, -2, 3, 4",
    "Да",
    "2024-02-01",
    "2024-02-02",
    "About group",
], layer_group_rows["MyGroup1"]
assert layer_group_rows["MyGroup2"][8] == "—"
group_error_row = next(
    row
    for row in range(layer_groups_tab.table.rowCount())
    if layer_groups_tab.table.item(row, 0).text() == "MyGroup2"
)
assert "не найден" in layer_groups_tab.table.item(
    group_error_row, 0
).toolTip()
assert "Групп слоёв: 2" in layer_groups_tab.status_label.text()
layer_groups_tab.search_edit.setText("mygroup1")
visible_group_rows = layer_groups_tab._visible_rows()
assert len(visible_group_rows) == 1, visible_group_rows
assert "показано: 1" in layer_groups_tab.status_label.text()
layer_groups_tab._on_find_clicked()
assert layer_groups_tab.table.currentRow() == visible_group_rows[0]
captured_group_exports = []
captured_group_previews = []
original_group_export = layer_groups_tab._export
layer_groups_tab._export = lambda kind: captured_group_exports.append(kind)
layer_groups_tab.preview_requested.connect(
    lambda item: captured_group_previews.append(item.name)
)
try:
    groups_context = layer_groups_tab._create_context_menu()
    groups_top = groups_context.actions()
    assert [action.text() for action in groups_top] == [
        "Предпросмотр (GetMap)",
        "Экспорт",
    ]
    groups_top[0].trigger()
    assert captured_group_previews == ["MyGroup1"], captured_group_previews
    groups_actions = groups_top[1].menu().actions()
    assert [action.text() for action in groups_actions] == ["Excel", "HTML"]
    for action in groups_actions:
        action.trigger()
finally:
    layer_groups_tab._export = original_group_export
assert captured_group_exports == ["xlsx", "html"]
layer_groups_tab.search_edit.clear()
assert len(layer_groups_tab._table_data()[1]) == 2
layer_group_refresh = []
layer_groups_tab.refresh_requested.connect(
    lambda: layer_group_refresh.append(True)
)
layer_groups_tab.refresh_button.click()
assert layer_group_refresh == [True]

resources_tab = panel.resources_tab
assert resources_tab.table.columnCount() == 15
assert resources_tab.search_edit.placeholderText() == (
    "Быстрый поиск по ресурсам…"
)
resource_headers = [
    resources_tab.table.horizontalHeaderItem(column).text()
    for column in range(resources_tab.table.columnCount())
]
assert resource_headers == [
    "Ресурс",
    "Рабочая область",
    "Хранилище",
    "Вид",
    "Нативное имя",
    "Заголовок",
    "Тип",
    "SRS",
    "BBox",
    "Атрибутов",
    "Размерность",
    "Параметры",
    "Включён",
    "Опубликован",
    "Изменён",
], resource_headers
assert resources_tab.status_label.text() == "Ресурсы не загружены."
resources_tab.set_loading(True)
assert not resources_tab.refresh_button.isEnabled()
assert not resources_tab.export_button.isEnabled()
assert resources_tab.status_label.text() == "Загрузка ресурсов…"
resources_tab.set_loading(False)
resources_tab.set_resources(
    [
        ResourceInfo(
            name="gdx2:field",
            workspace="gdx2",
            store="gdx2db",
            kind="Тип объектов",
            native_name="field",
            title="Field parcels",
            type="MultiPolygon",
            srs="EPSG:3857",
            bbox="-1, -2, 3, 4",
            attributes_count=16,
            enabled=True,
            advertised=False,
            modified="2024-03-01",
        ),
        ResourceInfo(
            name="dem",
            workspace="gdx2",
            store="rasters",
            kind="Покрытие",
            native_name="dem_tif",
            title="Elevation",
            type="GeoTIFF",
            srs="EPSG:4326",
            bbox="1, 2, 3, 4",
            dimension_names=["RED"],
            parameters=["InputTransparentColor=000000"],
            enabled=True,
            modified="2024-03-02",
        ),
    ]
)
assert resources_tab.table.rowCount() == 2
resource_rows = {
    resources_tab.table.item(row, 0).text(): [
        resources_tab.table.item(row, column).text()
        for column in range(resources_tab.table.columnCount())
    ]
    for row in range(resources_tab.table.rowCount())
}
assert resource_rows["gdx2:field"] == [
    "gdx2:field",
    "gdx2",
    "gdx2db",
    "Тип объектов",
    "field",
    "Field parcels",
    "MultiPolygon",
    "EPSG:3857",
    "-1, -2, 3, 4",
    "16",
    "—",
    "—",
    "Да",
    "Нет",
    "2024-03-01",
], resource_rows["gdx2:field"]
assert resource_rows["dem"][3] == "Покрытие"
assert resource_rows["dem"][10] == "1: RED"
assert resource_rows["dem"][11] == "InputTransparentColor=000000"
assert "Ресурсов: 2" in resources_tab.status_label.text()
resources_tab.search_edit.setText("Покрытие")
visible_resource_rows = resources_tab._visible_rows()
assert len(visible_resource_rows) == 1, visible_resource_rows
assert "показано: 1" in resources_tab.status_label.text()
resources_tab._on_find_clicked()
assert resources_tab.table.currentRow() == visible_resource_rows[0]
resources_tab.search_edit.clear()
assert len(resources_tab._table_data()[1]) == 2

catalog = GwcCatalog(
    layers=[
        GwcLayerInfo(
            name="gdx2:stl",
            workspace="gdx2",
            enabled=True,
            grid_subsets=[
                GwcGridSubset(
                    gridset_name="WebMercatorQuad",
                    srs="EPSG:3857",
                    srs_number=3857,
                    extent_coords=[-1.0, -2.0, 3.0, 4.0],
                    bbox="-1, -2, 3, 4",
                    zoom_levels=3,
                )
            ],
            crs="EPSG:3857",
            bbox="-1, -2, 3, 4",
            bbox_coords=[-1.0, -2.0, 3.0, 4.0],
            srs_number=3857,
            mime_formats=["image/png", "image/jpeg"],
        ),
        GwcLayerInfo(
            name="topp:states",
            workspace="topp",
            error=(
                "GWC-ресурс не найден (HTTP 404). "
                "Проверьте адрес и контекст GeoServer."
            ),
        ),
    ],
    gridsets=["WebMercatorQuad"],
    quota=GwcDiskQuota(
        enabled=False, quota_bytes=524288000, used_bytes=1024
    ),
)
gwc_tab = panel.gwc_tab
assert gwc_tab.table.columnCount() == 9
assert gwc_tab.search_edit.placeholderText() == (
    "Быстрый поиск по слоям кэша…"
)
gwc_headers = [
    gwc_tab.table.horizontalHeaderItem(column).text()
    for column in range(gwc_tab.table.columnCount())
]
assert gwc_headers == [
    "Слой кэша",
    "Рабочая область",
    "Gridsets",
    "SRS",
    "BBox",
    "MIME-форматы",
    "Включён",
    "Размер кэша",
    "Последняя очистка",
], gwc_headers
assert gwc_tab.summary_label.text() == "Кэш GWC не загружен."
assert gwc_tab.status_label.text() == "Кэш GWC не загружен."
gwc_tab.set_loading(True)
assert not gwc_tab.refresh_button.isEnabled()
assert not gwc_tab.export_button.isEnabled()
assert gwc_tab.summary_label.text() == "Загрузка данных кэша GWC…"
assert gwc_tab.status_label.text() == "Загрузка данных кэша GWC…"
gwc_tab.set_loading(False)
gwc_tab.set_gwc(catalog)
assert gwc_tab.summary_label.text() == (
    "Слоёв кэша: 2 · Gridsets: 1 · Квота диска: 500 МБ (выключена)"
), gwc_tab.summary_label.text()
assert gwc_tab.table.rowCount() == 2
gwc_rows = {
    gwc_tab.table.item(row, 0).text(): [
        gwc_tab.table.item(row, column).text()
        for column in range(gwc_tab.table.columnCount())
    ]
    for row in range(gwc_tab.table.rowCount())
}
assert gwc_rows["gdx2:stl"] == [
    "gdx2:stl",
    "gdx2",
    "WebMercatorQuad",
    "EPSG:3857",
    "-1, -2, 3, 4",
    "image/png, image/jpeg",
    "Да",
    "—",
    "—",
], gwc_rows["gdx2:stl"]
assert gwc_rows["topp:states"][2:] == ["—"] * 7
assert "Слоёв кэша: 2" in gwc_tab.status_label.text()

gwc_layer = catalog.layers[0]
seed_dialog = gwc_tab_module.SeedCacheDialog(gwc_layer)
assert seed_dialog.windowTitle() == "Seed кэша слоя"
assert seed_dialog.gridset_combo.currentText() == "WebMercatorQuad"
assert seed_dialog.srs_label.text() == "EPSG:3857"
assert seed_dialog.bbox_label.text() == "-1, -2, 3, 4"
assert seed_dialog.format_combo.currentText() == "image/png"
seed_values = seed_dialog.values()
assert seed_values["subset"] is gwc_layer.grid_subsets[0]
assert seed_values["zoom_start"] == 0
assert seed_values["zoom_stop"] == 2
assert seed_values["thread_count"] == 2
seed_dialog.deleteLater()

gdx2_row = next(
    row
    for row in range(gwc_tab.table.rowCount())
    if gwc_tab.table.item(row, 0).text() == "gdx2:stl"
)
gwc_tab.table.selectRow(gdx2_row)
gwc_context = gwc_tab._create_context_menu()
gwc_top_actions = gwc_context.actions()
assert [action.text() for action in gwc_top_actions] == [
    "Очистить кэш слоя",
    "Seed кэша…",
    "Экспорт",
], [action.text() for action in gwc_top_actions]
assert [
    action.text() for action in gwc_top_actions[2].menu().actions()
] == ["Excel", "HTML"]

class FakeGwcClient:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def truncate_gwc_layer(self, layer_name, **kwargs):
        self.calls.append(("truncate", layer_name, kwargs))
        if self.fail:
            raise GeoServerError("Сервер вернул ошибку HTTP 500.")
        return None

    def seed_gwc_layer(self, layer_name, **kwargs):
        self.calls.append(("seed", layer_name, kwargs))
        if self.fail:
            raise GeoServerError("Сервер вернул ошибку HTTP 500.")
        return None


class FakeSeedDialog:
    def __init__(self, layer, parent=None):
        self.layer = layer
        self.parent = parent

    def exec(self):
        return QDialog.DialogCode.Accepted

    def values(self):
        return {
            "subset": self.layer.grid_subsets[0],
            "tile_format": "image/jpeg",
            "zoom_start": 1,
            "zoom_stop": 2,
            "thread_count": 4,
        }


message_boxes = []
original_question = QMessageBox.question
original_information = QMessageBox.information
original_warning = QMessageBox.warning


def fake_question(*args, **kwargs):
    message_boxes.append(("question", args[1], args[2]))
    return QMessageBox.StandardButton.Yes


def fake_information(*args, **kwargs):
    message_boxes.append(("information", args[1], args[2]))
    return QMessageBox.StandardButton.Ok


def fake_warning(*args, **kwargs):
    message_boxes.append(("warning", args[1], args[2]))
    return QMessageBox.StandardButton.Ok


try:
    QMessageBox.question = fake_question
    QMessageBox.information = fake_information
    QMessageBox.warning = fake_warning
    fake_gwc = FakeGwcClient()
    gwc_tab.set_client(fake_gwc)
    gwc_tab._truncate_layer(gwc_layer)
    assert fake_gwc.calls == [
        (
            "truncate",
            "gdx2:stl",
            {
                "srs": "EPSG:3857",
                "bounds": [-1.0, -2.0, 3.0, 4.0],
                "zoom_start": 0,
                "zoom_stop": 2,
                "tile_format": "image/png",
            },
        )
    ], fake_gwc.calls
    assert gwc_layer.last_truncate
    assert "Кэш слоя «gdx2:stl» очищен." in gwc_tab.status_label.text()
    assert message_boxes[-1][0] == "information"
    assert "очищен" in message_boxes[-1][2]

    original_dialog = gwc_tab_module.SeedCacheDialog
    gwc_tab_module.SeedCacheDialog = FakeSeedDialog
    try:
        gwc_tab._seed_layer(gwc_layer)
    finally:
        gwc_tab_module.SeedCacheDialog = original_dialog
    assert fake_gwc.calls[-1] == (
        "seed",
        "gdx2:stl",
        {
            "srs": "EPSG:3857",
            "bounds": [-1.0, -2.0, 3.0, 4.0],
            "zoom_start": 1,
            "zoom_stop": 2,
            "tile_format": "image/jpeg",
            "thread_count": 4,
        },
    ), fake_gwc.calls
    assert "Seed кэша запущен для слоя «gdx2:stl»." in (
        gwc_tab.status_label.text()
    )
    assert message_boxes[-1][0] == "information"

    failing_gwc = FakeGwcClient(fail=True)
    gwc_tab.set_client(failing_gwc)
    gwc_tab._truncate_layer(gwc_layer)
    assert "Не удалось очистить кэш слоя «gdx2:stl»: " in (
        gwc_tab.status_label.text()
    )
    assert message_boxes[-1][0] == "warning"
    assert "Не удалось очистить кэш слоя" in message_boxes[-1][2]
    gwc_tab.set_client(None)
finally:
    QMessageBox.question = original_question
    QMessageBox.information = original_information
    QMessageBox.warning = original_warning

# Контекстное меню «Добавить» → «Как WMS» / «Как WFS» / «Как WMTS»
menu_tab = LayersTab(window)
vector_layer = LayerInfo(
    name="gdx2:field",
    title="Месторождения",
    type="Векторный",
    srs="EPSG:3857",
    default_style="polygon",
)
raster_layer = LayerInfo(
    name="topp:dem",
    title="Высоты",
    type="Растровый",
    srs="EPSG:4326",
)
menu_tab.set_layers([vector_layer, raster_layer])
assert (
    menu_tab.table.contextMenuPolicy()
    == Qt.ContextMenuPolicy.CustomContextMenu
)
field_row = next(
    row
    for row in range(menu_tab.table.rowCount())
    if menu_tab.table.item(row, 0).text() == "gdx2:field"
)
assert menu_tab._layer_at_row(field_row) is vector_layer

menu = menu_tab._create_context_menu(vector_layer)
top_actions = menu.actions()
assert [action.text() for action in top_actions] == [
    "Добавить",
    "Предпросмотр (GetMap)",
    "Экспорт",
]
add_menu = top_actions[0].menu()
assert add_menu is not None
add_actions = add_menu.actions()
assert [action.text() for action in add_actions] == [
    "Как WMS",
    "Как WFS",
    "Как WMTS",
    "С параметрами…",
]
assert all(action.isEnabled() for action in add_actions)

export_menu = top_actions[2].menu()
assert export_menu is not None
export_actions = export_menu.actions()
assert [action.text() for action in export_actions] == ["Excel", "HTML"]
assert all(action.isEnabled() for action in export_actions)
captured_previews = []
captured_options = []
menu_tab.preview_requested.connect(
    lambda layer: captured_previews.append(layer.name)
)
menu_tab.layer_add_options_requested.connect(
    lambda layers, kind: captured_options.append(
        ([item.name for item in layers], kind)
    )
)
top_actions[1].trigger()
assert captured_previews == ["gdx2:field"], captured_previews
menu_tab.table.selectRow(field_row)
add_actions[3].trigger()
assert captured_options == [(["gdx2:field"], "wms")], captured_options
captured_exports = []
original_export = menu_tab._export
menu_tab._export = lambda kind: captured_exports.append(kind)
try:
    for action in export_actions:
        action.trigger()
finally:
    menu_tab._export = original_export
assert captured_exports == ["xlsx", "html"], captured_exports

raster_menu = menu_tab._create_context_menu(raster_layer)
raster_actions = raster_menu.actions()[0].menu().actions()
assert [action.text() for action in raster_actions] == [
    "Как WMS",
    "Как WFS",
    "Как WMTS",
    "С параметрами…",
]
assert raster_actions[0].isEnabled()
assert not raster_actions[1].isEnabled()
assert raster_actions[2].isEnabled()

captured = []
menu_tab.add_layer_requested.connect(
    lambda layer, kind: captured.append((layer.name, kind))
)
for action in add_actions[:3]:
    action.trigger()
assert captured == [
    ("gdx2:field", "wms"),
    ("gdx2:field", "wfs"),
    ("gdx2:field", "wmts"),
], captured

# URI для WMS, WFS и WMTS
client = GeoServerClient(
    "http://localhost:8080/geoserver", "admin", "geoserver"
)


def parse_encoded_uri(source):
    uri = QgsDataSourceUri()
    uri.setEncodedUri(source)
    return uri


wms_uri = parse_encoded_uri(build_wms_uri(client, vector_layer))
assert wms_uri.param("url") == "http://localhost:8080/geoserver/wms"
assert wms_uri.param("layers") == "gdx2:field"
assert wms_uri.param("styles") == "polygon"
assert wms_uri.param("format") == "image/png"
assert wms_uri.param("crs") == "EPSG:3857"
assert wms_uri.username() == "admin"
assert wms_uri.password() == "geoserver"

wfs_source = build_wfs_uri(client, vector_layer)
assert "typename='gdx2:field'" in wfs_source, wfs_source
assert "url='http://localhost:8080/geoserver/wfs'" in wfs_source, wfs_source
assert "srsname='EPSG:3857'" in wfs_source, wfs_source
assert "user='admin'" in wfs_source, wfs_source
assert "password='geoserver'" in wfs_source, wfs_source

wmts_settings = WmtsLayerSettings(
    layer="gdx2:field",
    style="polygon",
    format="image/png",
    tile_matrix_set="WebMercatorQuad",
    crs="EPSG:3857",
)
wmts_uri = parse_encoded_uri(
    build_wmts_uri(client, vector_layer, wmts_settings)
)
assert (
    wmts_uri.param("url")
    == "http://localhost:8080/geoserver/gwc/service/wmts"
)
assert wmts_uri.param("layers") == "gdx2:field"
assert wmts_uri.param("styles") == "polygon"
assert wmts_uri.param("format") == "image/png"
assert wmts_uri.param("crs") == "EPSG:3857"
assert wmts_uri.param("tileMatrixSet") == "WebMercatorQuad"
assert wmts_uri.username() == "admin"
assert wmts_uri.password() == "geoserver"

advanced_options = LayerAddOptions(
    crs="EPSG:4326",
    format="image/jpeg",
    version="1.3.0",
)
advanced_wms = parse_encoded_uri(
    build_wms_uri(client, vector_layer, advanced_options)
)
assert advanced_wms.param("crs") == "EPSG:4326"
assert advanced_wms.param("format") == "image/jpeg"
assert advanced_wms.param("version") == "1.3.0"
advanced_wfs = build_wfs_uri(
    client,
    vector_layer,
    LayerAddOptions(
        crs="EPSG:4326", format="GML3", version="2.0.0"
    ),
)
assert "srsname='EPSG:4326'" in advanced_wfs, advanced_wfs
assert "version='2.0.0'" in advanced_wfs, advanced_wfs
assert "outputFormat='GML3'" in advanced_wfs, advanced_wfs
advanced_wmts = parse_encoded_uri(
    build_wmts_uri(
        client,
        vector_layer,
        wmts_settings,
        LayerAddOptions(format="image/jpeg"),
    )
)
assert advanced_wmts.param("format") == "image/jpeg"

with tempfile.TemporaryDirectory() as tmp_dir:
    temporary_settings = QSettings(
        str(Path(tmp_dir) / "layer_add.ini"),
        getattr(QSettings, "Format", QSettings).IniFormat,
    )
    add_dialog = LayerAddDialog(
        [vector_layer, raster_layer],
        "wfs",
        parent=menu_tab,
        settings=temporary_settings,
    )
    assert add_dialog.kind() == "wfs"
    assert [item.name for item in add_dialog.selected_layers()] == [
        "gdx2:field",
        "topp:dem",
    ]
    assert add_dialog.windowTitle() == "Добавление слоёв GeoServer"
    assert add_dialog.version_combo.currentText() == "1.1.0"
    assert add_dialog.options().format == ""
    add_dialog.kind_combo.setCurrentIndex(
        add_dialog.kind_combo.findData("wmts")
    )
    assert add_dialog.kind() == "wmts"
    assert add_dialog.version_combo.currentText() == "1.0.0"
    add_dialog.crs_combo.setCurrentText("EPSG:3857")
    add_dialog.format_combo.setCurrentText("image/jpeg")
    add_dialog.layers_list.item(1).setCheckState(Qt.CheckState.Unchecked)
    add_dialog.accept()
    assert add_dialog.result() == QDialog.DialogCode.Accepted
    assert [item.name for item in add_dialog.selected_layers()] == [
        "gdx2:field"
    ]
    saved_options = add_dialog.options()
    assert saved_options.crs == "EPSG:3857"
    assert saved_options.format == "image/jpeg"
    assert saved_options.version == "1.0.0"
    assert load_layer_add_options(
        "wmts", temporary_settings
    ) == saved_options
    add_dialog.deleteLater()

sld_dialog = SldEditorDialog("roads", "<StyledLayerDescriptor/>", menu_tab)
assert sld_dialog.windowTitle() == "Редактирование SLD"
assert sld_dialog.sld_text() == "<StyledLayerDescriptor/>"
sld_dialog.editor.setPlainText("<StyledLayerDescriptor/>\n")
assert sld_dialog.sld_text().endswith("\n")
sld_dialog.deleteLater()

captured_preview_urls = []
original_panel_preview = panel._open_preview_url
original_panel_connected = panel._connected
original_panel_client = panel._client
original_panel_layers = panel.layers_tab.layers()
panel._open_preview_url = (
    lambda url, tab, name: captured_preview_urls.append((url, name)) or True
)
panel._connected = True
panel._client = client
try:
    panel._on_layer_preview_requested(vector_layer)
    panel._on_layer_group_preview_requested(
        LayerGroupInfo(
            name="gdx2:group",
            crs="EPSG:4326",
            bbox="1, 2, 3, 4",
        )
    )
    preview_layer = LayerInfo(
        name="gdx2:field",
        workspace="gdx2",
        title="Месторождения",
        type="Векторный",
        srs="EPSG:3857",
        latlon_bbox=[10.0, 20.0, 30.0, 40.0],
        default_style="polygon",
        styles=["polygon"],
    )
    panel.layers_tab.set_layers([preview_layer])
    panel._on_style_preview_requested(
        StyleInfo(name="polygon", workspace="gdx2")
    )
finally:
    panel._open_preview_url = original_panel_preview
    panel._connected = original_panel_connected
    panel._client = original_panel_client
    panel.layers_tab.set_layers(original_panel_layers)
assert len(captured_preview_urls) == 3, captured_preview_urls
assert "LAYERS=gdx2%3Afield" in captured_preview_urls[0][0]
assert "REQUEST=GetMap" in captured_preview_urls[0][0]
assert "LAYERS=gdx2%3Agroup" in captured_preview_urls[1][0]
assert "BBOX=1%2C2%2C3%2C4" in captured_preview_urls[1][0]
assert "BBOX=10%2C20%2C30%2C40" in captured_preview_urls[2][0]
assert "STYLES=polygon" in captured_preview_urls[2][0]

try:
    create_ows_layer(client, raster_layer, "wfs")
    raise AssertionError("WFS для растрового слоя должен быть отклонён")
except LayerAddError as error:
    assert "векторных" in str(error), error

menu_tab.deleteLater()

# Мгновенное переключение языка En/Ru без перезагрузки плагина
language_events = []
panel.language_changed.connect(
    lambda language: language_events.append(language)
)
panel.language_button.click()
assert language_events == ["en"], language_events
assert panel._tabs.tabText(0) == "Connection"
assert panel._tabs.tabText(1) == "Information"
assert panel._tabs.tabText(2) == "Layers"
assert panel._tabs.tabText(3) == "Fonts"
assert panel._tabs.tabText(4) == "Styles"
assert panel._tabs.tabText(5) == "Workspaces"
assert panel._tabs.tabText(6) == "Stores"
assert panel._tabs.tabText(7) == "Layer Groups"
assert panel._tabs.tabText(8) == "Resources"
assert panel._tabs.tabText(9) == "GWC Cache"
assert panel.language_button.text() == "Ru", panel.language_button.text()
assert (
    panel.language_button.toolTip()
    == "Current language: English. Click for Russian."
), panel.language_button.toolTip()
assert panel.connect_button.text() == "Connect"
assert layers_tab.find_button.text() == "Find"
assert layers_tab.refresh_button.text() == "Refresh"
assert layers_tab.export_button.text() == "Export"
assert layers_tab.search_edit.placeholderText() == (
    "Quick search in layers…"
)
assert [
    action.text() for action in layers_tab.export_button.menu().actions()
] == ["Excel", "HTML"]
english_layer_headers = [
    layers_tab.table.horizontalHeaderItem(column).text()
    for column in range(layers_tab.table.columnCount())
]
for expected in (
    "Layer",
    "Name",
    "Native SRS",
    "Native name",
    "DB type",
    "Host",
    "Port",
    "Database",
    "Schema",
    "DB user",
    "GWC",
):
    assert expected in english_layer_headers, (
        expected,
        english_layer_headers,
    )
english_gwc_values = {
    layers_tab.table.item(row, 0).text(): layers_tab.table.item(
        row, english_layer_headers.index("GWC")
    ).text()
    for row in range(layers_tab.table.rowCount())
}
assert english_gwc_values == {
    "gdx2:field": "Yes",
    "topp:states": "No",
}, english_gwc_values
assert "Layers: 2" in layers_tab.status_label.text(), (
    layers_tab.status_label.text()
)
assert fonts_tab.search_edit.placeholderText() == (
    "Quick search in fonts…"
)
assert fonts_tab.refresh_button.text() == "Refresh"
assert styles_tab.search_edit.placeholderText() == (
    "Quick search in styles…"
)
assert styles_tab.style_button.text() == "Style"
assert [
    action.text() for action in styles_tab.style_button.menu().actions()
] == [
    "Import SLD…",
    "Edit SLD…",
    "Copy style…",
    "Set as default…",
    "Preview style…",
], [action.text() for action in styles_tab.style_button.menu().actions()]
english_layers_menu = layers_tab._create_context_menu(
    layers_tab._layer_at_row(0)
)
assert [action.text() for action in english_layers_menu.actions()] == [
    "Add",
    "Preview (GetMap)",
    "Export",
]
assert [
    action.text()
    for action in english_layers_menu.actions()[0].menu().actions()
] == ["As WMS", "As WFS", "As WMTS", "With options…"]
assert workspaces_tab.search_edit.placeholderText() == (
    "Quick search in workspaces…"
)
assert stores_tab.search_edit.placeholderText() == (
    "Quick search in stores…"
)
assert layer_groups_tab.search_edit.placeholderText() == (
    "Quick search in layer groups…"
)
assert layer_groups_tab.refresh_button.text() == "Refresh"
assert layer_groups_tab.table.horizontalHeaderItem(0).text() == "Group"
assert layer_groups_tab.table.horizontalHeaderItem(4).text() == (
    "Group layers"
)
group1_row = next(
    row
    for row in range(layer_groups_tab.table.rowCount())
    if layer_groups_tab.table.item(row, 0).text() == "MyGroup1"
)
assert layer_groups_tab.table.item(group1_row, 8).text() == "Yes"
assert "Layer groups: 2" in layer_groups_tab.status_label.text(), (
    layer_groups_tab.status_label.text()
)
assert resources_tab.search_edit.placeholderText() == (
    "Quick search in resources…"
)
assert resources_tab.table.horizontalHeaderItem(0).text() == "Resource"
assert resources_tab.table.horizontalHeaderItem(3).text() == "Kind"
resource_field_row = next(
    row
    for row in range(resources_tab.table.rowCount())
    if resources_tab.table.item(row, 0).text() == "gdx2:field"
)
assert resources_tab.table.item(resource_field_row, 3).text() == (
    "Feature type"
)
assert resources_tab.table.item(resource_field_row, 12).text() == "Yes"
assert "Resources: 2" in resources_tab.status_label.text(), (
    resources_tab.status_label.text()
)
assert gwc_tab.search_edit.placeholderText() == (
    "Quick search in cache layers…"
)
assert gwc_tab.table.horizontalHeaderItem(0).text() == "Cache layer"
assert gwc_tab.table.horizontalHeaderItem(5).text() == "MIME formats"
assert gwc_tab.table.horizontalHeaderItem(6).text() == "Enabled"
assert gwc_tab.table.horizontalHeaderItem(7).text() == "Cache size"
assert gwc_tab.table.horizontalHeaderItem(8).text() == "Last truncate"
assert gwc_tab.summary_label.text() == (
    "Tile layers: 2 · Gridsets: 1 · Disk quota: 500 MB (disabled)"
), gwc_tab.summary_label.text()
assert "Failed to clear cache for layer “gdx2:stl”:" in (
    gwc_tab.status_label.text()
), gwc_tab.status_label.text()
assert not re.search(
    "[А-Яа-яЁё]", gwc_tab.status_label.text()
), gwc_tab.status_label.text()
assert "Tile layers: 2" in gwc_tab.status_label.text()
gwc_tab.table.selectRow(
    next(
        row
        for row in range(gwc_tab.table.rowCount())
        if gwc_tab.table.item(row, 0).text() == "gdx2:stl"
    )
)
english_gwc_menu = gwc_tab._create_context_menu()
assert [action.text() for action in english_gwc_menu.actions()] == [
    "Clear layer cache",
    "Seed cache…",
    "Export",
]
assert [
    action.text()
    for action in english_gwc_menu.actions()[2].menu().actions()
] == ["Excel", "HTML"]
english_groups_menu = layer_groups_tab._create_context_menu()
assert [action.text() for action in english_groups_menu.actions()] == [
    "Export"
]
assert [
    action.text()
    for action in english_groups_menu.actions()[0].menu().actions()
] == ["Excel", "HTML"]
assert "Not connected" in panel.connection_status.text(), (
    panel.connection_status.text()
)
assert not re.search(
    "[А-Яа-яЁё]", panel.connection_status.text()
), panel.connection_status.text()
info_text = panel.info_view.toPlainText()
assert "First connect to the GeoServer server" in info_text, info_text
assert not re.search("[А-Яа-яЁё]", info_text), info_text

panel.language_button.click()
assert language_events == ["en", "ru"], language_events
assert panel._tabs.tabText(0) == "Соединение"
assert panel._tabs.tabText(7) == "Группы слоёв"
assert panel._tabs.tabText(8) == "Ресурсы"
assert panel._tabs.tabText(9) == "Кэш GWC"
assert panel.language_button.text() == "En", panel.language_button.text()
assert (
    panel.language_button.toolTip()
    == "Текущий язык: Русский. Нажмите для English."
), panel.language_button.toolTip()
assert panel.connect_button.text() == "Соединить"
assert layers_tab.search_edit.placeholderText() == "Быстрый поиск по слоям…"
assert "Слоёв: 2" in layers_tab.status_label.text(), (
    layers_tab.status_label.text()
)
assert layer_groups_tab.table.horizontalHeaderItem(0).text() == "Группа"
assert "Групп слоёв: 2" in layer_groups_tab.status_label.text(), (
    layer_groups_tab.status_label.text()
)
assert resources_tab.table.horizontalHeaderItem(0).text() == "Ресурс"
assert "Ресурсов: 2" in resources_tab.status_label.text(), (
    resources_tab.status_label.text()
)
assert gwc_tab.summary_label.text() == (
    "Слоёв кэша: 2 · Gridsets: 1 · Квота диска: 500 МБ (выключена)"
), gwc_tab.summary_label.text()
assert "Не удалось очистить кэш слоя «gdx2:stl»:" in (
    gwc_tab.status_label.text()
), gwc_tab.status_label.text()

panel.show()
window.show()
app.processEvents()

panel.shutdown()
panel.deleteLater()
window.close()
app.processEvents()

# Версия плагина отображается в заголовке панели, а не главного окна QGIS
assert panel.windowTitle() == "ZGeo-GS — GeoServer {}".format(
    plugin_version
), panel.windowTitle()
assert panel.windowTitle().endswith(plugin_version), panel.windowTitle()
title_window = QMainWindow()
title_window.setWindowTitle("QGIS — тест")
title_plugin = ZGeoGsPlugin(FakeIface(title_window))
title_plugin.initGui()
assert title_window.windowTitle() == "QGIS — тест", title_window.windowTitle()
assert title_plugin.action is not None
title_plugin._on_language_changed("en")
assert title_plugin.action.toolTip() == (
    "ZGeo-GS — connect to GeoServer via REST API"
), title_plugin.action.toolTip()
assert title_plugin.action.statusTip() == "Open the ZGeo-GS panel"
assert title_plugin.status_indicator is not None
assert title_plugin.status_indicator.toolTip() == (
    "No connection to GeoServer"
), title_plugin.status_indicator.toolTip()
title_plugin._on_language_changed("ru")
assert title_plugin.action.toolTip() == (
    "ZGeo-GS — подключение к GeoServer по REST API"
), title_plugin.action.toolTip()
assert title_plugin.action.statusTip() == "Открыть панель ZGeo-GS"
assert title_plugin.status_indicator.toolTip() == (
    "Нет соединения с GeoServer"
), title_plugin.status_indicator.toolTip()
title_window.setWindowTitle("Проект — QGIS")
app.processEvents()
assert title_window.windowTitle() == "Проект — QGIS", (
    title_window.windowTitle()
)
title_plugin.unload()
assert title_window.windowTitle() == "Проект — QGIS", (
    title_window.windowTitle()
)
title_window.close()
title_window.deleteLater()
app.processEvents()

if old_server is None:
    settings.remove("zgeogs/server")
else:
    settings.setValue("zgeogs/server", old_server)
if old_login is None:
    settings.remove("zgeogs/login")
else:
    settings.setValue("zgeogs/login", old_login)
if old_language is None:
    settings.remove("zgeogs/language")
    set_ui_language("ru")
else:
    settings.setValue("zgeogs/language", old_language)
    set_ui_language(str(old_language))

app.exitQgis()
print("ZGeo-GS QGIS smoke test: OK", flush=True)
# В QGIS-окружении выгрузка тяжёлых модулей может занимать минуты —
# завершаем процесс принудительно.
os._exit(0)
