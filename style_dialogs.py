"""Диалоги редактирования SLD стилей GeoServer."""

from __future__ import annotations

from typing import Optional

from qgis.PyQt.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .i18n import tr_format, tr_text
from .ui_i18n import mark_dynamic, translate_widget_tree


class SldEditorDialog(QDialog):
    """Простой редактор XML SLD с возвратом изменённого текста."""

    def __init__(
        self,
        style_name: str,
        content: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr_text("Редактирование SLD"))
        self.resize(760, 560)

        layout = QVBoxLayout(self)
        self.label = QLabel(
            tr_format("Стиль: {}", style_name or "—"), self
        )
        self.label.setWordWrap(True)
        mark_dynamic(self.label)
        layout.addWidget(self.label)

        self.editor = QPlainTextEdit(self)
        self.editor.setPlainText(content)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.editor, 1)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText(
            tr_text("Сохранить")
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(
            tr_text("Отмена")
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        translate_widget_tree(self)

    def sld_text(self) -> str:
        return self.editor.toPlainText()
