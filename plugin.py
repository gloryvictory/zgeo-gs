"""Регистрация ZGeo-GS в интерфейсе QGIS."""

from __future__ import annotations

import configparser
import re
from pathlib import Path
from typing import Optional

from qgis.gui import QgsStatusBar
from qgis.PyQt.QtCore import QTimer, Qt
from qgis.PyQt.QtGui import QIcon

try:
    from qgis.PyQt.QtWidgets import QAction, QToolBar
except ImportError:  # Qt 6 / PyQt 6
    from qgis.PyQt.QtGui import QAction
    from qgis.PyQt.QtWidgets import QToolBar

from .panel import ZGeoGsPanel
from .status_indicator import StatusIndicator

PLUGIN_DIR = Path(__file__).resolve().parent
MENU_NAME = "&ZGeo-GS"
TOOLBAR_NAME = "ZGeo-GS"
_TITLE_SUFFIX_RE = re.compile(r"\s*\[ZGeo-GS [^\]]*\]\s*$")


def read_plugin_version() -> str:
    """Версия плагина из ``metadata.txt`` (пустая строка при ошибке)."""

    config = configparser.ConfigParser()
    try:
        config.read(PLUGIN_DIR / "metadata.txt", encoding="utf-8")
        return config.get("general", "version", fallback="").strip()
    except (OSError, configparser.Error):
        return ""


