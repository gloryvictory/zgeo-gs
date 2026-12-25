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
    "layer_add_dialog.py",
    "style_dialogs.py",
    "preview.py",
    "panel_tasks.py",
    "panel_actions.py",
    "panel_builders.py",
    "wmts.py",
    "geoserver_client.py",
    "geoserver_core/__init__.py",
    "geoserver_core/base.py",
    "geoserver_core/models.py",
    "geoserver_core/core.py",
    "geoserver_core/workspaces.py",
    "geoserver_core/stores.py",
    "geoserver_core/layers.py",
    "geoserver_core/layer_groups.py",
    "geoserver_core/resources.py",
    "geoserver_core/gwc.py",
    "geoserver_core/styles.py",
    "geoserver_core/client.py",
    "CHANGELOG.md",
    "status_indicator.py",
    "metadata.txt",
    "icon.svg",
    "README.md",
    "README.en.md",
    "CHANGELOG.md",
    "scripts/capture_docs.py",
    "docs/screenshots/README.md",
    "docs/screenshots/01-connection.png",
    "docs/screenshots/02-info.png",
    "docs/screenshots/03-layers.png",
    "docs/screenshots/04-fonts.png",
    "docs/screenshots/05-styles.png",
    "docs/screenshots/06-workspaces.png",
    "docs/screenshots/07-stores.png",
    "docs/screenshots/08-layer-groups.png",
    "docs/screenshots/09-resources.png",
    "docs/screenshots/10-gwc.png",
    "docs/screenshots/language-toggle-ru-en.gif",
    "LICENSE",
)


class StructureTest(unittest.TestCase):
    def test_required_files_exist(self):
        for name in REQUIRED_FILES:
            path = ROOT / name
            self.assertTrue(path.is_file(), name)
            self.assertGreater(path.stat().st_size, 0, name)

    def test_readme_limitations_and_screenshots(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Известные ограничения", readme)
        self.assertIn("## Скриншоты и GIF", readme)
        self.assertIn("README.en.md", readme)
        self.assertIn("docs/screenshots/language-toggle-ru-en.gif", readme)
        english = (ROOT / "README.en.md").read_text(encoding="utf-8")
        self.assertIn("## Known limitations", english)
        self.assertIn("docs/screenshots/01-connection.png", english)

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
        paths = [ROOT / "geoserver_client.py"]
        paths.extend((ROOT / "geoserver_core").glob("*.py"))
        for path in paths:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("from qgis", text, path.name)
            self.assertNotIn("import qgis", text, path.name)

    def test_client_is_split_into_domain_modules(self):
        expected = {
            "base",
            "models",
            "core",
            "workspaces",
            "stores",
            "layers",
            "layer_groups",
            "resources",
            "gwc",
            "styles",
            "client",
        }
        actual = {path.stem for path in (ROOT / "geoserver_core").glob("*.py")}
        self.assertTrue(expected.issubset(actual))
        self.assertLess((ROOT / "geoserver_client.py").stat().st_size, 2000)
        self.assertLess((ROOT / "panel.py").stat().st_size, 70000)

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
