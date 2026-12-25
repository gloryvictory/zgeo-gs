"""Тесты выбора параметров WMTS по capabilities GeoWebCache."""

from __future__ import annotations

import base64
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from wmts import (  # noqa: E402
    WmtsError,
    capabilities_url,
    fetch_wmts_layer,
    normalize_crs,
    parse_wmts_capabilities,
)

CAPABILITIES = """<?xml version="1.0" encoding="UTF-8"?>
<Capabilities xmlns="http://www.opengis.net/wmts/1.0"
              xmlns:ows="http://www.opengis.net/ows/1.1"
              version="1.0.0">
  <Contents>
    <Layer>
      <ows:Title>Дороги</ows:Title>
      <ows:Identifier>cite:roads</ows:Identifier>
      <Style isDefault="false"><ows:Identifier>line</ows:Identifier></Style>
      <Style isDefault="true"><ows:Identifier>highway</ows:Identifier></Style>
      <Format>application/vnd.mapbox-vector-tile</Format>
      <Format>image/png</Format>
      <Format>image/jpeg</Format>
      <TileMatrixSetLink>
        <TileMatrixSet>EPSG:4326</TileMatrixSet>
      </TileMatrixSetLink>
      <TileMatrixSetLink>
        <TileMatrixSet>WebMercatorQuad</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <Layer>
      <ows:Identifier>topp:states</ows:Identifier>
      <Style><ows:Identifier>polygon</ows:Identifier></Style>
      <Format>image/jpeg</Format>
      <Format>image/png</Format>
      <TileMatrixSetLink>
        <TileMatrixSet>EPSG:900913</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <Layer>
      <ows:Identifier>topp:ortho</ows:Identifier>
      <Style isDefault="true"><ows:Identifier>raster</ows:Identifier></Style>
      <Format>application/vnd.mapbox-vector-tile</Format>
      <Format>image/webp</Format>
      <TileMatrixSetLink>
        <TileMatrixSet>EPSG:4326</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <Layer>
      <ows:Identifier>cite:no-image</ows:Identifier>
      <Style isDefault="true"><ows:Identifier>line</ows:Identifier></Style>
      <Format>application/vnd.mapbox-vector-tile</Format>
      <TileMatrixSetLink>
        <TileMatrixSet>EPSG:4326</TileMatrixSet>
      </TileMatrixSetLink>
    </Layer>
    <TileMatrixSet>
      <ows:Identifier>EPSG:4326</ows:Identifier>
      <ows:SupportedCRS>urn:ogc:def:crs:EPSG::4326</ows:SupportedCRS>
    </TileMatrixSet>
    <TileMatrixSet>
      <ows:Identifier>EPSG:900913</ows:Identifier>
      <ows:SupportedCRS>urn:ogc:def:crs:EPSG::900913</ows:SupportedCRS>
    </TileMatrixSet>
    <TileMatrixSet>
      <ows:Identifier>WebMercatorQuad</ows:Identifier>
      <ows:SupportedCRS>urn:ogc:def:crs:EPSG::3857</ows:SupportedCRS>
    </TileMatrixSet>
  </Contents>
</Capabilities>
"""


