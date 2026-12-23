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
from i18n import set_language, tr_text  # noqa: E402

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

    def test_custom_prefix_for_styles(self):
        self.assertRegex(
            suggested_filename("xlsx", "styles"),
            r"^geoserver-styles-\d{8}-\d{6}\.xlsx$",
        )
        self.assertRegex(
            suggested_filename(".html", "styles"),
            r"^geoserver-styles-\d{8}-\d{6}\.html$",
        )

    def test_custom_prefix_for_fonts(self):
        self.assertRegex(
            suggested_filename("xlsx", "fonts"),
            r"^geoserver-fonts-\d{8}-\d{6}\.xlsx$",
        )
        self.assertRegex(
            suggested_filename(".html", "fonts"),
            r"^geoserver-fonts-\d{8}-\d{6}\.html$",
        )

    def test_custom_prefix_for_workspaces(self):
        self.assertRegex(
            suggested_filename("xlsx", "workspaces"),
            r"^geoserver-workspaces-\d{8}-\d{6}\.xlsx$",
        )
        self.assertRegex(
            suggested_filename(".html", "workspaces"),
            r"^geoserver-workspaces-\d{8}-\d{6}\.html$",
        )

    def test_custom_prefix_for_stores(self):
        self.assertRegex(
            suggested_filename("xlsx", "stores"),
            r"^geoserver-stores-\d{8}-\d{6}\.xlsx$",
        )
        self.assertRegex(
            suggested_filename(".html", "stores"),
            r"^geoserver-stores-\d{8}-\d{6}\.html$",
        )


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

    def test_writes_styles_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "styles.xlsx"
            headers = ["Стиль", "Рабочая область", "Формат"]
            rows = [["burg", "—", "sld"], ["roads", "cite", "sld"]]
            write_xlsx(path, headers, rows, sheet_name="Стили")

            with zipfile.ZipFile(path) as archive:
                workbook = archive.read("xl/workbook.xml").decode("utf-8")
                sheet = archive.read("xl/worksheets/sheet1.xml").decode(
                    "utf-8"
                )
            self.assertIn('name="Стили"', workbook)
            self.assertIn("roads", sheet)
            self.assertIn("cite", sheet)

    def test_writes_fonts_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fonts.xlsx"
            headers = ["Шрифт"]
            rows = [["Arial"], ["DejaVu Sans"], ["Times New Roman"]]
            write_xlsx(path, headers, rows, sheet_name="Шрифты")

            with zipfile.ZipFile(path) as archive:
                workbook = archive.read("xl/workbook.xml").decode("utf-8")
                sheet = archive.read("xl/worksheets/sheet1.xml").decode(
                    "utf-8"
                )
            self.assertIn('name="Шрифты"', workbook)
            self.assertIn("DejaVu Sans", sheet)
            self.assertIn("Times New Roman", sheet)
            self.assertIn("<autoFilter", sheet)

    def test_writes_workspaces_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workspaces.xlsx"
            headers = [
                "Рабочая область",
                "Изолированная",
                "Создана",
            ]
            rows = [["cite", "Да", "2024-01-15"], ["topp", "Нет", ""]]
            write_xlsx(
                path, headers, rows, sheet_name="Рабочие Области"
            )

            with zipfile.ZipFile(path) as archive:
                workbook = archive.read("xl/workbook.xml").decode("utf-8")
                sheet = archive.read("xl/worksheets/sheet1.xml").decode(
                    "utf-8"
                )
            self.assertIn('name="Рабочие Области"', workbook)
            self.assertIn("cite", sheet)
            self.assertIn("topp", sheet)
            self.assertIn("<autoFilter", sheet)

    def test_writes_stores_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stores.xlsx"
            headers = ["Хранилище", "Рабочая область", "Тип"]
            rows = [["roads", "cite", "PostGIS"], ["dem", "cite", "GeoTIFF"]]
            write_xlsx(path, headers, rows, sheet_name="Хранилища")

            with zipfile.ZipFile(path) as archive:
                workbook = archive.read("xl/workbook.xml").decode("utf-8")
                sheet = archive.read("xl/worksheets/sheet1.xml").decode(
                    "utf-8"
                )
            self.assertIn('name="Хранилища"', workbook)
            self.assertIn("roads", sheet)
            self.assertIn("PostGIS", sheet)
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

    def test_writes_styles_page(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "styles.html"
            headers = ["Стиль", "Рабочая область", "Формат"]
            rows = [["burg", "—", "sld"], ["roads", "cite", "sld"]]
            write_html(path, headers, rows, title="Стили GeoServer")
            text = path.read_text(encoding="utf-8")
            self.assertIn("Стили GeoServer", text)
            self.assertIn("<th>Рабочая область</th>", text)
            self.assertIn("roads", text)
            self.assertIn("строк: 2", text)

    def test_writes_fonts_page(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fonts.html"
            headers = ["Шрифт"]
            rows = [["Arial"], ["DejaVu Sans"], ["Times New Roman"]]
            write_html(path, headers, rows, title="Шрифты GeoServer")
            text = path.read_text(encoding="utf-8")
            self.assertIn("Шрифты GeoServer", text)
            self.assertIn("<th>Шрифт</th>", text)
            self.assertIn("DejaVu Sans", text)
            self.assertIn("строк: 3", text)

    def test_writes_workspaces_page(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workspaces.html"
            headers = ["Рабочая область", "Изолированная", "Создана"]
            rows = [["cite", "Да", "2024-01-15"], ["topp", "Нет", ""]]
            write_html(
                path,
                headers,
                rows,
                title="Рабочие Области GeoServer",
            )
            text = path.read_text(encoding="utf-8")
            self.assertIn("Рабочие Области GeoServer", text)
            self.assertIn("<th>Рабочая область</th>", text)
            self.assertIn("cite", text)
            self.assertIn("строк: 2", text)

    def test_writes_stores_page(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stores.html"
            headers = ["Хранилище", "Рабочая область", "Тип"]
            rows = [["roads", "cite", "PostGIS"], ["dem", "cite", "GeoTIFF"]]
            write_html(
                path,
                headers,
                rows,
                title="Хранилища GeoServer",
            )
            text = path.read_text(encoding="utf-8")
            self.assertIn("Хранилища GeoServer", text)
            self.assertIn("<th>Хранилище</th>", text)
            self.assertIn("PostGIS", text)
            self.assertIn("строк: 2", text)


class LocalizedExportTest(unittest.TestCase):
    def tearDown(self) -> None:
        set_language("ru")

    def test_english_exports_defaults_and_lang(self):
        set_language("en")
        with tempfile.TemporaryDirectory() as directory:
            xlsx_path = Path(directory) / "layers.xlsx"
            write_xlsx(xlsx_path, HEADERS, ROWS)
            with zipfile.ZipFile(xlsx_path) as archive:
                workbook = archive.read("xl/workbook.xml").decode("utf-8")
            self.assertIn('name="Layers"', workbook)

            groups_path = Path(directory) / "groups.xlsx"
            write_xlsx(
                groups_path,
                [tr_text("Группа"), tr_text("Режим")],
                [["g", "SINGLE"]],
                sheet_name=tr_text("Группы слоёв"),
            )
            with zipfile.ZipFile(groups_path) as archive:
                groups_book = archive.read("xl/workbook.xml").decode("utf-8")
                groups_sheet = archive.read(
                    "xl/worksheets/sheet1.xml"
                ).decode("utf-8")
            self.assertIn('name="Layer Groups"', groups_book)
            self.assertIn(">Group<", groups_sheet)
            self.assertIn(">Mode<", groups_sheet)

            html_path = Path(directory) / "layers.html"
            write_html(html_path, HEADERS, ROWS)
            text = html_path.read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', text)
            self.assertIn("<title>GeoServer Layers</title>", text)
            self.assertRegex(text, r"Generated \d{2}\.\d{2}\.\d{4} .* rows: 2")

        set_language("ru")
        with tempfile.TemporaryDirectory() as directory:
            html_path = Path(directory) / "layers.html"
            write_html(html_path, HEADERS, ROWS, title="Слои GeoServer")
            text = html_path.read_text(encoding="utf-8")
            self.assertIn('<html lang="ru">', text)
            self.assertIn("строк: 2", text)


if __name__ == "__main__":
    unittest.main()
