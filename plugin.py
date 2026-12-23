"""Регистрация ZGeo-GS в интерфейсе QGIS."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from qgis.gui import QgsStatusBar
from qgis.PyQt.QtCore import QSettings, QTimer, Qt
from qgis.PyQt.QtGui import QIcon

try:
    from qgis.PyQt.QtWidgets import QAction, QToolBar
except ImportError:  # Qt 6 / PyQt 6
    from qgis.PyQt.QtGui import QAction
    from qgis.PyQt.QtWidgets import QToolBar

from .i18n import (
    DEFAULT_LANGUAGE,
    normalize_language,
    set_language,
    tr_text,
)
from .panel import ZGeoGsPanel, SETTINGS_LANGUAGE
from .status_indicator import StatusIndicator

PLUGIN_DIR = Path(__file__).resolve().parent
MENU_NAME = "&ZGeo-GS"
TOOLBAR_NAME = "ZGeo-GS"


class ZGeoGsPlugin:
    """QGIS-плагин ZGeo-GS."""

    def __init__(self, iface) -> None:
        self.iface = iface
        self.action: Optional[QAction] = None
        self.toolbar: Optional[QToolBar] = None
        self.panel: Optional[ZGeoGsPanel] = None
        self.status_indicator: Optional[StatusIndicator] = None
        self._status_bar = None

    def initGui(self) -> None:
        set_language(
            normalize_language(
                QSettings().value(SETTINGS_LANGUAGE, DEFAULT_LANGUAGE)
            )
        )
        icon = QIcon(str(PLUGIN_DIR / "icon.svg"))

        self._remove_stale_toolbar()

        self.action = QAction(icon, "ZGeo-GS", self.iface.mainWindow())
        self.action.setObjectName("ZGeoGsAction")
        self.action.setCheckable(True)
        self.action.triggered.connect(self._toggle_panel)
        self._apply_action_language()

        self.toolbar = QToolBar(TOOLBAR_NAME, self.iface.mainWindow())
        self.toolbar.setObjectName("ZGeoGsToolbar")
        self.toolbar.addAction(self.action)
        self._add_toolbar()

        self.iface.addPluginToMenu(MENU_NAME, self.action)
        add_toolbar_icon = getattr(self.iface, "addToolBarIcon", None)
        if callable(add_toolbar_icon):
            add_toolbar_icon(self.action)

        self._add_status_indicator()

        QTimer.singleShot(0, self._ensure_toolbar_visible)
        QTimer.singleShot(750, self._ensure_toolbar_visible)
        QTimer.singleShot(2500, self._ensure_toolbar_visible)

    def unload(self) -> None:
        if self.panel is not None:
            for signal, slot in (
                (self.panel.connection_changed, self._on_connection_changed),
                (self.panel.language_changed, self._on_language_changed),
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

    def _apply_action_language(self) -> None:
        if self.action is None:
            return
        self.action.setText(tr_text("ZGeo-GS"))
        self.action.setToolTip(
            tr_text("ZGeo-GS — подключение к GeoServer по REST API")
        )
        self.action.setStatusTip(tr_text("Открыть панель ZGeo-GS"))

    def _on_language_changed(self, language: str) -> None:
        set_language(language)
        self._apply_action_language()
        if self.status_indicator is not None:
            self.status_indicator.retranslate()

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
            self.panel.language_changed.connect(
                self._on_language_changed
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
