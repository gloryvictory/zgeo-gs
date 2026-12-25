"""Тесты встроенной локализации ZGeo-GS без запуска QGIS."""

from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import i18n  # noqa: E402

CYRILLIC = re.compile("[А-Яа-яЁё]")


class I18nTest(unittest.TestCase):
    def tearDown(self) -> None:
        i18n.set_language("ru")

    def test_language_state_and_toggle(self):
        self.assertEqual(i18n.normalize_language("EN"), "en")
        self.assertEqual(i18n.normalize_language("русский"), "ru")
        self.assertEqual(i18n.set_language("en"), "en")
        self.assertTrue(i18n.is_english())
        self.assertEqual(i18n.toggle_language(), "ru")
        self.assertFalse(i18n.is_english())
        self.assertEqual(i18n.tr_text("Слои"), "Слои")

    def test_dictionary_has_no_duplicate_keys(self):
        tree = ast.parse((ROOT / "i18n.py").read_text(encoding="utf-8"))
        keys = []
        for node in ast.walk(tree):
            value_node = None
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
                value_node = node.value
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
                value_node = node.value
            if any(
                isinstance(target, ast.Name) and target.id == "_EN"
                for target in targets
            ) and isinstance(value_node, ast.Dict):
                keys = [
                    ast.literal_eval(key) for key in value_node.keys
                ]
        self.assertGreater(len(keys), 150)
        duplicates = sorted(
            {key for key in keys if keys.count(key) > 1}
        )
        self.assertEqual(duplicates, [])

    def test_english_dictionary_has_no_cyrillic_values(self):
        for key, value in i18n._EN.items():
            self.assertTrue(key, value)
            self.assertTrue(value, key)
            self.assertNotRegex(
                value, CYRILLIC, "Cyrillic value for {}".format(key)
            )

    def test_pattern_rules_have_no_duplicates(self):
        tree = ast.parse((ROOT / "i18n.py").read_text(encoding="utf-8"))
        patterns = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Name):
                continue
            if node.func.id != "add" or not node.args:
                continue
            if isinstance(node.args[0], ast.Constant):
                patterns.append(node.args[0].value)
        self.assertGreater(len(patterns), 50)
        duplicates = sorted(
            {pattern for pattern in patterns if patterns.count(pattern) > 1}
        )
        self.assertEqual(duplicates, [])
        for pattern in patterns:
            re.compile(pattern, re.MULTILINE)

    def test_static_ui_terms_are_translated(self):
        samples = {
            "Соединение": "Connection",
            "Информация": "Information",
            "Слои": "Layers",
            "Шрифты": "Fonts",
            "Стили": "Styles",
            "Рабочие Области": "Workspaces",
            "Хранилища": "Stores",
            "Группы слоёв": "Layer Groups",
            "Ресурсы": "Resources",
            "Кэш GWC": "GWC Cache",
            "Группы слоёв GeoServer": "GeoServer Layer Groups",
            "Ресурсы GeoServer": "GeoServer Resources",
            "Кэш GWC GeoServer": "GeoServer GWC Cache",
            "Очистить кэш слоя": "Clear layer cache",
            "Seed кэша…": "Seed cache…",
            "En/Ru": "En/Ru",
            "Текущий язык: Русский. Нажмите для English.": (
                "Current language: Russian. Click for English."
            ),
            "Текущий язык: English. Нажмите для русского.": (
                "Current language: English. Click for Russian."
            ),
            "Группа": "Group",
            "Режим": "Mode",
            "Опубликована": "Advertised",
            "Ресурс": "Resource",
            "Атрибутов": "Attributes",
            "Набор gridset": "Gridsets",
            "MIME-форматы": "MIME formats",
            "Последняя очистка": "Last truncate",
        }
        i18n.set_language("en")
        for source, expected in samples.items():
            translated = i18n.tr_text(source)
            self.assertEqual(translated, expected)
            self.assertNotRegex(translated, CYRILLIC)

    def test_format_helpers(self):
        i18n.set_language("ru")
        self.assertEqual(i18n.tr_format("Слоёв: {}", 12), "Слоёв: 12")
        self.assertEqual(i18n.format_bytes(0), "0 Б")
        self.assertEqual(i18n.format_bytes(512), "512 Б")
        self.assertEqual(i18n.format_bytes(1024), "1 КБ")
        self.assertEqual(i18n.format_bytes(1536), "1.5 КБ")
        self.assertEqual(i18n.format_bytes(524288000), "500 МБ")

        i18n.set_language("en")
        self.assertEqual(i18n.tr_format("Слоёв: {}", 12), "Layers: 12")
        self.assertEqual(i18n.format_bytes(0), "0 B")
        self.assertEqual(i18n.format_bytes(1024), "1 KB")
        self.assertEqual(i18n.format_bytes(1536), "1.5 KB")
        self.assertEqual(i18n.format_bytes(524288000), "500 MB")
        self.assertEqual(i18n.format_bytes(None), "")
        self.assertEqual(i18n.format_bytes("bad"), "")

    def test_dynamic_patterns_and_nested_errors(self):
        i18n.set_language("en")
        cases = {
            "Не удалось очистить кэш слоя «x»: "
            "Сервер вернул ошибку HTTP 500.": (
                "Failed to clear cache for layer “x”: "
                "The server returned HTTP 500 error."
            ),
            "Не удалось запустить seed кэша слоя «x»: "
            "GWC не поддерживается сервером или недоступен.": (
                "Failed to start cache seeding for layer “x”: "
                "GWC is not supported by the server or is unavailable."
            ),
            "Не удалось получить состояние компонентов: "
            "Сервер вернул ошибку HTTP 500.": (
                "Failed to load component status: "
                "The server returned HTTP 500 error."
            ),
            "Не удалось получить SLD-стиль: "
            "REST-ресурс не найден (HTTP 404). "
            "Проверьте адрес и контекст GeoServer.": (
                "Failed to load SLD style: REST resource not found "
                "(HTTP 404). Check the GeoServer address and context."
            ),
            "Не удалось получить глобальные стили: "
            "Сервер вернул ошибку HTTP 500.": (
                "Failed to load global styles: "
                "The server returned HTTP 500 error."
            ),
            "Не удалось создать слой «x» как WMS: Слои не найдены.": (
                "Failed to create layer “x” as WMS: No layers found."
            ),
            "не удалось добавить x: "
            "Не удалось создать слой «x» как WMS: Слои не найдены.": (
                "failed to add x: Failed to create layer “x” as WMS: "
                "No layers found."
            ),
            "добавлен Слой WMS: x": "WMS layer added: x",
            "Слои: 3": "Layers: 3",
            "Показано 2 из 3 строк.": "Showing 2 of 3 rows.",
            "Кэш слоя «x» очищен.": "Cache for layer “x” has been cleared.",
            "Seed кэша запущен для слоя «x».": (
                "Cache seeding started for layer “x”."
            ),
            "SLD-стиль не найден (HTTP 404). "
            "Проверьте адрес и контекст GeoServer.": (
                "SLD style not found (HTTP 404). "
                "Check the GeoServer address and context."
            ),
            "WFS поддерживается только для векторных слоёв "
            "(«x» — растровый).": (
                "WFS is supported only for vector layers "
                "(“x” — raster)."
            ),
            "Сервер вернул пустой ответ на запрос "
            "/gwc/rest/layers.json.": (
                "The server returned an empty response for "
                "/gwc/rest/layers.json."
            ),
            "Сервер вернул не JSON на запрос /gwc/rest/layers.json.": (
                "The server returned non-JSON for /gwc/rest/layers.json."
            ),
            "Не удалось получить список gridsets GWC: "
            "Сервер вернул ошибку HTTP 500.": (
                "Failed to load GWC gridsets: "
                "The server returned HTTP 500 error."
            ),
            "Файл сохранён:\nC:\\layers.xlsx": (
                "File saved:\nC:\\layers.xlsx"
            ),
        }
        for source, expected in cases.items():
            translated = i18n.tr_text(source)
            self.assertEqual(translated, expected)
            self.assertNotRegex(translated, CYRILLIC)

    def test_multiline_warnings_are_fully_translated(self):
        i18n.set_language("en")
        source = "\n".join(
            [
                "Подробности получены для первых 1 из 2 групп слоёв.",
                "Не удалось получить сведения о 1 группах слоёв.",
                "Не удалось получить квоту диска GWC: "
                "Сервер вернул ошибку HTTP 500.",
            ]
        )
        translated = i18n.tr_text(source)
        self.assertNotRegex(translated, CYRILLIC)
        self.assertEqual(len(translated.splitlines()), 3)
        self.assertIn("details", translated.lower())

        i18n.set_language("ru")
        self.assertEqual(i18n.tr_text(source), source)

    def test_new_style_and_layer_dialog_messages_are_translated(self):
        keys = (
            "Стиль",
            "Импорт SLD…",
            "Редактировать SLD…",
            "Копировать стиль…",
            "Назначить по умолчанию…",
            "Предпросмотр стиля…",
            "Редактирование SLD",
            "Добавление слоёв GeoServer",
            "Способ добавления:",
            "Система координат (CRS):",
            "Формат:",
            "Версия:",
            "С параметрами…",
            "Предпросмотр (GetMap)",
        )
        for key in keys:
            self.assertIn(key, i18n._EN)
            self.assertNotRegex(i18n._EN[key], CYRILLIC)
        original = i18n.set_language("en")
        try:
            cases = {
                "добавлено слоёв (WMS): 2": "layers added (WMS): 2",
                "стиль сохранён: roads": "style saved: roads",
                "стиль roads назначен слою cite:roads": (
                    "style roads set as default for layer cite:roads"
                ),
                "открыт предпросмотр: topp:states": (
                    "preview opened: topp:states"
                ),
            }
            for source, expected in cases.items():
                translated = i18n.tr_text(source)
                self.assertEqual(translated, expected)
                self.assertNotRegex(translated, CYRILLIC)
            for source, expected_start in (
                (
                    "не удалось добавить слои: topp:states: "
                    "Сервер вернул ошибку HTTP 500.",
                    "Failed to add layers:",
                ),
                (
                    "не удалось назначить стиль: "
                    "Сервер вернул ошибку HTTP 500.",
                    "Failed to set default style:",
                ),
                (
                    "не удалось открыть браузер для предпросмотра: topp:states",
                    "failed to open the browser for preview:",
                ),
            ):
                translated = i18n.tr_text(source)
                self.assertTrue(
                    translated.startswith(expected_start), translated
                )
                self.assertNotRegex(translated, CYRILLIC)
        finally:
            i18n.set_language(original)

    def test_new_tab_static_labels_exist_in_dictionary(self):
        files = (
            "table_tab.py",
            "layer_groups_tab.py",
            "resources_tab.py",
            "gwc_tab.py",
        )
        for filename in files:
            tree = ast.parse(
                (ROOT / filename).read_text(encoding="utf-8")
            )
            for node in ast.walk(tree):
                if not isinstance(node, ast.Assign):
                    continue
                targets = [
                    target
                    for target in node.targets
                    if isinstance(target, ast.Name)
                ]
                if not targets or not any(
                    target.id.isupper() for target in targets
                ):
                    continue
                for value_node in ast.walk(node.value):
                    if not isinstance(value_node, ast.Constant):
                        continue
                    value = value_node.value
                    if not isinstance(value, str):
                        continue
                    if not CYRILLIC.search(value):
                        continue
                    self.assertIn(
                        value,
                        i18n._EN,
                        "{}: {}".format(filename, value),
                    )


if __name__ == "__main__":
    unittest.main()
