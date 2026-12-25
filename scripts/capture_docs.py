"""Съёмка скриншотов вкладок и GIF переключения языка для документации.

Запуск из QGIS Python (нужен реальный GeoServer):

    $env:QT_QPA_PLATFORM = "offscreen"
    $env:ZGEOGS_CAPTURE_URL = "http://127.0.0.1:8080/geoserver"
    & "C:\\Program Files\\QGIS 4.2.3\\bin\\python-qgis.bat" .\\scripts\\capture_docs.py

По умолчанию сохраняет файлы в ``docs/screenshots``. Для GIF используется
Pillow, входящий в поставку QGIS; плагин от него не зависит.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_package():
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
    return package


load_package()

from PIL import Image  # noqa: E402
from qgis.core import QgsApplication  # noqa: E402
from qgis.PyQt.QtWidgets import QMainWindow  # noqa: E402

from zgeo_gs.i18n import set_language  # noqa: E402
from zgeo_gs.panel import ZGeoGsPanel  # noqa: E402

SERVER = os.environ.get(
    "ZGEOGS_CAPTURE_URL", "http://127.0.0.1:8080/geoserver"
)
LOGIN = os.environ.get("ZGEOGS_CAPTURE_LOGIN", "admin")
PASSWORD = os.environ.get("ZGEOGS_CAPTURE_PASSWORD", "geoserver")
OUTPUT = Path(
    os.environ.get("ZGEOGS_CAPTURE_OUTPUT", str(ROOT / "docs" / "screenshots"))
)

TAB_SLUGS = (
    "connection",
    "info",
    "layers",
    "fonts",
    "styles",
    "workspaces",
    "stores",
    "layer-groups",
    "resources",
    "gwc",
)


class FakeIface:
    def __init__(self, window):
        self._window = window

    def mainWindow(self):
        return self._window

    def addPluginToMenu(self, _menu, _action):
        pass

    def removePluginMenu(self, _menu, _action):
        pass

    def addDockWidget(self, _area, _dock):
        pass

    def removeDockWidget(self, _dock):
        pass


def process(app, seconds: float = 0.15) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)


def wait_ready(app, panel, index: int, timeout: float = 25.0) -> None:
    widget = panel._tabs.widget(index)
    panel._tabs.setCurrentIndex(index)
    process(app, 0.3)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        loading = bool(getattr(widget, "_loading", False))
        has_data = getattr(widget, "has_data", None)
        ready = True if has_data is None else bool(has_data())
        tasks_running = any(
            getattr(panel, name, None) is not None
            for name in (
                "_layers_task",
                "_fonts_task",
                "_styles_task",
                "_workspaces_task",
                "_stores_task",
                "_layer_groups_task",
                "_resources_task",
                "_gwc_task",
            )
        )
        if ready and not loading and not tasks_running:
            break
        time.sleep(0.1)
    process(app, 0.4)


def save_pixmap(panel, path: Path) -> None:
    pixmap = panel.grab()
    if pixmap.isNull():
        raise RuntimeError("QWidget.grab() returned a null pixmap")
    if not pixmap.save(str(path), "PNG"):
        raise RuntimeError("Failed to save screenshot: {}".format(path))


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    app = QgsApplication([], False)
    app.initQgis()
    try:
        window = QMainWindow()
        panel = ZGeoGsPanel(FakeIface(window), window)
        panel.resize(980, 700)
        panel.show()
        set_language("ru")
        panel.retranslate_ui()
        panel.server_edit.setText(SERVER)
        panel.login_edit.setText(LOGIN)
        panel.password_edit.setText(PASSWORD)
        process(app, 0.3)
        panel._on_connect_clicked()
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline and not panel._connected:
            app.processEvents()
            time.sleep(0.05)
        if not panel._connected:
            raise RuntimeError("Cannot connect to GeoServer: {}".format(SERVER))
        process(app, 0.5)

        ru_frames = []
        for index, slug in enumerate(TAB_SLUGS):
            wait_ready(app, panel, index)
            path = OUTPUT / "{:02d}-{}.png".format(index + 1, slug)
            save_pixmap(panel, path)
            ru_frames.append(path)
            print("Saved", path.name)

        panel.language_button.click()
        process(app, 0.4)
        with tempfile.TemporaryDirectory() as tmp:
            en_paths = []
            for index, slug in enumerate(TAB_SLUGS):
                panel._tabs.setCurrentIndex(index)
                process(app, 0.35)
                path = Path(tmp) / "en-{:02d}-{}.png".format(
                    index + 1, slug
                )
                save_pixmap(panel, path)
                en_paths.append(path)

            images = []
            for path in ru_frames + en_paths:
                image = Image.open(path).convert("RGB")
                width = 760
                height = int(image.height * width / image.width)
                image = image.resize((width, height), Image.Resampling.LANCZOS)
                images.append(
                    image.convert("P", palette=Image.Palette.ADAPTIVE, colors=128)
                )
            gif_path = OUTPUT / "language-toggle-ru-en.gif"
            images[0].save(
                gif_path,
                save_all=True,
                append_images=images[1:],
                duration=1100,
                loop=0,
                optimize=True,
            )
            print("Saved", gif_path.name)

        panel.language_button.click()
        process(app, 0.2)
        panel.hide()
        window.close()
        process(app, 0.2)
    finally:
        app.exitQgis()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
