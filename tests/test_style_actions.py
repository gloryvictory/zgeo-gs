"""Тесты редактирования стилей GeoServer и URL предпросмотра."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from geoserver_client import (  # noqa: E402
    GeoServerAuthError,
    GeoServerClient,
    GeoServerResponseError,
    LayerGroupInfo,
    LayerInfo,
    StyleInfo,
)
from geoserver_core.layers import _apply_resource_details  # noqa: E402
from i18n import set_language  # noqa: E402
from preview import (  # noqa: E402
    available_preview_layers,
    getmap_url,
    layer_group_preview_url,
    layer_preview_url,
    openlayers_preview_url,
)
from tests.test_geoserver_client import (  # noqa: E402
    FakeGeoServer,
)

SLD = b"""<?xml version="1.0" encoding="UTF-8"?>
<StyledLayerDescriptor version="1.0.0"
 xmlns="http://www.opengis.net/sld">
  <NamedLayer><Name>roads</Name></NamedLayer>
</StyledLayerDescriptor>
"""


class StyleActionsTest(unittest.TestCase):
    def setUp(self):
        self.server = None
        set_language("ru")

    def tearDown(self):
        if self.server is not None:
            self.server.close()
        set_language("ru")

    def _client(self, routes=None, post_routes=None, put_routes=None):
        self.server = FakeGeoServer(
            routes or {},
            post_routes=post_routes,
            put_routes=put_routes,
        )
        return GeoServerClient(self.server.url)

    def test_upload_new_global_style_posts_sld(self):
        client = self._client(
            post_routes={"/geoserver/rest/styles": (201, "", "text/plain")}
        )
        client.upload_style_sld("New Style", "", SLD)

        path, body, content_type = self.server.post_requests[-1]
        self.assertEqual(path, "/geoserver/rest/styles?name=New%20Style")
        self.assertEqual(content_type, "application/vnd.ogc.sld+xml")
        self.assertEqual(body, SLD.decode("utf-8"))

    def test_upload_workspace_style_overwrite_puts_sld(self):
        client = self._client(
            put_routes={
                "/geoserver/rest/workspaces/cite/styles/roads": (
                    200,
                    "",
                    "text/plain",
                )
            }
        )
        client.upload_style_sld("roads", "cite", SLD, overwrite=True)

        path, body, content_type = self.server.put_requests[-1]
        self.assertEqual(
            path, "/geoserver/rest/workspaces/cite/styles/roads"
        )
        self.assertEqual(content_type, "application/vnd.ogc.sld+xml")
        self.assertIn("<StyledLayerDescriptor", body)

    def test_upload_style_rejects_empty_and_html(self):
        client = GeoServerClient("http://127.0.0.1:9/geoserver")
        with self.assertRaises(ValueError):
            client.upload_style_sld("bad", "", "")
        with self.assertRaises(ValueError):
            client.upload_style_sld("bad", "", "<html><body>error</body></html>")
        with self.assertRaises(ValueError):
            client.upload_style_sld("", "", SLD)
        with self.assertRaises(ValueError):
            client.upload_style_sld("bad", "", 123)

    def test_upload_style_requires_auth(self):
        client = self._client(post_routes={})
        client.login = "admin"
        client.password = "wrong"
        with self.assertRaises(GeoServerAuthError):
            client.upload_style_sld("roads", "", SLD)

    def test_upload_style_not_found_reports_resource(self):
        self.server = FakeGeoServer({}, put_routes={})
        client = GeoServerClient(self.server.url)
        with self.assertRaises(GeoServerResponseError) as context:
            client.upload_style_sld("missing", "", SLD, overwrite=True)
        self.assertIn("SLD-стиль", str(context.exception))

    def test_copy_style_downloads_and_uploads_new_name(self):
        routes = {
            "/geoserver/rest/workspaces/cite/styles/highway.sld": (
                200,
                SLD,
                "application/vnd.ogc.sld+xml",
            )
        }
        post_routes = {"/geoserver/rest/styles": (201, "", "text/plain")}
        client = self._client(routes, post_routes=post_routes)
        client.copy_style_sld(
            StyleInfo(name="highway", workspace="cite"),
            "highway_copy",
            target_workspace="",
        )

        self.assertEqual(
            self.server.requests[-1],
            "/geoserver/rest/workspaces/cite/styles/highway.sld",
        )
        path, body, _content_type = self.server.post_requests[-1]
        self.assertEqual(path, "/geoserver/rest/styles?name=highway_copy")
        self.assertIn("StyledLayerDescriptor", body)

    def test_copy_style_validates_new_name(self):
        client = GeoServerClient("http://127.0.0.1:9/geoserver")
        with self.assertRaises(ValueError):
            client.copy_style_sld(StyleInfo(name="roads"), "  ")

    def test_set_layer_default_global_style(self):
        client = self._client(
            put_routes={
                "/geoserver/rest/layers/cite:roads": (
                    200,
                    "",
                    "text/plain",
                )
            }
        )
        client.set_layer_default_style("cite:roads", "roads")

        path, body, content_type = self.server.put_requests[-1]
        self.assertEqual(path, "/geoserver/rest/layers/cite:roads")
        self.assertEqual(content_type, "application/json")
        self.assertEqual(
            body,
            {"layer": {"defaultStyle": {"name": "roads"}}},
        )

    def test_set_layer_default_workspace_style(self):
        client = self._client(
            put_routes={
                "/geoserver/rest/layers/cite:roads": (
                    200,
                    "",
                    "text/plain",
                )
            }
        )
        client.set_layer_default_style(
            "cite:roads", "highway", style_workspace="cite"
        )
        _path, body, _content_type = self.server.put_requests[-1]
        self.assertEqual(
            body["layer"]["defaultStyle"],
            {"name": "highway", "workspace": "cite"},
        )

    def test_set_default_style_validates_names(self):
        client = GeoServerClient("http://127.0.0.1:9/geoserver")
        with self.assertRaises(ValueError):
            client.set_layer_default_style("", "roads")
        with self.assertRaises(ValueError):
            client.set_layer_default_style("cite:roads", "")


class PreviewTest(unittest.TestCase):
    def test_getmap_url_contains_wms_parameters(self):
        url = getmap_url(
            "http://localhost:8080/geoserver/",
            "cite:roads",
            bbox=(10, 20, 30, 40),
            srs="EPSG:4326",
            width=400,
            height=300,
            style="line",
        )
        self.assertTrue(url.startswith("http://localhost:8080/geoserver/wms?"))
        self.assertIn("REQUEST=GetMap", url)
        self.assertIn("LAYERS=cite%3Aroads", url)
        self.assertIn("STYLES=line", url)
        self.assertIn("BBOX=10%2C20%2C30%2C40", url)
        self.assertIn("SRS=EPSG%3A4326", url)
        self.assertIn("WIDTH=400", url)
        self.assertIn("HEIGHT=300", url)
        self.assertIn("FORMAT=image%2Fpng", url)

    def test_layer_preview_prefers_latlon_bbox(self):
        layer = LayerInfo(
            name="cite:roads",
            srs="EPSG:3857",
            native_srs="EPSG:3857",
            native_bbox=[1, 2, 3, 4],
            latlon_bbox=[-10, -5, 10, 5],
            default_style="line",
        )
        url = layer_preview_url("http://example.test/geoserver", layer)
        self.assertIn("BBOX=-10%2C-5%2C10%2C5", url)
        self.assertIn("SRS=EPSG%3A4326", url)
        self.assertIn("STYLES=line", url)

    def test_layer_preview_uses_native_bbox_and_style_override(self):
        layer = LayerInfo(
            name="cite:roads",
            native_srs="EPSG:3857",
            native_bbox=[100, 200, 300, 400],
            default_style="line",
        )
        url = layer_preview_url(
            "http://example.test/geoserver", layer, style="highway"
        )
        self.assertIn("BBOX=100%2C200%2C300%2C400", url)
        self.assertIn("SRS=EPSG%3A3857", url)
        self.assertIn("STYLES=highway", url)

    def test_layer_preview_falls_back_to_world(self):
        url = layer_preview_url(
            "http://example.test/geoserver", LayerInfo(name="cite:empty")
        )
        self.assertIn("BBOX=-180%2C-90%2C180%2C90", url)
        self.assertIn("SRS=EPSG%3A4326", url)

    def test_layer_group_preview_uses_group_bbox_and_crs(self):
        group = LayerGroupInfo(
            name="cite:group", crs="EPSG:3857", bbox="1, 2, 3, 4"
        )
        url = layer_group_preview_url(
            "http://example.test/geoserver", group
        )
        self.assertIn("LAYERS=cite%3Agroup", url)
        self.assertIn("BBOX=1%2C2%2C3%2C4", url)
        self.assertIn("SRS=EPSG%3A3857", url)

    def test_openlayers_preview_url(self):
        url = openlayers_preview_url(
            "http://example.test/geoserver/", "cite:roads"
        )
        self.assertIn("MapPreviewPage", url)
        self.assertIn("cite%3Aroads", url)

    def test_resource_details_store_bounding_boxes(self):
        info = LayerInfo(name="cite:roads")
        _apply_resource_details(
            info,
            {
                "featureType": {
                    "name": "roads",
                    "nativeBoundingBox": {
                        "minx": 100.0,
                        "miny": 200.0,
                        "maxx": 300.0,
                        "maxy": 400.0,
                    },
                    "latLonBoundingBox": {
                        "minx": 10.0,
                        "miny": 20.0,
                        "maxx": 30.0,
                        "maxy": 40.0,
                    },
                }
            },
        )
        self.assertEqual(info.native_bbox, [100.0, 200.0, 300.0, 400.0])
        self.assertEqual(info.latlon_bbox, [10.0, 20.0, 30.0, 40.0])

    def test_available_preview_layers_matches_style_and_workspace(self):
        style = StyleInfo(name="roads", workspace="cite")
        matching = LayerInfo(
            name="cite:roads", workspace="cite", styles=["roads", "line"]
        )
        other_workspace = LayerInfo(
            name="other:roads", workspace="other", styles=["roads"]
        )
        default_only = LayerInfo(
            name="cite:roads2", workspace="cite", default_style="roads"
        )
        global_layer = LayerInfo(
            name="cite:roads3", workspace="cite", styles=["points"]
        )
        self.assertEqual(
            available_preview_layers(
                [matching, other_workspace, default_only, global_layer],
                style,
            ),
            [matching, default_only],
        )
        global_style = StyleInfo(name="roads")
        self.assertEqual(
            available_preview_layers(
                [matching, other_workspace, default_only], global_style
            ),
            [matching, other_workspace, default_only],
        )


if __name__ == "__main__":
    unittest.main()
