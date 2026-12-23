"""Индикатор состояния соединения для статусной строки QGIS."""

from __future__ import annotations

from qgis.PyQt.QtCore import QPointF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFontMetrics, QPainter, QPalette
from qgis.PyQt.QtWidgets import QSizePolicy, QWidget

from .i18n import tr_format, tr_text

CONNECTED_COLOR = QColor("#2e9e44")
DISCONNECTED_COLOR = QColor("#d9534f")

TEXT_CONNECTED = "GeoServer: подключено"
TEXT_DISCONNECTED = "GeoServer: не подключено"


class StatusIndicator(QWidget):
    """Зелёная или красная точка с подписью для левой части статусной строки."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._connected = False
        self._server = ""
        self.setObjectName("ZGeoGsStatusIndicator")
        self.setFixedHeight(20)
        self.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )
        self._update_tooltip()
        self.update()

    def _update_tooltip(self) -> None:
        if self._connected:
            if self._server:
                tooltip = tr_format(
                    "Подключено к GeoServer: {}", self._server
                )
            else:
                tooltip = tr_text("Подключено к GeoServer")
        else:
            tooltip = tr_text("Нет соединения с GeoServer")
        self.setToolTip(tooltip)

    def retranslate(self) -> None:
        """Обновить подпись и подсказку после смены языка."""

        self._update_tooltip()
        self.updateGeometry()
        self.update()

    def set_state(self, connected: bool, server: str = "") -> None:
        """Обновить состояние индикатора."""

        self._connected = bool(connected)
        self._server = (server or "").strip()
        self._update_tooltip()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt API
        metrics = QFontMetrics(self.font())
        width = max(
            metrics.horizontalAdvance(tr_text(TEXT_CONNECTED)),
            metrics.horizontalAdvance(tr_text(TEXT_DISCONNECTED)),
        )
        return QSize(width + 30, 20)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API, ARG002
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        diameter = 10.0
        margin = 4.0
        center = QPointF(margin + diameter / 2.0, self.height() / 2.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(CONNECTED_COLOR if self._connected else DISCONNECTED_COLOR)
        painter.drawEllipse(center, diameter / 2.0, diameter / 2.0)

        text = tr_text(TEXT_CONNECTED if self._connected else TEXT_DISCONNECTED)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        text_rect = self.rect().adjusted(int(margin + diameter + 6), 0, 0, 0)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
