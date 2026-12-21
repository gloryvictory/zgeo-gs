"""Экспорт стиля GeoServer в SLD без зависимостей от QGIS."""

from __future__ import annotations

from typing import Any

__all__ = ["save_style_sld", "suggested_sld_filename"]


def suggested_sld_filename(style: Any) -> str:
    """Предложить имя файла ``.sld`` для выбранного стиля."""

    filename = str(getattr(style, "filename", "") or "").strip()
    filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    if not filename:
        name = str(getattr(style, "name", "") or "").strip()
        filename = name.replace(":", "_") or "style"
    if not filename.lower().endswith(".sld"):
        filename += ".sld"
    return filename


def save_style_sld(client: Any, style: Any, path: str) -> None:
    """Загрузить SLD стиля через REST API и сохранить его в файл."""

    content = client.fetch_style_sld(style.name, style.workspace)
    with open(path, "wb") as stream:
        stream.write(content)
