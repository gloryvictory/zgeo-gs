"""Перевод виджетов Qt на лету без перезагрузки плагина.

Исходные русские подписи сохраняются на объектах виджетов и действий, поэтому
переключение языка не теряет исходные ключи. Динамические подписи (статусы,
HTML-сводки) помечаются как пропускаемые и обновляются самими вкладками.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from qgis.PyQt.QtGui import QAction
from qgis.PyQt.QtWidgets import (
    QAbstractButton,
    QGroupBox,
    QLabel,
    QLineEdit,
    QWidget,
)

from .i18n import tr_text

SKIP_PROPERTY = "zgeo_i18n_skip"


def mark_dynamic(widget: Any) -> None:
    """Не переводить текст виджета автоматически (обновляется вкладкой)."""

    if widget is not None:
        widget.setProperty(SKIP_PROPERTY, True)


def _mapping(obj: Any) -> Dict[str, str]:
    mapping: Optional[Dict[str, str]] = getattr(obj, "_zgeo_i18n_texts", None)
    if not isinstance(mapping, dict):
        mapping = {}
        try:
            setattr(obj, "_zgeo_i18n_texts", mapping)
        except (AttributeError, TypeError, RuntimeError):
            return {}
    return mapping


def _localize_property(
    obj: Any,
    name: str,
    getter: Callable[[], Any],
    setter: Callable[[Any], None],
) -> None:
    try:
        value = getter()
    except (RuntimeError, AttributeError):
        return
    if value is None:
        return
    text = str(value)
    if not text:
        return
    mapping = _mapping(obj)
    key = mapping.get(name)
    if key is None:
        key = text
        mapping[name] = key
    translated = tr_text(key)
    if translated != text:
        try:
            setter(translated)
        except (RuntimeError, TypeError, AttributeError):
            pass


def translate_widget_tree(root: Any) -> None:
    """Перевести статические подписи в ``root`` и запомнить исходные ключи."""

    if root is None:
        return
    objects = []
    if isinstance(root, QWidget):
        objects.append(root)
        objects.extend(root.findChildren(QWidget))
    elif isinstance(root, QAction):
        objects.append(root)

    menus = []
    actions = {}
    for widget in objects:
        try:
            if widget.property(SKIP_PROPERTY):
                continue
        except (RuntimeError, AttributeError):
            pass
        if isinstance(widget, QLabel):
            _localize_property(
                widget, "text", widget.text, widget.setText
            )
        elif isinstance(widget, QAbstractButton):
            _localize_property(
                widget, "text", widget.text, widget.setText
            )
        elif isinstance(widget, QGroupBox):
            _localize_property(
                widget, "title", widget.title, widget.setTitle
            )
        if isinstance(widget, QLineEdit):
            _localize_property(
                widget,
                "placeholderText",
                widget.placeholderText,
                widget.setPlaceholderText,
            )
        if isinstance(widget, QWidget):
            _localize_property(
                widget, "toolTip", widget.toolTip, widget.setToolTip
            )
            _localize_property(
                widget,
                "statusTip",
                widget.statusTip,
                widget.setStatusTip,
            )
            try:
                if widget.isWindow():
                    _localize_property(
                        widget,
                        "windowTitle",
                        widget.windowTitle,
                        widget.setWindowTitle,
                    )
            except (RuntimeError, AttributeError):
                pass
            # QMenu — тоже QWidget; переводим его действия ниже.
            try:
                from qgis.PyQt.QtWidgets import QMenu

                if isinstance(widget, QMenu):
                    menus.append(widget)
            except (ImportError, RuntimeError):
                pass
            try:
                for action in widget.actions():
                    actions[id(action)] = action
            except (RuntimeError, AttributeError):
                pass
            try:
                menu = widget.menu() if hasattr(widget, "menu") else None
                if menu is not None:
                    menus.append(menu)
            except (RuntimeError, AttributeError, TypeError):
                pass

    for menu in menus:
        try:
            for action in menu.actions():
                actions[id(action)] = action
                submenu = action.menu()
                if submenu is not None:
                    for child in submenu.actions():
                        actions[id(child)] = child
            if menu.menuAction() is not None:
                actions[id(menu.menuAction())] = menu.menuAction()
        except (RuntimeError, AttributeError):
            pass

    for action in actions.values():
        _localize_property(action, "text", action.text, action.setText)
        _localize_property(
            action, "toolTip", action.toolTip, action.setToolTip
        )
        _localize_property(
            action, "statusTip", action.statusTip, action.setStatusTip
        )