class WmtsParseTest(unittest.TestCase):
    def test_capabilities_url(self):
        self.assertEqual(
            capabilities_url("http://localhost:8080/geoserver/"),
            "http://localhost:8080/geoserver/gwc/service/wmts"
            "?SERVICE=WMTS&REQUEST=GetCapabilities&VERSION=1.0.0",
        )

    def test_normalize_crs(self):
        cases = {
            "EPSG:4326": "EPSG:4326",
            "urn:ogc:def:crs:EPSG::3857": "EPSG:3857",
            "urn:ogc:def:crs:EPSG:6.18:3857": "EPSG:3857",
            "http://www.opengis.net/def/crs/EPSG/0/3857": "EPSG:3857",
            "urn:ogc:def:crs:EPSG::900913": "EPSG:3857",
            "": "",
            "OGC:CRS84": "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_crs(raw), expected)

    def test_preferred_format_is_selected_when_supported(self):
        settings = parse_wmts_capabilities(
            CAPABILITIES,
            "cite:roads",
            preferred_format="image/jpeg",
        )
        self.assertEqual(settings.format, "image/jpeg")
        fallback = parse_wmts_capabilities(
            CAPABILITIES,
            "cite:roads",
            preferred_format="image/webp",
        )
        self.assertEqual(fallback.format, "image/png")

    def test_selects_default_style_format_and_matching_tms(self):
        settings = parse_wmts_capabilities(
            CAPABILITIES, "cite:roads", preferred_srs="EPSG:3857"
        )
        self.assertEqual(settings.style, "highway")
        self.assertEqual(settings.format, "image/png")
        self.assertEqual(settings.tile_matrix_set, "WebMercatorQuad")
        self.assertEqual(settings.crs, "EPSG:3857")

    def test_preferred_srs_selects_other_tms(self):
        settings = parse_wmts_capabilities(
            CAPABILITIES, "cite:roads", preferred_srs="EPSG:4326"
        )
        self.assertEqual(settings.tile_matrix_set, "EPSG:4326")
        self.assertEqual(settings.crs, "EPSG:4326")

    def test_900913_is_normalized_but_tms_identifier_is_kept(self):
        settings = parse_wmts_capabilities(
            CAPABILITIES, "topp:states", preferred_srs="EPSG:3857"
        )
        self.assertEqual(settings.style, "polygon")
        self.assertEqual(settings.format, "image/png")
        self.assertEqual(settings.tile_matrix_set, "EPSG:900913")
        self.assertEqual(settings.crs, "EPSG:3857")

    def test_falls_back_to_first_tms_and_webp(self):
        settings = parse_wmts_capabilities(
            CAPABILITIES, "topp:ortho", preferred_srs="EPSG:12345"
        )
        self.assertEqual(settings.style, "raster")
        self.assertEqual(settings.format, "image/webp")
        self.assertEqual(settings.tile_matrix_set, "EPSG:4326")
        self.assertEqual(settings.crs, "EPSG:4326")

    def test_missing_layer_raises(self):
        with self.assertRaises(WmtsError) as context:
            parse_wmts_capabilities(CAPABILITIES, "cite:missing")
        self.assertIn("не найден", str(context.exception))

    def test_layer_without_image_format_raises(self):
        with self.assertRaises(WmtsError) as context:
            parse_wmts_capabilities(CAPABILITIES, "cite:no-image")
        self.assertIn("растровый формат", str(context.exception))

    def test_invalid_xml_raises(self):
        with self.assertRaises(WmtsError) as context:
            parse_wmts_capabilities("<html><unclosed>", "cite:roads")
        self.assertIn("XML", str(context.exception))


class _WmtsHandler(BaseHTTPRequestHandler):
    xml = CAPABILITIES.encode("utf-8")
    requests = []

    def do_GET(self):
        type(self).requests.append(
            (self.path, self.headers.get("Authorization"))
        )
        if self.path.startswith("/private/"):
            self.send_response(401)
            self.end_headers()
            return
        if self.path.startswith("/html/"):
            body = b"<html><body>GeoWebCache disabled<br></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
        else:
            body = self.xml
            self.send_response(200)
            self.send_header("Content-Type", "application/xml")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        pass


class WmtsFetchTest(unittest.TestCase):
    def setUp(self):
        _WmtsHandler.requests = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _WmtsHandler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.base = "http://127.0.0.1:{}".format(
            self.server.server_address[1]
        )

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_fetch_sends_auth_and_parses_capabilities(self):
        settings = fetch_wmts_layer(
            self.base + "/geoserver",
            "cite:roads",
            "admin",
            "geoserver",
            preferred_srs="EPSG:3857",
            timeout=5,
        )
        self.assertEqual(settings.style, "highway")
        self.assertEqual(settings.tile_matrix_set, "WebMercatorQuad")

        path, auth = _WmtsHandler.requests[-1]
        self.assertTrue(path.startswith("/geoserver/gwc/service/wmts?"))
        self.assertIn("SERVICE=WMTS", path)
        self.assertIn("REQUEST=GetCapabilities", path)
        expected = "Basic " + base64.b64encode(b"admin:geoserver").decode()
        self.assertEqual(auth, expected)

    def test_auth_error(self):
        with self.assertRaises(WmtsError) as context:
            fetch_wmts_layer(
                self.base + "/private", "cite:roads", "admin", "wrong"
            )
        self.assertIn("логин или пароль", str(context.exception))

    def test_html_response_is_not_xml(self):
        with self.assertRaises(WmtsError) as context:
            fetch_wmts_layer(self.base + "/html", "cite:roads")
        self.assertIn("XML", str(context.exception))


if __name__ == "__main__":
    unittest.main()
