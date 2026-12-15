"""Offscreen smoke-тест панели и индикатора в Python из QGIS.

Запуск из корня репозитория:

    $env:QT_QPA_PLATFORM = "offscreen"
    & 'C:\\Program Files\\QGIS 4.2.3\\bin\\python-qgis.bat' .\\zgeo-gs\\tests\\qgis_smoke.py
"""

from __future__ import annotations

import importlib.util
import os
import sys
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

from qgis.core import QgsApplication  # noqa: E402
from qgis.gui import QgsStatusBar  # noqa: E402
from qgis.PyQt.QtCore import QSettings  # noqa: E402
from qgis.PyQt.QtWidgets import QMainWindow, QStatusBar  # noqa: E402

app = QgsApplication([], False)
app.initQgis()

from zgeo_gs.panel import ZGeoGsPanel  # noqa: E402
from zgeo_gs.geoserver_client import LayerInfo  # noqa: E402
from zgeo_gs.status_indicator import StatusIndicator  # noqa: E402


class FakeIface:
    def __init__(self, window):
        self._window = window

    def mainWindow(self):
        return self._window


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
settings.setValue("zgeogs/server", "http://localhost:8080/geoserver")
settings.setValue("zgeogs/login", "admin")

panel = ZGeoGsPanel(FakeIface(window), window)
assert panel._tabs.count() == 3
assert panel._tabs.tabText(0) == "Соединение"
assert panel._tabs.tabText(1) == "Информация"
assert panel._tabs.tabText(2) == "Слои"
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
assert layers_tab.table.columnCount() == 18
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
):
    assert expected in headers, (expected, headers)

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

panel.show()
window.show()
app.processEvents()

panel.shutdown()
panel.deleteLater()
window.close()
app.processEvents()

if old_server is None:
    settings.remove("zgeogs/server")
else:
    settings.setValue("zgeogs/server", old_server)
if old_login is None:
    settings.remove("zgeogs/login")
else:
    settings.setValue("zgeogs/login", old_login)

app.exitQgis()
print("ZGeo-GS QGIS smoke test: OK", flush=True)
# В QGIS-окружении выгрузка тяжёлых модулей может занимать минуты —
# завершаем процесс принудительно.
os._exit(0)
