"""Опциональные интеграционные тесты с реальным GeoServer.

Запускаются только если задан ``ZGEOGS_INTEGRATION_URL`` (например, URL
GeoServer из Docker). По умолчанию набор пропускается и безопасен для
обычного ``unittest discover``.
"""

from __future__ import annotations

import os
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from geoserver_client import (  # noqa: E402
    GeoServerAuthError,
    GeoServerClient,
    GeoServerResponseError,
    StyleInfo,
)

INTEGRATION_URL = os.environ.get("ZGEOGS_INTEGRATION_URL", "").strip()
INTEGRATION_LOGIN = os.environ.get("ZGEOGS_INTEGRATION_LOGIN", "admin")
INTEGRATION_PASSWORD = os.environ.get(
    "ZGEOGS_INTEGRATION_PASSWORD", "geoserver"
)

SLD_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<StyledLayerDescriptor version="1.0.0"
 xmlns="http://www.opengis.net/sld"
 xmlns:ogc="http://www.opengis.net/ogc">
  <NamedLayer>
    <Name>{name}</Name>
    <UserStyle>
      <Title>{title}</Title>
      <FeatureTypeStyle>
        <Rule>
          <PolygonSymbolizer>
            <Fill><CssParameter name="fill">#ff0000</CssParameter></Fill>
          </PolygonSymbolizer>
        </Rule>
      </FeatureTypeStyle>
    </UserStyle>
  </NamedLayer>
</StyledLayerDescriptor>
"""


@unittest.skipUnless(
    INTEGRATION_URL,
    "ZGEOGS_INTEGRATION_URL is not set; integration tests are optional",
)
class GeoServerIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = GeoServerClient(
            INTEGRATION_URL,
            login=INTEGRATION_LOGIN,
            password=INTEGRATION_PASSWORD,
            timeout=30.0,
        )
        cls.info = cls.client.fetch_info()

    def test_info_and_catalogs_parse(self):
        self.assertTrue(self.info.version.get("Version"))
        layers = self.client.fetch_layers(limit=5)
        self.assertTrue(layers.layers)
        first = layers.layers[0]
        self.assertTrue(first.name)
        styles = self.client.fetch_styles(limit=5)
        self.assertTrue(styles.styles)
        workspaces = self.client.fetch_workspaces(limit=3)
        self.assertTrue(workspaces.workspaces)
        stores = self.client.fetch_stores(limit=3)
        self.assertTrue(stores.stores)
        groups = self.client.fetch_layer_groups(limit=3)
        self.assertIsInstance(groups.total, int)
        resources = self.client.fetch_resources(limit=3)
        self.assertIsInstance(resources.total, int)

    def test_rest_error_for_missing_style(self):
        with self.assertRaises(GeoServerResponseError):
            self.client.fetch_style_sld(
                "missing_style_{}".format(uuid.uuid4().hex), ""
            )

    def test_auth_error(self):
        wrong = GeoServerClient(
            INTEGRATION_URL,
            login=INTEGRATION_LOGIN,
            password=INTEGRATION_PASSWORD + "_wrong",
            timeout=15.0,
        )
        with self.assertRaises(GeoServerAuthError):
            wrong.fetch_info()

    def test_style_upload_copy_update_and_default(self):
        suffix = uuid.uuid4().hex[:10]
        name = "zgeogs_it_{}".format(suffix)
        copy_name = name + "_copy"
        sld = SLD_TEMPLATE.format(name=name, title="ZGeo-GS integration")
        self.client.upload_style_sld(name, "", sld, overwrite=False)
        first = self.client.fetch_style_sld(name, "").decode("utf-8")
        self.assertIn("StyledLayerDescriptor", first)
        self.assertIn("#ff0000", first)

        updated = sld.replace("#ff0000", "#00ff00")
        self.client.upload_style_sld(name, "", updated, overwrite=True)
        downloaded = self.client.fetch_style_sld(name, "").decode("utf-8")
        self.assertIn("#00ff00", downloaded)

        self.client.copy_style_sld(
            StyleInfo(name=name, workspace=""), copy_name, ""
        )
        copied = self.client.fetch_style_sld(copy_name, "").decode("utf-8")
        self.assertIn("StyledLayerDescriptor", copied)
        self.assertIn("#00ff00", copied)

        layers = self.client.fetch_layers(limit=20).layers
        vector = next(
            (
                layer
                for layer in layers
                if layer.is_vector and layer.default_style
            ),
            None,
        )
        if vector is None:
            self.skipTest("No vector layer with a default style found")
        original_style = vector.default_style
        original_workspace = vector.workspace
        known_styles = self.client.fetch_styles(limit=0).styles
        for candidate in known_styles:
            if candidate.name == original_style and candidate.workspace:
                original_workspace = candidate.workspace
                break
        try:
            self.client.set_layer_default_style(
                vector.name, copy_name, ""
            )
            refreshed = self.client.fetch_layers(limit=0)
            changed = next(
                item for item in refreshed.layers if item.name == vector.name
            )
            self.assertEqual(changed.default_style, copy_name)
        finally:
            self.client.set_layer_default_style(
                vector.name, original_style, original_workspace
            )

    def test_gwc_fetch_truncate_and_seed(self):
        catalog = self.client.fetch_gwc_cache(limit=10)
        if not catalog.layers:
            self.skipTest("GeoWebCache has no cached layers")
        layer = catalog.layers[0]
        subset = next(
            (item for item in layer.grid_subsets if item.gridset_name),
            None,
        )
        srs = subset.srs if subset is not None else layer.srs
        bounds = (
            list(subset.extent_coords)
            if subset is not None and subset.extent_coords
            else None
        )
        self.client.truncate_gwc_layer(
            layer.name,
            srs=srs,
            bounds=bounds,
            zoom_start=0,
            zoom_stop=1,
            tile_format="image/png",
        )
        self.client.seed_gwc_layer(
            layer.name,
            srs=srs,
            bounds=bounds,
            zoom_start=0,
            zoom_stop=1,
            tile_format="image/png",
            thread_count=1,
        )
        refreshed = self.client.fetch_gwc_layers()
        self.assertIn(layer.name, refreshed)


if __name__ == "__main__":
    unittest.main()
