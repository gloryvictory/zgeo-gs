"""Диалог добавления слоёв GeoServer с выбором CRS, формата и версии OWS."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from qgis.PyQt.QtCore import QSettings, Qt
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr_text
from .layer_add import KIND_LABELS, LayerAddOptions
from .ui_i18n import translate_widget_tree

FORMAT_CHOICES: Dict[str, Tuple[str, ...]] = {
    "wms": ("image/png", "image/jpeg", "image/webp", "image/tiff"),
    "wfs": ("", "GML2", "GML3", "application/json"),
    "wmts": ("image/png", "image/jpeg", "image/webp"),
}
VERSION_CHOICES: Dict[str, Tuple[str, ...]] = {
    "wms": ("1.1.1", "1.3.0"),
    "wfs": ("1.0.0", "1.1.0", "2.0.0"),
    "wmts": ("1.0.0",),
}
DEFAULT_FORMATS = {"wms": "image/png", "wfs": "", "wmts": "image/png"}
DEFAULT_VERSIONS = {"wms": "1.1.1", "wfs": "1.1.0", "wmts": "1.0.0"}
COMMON_CRS = ("EPSG:4326", "EPSG:3857", "EPSG:32637")


def _option_key(kind: str, name: str) -> str:
    return "zgeogs/layer_add/{}/{}".format(kind, name)


def load_layer_add_options(
    kind: str, settings: Optional[QSettings] = None
) -> LayerAddOptions:
    """Загрузить сохранённые параметры добавления слоёв для типа OWS."""

    kind = kind if kind in VERSION_CHOICES else "wms"
    store = settings if settings is not None else QSettings()
    crs = str(store.value(_option_key(kind, "crs"), "") or "")
    fmt = str(
        store.value(
            _option_key(kind, "format"), DEFAULT_FORMATS.get(kind, "")
        )
        or ""
    )
    version = str(
        store.value(
            _option_key(kind, "version"), DEFAULT_VERSIONS.get(kind, "")
        )
        or ""
    )
    return LayerAddOptions(crs=crs, format=fmt, version=version)


def save_layer_add_options(
    kind: str,
    options: LayerAddOptions,
    settings: Optional[QSettings] = None,
) -> None:
    """Сохранить параметры подключения для следующих добавлений."""

    kind = kind if kind in VERSION_CHOICES else "wms"
    store = settings if settings is not None else QSettings()
    store.setValue(_option_key(kind, "crs"), options.crs.strip())
    store.setValue(_option_key(kind, "format"), options.format.strip())
    store.setValue(_option_key(kind, "version"), options.version.strip())


class LayerAddDialog(QDialog):
    """Выбор слоёв и параметров WMS/WFS/WMTS перед добавлением в QGIS."""

    def __init__(
        self,
        layers: Sequence[object],
        kind: str = "wms",
        parent: Optional[QWidget] = None,
        settings: Optional[QSettings] = None,
    ) -> None:
        super().__init__(parent)
        self._layers: List[object] = list(layers)
        self._settings = settings
        self.setWindowTitle(tr_text("Добавление слоёв GeoServer"))
        self.resize(480, 460)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        form = QFormLayout()
        self.kind_combo = QComboBox(self)
        for option_kind in ("wms", "wfs", "wmts"):
            self.kind_combo.addItem(KIND_LABELS[option_kind], option_kind)
        if kind in VERSION_CHOICES:
            self.kind_combo.setCurrentIndex(
                self.kind_combo.findData(kind)
            )
        self.kind_combo.currentIndexChanged.connect(self._on_kind_changed)
        form.addRow(tr_text("Способ добавления:"), self.kind_combo)

        self.crs_combo = QComboBox(self)
        self.crs_combo.setEditable(True)
        self.crs_combo.addItems(list(COMMON_CRS))
        form.addRow(tr_text("Система координат (CRS):"), self.crs_combo)

        self.format_combo = QComboBox(self)
        self.format_combo.setEditable(True)
        form.addRow(tr_text("Формат:"), self.format_combo)

        self.version_combo = QComboBox(self)
        form.addRow(tr_text("Версия:"), self.version_combo)
        layout.addLayout(form)

        hint = QLabel(
            tr_text("Отметьте слои, которые нужно добавить в проект:"), self
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.layers_list = QListWidget(self)
        for layer in self._layers:
            name = str(getattr(layer, "name", "") or "")
            title = str(getattr(layer, "title", "") or "")
            label = "{} — {}".format(name, title) if title and title != name else name
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, layer)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.layers_list.addItem(item)
        layout.addWidget(self.layers_list, 1)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            tr_text("Добавить")
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(
            tr_text("Отмена")
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

        for layer in self._layers:
            srs = str(getattr(layer, "srs", "") or "").strip()
            if srs and self.crs_combo.findText(srs) < 0:
                self.crs_combo.addItem(srs)
        translate_widget_tree(self)
        self._apply_kind_options()
        self._apply_saved_values()

    def _apply_kind_options(self) -> None:
        kind = self.kind()
        saved = load_layer_add_options(kind, self._settings)
        self.format_combo.clear()
        choices = list(FORMAT_CHOICES.get(kind, ()))
        for value in choices:
            self.format_combo.addItem(value or "—", value)
        default_format = saved.format or DEFAULT_FORMATS.get(kind, "")
        if not default_format and kind == "wfs":
            self.format_combo.setCurrentIndex(0)
        else:
            self.format_combo.setCurrentText(default_format)

        versions = list(VERSION_CHOICES.get(kind, ()))
        self.version_combo.clear()
        self.version_combo.addItems(versions)
        wanted_version = saved.version or DEFAULT_VERSIONS.get(kind, "")
        if wanted_version in versions:
            self.version_combo.setCurrentText(wanted_version)

    def _apply_saved_values(self) -> None:
        saved = load_layer_add_options(self.kind(), self._settings)
        first_crs = ""
        if self._layers:
            first_crs = str(getattr(self._layers[0], "srs", "") or "").strip()
        crs = saved.crs or first_crs or "EPSG:4326"
        self.crs_combo.setCurrentText(crs)

    def _on_kind_changed(self, *_args) -> None:
        self._apply_kind_options()
        self._apply_saved_values()

    def kind(self) -> str:
        return str(self.kind_combo.currentData() or "wms")

    def selected_layers(self) -> List[object]:
        selected = []
        for row in range(self.layers_list.count()):
            item = self.layers_list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                layer = item.data(Qt.ItemDataRole.UserRole)
                if layer is not None:
                    selected.append(layer)
        return selected

    def options(self) -> LayerAddOptions:
        chosen_format = self.format_combo.currentText().strip()
        if chosen_format == "—":
            chosen_format = ""
        return LayerAddOptions(
            crs=self.crs_combo.currentText().strip(),
            format=chosen_format,
            version=self.version_combo.currentText().strip(),
        )

    def accept(self) -> None:
        if not self.selected_layers():
            return
        save_layer_add_options(self.kind(), self.options(), self._settings)
        super().accept()
