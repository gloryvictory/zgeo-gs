"""Контроллеры действий панели: добавление слоёв, стили и предпросмотр."""

from __future__ import annotations

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import QApplication, QInputDialog, QMessageBox

from .geoserver_client import GeoServerError, LayerInfo
from .i18n import tr_format, tr_text
from .layer_add import (
    KIND_LABELS,
    LayerAddError,
    add_layer_to_project,
)
from .layer_add_dialog import LayerAddDialog
from .panel_builders import CONNECTED_COLOR, ERROR_COLOR
from .preview import (
    available_preview_layers,
    layer_group_preview_url,
    layer_preview_url,
)


class PanelActionsMixin:
    """Методы-контроллеры, вызываемые из UI панели ZGeo-GS."""

    def _on_add_layer_options_requested(
        self, layers: object, kind: str
    ) -> None:
        """Добавить один или несколько слоёв с выбором CRS/формата/версии."""

        if not self._connected or self._client is None:
            QMessageBox.warning(
                self,
                tr_text("ZGeo-GS — добавление слоя"),
                tr_text(
                    "Сначала подключитесь к GeoServer на вкладке «Соединение»."
                ),
            )
            return
        selected_layers = [
            layer for layer in (layers or []) if isinstance(layer, LayerInfo)
        ]
        if not selected_layers:
            return
        dialog = LayerAddDialog(selected_layers, kind, self)
        if dialog.exec() != LayerAddDialog.DialogCode.Accepted:
            return
        chosen_layers = [
            layer
            for layer in dialog.selected_layers()
            if isinstance(layer, LayerInfo)
        ]
        if not chosen_layers:
            return
        options = dialog.options()
        chosen_kind = dialog.kind()
        label = KIND_LABELS.get(chosen_kind, chosen_kind.upper())
        added = []
        errors = []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for layer in chosen_layers:
                try:
                    name = add_layer_to_project(
                        self._client,
                        layer,
                        chosen_kind,
                        self.iface,
                        options=options,
                    )
                    added.append(name)
                except LayerAddError as error:
                    errors.append("{}: {}".format(layer.name, error))
                except Exception as error:  # noqa: BLE001
                    errors.append(
                        "{}: Непредвиденная ошибка: {}".format(
                            layer.name, error
                        )
                    )
        finally:
            QApplication.restoreOverrideCursor()

        if added:
            self.layers_tab.set_message(
                "добавлено слоёв ({}): {}".format(label, len(added)),
                CONNECTED_COLOR,
            )
        if errors:
            text = "\n".join(errors)
            self._log_warning(text)
            self.layers_tab.set_message(
                "не удалось добавить слои: {}".format(text), ERROR_COLOR
            )
            QMessageBox.warning(
                self,
                tr_text("ZGeo-GS — добавление слоя"),
                tr_text(text),
            )

    def _open_preview_url(self, url: str, tab, name: str) -> bool:
        opened = bool(QDesktopServices.openUrl(QUrl(url)))
        if opened:
            tab.set_message(
                "открыт предпросмотр: {}".format(name), CONNECTED_COLOR
            )
        else:
            tab.set_message(
                "не удалось открыть браузер для предпросмотра: {}".format(
                    name
                ),
                ERROR_COLOR,
            )
        return opened

    def _on_layer_preview_requested(self, layer: object) -> None:
        if not self._connected or self._client is None:
            return
        if not isinstance(layer, LayerInfo):
            return
        url = layer_preview_url(self._client.server_url, layer)
        self._open_preview_url(url, self.layers_tab, layer.name)

    def _on_layer_group_preview_requested(self, group: object) -> None:
        if not self._connected or self._client is None:
            return
        name = str(getattr(group, "name", "") or "")
        if not name:
            return
        url = layer_group_preview_url(self._client.server_url, group)
        self._open_preview_url(url, self.layer_groups_tab, name)

    def _on_style_preview_requested(self, style: object) -> None:
        if not self._connected or self._client is None:
            return
        layers = available_preview_layers(self.layers_tab.layers(), style)
        if not layers:
            QMessageBox.information(
                self,
                tr_text("ZGeo-GS — предпросмотр стиля"),
                tr_text(
                    "Нет загруженных слоёв, использующих выбранный стиль. "
                    "Обновите вкладку «Слои»."
                ),
            )
            return
        layer = layers[0]
        if len(layers) > 1:
            names = [item.name for item in layers]
            value, accepted = QInputDialog.getItem(
                self,
                tr_text("ZGeo-GS — предпросмотр стиля"),
                tr_text("Выберите слой для предпросмотра стиля:"),
                names,
                0,
                False,
            )
            if not accepted:
                return
            layer = next(
                (item for item in layers if item.name == value), layers[0]
            )
        url = layer_preview_url(
            self._client.server_url,
            layer,
            style=getattr(style, "name", ""),
        )
        self._open_preview_url(url, self.styles_tab, layer.name)

    def _on_default_style_requested(self, style: object) -> None:
        if not self._connected or self._client is None:
            return
        style_name = str(getattr(style, "name", "") or "")
        style_workspace = str(getattr(style, "workspace", "") or "")
        if not style_name:
            return
        layers = self.layers_tab.layers()
        if not layers:
            QMessageBox.information(
                self,
                tr_text("ZGeo-GS — стиль по умолчанию"),
                tr_text(
                    "Список слоёв ещё не загружен. Откройте вкладку «Слои» "
                    "и повторите попытку."
                ),
            )
            return
        names = [layer.name for layer in layers]
        value, accepted = QInputDialog.getItem(
            self,
            tr_text("ZGeo-GS — стиль по умолчанию"),
            tr_format("Назначить стиль «{}» слою:", style_name),
            names,
            0,
            False,
        )
        if not accepted or not value:
            return
        layer = next((item for item in layers if item.name == value), None)
        if layer is None:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        error_text = ""
        try:
            self._client.set_layer_default_style(
                layer.name, style_name, style_workspace
            )
        except (GeoServerError, ValueError) as error:
            error_text = str(error)
        finally:
            QApplication.restoreOverrideCursor()
        if error_text:
            self._log_warning(error_text)
            self.styles_tab.set_message(
                "не удалось назначить стиль: {}".format(error_text),
                ERROR_COLOR,
            )
            QMessageBox.warning(
                self,
                tr_text("ZGeo-GS — стиль по умолчанию"),
                tr_text(error_text),
            )
            return
        layer.default_style = style_name
        self.styles_tab.set_message(
            "стиль {} назначен слою {}".format(style_name, layer.name),
            CONNECTED_COLOR,
        )
        if self._layers_task is None:
            self._start_layers_load()
