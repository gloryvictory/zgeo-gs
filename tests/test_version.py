"""Проверка чтения версии плагина из metadata.txt."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from version import read_plugin_version  # noqa: E402


class PluginVersionTest(unittest.TestCase):
    def test_reads_project_metadata_version(self):
        self.assertEqual(read_plugin_version(), "0.13.0")

    def test_reads_custom_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "metadata.txt").write_text(
                "[general]\nname=Test\nversion=1.2.3\n", encoding="utf-8"
            )
            self.assertEqual(read_plugin_version(Path(directory)), "1.2.3")

    def test_returns_empty_string_without_version(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(read_plugin_version(Path(directory)), "")
            Path(directory, "metadata.txt").write_text(
                "[general]\nname=Test\n", encoding="utf-8"
            )
            self.assertEqual(read_plugin_version(Path(directory)), "")


if __name__ == "__main__":
    unittest.main()