class ZGeoGsPlugin:
    """QGIS-плагин ZGeo-GS."""

    def __init__(self, iface) -> None:
        self.iface = iface
        self.action: Optional[QAction] = None
        self.toolbar: Optional[QToolBar] = None
        self.panel: Optional[ZGeoGsPanel] = None
        self.status_indicator: Optional[StatusIndicator] = None
        self._status_bar = None
        self._version = ""
        self._version_label = ""
        self._title_suffix = ""
        self._main_window = None
        self._updating_title = False

    def initGui(self) -> None:
        icon = QIcon(str(PLUGIN_DIR / "icon.svg"))

        self._remove_stale_toolbar()

        self.action = QAction(icon, "ZGeo-GS", self.iface.mainWindow())
        self.action.setObjectName("ZGeoGsAction")
        self.action.setCheckable(True)
        self.action.setToolTip(
            "ZGeo-GS — подключение к GeoServer по REST API"
        )
        self.action.setStatusTip("Открыть панель ZGeo-GS")
        self.action.triggered.connect(self._toggle_panel)

        self.toolbar = QToolBar(TOOLBAR_NAME, self.iface.mainWindow())
        self.toolbar.setObjectName("ZGeoGsToolbar")
        self.toolbar.addAction(self.action)
        self._add_toolbar()

        self.iface.addPluginToMenu(MENU_NAME, self.action)
        add_toolbar_icon = getattr(self.iface, "addToolBarIcon", None)
        if callable(add_toolbar_icon):
            add_toolbar_icon(self.action)

        self._add_status_indicator()
        self._add_version_to_title()

        QTimer.singleShot(0, self._ensure_toolbar_visible)
        QTimer.singleShot(750, self._ensure_toolbar_visible)
        QTimer.singleShot(2500, self._ensure_toolbar_visible)

    def unload(self) -> None:
        self._remove_version_from_title()

        if self.panel is not None:
            for signal, slot in (
                (self.panel.connection_changed, self._on_connection_changed),
                (
                    self.panel.visibilityChanged,
                    self._on_panel_visibility_changed,
                ),
            ):
                try:
                    signal.disconnect(slot)
                except (TypeError, RuntimeError):
                    pass

            try:
                self.iface.mainWindow().removeDockWidget(self.panel)
            except (TypeError, RuntimeError):
                pass
            try:
                self.panel.shutdown()
                self.panel.close()
                self.panel.deleteLater()
            except (TypeError, RuntimeError):
                pass
            self.panel = None

        self._remove_status_indicator()

        if self.toolbar is not None:
            try:
                self._remove_toolbar()
            except (TypeError, RuntimeError):
                pass
            self.toolbar.deleteLater()
            self.toolbar = None

        if self.action is not None:
            remove_toolbar_icon = getattr(
                self.iface, "removeToolBarIcon", None
            )
            if callable(remove_toolbar_icon):
                try:
                    remove_toolbar_icon(self.action)
                except (TypeError, RuntimeError):
                    pass
            try:
                self.iface.removePluginMenu(MENU_NAME, self.action)
            except (TypeError, RuntimeError):
                pass
            try:
                self.action.deleteLater()
            except (TypeError, RuntimeError):
                pass
            self.action = None

    # ----------------------------------------------------- main window title

    def _decorate_title(self, title: str) -> str:
        if not self._version:
            return title
        base = _TITLE_SUFFIX_RE.sub("", title or "").rstrip()
        if not base:
            return self._version_label
        return base + self._title_suffix

    def _set_window_title(self, title: str) -> None:
        window = self._main_window
        if window is None or self._updating_title:
            return
        if window.windowTitle() == title:
            return
        self._updating_title = True
        try:
            window.setWindowTitle(title)
        except (RuntimeError, AttributeError, TypeError):
            pass
        finally:
            self._updating_title = False

    def _on_window_title_changed(self, title: str) -> None:
        if self._updating_title or not self._version:
            return
        self._set_window_title(self._decorate_title(str(title)))

    def _add_version_to_title(self) -> None:
        main_window = self.iface.mainWindow()
        version = read_plugin_version()
        if main_window is None or not version:
            return

        self._version = version
        self._version_label = "ZGeo-GS {}".format(version)
        self._title_suffix = " [{}]".format(self._version_label)
        self._main_window = main_window
        changed = getattr(main_window, "windowTitleChanged", None)
        if changed is not None:
            try:
                changed.connect(self._on_window_title_changed)
            except (TypeError, RuntimeError, AttributeError):
                pass
        try:
            self._set_window_title(
                self._decorate_title(main_window.windowTitle())
            )
        except (RuntimeError, AttributeError, TypeError):
            pass

    def _remove_version_from_title(self) -> None:
        main_window = self._main_window
        if main_window is not None:
            changed = getattr(main_window, "windowTitleChanged", None)
            if changed is not None:
                try:
                    changed.disconnect(self._on_window_title_changed)
                except (TypeError, RuntimeError, AttributeError):
                    pass
            try:
                current = main_window.windowTitle()
                restored = _TITLE_SUFFIX_RE.sub("", current).rstrip()
                if restored == self._version_label:
                    restored = ""
                if restored != current:
                    self._updating_title = True
                    try:
                        main_window.setWindowTitle(restored)
                    finally:
                        self._updating_title = False
            except (RuntimeError, AttributeError, TypeError):
                pass

        self._main_window = None
        self._version = ""
        self._version_label = ""
        self._title_suffix = ""
        self._updating_title = False

    # ------------------------------------------------------------ toolbar

    def _add_toolbar(self) -> None:
        add_toolbar = getattr(self.iface, "addToolBar", None)
        if callable(add_toolbar):
            add_toolbar(self.toolbar)
        else:
            self.iface.mainWindow().addToolBar(self.toolbar)
        self.toolbar.show()

    def _remove_toolbar(self) -> None:
        if self.toolbar is None:
            return
        remove_toolbar = getattr(self.iface, "removeToolBar", None)
        if callable(remove_toolbar):
            remove_toolbar(self.toolbar)
        else:
            self.iface.mainWindow().removeToolBar(self.toolbar)

    def _remove_stale_toolbar(self) -> None:
        """Убрать панель, оставшуюся после перезагрузки плагина."""

        main_window = self.iface.mainWindow()
        stale = main_window.findChild(QToolBar, "ZGeoGsToolbar")
        if stale is not None and stale is not self.toolbar:
            main_window.removeToolBar(stale)
            stale.deleteLater()

    def _ensure_toolbar_visible(self) -> None:
        if self.toolbar is None:
            return
        try:
            if self.toolbar.parentWidget() is None:
                self._add_toolbar()
            self.toolbar.show()
        except RuntimeError:
            pass

    # ----------------------------------------------------- status indicator

    def _add_status_indicator(self) -> None:
        self.status_indicator = StatusIndicator()
        status_bar = self._get_status_bar()
        if status_bar is None:
            self.status_indicator = None
            return

        self._status_bar = status_bar
        anchor = getattr(
            getattr(QgsStatusBar, "Anchor", QgsStatusBar),
            "AnchorLeft",
            0,
        )
        try:
            status_bar.addPermanentWidget(
                self.status_indicator, 0, anchor
            )
        except TypeError:
            try:
                status_bar.addPermanentWidget(self.status_indicator, 0)
            except AttributeError:
                status_bar.addWidget(self.status_indicator, 0)

    def _remove_status_indicator(self) -> None:
        if self._status_bar is not None and self.status_indicator is not None:
            try:
                self._status_bar.removeWidget(self.status_indicator)
            except (TypeError, RuntimeError, AttributeError):
                pass
        if self.status_indicator is not None:
            try:
                self.status_indicator.deleteLater()
            except RuntimeError:
                pass
            self.status_indicator = None
        self._status_bar = None

    def _get_status_bar(self):
        getter = getattr(self.iface, "statusBarIface", None)
        if callable(getter):
            try:
                status_bar = getter()
            except (TypeError, RuntimeError):
                status_bar = None
            if status_bar is not None:
                return status_bar
        main_window = self.iface.mainWindow()
        if main_window is not None:
            return main_window.statusBar()
        return None

    def _on_connection_changed(self, connected: bool, server: str) -> None:
        if self.status_indicator is not None:
            self.status_indicator.set_state(connected, server)

    # --------------------------------------------------------------- panel

    def _toggle_panel(self, checked: bool) -> None:
        if checked:
            self._show_panel()
        elif self.panel is not None:
            self.panel.hide()

    def _show_panel(self) -> None:
        if self.panel is None:
            self.panel = ZGeoGsPanel(
                self.iface, self.iface.mainWindow()
            )
            self.panel.connection_changed.connect(
                self._on_connection_changed
            )
            self.panel.visibilityChanged.connect(
                self._on_panel_visibility_changed
            )
            self.panel.destroyed.connect(self._on_panel_destroyed)
            self.iface.mainWindow().addDockWidget(
                Qt.DockWidgetArea.RightDockWidgetArea, self.panel
            )
            self.panel.setFloating(False)
            self._on_connection_changed(False, "")

        if self.panel.isMinimized():
            self.panel.showNormal()
        self.panel.show()
        self.panel.raise_()
        self.panel.activateWindow()

        if self.action is not None:
            self.action.setChecked(True)

    def _on_panel_visibility_changed(self, visible: bool) -> None:
        if self.action is not None and self.action.isChecked() != visible:
            self.action.setChecked(visible)

    def _on_panel_destroyed(self, _object=None) -> None:
        self.panel = None
        if self.action is not None:
            self.action.setChecked(False)
        self._on_connection_changed(False, "")
