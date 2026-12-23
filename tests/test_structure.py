"""Проверка структуры и метаданных плагина."""

from __future__ import annotations

import configparser
import py_compile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = (
    "__init__.py",
    "plugin.py",
    "panel.py",
    "layers_tab.py",
    "fonts_tab.py",
    "styles_tab.py",
    "workspaces_tab.py",
    "stores_tab.py",
    "layer_export.py",
    "i18n.py",
    "ui_i18n.py",
    "table_tab.py",
    "layer_groups_tab.py",
    "resources_tab.py",
    "gwc_tab.py",
    "style_export.py",
    "version.py",
    "layer_add.py",
    "wmts.py",
    "geoserver_client.py",
    "status_indicator.py",
    "metadata.txt",
    "icon.svg",
    "README.md",
    "LICENSE",
)


class StructureTest(unittest.TestCase):
    def test_required_files_exist(self):
        for name in REQUIRED_FILES:
            self.assertTrue((ROOT / name).is_file(), name)

    def test_metadata(self):
        config = configparser.ConfigParser()
        config.read(ROOT / "metadata.txt", encoding="utf-8")

        self.assertEqual(config.get("general", "name"), "ZGeo-GS")
        self.assertTrue(config.get("general", "version").strip())
        self.assertTrue((ROOT / config.get("general", "icon")).is_file())
        self.assertIn("GeoServer", config.get("general", "description"))

    def test_class_factory(self):
        text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("def classFactory", text)
        self.assertIn("ZGeoGsPlugin", text)

    def test_python_sources_compile(self):
        for path in ROOT.glob("*.py"):
            py_compile.compile(str(path), doraise=True)

    def test_rest_client_has_no_qgis_dependency(self):
        text = (ROOT / "geoserver_client.py").read_text(encoding="utf-8")
        self.assertNotIn("from qgis", text)
        self.assertNotIn("import qgis", text)

    def test_i18n_has_no_qgis_dependency(self):
        text = (ROOT / "i18n.py").read_text(encoding="utf-8")
        self.assertNotIn("from qgis", text)
        self.assertNotIn("import qgis", text)

    def test_wmts_parser_has_no_qgis_dependency(self):
        text = (ROOT / "wmts.py").read_text(encoding="utf-8")
        self.assertNotIn("from qgis", text)
        self.assertNotIn("import qgis", text)


if __name__ == "__main__":
    unittest.main()
