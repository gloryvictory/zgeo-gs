"""Панель ZGeo-GS: соединение с GeoServer и информация REST API."""

from __future__ import annotations

from html import escape
from typing import List, Optional

from qgis.core import QgsApplication, QgsMessageLog, QgsTask

try:
    from qgis.core import Qgis

    _WARNING_LEVEL = Qgis.MessageLevel.Warning
except AttributeError:  # QGIS 3.x
    from qgis.core import Qgis

    _WARNING_LEVEL = Qgis.Warning

from qgis.PyQt.QtCore import QSettings, Qt, pyqtSignal
from qgis.PyQt.QtGui import QPalette
from qgis.PyQt.QtWidgets import (
    QApplication,
    QDockWidget,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .geoserver_client import (
    DEFAULT_LOGIN,
    DEFAULT_PASSWORD,
    DEFAULT_SERVER,
    GeoServerClient,
    GeoServerError,
    GeoServerInfo,
    GwcCatalog,
    LayerCatalog,
    LayerGroupCatalog,
    LayerInfo,
    ResourceCatalog,
    StoreCatalog,
    StyleCatalog,
    WorkspaceCatalog,
)
from .fonts_tab import FontsTab
from .gwc_tab import GwcTab
from .i18n import (
    DEFAULT_LANGUAGE,
    get_language,
    normalize_language,
    set_language,
    toggle_language,
    tr_format,
    tr_text,
)
from .layer_add import (
    KIND_LABELS,
    LayerAddError,
    add_layer_to_project,
)
from .layer_groups_tab import LayerGroupsTab
from .layers_tab import LayersTab
from .resources_tab import ResourcesTab
from .stores_tab import StoresTab
from .styles_tab import StylesTab
from .ui_i18n import mark_dynamic, translate_widget_tree
from .version import read_plugin_version
from .workspaces_tab import WorkspacesTab

CONNECTED_COLOR = "#2e9e44"
ERROR_COLOR = "#d9534f"
WARNING_COLOR = "#b8860b"
MUTED_COLOR = "#888888"

SETTINGS_SERVER = "zgeogs/server"
SETTINGS_LOGIN = "zgeogs/login"
SETTINGS_LANGUAGE = "zgeogs/language"


class InfoTask(QgsTask):
    """Фоновый запрос информации из REST API GeoServer."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: запрос к GeoServer"))
        self.client = client
        self.info: Optional[GeoServerInfo] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.info = self.client.fetch_info()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class LayersTask(QgsTask):
    """Фоновая загрузка слоёв и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка слоёв"))
        self.client = client
        self.catalog: Optional[LayerCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_layers()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class FontsTask(QgsTask):
    """Фоновая загрузка списка шрифтов GeoServer."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка шрифтов"))
        self.client = client
        self.fonts: Optional[List[str]] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.fonts = self.client.fetch_fonts()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class StylesTask(QgsTask):
    """Фоновая загрузка стилей GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка стилей"))
        self.client = client
        self.catalog: Optional[StyleCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_styles()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class WorkspacesTask(QgsTask):
    """Фоновая загрузка рабочих областей GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка рабочих областей"))
        self.client = client
        self.catalog: Optional[WorkspaceCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_workspaces()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class StoresTask(QgsTask):
    """Фоновая загрузка хранилищ GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка хранилищ"))
        self.client = client
        self.catalog: Optional[StoreCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_stores()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class LayerGroupsTask(QgsTask):
    """Фоновая загрузка групп слоёв GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка групп слоёв"))
        self.client = client
        self.catalog: Optional[LayerGroupCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_layer_groups()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class ResourcesTask(QgsTask):
    """Фоновая загрузка ресурсов GeoServer (типов объектов и покрытий)."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка ресурсов"))
        self.client = client
        self.catalog: Optional[ResourceCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_resources()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class GwcCacheTask(QgsTask):
    """Фоновая загрузка слоёв, gridsets и квоты GeoWebCache."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка кэша GWC"))
        self.client = client
        self.catalog: Optional[GwcCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_gwc_cache()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class ZGeoGsPanel(QDockWidget):
    """Док-панель с вкладками GeoServer и переключением языка En/Ru."""

    connection_changed = pyqtSignal(bool, str)
    language_changed = pyqtSignal(str)

    def __init__(self, iface, parent=None) -> None:
        version = read_plugin_version()
        title = "ZGeo-GS — GeoServer"
        if version:
            title = "ZGeo-GS — GeoServer {}".format(version)
        super().__init__(title, parent)
        self.iface = iface
        self._settings = QSettings()
        set_language(
            normalize_language(
                self._settings.value(SETTINGS_LANGUAGE, DEFAULT_LANGUAGE)
            )
        )
        self._client: Optional[GeoServerClient] = None
        self._info: Optional[GeoServerInfo] = None
        self._task: Optional[InfoTask] = None
        self._layers_task: Optional[LayersTask] = None
        self._fonts_task: Optional[FontsTask] = None
        self._styles_task: Optional[StylesTask] = None
        self._workspaces_task: Optional[WorkspacesTask] = None
        self._stores_task: Optional[StoresTask] = None
        self._layer_groups_task: Optional[LayerGroupsTask] = None
        self._resources_task: Optional[ResourcesTask] = None
        self._gwc_task: Optional[GwcCacheTask] = None
        self._pending_client: Optional[GeoServerClient] = None
        self._pending_mode = ""
        self._busy = False
        self._connected = False
        self._layers_loaded = False
        self._fonts_loaded = False
        self._styles_loaded = False
        self._workspaces_loaded = False
        self._stores_loaded = False
        self._layer_groups_loaded = False
        self._resources_loaded = False
        self._gwc_loaded = False
        self._connection_message = ""
        self._connection_color = ""
        self._info_message = ""
        self._info_color = ""

        self.setObjectName("ZGeoGsPanel")
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea
            | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.setMinimumWidth(420)
        self.resize(480, 640)

        self._build_ui()
        self._restore_settings()
        self._update_connection_ui()
        self._set_connection_message("Не подключено", ERROR_COLOR)
        self._render_info(None)

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        container = QWidget(self)
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(6, 6, 6, 0)
        top.addStretch(1)
        self.language_button = QPushButton("En", container)
        self.language_button.setToolTip("Переключить язык интерфейса")
        self.language_button.clicked.connect(self._on_language_toggled)
        top.addWidget(self.language_button)
        container_layout.addLayout(top)

        self._tabs = QTabWidget(container)
        self._tabs.addTab(self._build_connection_tab(), "Соединение")
        self._tabs.addTab(self._build_info_tab(), "Информация")
        self.layers_tab = LayersTab(self)
        self.layers_tab.refresh_requested.connect(
            self._on_layers_refresh_clicked
        )
        self.layers_tab.add_layer_requested.connect(
            self._on_add_layer_requested
        )
        self._tabs.addTab(self.layers_tab, "Слои")
        self.fonts_tab = FontsTab(self)
        self.fonts_tab.refresh_requested.connect(
            self._on_fonts_refresh_clicked
        )
        self._tabs.addTab(self.fonts_tab, "Шрифты")
        self.styles_tab = StylesTab(self)
        self.styles_tab.refresh_requested.connect(
            self._on_styles_refresh_clicked
        )
        self._tabs.addTab(self.styles_tab, "Стили")
        self.workspaces_tab = WorkspacesTab(self)
        self.workspaces_tab.refresh_requested.connect(
            self._on_workspaces_refresh_clicked
        )
        self._tabs.addTab(self.workspaces_tab, "Рабочие Области")
        self.stores_tab = StoresTab(self)
        self.stores_tab.refresh_requested.connect(
            self._on_stores_refresh_clicked
        )
        self._tabs.addTab(self.stores_tab, "Хранилища")
        self.layer_groups_tab = LayerGroupsTab(self)
        self.layer_groups_tab.refresh_requested.connect(
            self._on_layer_groups_refresh_clicked
        )
        self._tabs.addTab(self.layer_groups_tab, "Группы слоёв")
        self.resources_tab = ResourcesTab(self)
        self.resources_tab.refresh_requested.connect(
            self._on_resources_refresh_clicked
        )
        self._tabs.addTab(self.resources_tab, "Ресурсы")
        self.gwc_tab = GwcTab(self)
        self.gwc_tab.refresh_requested.connect(
            self._on_gwc_refresh_clicked
        )
        self._tabs.addTab(self.gwc_tab, "Кэш GWC")
        self._tabs.currentChanged.connect(self._on_tab_changed)
        container_layout.addWidget(self._tabs, 1)
        self.setWidget(container)

        translate_widget_tree(self)
        self._update_language_button()
        self._apply_tab_titles()

    def _build_connection_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        group = QGroupBox("Параметры соединения", page)
        form = QFormLayout(group)
        form.setContentsMargins(12, 16, 12, 12)
        form.setSpacing(8)
        form.setLabelAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )

        self.server_edit = QLineEdit(group)
        self.server_edit.setPlaceholderText(DEFAULT_SERVER)
        self.server_edit.setClearButtonEnabled(True)
        self.server_edit.setToolTip(
            "Полный адрес GeoServer, включая контекст. "
            "Например: http://localhost:8080/geoserver"
        )
        form.addRow("Имя сервера:", self.server_edit)

        self.login_edit = QLineEdit(group)
        self.login_edit.setPlaceholderText(DEFAULT_LOGIN)
        self.login_edit.setClearButtonEnabled(True)
        self.login_edit.setToolTip("Пользователь GeoServer")
        form.addRow("Логин:", self.login_edit)

        self.password_edit = QLineEdit(group)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText(DEFAULT_PASSWORD)
        self.password_edit.setToolTip(
            "Пароль пользователя GeoServer. В настройках QGIS не сохраняется."
        )
        form.addRow("Пароль:", self.password_edit)

        for field in (
            self.server_edit,
            self.login_edit,
            self.password_edit,
        ):
            field.returnPressed.connect(self._on_connect_clicked)

        layout.addWidget(group)

        self.connect_button = QPushButton("Соединить", page)
        self.connect_button.setMinimumHeight(34)
        self.connect_button.clicked.connect(self._on_connect_clicked)
        layout.addWidget(self.connect_button)

        self.connection_status = QLabel(page)
        self.connection_status.setWordWrap(True)
        self.connection_status.setTextFormat(Qt.TextFormat.RichText)
        self.connection_status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        mark_dynamic(self.connection_status)
        layout.addWidget(self.connection_status)

        hint = QLabel(
            "Запросы идут к REST API: <адрес сервера>/rest. "
            "Для GeoServer по умолчанию это "
            "http://localhost:8080/geoserver.",
            page,
        )
        hint.setWordWrap(True)
        hint.setTextFormat(Qt.TextFormat.PlainText)
        hint.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        layout.addWidget(hint)

        layout.addStretch(1)
        return page

    def _build_info_tab(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Информация о сервере", page)
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        header.addWidget(title)
        header.addStretch(1)

        self.refresh_button = QPushButton("Обновить", page)
        self.refresh_button.setToolTip(
            "Повторить REST-запросы к GeoServer"
        )
        self.refresh_button.clicked.connect(self._on_refresh_clicked)
        header.addWidget(self.refresh_button)
        layout.addLayout(header)

        self.info_status = QLabel(page)
        self.info_status.setWordWrap(True)
        self.info_status.setTextFormat(Qt.TextFormat.RichText)
        self.info_status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        mark_dynamic(self.info_status)
        layout.addWidget(self.info_status)

        self.info_view = QTextBrowser(page)
        self.info_view.setOpenExternalLinks(True)
        self.info_view.setReadOnly(True)
        layout.addWidget(self.info_view, 1)

        return page

    # ---------------------------------------------------- язык интерфейса

    def _apply_tab_titles(self) -> None:
        titles = (
            "Соединение",
            "Информация",
            "Слои",
            "Шрифты",
            "Стили",
            "Рабочие Области",
            "Хранилища",
            "Группы слоёв",
            "Ресурсы",
            "Кэш GWC",
        )
        for index, title in enumerate(titles):
            if index < self._tabs.count():
                self._tabs.setTabText(index, tr_text(title))

    def _update_language_button(self) -> None:
        is_english = get_language() == "en"
        self.language_button.setText("Ru" if is_english else "En")
        if is_english:
            tooltip = "Текущий язык: English. Нажмите для русского."
        else:
            tooltip = "Текущий язык: Русский. Нажмите для English."
        self.language_button.setToolTip(tr_text(tooltip))

    def _on_language_toggled(self) -> None:
        language = toggle_language()
        self._settings.setValue(SETTINGS_LANGUAGE, language)
        self.retranslate_ui()
        self.language_changed.emit(language)

    def retranslate_ui(self) -> None:
        """Перевести всю панель и все вкладки без перезагрузки плагина."""

        translate_widget_tree(self)
        self._apply_tab_titles()
        self._update_language_button()
        self._update_connection_ui()
        self._render_connection_message()
        self._render_info_message()
        self._render_info(self._info)
        for widget in (
            self.layers_tab,
            self.fonts_tab,
            self.styles_tab,
            self.workspaces_tab,
            self.stores_tab,
            self.layer_groups_tab,
            self.resources_tab,
            self.gwc_tab,
        ):
            retranslate = getattr(widget, "retranslate_ui", None)
            if callable(retranslate):
                retranslate()

    # ------------------------------------------------------------ settings

    def _restore_settings(self) -> None:
        server = self._settings.value(SETTINGS_SERVER, DEFAULT_SERVER)
        login = self._settings.value(SETTINGS_LOGIN, DEFAULT_LOGIN)
        self.server_edit.setText(str(server or DEFAULT_SERVER))
        self.login_edit.setText(str(login or DEFAULT_LOGIN))
        self.password_edit.setText(DEFAULT_PASSWORD)

    def _save_settings(self) -> None:
        server = (
            self._client.server_url
            if self._client is not None
            else self.server_edit.text().strip()
        )
        self._settings.setValue(SETTINGS_SERVER, server)
        self._settings.setValue(
            SETTINGS_LOGIN, self.login_edit.text().strip()
        )

    # ------------------------------------------------------------- actions

    def _on_connect_clicked(self) -> None:
        if self._busy:
            return
        if self._connected:
            self._disconnect()
            return

        try:
            client = GeoServerClient(
                self.server_edit.text(),
                self.login_edit.text(),
                self.password_edit.text(),
            )
        except ValueError as error:
            self._set_connection_message(str(error), ERROR_COLOR)
            QMessageBox.warning(self, "ZGeo-GS", tr_text(str(error)))
            return

        self._pending_mode = "connect"
        self._start_task(client)

    def _on_refresh_clicked(self) -> None:
        if self._busy or not self._connected or self._client is None:
            return
        self._pending_mode = "refresh"
        self._start_task(self._client)

    def _disconnect(self) -> None:
        if self._busy:
            return
        self._client = None
        self._connected = False
        self._info = None
        self._pending_mode = ""
        self._pending_client = None
        self._stop_layers_task()
        self._layers_loaded = False
        self.layers_tab.clear()
        self._stop_fonts_task()
        self._fonts_loaded = False
        self.fonts_tab.clear()
        self._stop_styles_task()
        self._styles_loaded = False
        self.styles_tab.set_client(None)
        self.styles_tab.clear()
        self._stop_workspaces_task()
        self._workspaces_loaded = False
        self.workspaces_tab.clear()
        self._stop_stores_task()
        self._stores_loaded = False
        self.stores_tab.clear()
        self._stop_layer_groups_task()
        self._layer_groups_loaded = False
        self.layer_groups_tab.clear()
        self._stop_resources_task()
        self._resources_loaded = False
        self.resources_tab.clear()
        self._stop_gwc_task()
        self._gwc_loaded = False
        self.gwc_tab.set_client(None)
        self.gwc_tab.clear()
        self._update_connection_ui()
        self._set_connection_message("Не подключено", ERROR_COLOR)
        self._set_info_message("")
        self._render_info(None)
        self.connection_changed.emit(False, "")

    # ---------------------------------------------------------------- task

    def _start_task(self, client: GeoServerClient) -> None:
        self._pending_client = client
        self._set_busy(True)

        if self._pending_mode == "connect":
            self._set_connection_message(
                "Подключение к {}…".format(client.server_url)
            )
            self._set_info_message("Ожидание ответа сервера…")
        else:
            self._set_info_message("Обновление информации…")

        task = InfoTask(client)
        task.taskCompleted.connect(self._on_task_completed)
        task.taskTerminated.connect(self._on_task_terminated)
        self._task = task

        manager = QgsApplication.taskManager()
        if manager is None:
            self._task = None
            mode = self._pending_mode
            self._pending_mode = ""
            self._pending_client = None
            self._handle_task_error(
                "Менеджер задач QGIS недоступен.", mode
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._task = None
            mode = self._pending_mode
            self._pending_mode = ""
            self._pending_client = None
            self._handle_task_error(
                "Не удалось запустить запрос: {}".format(error), mode
            )

    def _on_task_completed(self) -> None:
        task = self._task
        self._task = None
        client = self._pending_client
        mode = self._pending_mode
        self._pending_client = None
        self._pending_mode = ""

        if task is None or task.info is None:
            self._handle_task_error(
                "Сервер не вернул информацию.", mode
            )
            return

        if mode == "connect" and client is not None:
            self._client = client
            self.styles_tab.set_client(client)
            self.gwc_tab.set_client(client)
            self._connected = True
            self._info = task.info
            self._save_settings()
            self._set_busy(False)
            self._set_connection_message(
                "Подключено: " + client.server_url, CONNECTED_COLOR
            )
            self.connection_changed.emit(True, client.server_url)
            self._render_info(task.info)
            self._set_info_message(
                "Информация получена: " + self._format_time(task.info)
            )
            self._tabs.setCurrentIndex(1)
            self._start_layers_load()
            self._start_fonts_load()
            self._start_styles_load()
            self._start_workspaces_load()
            self._start_stores_load()
            self._start_layer_groups_load()
            self._start_resources_load()
            self._start_gwc_load()
            return

        self._info = task.info
        self._render_info(task.info)
        self._set_busy(False)
        self._set_info_message(
            "Информация обновлена: " + self._format_time(task.info)
        )

    def _on_task_terminated(self) -> None:
        task = self._task
        self._task = None
        mode = self._pending_mode
        self._pending_client = None
        self._pending_mode = ""

        message = (
            task.error
            if task is not None and task.error
            else "Запрос к GeoServer прерван."
        )
        self._handle_task_error(message, mode)

    def _handle_task_error(self, message: str, mode: str) -> None:
        self._log_warning(message)

        if mode == "connect":
            self._connected = False
            self._client = None

        self._set_busy(False)

        if mode == "connect":
            self._set_connection_message(message, ERROR_COLOR)
            self.connection_changed.emit(False, "")
            QMessageBox.warning(
                self, "ZGeo-GS — ошибка подключения", tr_text(message)
            )
        else:
            self._set_info_message(
                "Не удалось обновить информацию: " + message, ERROR_COLOR
            )

    # ------------------------------------------------------------- layers

    def _on_tab_changed(self, index: int) -> None:
        if (
            index == 2
            and self._connected
            and not self._layers_loaded
            and self._layers_task is None
        ):
            self._start_layers_load()
        if (
            index == 3
            and self._connected
            and not self._fonts_loaded
            and self._fonts_task is None
        ):
            self._start_fonts_load()
        if (
            index == 4
            and self._connected
            and not self._styles_loaded
            and self._styles_task is None
        ):
            self._start_styles_load()
        if (
            index == 5
            and self._connected
            and not self._workspaces_loaded
            and self._workspaces_task is None
        ):
            self._start_workspaces_load()
        if (
            index == 6
            and self._connected
            and not self._stores_loaded
            and self._stores_task is None
        ):
            self._start_stores_load()
        if (
            index == 7
            and self._connected
            and not self._layer_groups_loaded
            and self._layer_groups_task is None
        ):
            self._start_layer_groups_load()
        if (
            index == 8
            and self._connected
            and not self._resources_loaded
            and self._resources_task is None
        ):
            self._start_resources_load()
        if (
            index == 9
            and self._connected
            and not self._gwc_loaded
            and self._gwc_task is None
        ):
            self._start_gwc_load()

    def _on_layers_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._layers_task is not None:
            return
        self._start_layers_load()

    def _on_add_layer_requested(self, layer: LayerInfo, kind: str) -> None:
        if not isinstance(layer, LayerInfo):
            return
        if not self._connected or self._client is None:
            QMessageBox.warning(
                self,
                tr_text("ZGeo-GS — добавление слоя"),
                tr_text(
                    "Сначала подключитесь к GeoServer на вкладке «Соединение»."
                ),
            )
            return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        error_text = ""
        added_name = ""
        try:
            added_name = add_layer_to_project(
                self._client, layer, kind, self.iface
            )
        except LayerAddError as error:
            error_text = str(error)
        except Exception as error:  # noqa: BLE001 - не роняем панель
            error_text = "Непредвиденная ошибка: {}".format(error)
        finally:
            QApplication.restoreOverrideCursor()

        if error_text:
            self._log_warning(error_text)
            self.layers_tab.set_message(
                "не удалось добавить {}: {}".format(layer.name, error_text),
                ERROR_COLOR,
            )
            QMessageBox.warning(
                self, tr_text("ZGeo-GS — добавление слоя"), tr_text(error_text)
            )
            return

        label = KIND_LABELS.get(kind, kind.upper())
        self.layers_tab.set_message(
            "добавлен {}: {}".format(label, added_name), CONNECTED_COLOR
        )

    def _start_layers_load(self) -> None:
        client = self._client
        if client is None or not self._connected:
            return

        task = LayersTask(client)
        task.taskCompleted.connect(
            lambda: self._on_layers_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_layers_terminated(task)
        )
        self._layers_task = task
        self.layers_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_layers_task()
            self.layers_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_layers_task()
            self.layers_tab.set_message(
                "Не удалось запустить запрос слоёв: {}".format(error),
                ERROR_COLOR,
            )

    def _on_layers_completed(
        self, task: LayersTask, client: GeoServerClient
    ) -> None:
        if self._layers_task is not task:
            return
        self._finish_layers_task()

        if not self._connected or self._client is not client:
            return

        catalog = task.catalog
        if catalog is None:
            self.layers_tab.set_message(
                "Сервер не вернул список слоёв.", ERROR_COLOR
            )
            return

        self.layers_tab.set_layers(catalog.layers)
        self._layers_loaded = True
        messages = list(catalog.warnings)
        if not catalog.layers:
            messages.insert(0, "Слои не найдены.")
        if messages:
            color = ERROR_COLOR if not catalog.layers else WARNING_COLOR
            self.layers_tab.set_message("\n".join(messages), color)

    def _on_layers_terminated(self, task: LayersTask) -> None:
        if self._layers_task is not task:
            return
        self._finish_layers_task()

        message = task.error or "Запрос списка слоёв прерван."
        self._log_warning(message)
        if self._connected:
            self.layers_tab.set_message(message, ERROR_COLOR)

    def _finish_layers_task(self) -> None:
        self._layers_task = None
        self.layers_tab.set_loading(False)

    def _stop_layers_task(self) -> None:
        task = self._layers_task
        self._layers_task = None
        self.layers_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # -------------------------------------------------------------- fonts

    def _on_fonts_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._fonts_task is not None:
            return
        self._start_fonts_load()

    def _start_fonts_load(self) -> None:
        client = self._client
        if client is None or not self._connected or self._fonts_task is not None:
            return

        task = FontsTask(client)
        task.taskCompleted.connect(
            lambda: self._on_fonts_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_fonts_terminated(task)
        )
        self._fonts_task = task
        self.fonts_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_fonts_task()
            self.fonts_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_fonts_task()
            self.fonts_tab.set_message(
                "Не удалось запустить запрос шрифтов: {}".format(error),
                ERROR_COLOR,
            )

    def _on_fonts_completed(
        self, task: FontsTask, client: GeoServerClient
    ) -> None:
        if self._fonts_task is not task:
            return
        self._finish_fonts_task()

        if not self._connected or self._client is not client:
            return

        fonts = task.fonts
        if fonts is None:
            self.fonts_tab.set_message(
                "Сервер не вернул список шрифтов.", ERROR_COLOR
            )
            return

        self.fonts_tab.set_fonts(fonts)
        self._fonts_loaded = True
        if not fonts:
            self.fonts_tab.set_message("Шрифты не найдены.", WARNING_COLOR)

    def _on_fonts_terminated(self, task: FontsTask) -> None:
        if self._fonts_task is not task:
            return
        self._finish_fonts_task()

        message = task.error or "Запрос списка шрифтов прерван."
        self._log_warning(message)
        if self._connected:
            self.fonts_tab.set_message(message, ERROR_COLOR)

    def _finish_fonts_task(self) -> None:
        self._fonts_task = None
        self.fonts_tab.set_loading(False)

    def _stop_fonts_task(self) -> None:
        task = self._fonts_task
        self._fonts_task = None
        self.fonts_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # ------------------------------------------------------------- styles

    def _on_styles_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._styles_task is not None:
            return
        self._start_styles_load()

    def _start_styles_load(self) -> None:
        client = self._client
        if client is None or not self._connected or self._styles_task is not None:
            return

        task = StylesTask(client)
        task.taskCompleted.connect(
            lambda: self._on_styles_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_styles_terminated(task)
        )
        self._styles_task = task
        self.styles_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_styles_task()
            self.styles_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_styles_task()
            self.styles_tab.set_message(
                "Не удалось запустить запрос стилей: {}".format(error),
                ERROR_COLOR,
            )

    def _on_styles_completed(
        self, task: StylesTask, client: GeoServerClient
    ) -> None:
        if self._styles_task is not task:
            return
        self._finish_styles_task()

        if not self._connected or self._client is not client:
            return

        catalog = task.catalog
        if catalog is None:
            self.styles_tab.set_message(
                "Сервер не вернул список стилей.", ERROR_COLOR
            )
            return

        self.styles_tab.set_styles(catalog.styles)
        self._styles_loaded = True
        messages = list(catalog.warnings)
        if not catalog.styles:
            messages.insert(0, "Стили не найдены.")
        if messages:
            color = ERROR_COLOR if not catalog.styles else WARNING_COLOR
            self.styles_tab.set_message("\n".join(messages), color)

    def _on_styles_terminated(self, task: StylesTask) -> None:
        if self._styles_task is not task:
            return
        self._finish_styles_task()

        message = task.error or "Запрос списка стилей прерван."
        self._log_warning(message)
        if self._connected:
            self.styles_tab.set_message(message, ERROR_COLOR)

    def _finish_styles_task(self) -> None:
        self._styles_task = None
        self.styles_tab.set_loading(False)

    def _stop_styles_task(self) -> None:
        task = self._styles_task
        self._styles_task = None
        self.styles_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # --------------------------------------------------------- workspaces

    def _on_workspaces_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._workspaces_task is not None:
            return
        self._start_workspaces_load()

    def _start_workspaces_load(self) -> None:
        client = self._client
        if (
            client is None
            or not self._connected
            or self._workspaces_task is not None
        ):
            return

        task = WorkspacesTask(client)
        task.taskCompleted.connect(
            lambda: self._on_workspaces_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_workspaces_terminated(task)
        )
        self._workspaces_task = task
        self.workspaces_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_workspaces_task()
            self.workspaces_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_workspaces_task()
            self.workspaces_tab.set_message(
                "Не удалось запустить запрос рабочих областей: {}".format(
                    error
                ),
                ERROR_COLOR,
            )

    def _on_workspaces_completed(
        self, task: WorkspacesTask, client: GeoServerClient
    ) -> None:
        if self._workspaces_task is not task:
            return
        self._finish_workspaces_task()

        if not self._connected or self._client is not client:
            return

        catalog = task.catalog
        if catalog is None:
            self.workspaces_tab.set_message(
                "Сервер не вернул список рабочих областей.", ERROR_COLOR
            )
            return

        self.workspaces_tab.set_workspaces(catalog.workspaces)
        self._workspaces_loaded = True
        messages = list(catalog.warnings)
        if not catalog.workspaces:
            messages.insert(0, "Рабочие области не найдены.")
        if messages:
            color = ERROR_COLOR if not catalog.workspaces else WARNING_COLOR
            self.workspaces_tab.set_message("\n".join(messages), color)

    def _on_workspaces_terminated(self, task: WorkspacesTask) -> None:
        if self._workspaces_task is not task:
            return
        self._finish_workspaces_task()

        message = task.error or "Запрос списка рабочих областей прерван."
        self._log_warning(message)
        if self._connected:
            self.workspaces_tab.set_message(message, ERROR_COLOR)

    def _finish_workspaces_task(self) -> None:
        self._workspaces_task = None
        self.workspaces_tab.set_loading(False)

    def _stop_workspaces_task(self) -> None:
        task = self._workspaces_task
        self._workspaces_task = None
        self.workspaces_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # --------------------------------------------------------------- stores

    def _on_stores_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._stores_task is not None:
            return
        self._start_stores_load()

    def _start_stores_load(self) -> None:
        client = self._client
        if (
            client is None
            or not self._connected
            or self._stores_task is not None
        ):
            return

        task = StoresTask(client)
        task.taskCompleted.connect(
            lambda: self._on_stores_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_stores_terminated(task)
        )
        self._stores_task = task
        self.stores_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_stores_task()
            self.stores_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_stores_task()
            self.stores_tab.set_message(
                "Не удалось запустить запрос хранилищ: {}".format(error),
                ERROR_COLOR,
            )

    def _on_stores_completed(
        self, task: StoresTask, client: GeoServerClient
    ) -> None:
        if self._stores_task is not task:
            return
        self._finish_stores_task()

        if not self._connected or self._client is not client:
            return

        catalog = task.catalog
        if catalog is None:
            self.stores_tab.set_message(
                "Сервер не вернул список хранилищ.", ERROR_COLOR
            )
            return

        self.stores_tab.set_stores(catalog.stores)
        self._stores_loaded = True
        messages = list(catalog.warnings)
        if not catalog.stores:
            messages.insert(0, "Хранилища не найдены.")
        if messages:
            color = ERROR_COLOR if not catalog.stores else WARNING_COLOR
            self.stores_tab.set_message("\n".join(messages), color)

    def _on_stores_terminated(self, task: StoresTask) -> None:
        if self._stores_task is not task:
            return
        self._finish_stores_task()

        message = task.error or "Запрос списка хранилищ прерван."
        self._log_warning(message)
        if self._connected:
            self.stores_tab.set_message(message, ERROR_COLOR)

    def _finish_stores_task(self) -> None:
        self._stores_task = None
        self.stores_tab.set_loading(False)

    def _stop_stores_task(self) -> None:
        task = self._stores_task
        self._stores_task = None
        self.stores_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # ------------------------------------------------------- layer groups

    def _on_layer_groups_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._layer_groups_task is not None:
            return
        self._start_layer_groups_load()

    def _start_layer_groups_load(self) -> None:
        client = self._client
        if (
            client is None
            or not self._connected
            or self._layer_groups_task is not None
        ):
            return

        task = LayerGroupsTask(client)
        task.taskCompleted.connect(
            lambda: self._on_layer_groups_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_layer_groups_terminated(task)
        )
        self._layer_groups_task = task
        self.layer_groups_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_layer_groups_task()
            self.layer_groups_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_layer_groups_task()
            self.layer_groups_tab.set_message(
                "Не удалось запустить запрос групп слоёв: {}".format(error),
                ERROR_COLOR,
            )

    def _on_layer_groups_completed(
        self, task: LayerGroupsTask, client: GeoServerClient
    ) -> None:
        if self._layer_groups_task is not task:
            return
        self._finish_layer_groups_task()

        if not self._connected or self._client is not client:
            return

        catalog = task.catalog
        if catalog is None:
            self.layer_groups_tab.set_message(
                "Сервер не вернул список групп слоёв.", ERROR_COLOR
            )
            return

        self.layer_groups_tab.set_layer_groups(catalog.groups)
        self._layer_groups_loaded = True
        messages = list(catalog.warnings)
        if not catalog.groups:
            messages.insert(0, "Группы слоёв не найдены.")
        if messages:
            color = ERROR_COLOR if not catalog.groups else WARNING_COLOR
            self.layer_groups_tab.set_message("\n".join(messages), color)

    def _on_layer_groups_terminated(self, task: LayerGroupsTask) -> None:
        if self._layer_groups_task is not task:
            return
        self._finish_layer_groups_task()

        message = task.error or "Запрос списка групп слоёв прерван."
        self._log_warning(message)
        if self._connected:
            self.layer_groups_tab.set_message(message, ERROR_COLOR)

    def _finish_layer_groups_task(self) -> None:
        self._layer_groups_task = None
        self.layer_groups_tab.set_loading(False)

    def _stop_layer_groups_task(self) -> None:
        task = self._layer_groups_task
        self._layer_groups_task = None
        self.layer_groups_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # ------------------------------------------------------------ resources

    def _on_resources_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._resources_task is not None:
            return
        self._start_resources_load()

    def _start_resources_load(self) -> None:
        client = self._client
        if (
            client is None
            or not self._connected
            or self._resources_task is not None
        ):
            return

        task = ResourcesTask(client)
        task.taskCompleted.connect(
            lambda: self._on_resources_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_resources_terminated(task)
        )
        self._resources_task = task
        self.resources_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_resources_task()
            self.resources_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_resources_task()
            self.resources_tab.set_message(
                "Не удалось запустить запрос ресурсов: {}".format(error),
                ERROR_COLOR,
            )

    def _on_resources_completed(
        self, task: ResourcesTask, client: GeoServerClient
    ) -> None:
        if self._resources_task is not task:
            return
        self._finish_resources_task()

        if not self._connected or self._client is not client:
            return

        catalog = task.catalog
        if catalog is None:
            self.resources_tab.set_message(
                "Сервер не вернул список ресурсов.", ERROR_COLOR
            )
            return

        self.resources_tab.set_resources(catalog.resources)
        self._resources_loaded = True
        messages = list(catalog.warnings)
        if not catalog.resources:
            messages.insert(0, "Ресурсы не найдены.")
        if messages:
            color = ERROR_COLOR if not catalog.resources else WARNING_COLOR
            self.resources_tab.set_message("\n".join(messages), color)

    def _on_resources_terminated(self, task: ResourcesTask) -> None:
        if self._resources_task is not task:
            return
        self._finish_resources_task()

        message = task.error or "Запрос списка ресурсов прерван."
        self._log_warning(message)
        if self._connected:
            self.resources_tab.set_message(message, ERROR_COLOR)

    def _finish_resources_task(self) -> None:
        self._resources_task = None
        self.resources_tab.set_loading(False)

    def _stop_resources_task(self) -> None:
        task = self._resources_task
        self._resources_task = None
        self.resources_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # ----------------------------------------------------------- кэш GWC

    def _on_gwc_refresh_clicked(self) -> None:
        if not self._connected or self._client is None:
            return
        if self._gwc_task is not None:
            return
        self._start_gwc_load()

    def _start_gwc_load(self) -> None:
        client = self._client
        if client is None or not self._connected or self._gwc_task is not None:
            return

        task = GwcCacheTask(client)
        task.taskCompleted.connect(
            lambda: self._on_gwc_completed(task, client)
        )
        task.taskTerminated.connect(
            lambda: self._on_gwc_terminated(task)
        )
        self._gwc_task = task
        self.gwc_tab.set_loading(True)

        manager = QgsApplication.taskManager()
        if manager is None:
            self._finish_gwc_task()
            self.gwc_tab.set_message(
                "Менеджер задач QGIS недоступен.", ERROR_COLOR
            )
            return
        try:
            manager.addTask(task)
        except (RuntimeError, TypeError) as error:
            self._finish_gwc_task()
            self.gwc_tab.set_message(
                "Не удалось запустить запрос кэша GWC: {}".format(error),
                ERROR_COLOR,
            )

    def _on_gwc_completed(
        self, task: GwcCacheTask, client: GeoServerClient
    ) -> None:
        if self._gwc_task is not task:
            return
        self._finish_gwc_task()

        if not self._connected or self._client is not client:
            return

        catalog = task.catalog
        if catalog is None:
            self.gwc_tab.set_message(
                "Сервер не вернул данные кэша GWC.", ERROR_COLOR
            )
            return

        self.gwc_tab.set_gwc(catalog)
        self._gwc_loaded = True
        messages = list(catalog.warnings)
        if not catalog.layers:
            messages.insert(0, "Слои не найдены.")
        if messages:
            color = ERROR_COLOR if not catalog.layers else WARNING_COLOR
            self.gwc_tab.set_message("\n".join(messages), color)

    def _on_gwc_terminated(self, task: GwcCacheTask) -> None:
        if self._gwc_task is not task:
            return
        self._finish_gwc_task()

        message = task.error or "Запрос кэша GWC прерван."
        self._log_warning(message)
        if self._connected:
            self.gwc_tab.set_message(message, ERROR_COLOR)

    def _finish_gwc_task(self) -> None:
        self._gwc_task = None
        self.gwc_tab.set_loading(False)

    def _stop_gwc_task(self) -> None:
        task = self._gwc_task
        self._gwc_task = None
        self.gwc_tab.set_loading(False)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass

    # ------------------------------------------------------------- state

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_connection_ui()

    def _update_connection_ui(self) -> None:
        connected = self._connected
        busy = self._busy
        fields_enabled = not connected and not busy

        self.server_edit.setEnabled(fields_enabled)
        self.login_edit.setEnabled(fields_enabled)
        self.password_edit.setEnabled(fields_enabled)
        self.connect_button.setEnabled(not busy)
        self.refresh_button.setEnabled(connected and not busy)

        if busy and not connected:
            text = tr_text("Соединение…")
        else:
            text = tr_text("Разъединить" if connected else "Соединить")
        self.connect_button.setText(text)

        if connected:
            self.connect_button.setToolTip(
                tr_text("Разорвать соединение с GeoServer")
            )
        else:
            self.connect_button.setToolTip(
                tr_text("Подключиться к GeoServer по REST API")
            )

    # ------------------------------------------------------------- render

    def _set_connection_message(
        self, text: str, color: Optional[str] = None
    ) -> None:
        self._connection_message = text or ""
        self._connection_color = color or ""
        self._render_connection_message()

    def _set_info_message(
        self, text: str, color: Optional[str] = None
    ) -> None:
        self._info_message = text or ""
        self._info_color = color or ""
        self._render_info_message()

    def _render_connection_message(self) -> None:
        self.connection_status.setText(
            self._format_message(
                tr_text(self._connection_message), self._connection_color
            )
        )

    def _render_info_message(self) -> None:
        self.info_status.setText(
            self._format_message(
                tr_text(self._info_message), self._info_color
            )
        )

    @staticmethod
    def _format_message(text: str, color: Optional[str] = None) -> str:
        if not text:
            return ""
        escaped = escape(text)
        if color:
            return "<span style='color:{}'>{}</span>".format(color, escaped)
        return escaped

    @staticmethod
    def _format_time(info: GeoServerInfo) -> str:
        return info.fetched_at.strftime("%d.%m.%Y %H:%M:%S")

    def _render_info(self, info: Optional[GeoServerInfo]) -> None:
        if info is None:
            self.info_view.setHtml(
                "<html><body style='font-family: sans-serif; font-size: 10pt;'>"
                "<p style='color:{}'>{}</p></body></html>".format(
                    MUTED_COLOR,
                    escape(
                        tr_text(
                            "Сначала подключитесь к серверу GeoServer "
                            "на вкладке «Соединение»."
                        )
                    ),
                )
            )
            return
        self.info_view.setHtml(self._info_html(info))

    def _info_html(self, info: GeoServerInfo) -> str:
        parts = [
            "<html><body style='font-family: sans-serif; font-size: 10pt;'>",
            "<h2 style='margin-top:0;'>GeoServer</h2>",
            "<table cellspacing='0' cellpadding='4' "
            "style='border-collapse: collapse;'>",
        ]

        rows = (
            (tr_text("Сервер"), info.server_url),
            (tr_text("Версия GeoServer"), info.version.get("Version", "")),
            (tr_text("Git-ревизия"), info.version.get("Git-Revision", "")),
            (tr_text("Сборка"), info.version.get("Build-Timestamp", "")),
            ("Java", info.version.get("Java-Version", "")),
            (
                tr_text("Операционная система"),
                info.version.get("Operating-System", ""),
            ),
            (tr_text("Обновлено"), self._format_time(info)),
        )
        for label, value in rows:
            if not value:
                continue
            parts.append(
                "<tr><td style='color:{}; padding-right:14px;'>{}</td>"
                "<td><b>{}</b></td></tr>".format(
                    MUTED_COLOR, escape(label), escape(value)
                )
            )
        parts.append("</table>")

        parts.append("<h3>{}</h3>".format(tr_text("Компоненты и состояние")))
        if info.status:
            if all(status == "—" for _, status in info.status):
                shown = [name for name, _ in info.status[:50]]
                parts.append(
                    "<p>{}</p>".format(
                        ", ".join(escape(name) for name in shown)
                    )
                )
                if len(info.status) > len(shown):
                    parts.append(
                        "<p style='color:{}'>{}</p>".format(
                            MUTED_COLOR,
                            escape(
                                tr_format(
                                    "… и ещё {}.",
                                    len(info.status) - len(shown),
                                )
                            ),
                        )
                    )
                parts.append(
                    "<p style='color:{}'>{}</p>".format(
                        MUTED_COLOR,
                        escape(
                            tr_text(
                                "Сервер вернул список компонентов "
                                "без детального статуса."
                            )
                        ),
                    )
                )
            else:
                parts.append(
                    "<table cellspacing='0' cellpadding='4' "
                    "style='border-collapse: collapse;'>"
                )
                for name, status in info.status:
                    normalized = status.strip().upper()
                    if normalized in (
                        "OK",
                        "AVAILABLE",
                        "RUNNING",
                        "READY",
                        "STARTED",
                    ):
                        color = CONNECTED_COLOR
                    elif normalized in (
                        "ERROR",
                        "FAILED",
                        "DOWN",
                        "UNAVAILABLE",
                        "STOPPED",
                    ):
                        color = ERROR_COLOR
                    else:
                        color = MUTED_COLOR
                    parts.append(
                        "<tr><td style='padding-right:14px;'>{}</td>"
                        "<td style='color:{}'><b>{}</b></td></tr>".format(
                            escape(name), color, escape(status)
                        )
                    )
                parts.append("</table>")
        else:
            parts.append(
                "<p style='color:{}'>{}</p>".format(
                    MUTED_COLOR, escape(tr_text("Состояние не получено."))
                )
            )

        parts.append(
            "<h3>{} "
            "<span style='color:{}; font-weight:normal;'>({})</span></h3>".format(
                escape(tr_text("Рабочие области")),
                MUTED_COLOR,
                len(info.workspaces),
            )
        )
        if info.workspaces:
            shown = info.workspaces[:100]
            parts.append(
                "<p>{}</p>".format(
                    ", ".join(escape(name) for name in shown)
                )
            )
            if len(info.workspaces) > len(shown):
                parts.append(
                    "<p style='color:{}'>{}</p>".format(
                        MUTED_COLOR,
                        escape(
                            tr_format(
                                "… и ещё {}.",
                                len(info.workspaces) - len(shown),
                            )
                        ),
                    )
                )
        else:
            parts.append(
                "<p style='color:{}'>{}</p>".format(
                    MUTED_COLOR,
                    escape(tr_text("Рабочие области не найдены.")),
                )
            )

        parts.append(
            "<h3>{} "
            "<span style='color:{}; font-weight:normal;'>({})</span></h3>".format(
                escape(tr_text("Слои")), MUTED_COLOR, len(info.layers)
            )
        )
        if info.layers:
            shown = info.layers[:200]
            parts.append(
                "<p style='font-family: monospace;'>{}</p>".format(
                    "<br>".join(escape(name) for name in shown)
                )
            )
            if len(info.layers) > len(shown):
                parts.append(
                    "<p style='color:{}'>{}</p>".format(
                        MUTED_COLOR,
                        escape(
                            tr_format(
                                "… и ещё {}.",
                                len(info.layers) - len(shown),
                            )
                        ),
                    )
                )
        else:
            parts.append(
                "<p style='color:{}'>{}</p>".format(
                    MUTED_COLOR, escape(tr_text("Слои не найдены."))
                )
            )

        if info.warnings:
            parts.append(
                "<h3>{}</h3><ul>".format(escape(tr_text("Предупреждения")))
            )
            for warning in info.warnings:
                parts.append(
                    "<li style='color:#b8860b;'>{}</li>".format(
                        escape(tr_text(warning))
                    )
                )
            parts.append("</ul>")

        parts.append(
            "<p style='color:{}; font-size:9pt;'>REST: GET "
            "/rest/about/version.json, /rest/about/status.json, "
            "/rest/workspaces.json, /rest/layers.json</p>".format(
                MUTED_COLOR
            )
        )
        parts.append("</body></html>")
        return "".join(parts)

    # ------------------------------------------------------------ cleanup

    @staticmethod
    def _log_warning(message: str) -> None:
        QgsMessageLog.logMessage(
            "ZGeo-GS: " + message, "ZGeo-GS", _WARNING_LEVEL
        )

    def shutdown(self) -> None:
        """Остановить фоновые запросы и освободить ресурсы."""

        self._stop_layers_task()
        self._stop_fonts_task()
        self._stop_styles_task()
        self._stop_workspaces_task()
        self._stop_stores_task()
        self._stop_layer_groups_task()
        self._stop_resources_task()
        self._stop_gwc_task()
        self._connected = False

        task = self._task
        self._task = None
        self._pending_client = None
        self._pending_mode = ""
        self._client = None
        self.styles_tab.set_client(None)
        self.gwc_tab.set_client(None)
        if task is None:
            return
        for signal in (task.taskCompleted, task.taskTerminated):
            try:
                signal.disconnect()
            except (TypeError, RuntimeError):
                pass
        try:
            task.cancel()
        except (RuntimeError, AttributeError):
            pass
