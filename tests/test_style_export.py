"""Тесты экспорта стиля GeoServer в SLD без запуска QGIS."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from style_export import save_style_sld, suggested_sld_filename  # noqa: E402


class SuggestedSldFilenameTest(unittest.TestCase):
    def test_uses_sld_filename_from_style(self):
        style = SimpleNamespace(name="burg", filename="burg.sld")
        self.assertEqual(suggested_sld_filename(style), "burg.sld")

    def test_appends_extension_when_missing(self):
        style = SimpleNamespace(name="roads", filename="roads")
        self.assertEqual(suggested_sld_filename(style), "roads.sld")

    def test_strips_directories_and_falls_back_to_name(self):
        style = SimpleNamespace(name="test1:test111", filename="dir/")
        self.assertEqual(suggested_sld_filename(style), "test1_test111.sld")
        windows_style = SimpleNamespace(name="burg", filename="sub\\burg.sld")
        self.assertEqual(suggested_sld_filename(windows_style), "burg.sld")

    def test_uses_default_for_empty_style(self):
        style = SimpleNamespace(name="", filename="")
        self.assertEqual(suggested_sld_filename(style), "style.sld")


class SaveStyleSldTest(unittest.TestCase):
    def test_fetches_workspace_style_and_writes_raw_xml(self):
        content = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<StyledLayerDescriptor version="1.0.0">'
            "<NamedLayer><Name>roads</Name></NamedLayer>"
            "</StyledLayerDescriptor>"
        ).encode("utf-8")

        class FakeClient:
            def __init__(self):
                self.calls = []

            def fetch_style_sld(self, name, workspace=""):
                self.calls.append((name, workspace))
                return content

        client = FakeClient()
        style = SimpleNamespace(name="roads", workspace="cite")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "roads.sld"
            save_style_sld(client, style, str(path))

            self.assertEqual(path.read_bytes(), content)
        self.assertEqual(client.calls, [("roads", "cite")])


if __name__ == "__main__":
    unittest.main()
