"""Чтение версии плагина ZGeo-GS из metadata.txt."""

from __future__ import annotations

import configparser
from pathlib import Path
from typing import Optional

PLUGIN_DIR = Path(__file__).resolve().parent


def read_plugin_version(directory: Optional[Path] = None) -> str:
    """Вернуть версию плагина из ``metadata.txt`` (пустую строку при ошибке)."""

    root = Path(directory) if directory is not None else PLUGIN_DIR
    config = configparser.ConfigParser()
    try:
        config.read(root / "metadata.txt", encoding="utf-8")
        return config.get("general", "version", fallback="").strip()
    except (OSError, configparser.Error):
        return ""
