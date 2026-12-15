"""Тесты экспорта таблицы в Excel и HTML."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from layer_export import (  # noqa: E402
    suggested_filename,
    write_html,
    write_xlsx,
)

HEADERS = ["Слой", "Тип", "Заметки"]
ROWS = [
    ["gdx2:field", "Векторный", "<b>&"],
    ["gdx2:sta", "Векторный", 'кавычки "тест"'],
]


class SuggestedFilenameTest(unittest.TestCase):
    def test_matches_timestamp_pattern(self):
        name = suggested_filename("xlsx")
        self.assertRegex(
            name, r"^geoserver-layers-\d{8}-\d{6}\.xlsx$"
        )

    def test_does_not_double_dot(self):
        self.assertTrue(suggested_filename(".html").endswith(".html"))


class XlsxExportTest(unittest.TestCase):
    def test_writes_valid_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layers.xlsx"
            write_xlsx(path, HEADERS, ROWS, sheet_name="Слои")

            self.assertTrue(path.is_file())
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                for required in (
                    "[Content_Types].xml",
                    "_rels/.rels",
                    "xl/workbook.xml",
                    "xl/_rels/workbook.xml.rels",
                    "xl/styles.xml",
                    "xl/worksheets/sheet1.xml",
                ):
                    self.assertIn(required, names)

                for name in names:
                    if name.endswith((".xml", ".rels")):
                        ElementTree.fromstring(archive.read(name))

                workbook = archive.read("xl/workbook.xml").decode("utf-8")
                self.assertIn('name="Слои"', workbook)

                sheet = archive.read("xl/worksheets/sheet1.xml").decode(
                    "utf-8"
                )
                self.assertIn("gdx2:field", sheet)
                self.assertIn("Векторный", sheet)
                self.assertIn("&lt;b&gt;&amp;", sheet)
                self.assertIn("<autoFilter", sheet)


class HtmlExportTest(unittest.TestCase):
    def test_writes_standalone_page(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layers.html"
            write_html(path, HEADERS, ROWS, title="Слои GeoServer")

            text = path.read_text(encoding="utf-8")
            self.assertIn('<meta charset="utf-8">', text)
            self.assertIn("<table>", text)
            self.assertIn("<th>Слой</th>", text)
            self.assertIn("gdx2:field", text)
            self.assertIn("&lt;b&gt;&amp;", text)
            self.assertIn("Слои GeoServer", text)
            self.assertIn("строк: 2", text)

    def test_escapes_title(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layers.html"
            write_html(path, HEADERS, ROWS, title="<Слои>")
            text = path.read_text(encoding="utf-8")
            self.assertIn("&lt;Слои&gt;", text)


if __name__ == "__main__":
    unittest.main()
