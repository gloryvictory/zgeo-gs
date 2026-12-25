"""Проверка сборки ZIP-архива плагина."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_zip  # noqa: E402


class BuildZipTest(unittest.TestCase):
    def test_build_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = build_zip.build(
                root=ROOT, output_dir=Path(directory)
            )

            self.assertTrue(archive.is_file())
            with zipfile.ZipFile(archive) as package:
                names = package.namelist()

        self.assertIn("zgeo_gs/__init__.py", names)
        self.assertIn("zgeo_gs/metadata.txt", names)
        self.assertIn("zgeo_gs/icon.svg", names)
        self.assertIn("zgeo_gs/panel.py", names)
        self.assertIn("zgeo_gs/layers_tab.py", names)
        self.assertIn("zgeo_gs/fonts_tab.py", names)
        self.assertIn("zgeo_gs/styles_tab.py", names)
        self.assertIn("zgeo_gs/workspaces_tab.py", names)
        self.assertIn("zgeo_gs/stores_tab.py", names)
        self.assertIn("zgeo_gs/table_tab.py", names)
        self.assertIn("zgeo_gs/layer_groups_tab.py", names)
        self.assertIn("zgeo_gs/resources_tab.py", names)
        self.assertIn("zgeo_gs/gwc_tab.py", names)
        self.assertIn("zgeo_gs/i18n.py", names)
        self.assertIn("zgeo_gs/ui_i18n.py", names)
        self.assertIn("zgeo_gs/layer_export.py", names)
        self.assertIn("zgeo_gs/style_export.py", names)
        self.assertIn("zgeo_gs/version.py", names)
        self.assertIn("zgeo_gs/layer_add.py", names)
        self.assertIn("zgeo_gs/wmts.py", names)
        self.assertIn("zgeo_gs/geoserver_client.py", names)
        self.assertIn("zgeo_gs/geoserver_core/__init__.py", names)
        self.assertIn("zgeo_gs/geoserver_core/styles.py", names)
        self.assertIn("zgeo_gs/geoserver_core/gwc.py", names)
        self.assertIn("zgeo_gs/panel_tasks.py", names)
        self.assertIn("zgeo_gs/panel_actions.py", names)
        self.assertIn("zgeo_gs/panel_builders.py", names)
        self.assertIn("zgeo_gs/preview.py", names)
        self.assertIn("zgeo_gs/layer_add_dialog.py", names)
        self.assertIn("zgeo_gs/style_dialogs.py", names)
        self.assertIn("zgeo_gs/README.en.md", names)
        self.assertIn("zgeo_gs/CHANGELOG.md", names)
        self.assertIn("zgeo_gs/status_indicator.py", names)
        self.assertIn("zgeo_gs/README.md", names)
        self.assertIn("zgeo_gs/LICENSE", names)

        self.assertFalse(
            any("__pycache__" in name for name in names),
            names,
        )
        self.assertFalse(
            any(name.startswith("zgeo_gs/tests/") for name in names),
            names,
        )
        self.assertFalse(
            any(name.startswith("zgeo_gs/scripts/") for name in names),
            names,
        )
        self.assertFalse(
            any(name.startswith("zgeo_gs/docs/") for name in names),
            names,
        )
        self.assertFalse(
            any(name.startswith("zgeo_gs/dist/") for name in names),
            names,
        )


if __name__ == "__main__":
    unittest.main()
