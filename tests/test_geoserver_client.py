"""Тесты REST-клиента GeoServer без запуска QGIS."""

from __future__ import annotations

import base64
import json
import socket
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, Optional, Tuple, Union

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from geoserver_client import (  # noqa: E402
    GeoServerAuthError,
    GeoServerClient,
    GeoServerConnectionError,
    GeoServerResponseError,
    normalize_server_url,
)

Route = Tuple[int, Union[str, bytes], str]


def _auth(login: str, password: str) -> str:
    token = base64.b64encode(
        "{}:{}".format(login, password).encode("utf-8")
    ).decode("ascii")
    return "Basic " + token


def _json_route(payload: object) -> Route:
    return (200, json.dumps(payload, ensure_ascii=False), "application/json")


VERSION = {
    "about": {
        "resource": [
            {
                "@name": "GeoServer",
                "Version": "2.25.0",
                "Git-Revision": "abc123",
                "Build-Timestamp": "2024-01-01 10:00",
                "Java-Version": "17.0.9",
                "Operating-System": "Linux",
            }
        ]
    }
}
STATUS = {
    "about": {
        "resource": [
            {"@name": "GeoServer", "Status": "OK"},
            {"@name": "GeoTools", "Status": "OK"},
        ]
    }
}
WORKSPACES = {"workspaces": {"workspace": [{"name": "topp"}, {"name": "cite"}]}}
WORKSPACES_WITH_HREF = {
    "workspaces": {
        "workspace": [
            {"name": "topp"},
            {
                "name": "cite",
                "href": "http://example.org/geoserver/rest/workspaces/cite.json",
            },
        ]
    }
}
WORKSPACE_DETAILS = {
    "/geoserver/rest/workspaces/cite.json": {
        "workspace": {
            "name": "cite",
            "isolated": True,
            "dateCreated": "2024-01-15 10:00:00.000 UTC",
            "dataStores": (
                "http://example.org/geoserver/rest/workspaces/cite/"
                "datastores.json"
            ),
            "coverageStores": (
                "http://example.org/geoserver/rest/workspaces/cite/"
                "coveragestores.json"
            ),
            "wmsStores": (
                "http://example.org/geoserver/rest/workspaces/cite/"
                "wmsstores.json"
            ),
            "wmtsStores": (
                "http://example.org/geoserver/rest/workspaces/cite/"
                "wmtsstores.json"
            ),
        }
    },
    "/geoserver/rest/workspaces/topp.json": {
        "workspace": {
            "name": "topp",
            "isolated": False,
            "dateCreated": "2024-01-16 11:00:00.000 UTC",
            "dataStores": "",
            "coverageStores": "",
            "wmsStores": "",
            "wmtsStores": "",
        }
    },
}
WORKSPACE_STORES = {
    "/geoserver/rest/workspaces/cite/datastores.json": {
        "dataStores": {
            "dataStore": [
                {"name": "roads"},
                {"name": "buildings"},
                {"name": "roads"},
            ]
        }
    },
    "/geoserver/rest/workspaces/cite/coveragestores.json": {
        "coverageStores": {"coverageStore": {"name": "dem"}}
    },
    "/geoserver/rest/workspaces/cite/wmsstores.json": {"wmsStores": ""},
    "/geoserver/rest/workspaces/cite/wmtsstores.json": {
        "wmtsStores": {"wmtsStore": [{"name": "cache"}]}
    },
    "/geoserver/rest/workspaces/topp/datastores.json": {
        "dataStores": {"dataStore": [{"name": "states_shapefile"}]}
    },
    "/geoserver/rest/workspaces/topp/coveragestores.json": {
        "coverageStores": ""
    },
    "/geoserver/rest/workspaces/topp/wmsstores.json": {"wmsStores": ""},
    "/geoserver/rest/workspaces/topp/wmtsstores.json": {"wmtsStores": ""},
}
STORE_WORKSPACES = {
    "workspaces": {
        "workspace": [
            {
                "name": "topp",
                "href": "http://example.org/geoserver/rest/workspaces/topp.json",
            },
            {"name": "cite"},
        ]
    }
}
STORE_LISTS = {
    "/geoserver/rest/workspaces/cite/datastores.json": {
        "dataStores": {
            "dataStore": [
                {
                    "name": "roads",
                    "href": (
                        "http://example.org/geoserver/rest/workspaces/cite/"
                        "datastores/roads.json"
                    ),
                },
                {"name": "roads"},
            ]
        }
    },
    "/geoserver/rest/workspaces/cite/coveragestores.json": {
        "coverageStores": {
            "coverageStore": {
                "name": "dem",
                "href": (
                    "http://example.org/geoserver/rest/workspaces/cite/"
                    "coveragestores/dem.json"
                ),
            }
        }
    },
    "/geoserver/rest/workspaces/cite/wmsstores.json": {
        "wmsStores": {
            "wmsStore": [
                {
                    "name": "remote",
                    "href": (
                        "http://example.org/geoserver/rest/workspaces/cite/"
                        "wmsstores/remote.json"
                    ),
                }
            ]
        }
    },
    "/geoserver/rest/workspaces/cite/wmtsstores.json": {
        "wmtsStores": {
            "wmtsStore": [
                {
                    "name": "tiles",
                    "href": (
                        "http://example.org/geoserver/rest/workspaces/cite/"
                        "wmtsstores/tiles.json"
                    ),
                }
            ]
        }
    },
    "/geoserver/rest/workspaces/topp/datastores.json": {
        "dataStores": {"dataStore": {"name": "states_shapefile"}}
    },
    "/geoserver/rest/workspaces/topp/coveragestores.json": {
        "coverageStores": ""
    },
    "/geoserver/rest/workspaces/topp/wmsstores.json": {"wmsStores": ""},
    "/geoserver/rest/workspaces/topp/wmtsstores.json": {"wmtsStores": ""},
}
STORE_DETAILS = {
    "/geoserver/rest/workspaces/cite/datastores/roads.json": {
        "dataStore": {
            "name": "roads",
            "description": "Дороги региона",
            "type": "PostGIS",
            "enabled": True,
            "workspace": {"name": "cite"},
            "connectionParameters": {
                "entry": [
                    {"@key": "host", "$": "db.example.org"},
                    {"@key": "port", "$": "5432"},
                    {"@key": "database", "$": "catalog"},
                    {"@key": "schema", "$": "public"},
                    {"@key": "user", "$": "gis_reader"},
                    {"@key": "dbtype", "$": "postgis"},
                    {"@key": "passwd", "$": "top-secret"},
                ]
            },
            "dateModified": "2024-03-01 12:00:00.000 UTC",
        }
    },
    "/geoserver/rest/workspaces/cite/coveragestores/dem.json": {
        "coverageStore": {
            "name": "dem",
            "description": "Цифровая модель рельефа",
            "type": "GeoTIFF",
            "enabled": False,
            "workspace": {"name": "cite"},
            "url": "file:dem.tif",
            "dateModified": "2024-03-02 12:00:00.000 UTC",
        }
    },
    "/geoserver/rest/workspaces/cite/wmsstores/remote.json": {
        "wmsStore": {
            "name": "remote",
            "description": "Удалённый WMS",
            "enabled": True,
            "workspace": {"name": "cite"},
            "capabilitiesURL": "https://example.org/wms?service=WMS",
            "user": "wms_user",
            "dateModified": "2024-03-03 12:00:00.000 UTC",
        }
    },
    "/geoserver/rest/workspaces/cite/wmtsstores/tiles.json": {
        "wmtsStore": {
            "name": "tiles",
            "enabled": True,
            "workspace": {"name": "cite"},
            "capabilitiesURL": "https://example.org/wmts",
            "dateModified": "2024-03-04 12:00:00.000 UTC",
        }
    },
    "/geoserver/rest/workspaces/topp/datastores/states_shapefile.json": {
        "dataStore": {
            "name": "states_shapefile",
            "type": "Shapefile",
            "enabled": True,
            "workspace": {"name": "topp"},
            "connectionParameters": {
                "entry": [
                    {"@key": "url", "$": "file:data/states.shp"},
                ]
            },
        }
    },
}
LAYERS = {
    "layers": {
        "layer": [{"name": "topp:states"}, {"name": "cite:roads"}]
    }
}

LAYER_DETAILS = {
    "/geoserver/rest/layers/cite:roads.json": {
        "layer": {
            "name": "roads",
            "type": "VECTOR",
            "defaultStyle": {"name": "line"},
            "styles": {"style": [{"name": "line"}, {"name": "highway"}]},
            "resource": {
                "@class": "featureType",
                "name": "cite:roads",
                "href": (
                    "http://example.org/geoserver/rest/workspaces/cite/"
                    "datastores/cite_store/featuretypes/roads.json"
                ),
            },
            "dateModified": "2024-02-02 10:00:00.000 UTC",
        }
    },
    "/geoserver/rest/layers/topp:states.json": {
        "layer": {
            "name": "states",
            "type": "RASTER",
            "defaultStyle": {"name": "raster"},
            "resource": {
                "@class": "coverage",
                "name": "topp:states",
                "href": (
                    "http://example.org/geoserver/rest/workspaces/topp/"
                    "coveragestores/states/coverages/states.json"
                ),
            },
        }
    },
    "/geoserver/rest/workspaces/cite/datastores/cite_store/"
    "featuretypes/roads.json": {
        "featureType": {
            "name": "roads",
            "nativeName": "roads_table",
            "title": "Дороги",
            "srs": "EPSG:4326",
            "nativeBoundingBox": {"crs": {"@class": "geographic", "$": "EPSG:4326"}},
            "store": {
                "@class": "dataStore",
                "name": "cite:cite_store",
                "href": (
                    "http://example.org/geoserver/rest/workspaces/cite/"
                    "datastores/cite_store.json"
                ),
            },
        }
    },
    "/geoserver/rest/workspaces/topp/coveragestores/states/"
    "coverages/states.json": {
        "coverage": {
            "name": "states",
            "nativeName": "states_grid",
            "title": "Штаты",
            "srs": "EPSG:3857",
            "nativeBoundingBox": {"crs": "EPSG:4326"},
            "store": {
                "@class": "coverageStore",
                "name": "topp:states",
                "href": (
                    "http://example.org/geoserver/rest/workspaces/topp/"
                    "coveragestores/states.json"
                ),
            },
        }
    },
    "/geoserver/rest/workspaces/cite/datastores/cite_store.json": {
        "dataStore": {
            "name": "cite_store",
            "type": "PostGIS",
            "connectionParameters": {
                "entry": [
                    {"@key": "host", "$": "db.example.org"},
                    {"@key": "port", "$": "5432"},
                    {"@key": "database", "$": "catalog"},
                    {"@key": "schema", "$": "public"},
                    {"@key": "user", "$": "gis_reader"},
                    {"@key": "dbtype", "$": "postgis"},
                    {"@key": "passwd", "$": "top-secret"},
                ]
            },
        }
    },
    "/geoserver/rest/workspaces/topp/coveragestores/states.json": {
        "coverageStore": {
            "name": "states",
            "type": "GeoTIFF",
            "connectionParameters": {
                "entry": [
                    {"@key": "url", "$": "file:states.tif"},
                    {"@key": "namespace", "$": "topp"},
                ]
            },
        }
    },
}


class FakeGeoServer:
    """Небольшой HTTP-сервер, имитирующий REST API GeoServer."""

    def __init__(
        self,
        routes: Dict[str, Route],
        login: str = "admin",
        password: str = "geoserver",
    ) -> None:
        self.routes = routes
        self.expected_auth = _auth(login, password)
        self.requests = []
        handler = self._make_handler()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.port = self.server.server_address[1]
        self.url = "http://127.0.0.1:{}/geoserver".format(self.port)

    def _make_handler(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 - HTTP API
                outer.requests.append(self.path)
                if self.headers.get("Authorization") != outer.expected_auth:
                    self.send_response(401)
                    self.send_header(
                        "WWW-Authenticate", 'Basic realm="GeoServer"'
                    )
                    self.end_headers()
                    return

                path = self.path.split("?", 1)[0]
                route = outer.routes.get(path)
                if route is None:
                    self.send_response(404)
                    self.end_headers()
                    return

                status, body, content_type = route
                payload = body if isinstance(body, bytes) else body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format, *args):  # noqa: A002
                pass

        return Handler

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


class NormalizeServerUrlTest(unittest.TestCase):
    def test_adds_scheme_and_strips_trailing_slash(self):
        self.assertEqual(
            normalize_server_url("localhost:8080/geoserver/"),
            "http://localhost:8080/geoserver",
        )

    def test_strips_rest_suffix(self):
        self.assertEqual(
            normalize_server_url("https://example.org/geoserver/rest/"),
            "https://example.org/geoserver",
        )
        self.assertEqual(
            normalize_server_url(
                "https://example.org/geoserver/rest/about/version.json"
            ),
            "https://example.org/geoserver",
        )

    def test_strips_web_interface_suffix(self):
        self.assertEqual(
            normalize_server_url("http://example.org/geoserver/web/"),
            "http://example.org/geoserver",
        )

    def test_rejects_empty_and_unsupported_scheme(self):
        with self.assertRaises(ValueError):
            normalize_server_url("")
        with self.assertRaises(ValueError):
            normalize_server_url("ftp://example.org/geoserver")
        with self.assertRaises(ValueError):
            normalize_server_url("http://")

    def test_rejects_credentials_and_bad_port(self):
        with self.assertRaises(ValueError):
            normalize_server_url(
                "http://admin:geoserver@example.org/geoserver"
            )
        with self.assertRaises(ValueError):
            normalize_server_url("http://example.org:not-a-port/geoserver")


class GeoServerClientTest(unittest.TestCase):
    def setUp(self) -> None:
        self.server: Optional[FakeGeoServer] = None

    def tearDown(self) -> None:
        if self.server is not None:
            self.server.close()

    def _start(
        self,
        routes: Dict[str, Route],
        login: str = "admin",
        password: str = "geoserver",
    ) -> FakeGeoServer:
        self.server = FakeGeoServer(routes, login, password)
        return self.server

    def _routes(self) -> Dict[str, Route]:
        return {
            "/geoserver/rest/about/version.json": _json_route(VERSION),
            "/geoserver/rest/about/status.json": _json_route(STATUS),
            "/geoserver/rest/workspaces.json": _json_route(WORKSPACES),
            "/geoserver/rest/layers.json": _json_route(LAYERS),
            "/geoserver/gwc/rest/layers": _json_route(["cite:roads"]),
        }

    def _layer_routes(self) -> Dict[str, Route]:
        routes = self._routes()
        for path, payload in LAYER_DETAILS.items():
            routes[path] = _json_route(payload)
        return routes

    def _workspace_routes(self) -> Dict[str, Route]:
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            WORKSPACES_WITH_HREF
        )
        for path, payload in WORKSPACE_DETAILS.items():
            routes[path] = _json_route(payload)
        for path, payload in WORKSPACE_STORES.items():
            routes[path] = _json_route(payload)
        return routes

    def _store_routes(self) -> Dict[str, Route]:
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            STORE_WORKSPACES
        )
        for path, payload in STORE_LISTS.items():
            routes[path] = _json_route(payload)
        for path, payload in STORE_DETAILS.items():
            routes[path] = _json_route(payload)
        return routes

    def test_fetch_layers(self):
        server = self._start(self._layer_routes())

        catalog = GeoServerClient(server.url).fetch_layers()

        self.assertEqual(catalog.total, 2)
        self.assertEqual(
            [layer.name for layer in catalog.layers],
            ["cite:roads", "topp:states"],
        )

        roads, states = catalog.layers
        self.assertEqual(roads.resource_name, "roads")
        self.assertEqual(roads.workspace, "cite")
        self.assertEqual(roads.type, "Векторный")
        self.assertEqual(roads.srs, "EPSG:4326")
        self.assertEqual(roads.native_srs, "EPSG:4326")
        self.assertEqual(roads.native_name, "roads_table")
        self.assertEqual(roads.title, "Дороги")
        self.assertEqual(roads.default_style, "line")
        self.assertEqual(roads.styles, ["line", "highway"])
        self.assertEqual(roads.styles_text, "line, highway")
        self.assertEqual(roads.store, "cite_store")
        self.assertEqual(roads.db_type, "postgis")
        self.assertEqual(roads.host, "db.example.org")
        self.assertEqual(roads.port, "5432")
        self.assertEqual(roads.database, "catalog")
        self.assertEqual(roads.schema, "public")
        self.assertEqual(roads.db_user, "gis_reader")
        self.assertEqual(roads.modified, "2024-02-02 10:00:00.000 UTC")
        self.assertEqual(roads.error, "")
        self.assertTrue(roads.in_gwc)
        self.assertEqual(roads.gwc_text, "Да")
        self.assertIn("/geoserver/gwc/rest/layers", server.requests)

        self.assertEqual(states.resource_name, "states")
        self.assertEqual(states.type, "Растровый")
        self.assertEqual(states.srs, "EPSG:3857")
        self.assertEqual(states.native_srs, "EPSG:4326")
        self.assertEqual(states.native_name, "states_grid")
        self.assertEqual(states.title, "Штаты")
        self.assertEqual(states.store, "states")
        # У растрового хранилища нет параметров БД — поля остаются пустыми.
        self.assertEqual(states.db_type, "")
        self.assertEqual(states.host, "")
        self.assertEqual(states.database, "")
        self.assertFalse(states.in_gwc)
        self.assertEqual(states.gwc_text, "Нет")
        self.assertEqual(catalog.warnings, [])

    def test_gwc_failure_marks_layers_as_not_in_gwc(self):
        routes = self._layer_routes()
        routes.pop("/geoserver/gwc/rest/layers")
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_layers()

        self.assertEqual(len(catalog.layers), 2)
        self.assertEqual(
            [layer.in_gwc for layer in catalog.layers], [False, False]
        )
        self.assertEqual(
            [layer.gwc_text for layer in catalog.layers], ["Нет", "Нет"]
        )
        self.assertEqual(catalog.warnings, [])

    def test_gwc_invalid_response_marks_layers_as_not_in_gwc(self):
        routes = self._layer_routes()
        routes["/geoserver/gwc/rest/layers"] = (
            200,
            "<html><body>login</body></html>",
            "text/html",
        )
        server = self._start(routes)
        client = GeoServerClient(server.url)

        self.assertEqual(client.fetch_gwc_layers(), set())
        catalog = client.fetch_layers()

        self.assertTrue(all(not layer.in_gwc for layer in catalog.layers))
        self.assertTrue(all(layer.gwc_text == "Нет" for layer in catalog.layers))
        self.assertEqual(catalog.warnings, [])

    def test_gwc_layers_parser_accepts_object_and_deduplicates(self):
        routes = self._layer_routes()
        routes["/geoserver/gwc/rest/layers"] = _json_route(
            {
                "layers": [
                    "cite:roads",
                    {"name": " cite:roads "},
                    "topp:other",
                    "",
                ]
            }
        )
        server = self._start(routes)
        client = GeoServerClient(server.url)

        self.assertEqual(
            client.fetch_gwc_layers(), {"cite:roads", "topp:other"}
        )
        catalog = client.fetch_layers()
        roads, states = catalog.layers
        self.assertTrue(roads.in_gwc)
        self.assertFalse(states.in_gwc)

    def test_store_parameters_are_requested_once(self):
        routes = self._layer_routes()
        roads_detail = LAYER_DETAILS["/geoserver/rest/layers/cite:roads.json"]
        roads2 = {"layer": dict(roads_detail["layer"], name="roads2")}
        routes["/geoserver/rest/layers/cite:roads2.json"] = _json_route(roads2)
        routes["/geoserver/rest/layers.json"] = _json_route(
            {
                "layers": {
                    "layer": [
                        {"name": "cite:roads"},
                        {"name": "cite:roads2"},
                    ]
                }
            }
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_layers()

        self.assertEqual(len(catalog.layers), 2)
        # Два слоя из одного хранилища не должны запрашивать его дважды.
        store_requests = [
            path
            for path in server.requests
            if path.endswith("/datastores/cite_store.json")
        ]
        self.assertEqual(len(store_requests), 1)
        self.assertTrue(
            all(layer.host == "db.example.org" for layer in catalog.layers)
        )

    def test_native_srs_falls_back_to_native_crs(self):
        routes = self._layer_routes()
        resource_path = (
            "/geoserver/rest/workspaces/cite/datastores/cite_store/"
            "featuretypes/roads.json"
        )
        routes[resource_path] = _json_route(
            {
                "featureType": {
                    "name": "roads",
                    "nativeName": "roads_table",
                    "title": "Дороги",
                    "srs": "EPSG:4326",
                    "nativeCRS": (
                        'PROJCS["WGS 84 / Pseudo-Mercator", '
                        'GEOGCS["WGS 84", AUTHORITY["EPSG","4326"]], '
                        'AUTHORITY["EPSG","3857"]]'
                    ),
                }
            }
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_layers()

        roads = catalog.layers[0]
        self.assertEqual(roads.native_srs, "EPSG:3857")
        # Хранилище берётся из пути ресурса, даже если ссылки store нет.
        self.assertEqual(roads.host, "db.example.org")

    def test_fetch_layers_limit(self):
        server = self._start(self._layer_routes())

        catalog = GeoServerClient(server.url).fetch_layers(limit=1)

        self.assertEqual(catalog.total, 2)
        self.assertEqual(len(catalog.layers), 1)
        self.assertIn("Показаны первые 1 из 2", catalog.warnings[0])

    def test_fetch_layers_detail_failure_keeps_row(self):
        server = self._start(self._routes())

        catalog = GeoServerClient(server.url).fetch_layers()

        self.assertEqual(len(catalog.layers), 2)
        self.assertTrue(all(layer.error for layer in catalog.layers))
        self.assertIn("HTTP 404", catalog.layers[0].error)
        self.assertTrue(
            any("сведения о 2 слоях" in warning for warning in catalog.warnings)
        )

    def test_fetch_layers_empty(self):
        routes = self._routes()
        routes["/geoserver/rest/layers.json"] = _json_route({"layers": ""})
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_layers()

        self.assertEqual(catalog.total, 0)
        self.assertEqual(catalog.layers, [])

    def test_fetch_info(self):
        server = self._start(self._routes())
        client = GeoServerClient(server.url)

        info = client.fetch_info()

        self.assertEqual(info.server_url, server.url)
        self.assertEqual(info.version_number, "2.25.0")
        self.assertEqual(info.version["Java-Version"], "17.0.9")
        self.assertEqual(
            info.status, [("GeoServer", "OK"), ("GeoTools", "OK")]
        )
        self.assertEqual(info.workspaces, ["cite", "topp"])
        self.assertEqual(info.layers, ["cite:roads", "topp:states"])
        self.assertEqual(info.warnings, [])
        self.assertIn("/geoserver/rest/about/version.json", server.requests)
        self.assertIn("/geoserver/rest/layers.json", server.requests)

    def test_status_list_format(self):
        routes = self._routes()
        routes["/geoserver/rest/about/status.json"] = _json_route(
            {
                "statuss": {
                    "status": [
                        {
                            "name": "GeoServer Main",
                            "href": "http://localhost/geoserver/rest/about/status/GeoServer+Main.json",
                        },
                        {
                            "name": "GeoWebCache",
                            "href": "http://localhost/geoserver/rest/about/status/GeoWebCache.json",
                        },
                    ]
                }
            }
        )
        server = self._start(routes)

        info = GeoServerClient(server.url).fetch_info()

        self.assertEqual(
            info.status,
            [("GeoServer Main", "—"), ("GeoWebCache", "—")],
        )

    def test_optional_endpoint_failure_is_a_warning(self):
        routes = self._routes()
        routes["/geoserver/rest/about/status.json"] = (
            500,
            "internal error",
            "text/plain",
        )
        server = self._start(routes)

        info = GeoServerClient(server.url).fetch_info()

        self.assertEqual(info.version_number, "2.25.0")
        self.assertEqual(info.workspaces, ["cite", "topp"])
        self.assertEqual(len(info.warnings), 1)
        self.assertIn("состояние", info.warnings[0])
        self.assertIn("HTTP 500", info.warnings[0])

    def test_empty_workspaces_and_layers(self):
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            {"workspaces": ""}
        )
        routes["/geoserver/rest/layers.json"] = _json_route({"layers": ""})
        server = self._start(routes)

        info = GeoServerClient(server.url).fetch_info()

        self.assertEqual(info.workspaces, [])
        self.assertEqual(info.layers, [])

    def test_lowercase_version_keys_are_normalized(self):
        routes = self._routes()
        routes["/geoserver/rest/about/version.json"] = _json_route(
            {
                "about": {
                    "resource": [
                        {
                            "@name": "GeoServer",
                            "version": "2.26.0",
                            "java-version": "21",
                        }
                    ]
                }
            }
        )
        server = self._start(routes)

        info = GeoServerClient(server.url).fetch_info()

        self.assertEqual(info.version_number, "2.26.0")
        self.assertEqual(info.version["Java-Version"], "21")

    def test_fetch_fonts(self):
        routes = self._routes()
        routes["/geoserver/rest/fonts.json"] = _json_route(
            {
                "fonts": [
                    "Times New Roman",
                    "Arial",
                    "Arial",
                    " Arial Bold ",
                    {"name": "Calibri"},
                    "",
                ]
            }
        )
        server = self._start(routes)
        client = GeoServerClient(server.url)

        self.assertEqual(
            client.fetch_fonts(),
            ["Arial", "Arial Bold", "Calibri", "Times New Roman"],
        )
        self.assertIn("/geoserver/rest/fonts.json", server.requests)

    def test_fetch_fonts_accepts_entry_object(self):
        routes = self._routes()
        routes["/geoserver/rest/fonts.json"] = _json_route(
            {"fonts": {"entry": ["DejaVu Sans", "DejaVu Serif"]}}
        )
        server = self._start(routes)
        client = GeoServerClient(server.url)

        self.assertEqual(
            client.fetch_fonts(), ["DejaVu Sans", "DejaVu Serif"]
        )

    def test_fetch_fonts_empty_list(self):
        routes = self._routes()
        routes["/geoserver/rest/fonts.json"] = _json_route({"fonts": []})
        server = self._start(routes)

        self.assertEqual(GeoServerClient(server.url).fetch_fonts(), [])

    def test_fetch_fonts_invalid_response_raises(self):
        for payload in ({}, {"fonts": "Arial"}, {"fonts": {"bad": []}}):
            with self.subTest(payload=payload):
                routes = self._routes()
                routes["/geoserver/rest/fonts.json"] = _json_route(payload)
                server = self._start(routes)

                with self.assertRaises(GeoServerResponseError):
                    GeoServerClient(server.url).fetch_fonts()

    def test_cp1251_fonts_json_is_decoded(self):
        routes = self._routes()
        raw = '{"fonts":["Arial Полужирный","Arial"]}'.encode("cp1251")
        routes["/geoserver/rest/fonts.json"] = (
            200,
            raw,
            "application/json",
        )
        server = self._start(routes)

        self.assertEqual(
            GeoServerClient(server.url).fetch_fonts(),
            ["Arial", "Arial Полужирный"],
        )

    def test_fetch_fonts_missing_endpoint_raises(self):
        server = self._start({})

        with self.assertRaises(GeoServerResponseError):
            GeoServerClient(server.url).fetch_fonts()

    def test_fetch_workspaces(self):
        server = self._start(self._workspace_routes())

        catalog = GeoServerClient(server.url).fetch_workspaces()

        self.assertEqual(catalog.total, 2)
        self.assertEqual(
            [workspace.name for workspace in catalog.workspaces],
            ["cite", "topp"],
        )
        cite, topp = catalog.workspaces
        self.assertIs(cite.isolated, True)
        self.assertEqual(cite.isolated_text, "Да")
        self.assertEqual(cite.created, "2024-01-15 10:00:00.000 UTC")
        self.assertEqual(cite.data_stores, ["buildings", "roads"])
        self.assertEqual(cite.data_stores_text, "buildings, roads")
        self.assertEqual(cite.coverage_stores, ["dem"])
        self.assertEqual(cite.wms_stores, [])
        self.assertEqual(cite.wms_stores_text, "—")
        self.assertEqual(cite.wmts_stores, ["cache"])
        self.assertEqual(cite.error, "")

        self.assertIs(topp.isolated, False)
        self.assertEqual(topp.isolated_text, "Нет")
        self.assertEqual(topp.created, "2024-01-16 11:00:00.000 UTC")
        self.assertEqual(topp.data_stores, ["states_shapefile"])
        self.assertEqual(topp.coverage_stores, [])
        self.assertEqual(topp.wms_stores, [])
        self.assertEqual(topp.wmts_stores, [])
        self.assertEqual(topp.error, "")
        self.assertEqual(catalog.warnings, [])
        self.assertIn("/geoserver/rest/workspaces.json", server.requests)
        self.assertIn("/geoserver/rest/workspaces/cite.json", server.requests)
        self.assertIn("/geoserver/rest/workspaces/topp.json", server.requests)
        self.assertIn(
            "/geoserver/rest/workspaces/topp/datastores.json",
            server.requests,
        )

    def test_fetch_workspaces_detail_failure_keeps_row(self):
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            WORKSPACES_WITH_HREF
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_workspaces()

        self.assertEqual(len(catalog.workspaces), 2)
        self.assertTrue(
            all(workspace.error for workspace in catalog.workspaces)
        )
        self.assertIn("HTTP 404", catalog.workspaces[0].error)
        self.assertEqual(
            [workspace.isolated_text for workspace in catalog.workspaces],
            ["—", "—"],
        )
        self.assertEqual(catalog.workspaces[0].data_stores_text, "—")
        self.assertTrue(
            any(
                "сведения о 2 рабочих областях" in warning
                for warning in catalog.warnings
            ),
            catalog.warnings,
        )
        self.assertFalse(
            any(path.endswith("/datastores.json") for path in server.requests)
        )

    def test_fetch_workspaces_store_failure_keeps_row(self):
        routes = self._workspace_routes()
        routes["/geoserver/rest/workspaces/cite/datastores.json"] = (
            500,
            "internal error",
            "text/plain",
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_workspaces()

        cite = catalog.workspaces[0]
        self.assertEqual(cite.error, "")
        self.assertEqual(cite.data_stores, [])
        self.assertEqual(cite.data_stores_text, "—")
        self.assertEqual(cite.coverage_stores, ["dem"])
        self.assertEqual(catalog.warnings, [])

    def test_fetch_workspaces_limit(self):
        server = self._start(self._workspace_routes())

        catalog = GeoServerClient(server.url).fetch_workspaces(limit=1)

        self.assertEqual(catalog.total, 2)
        self.assertEqual(len(catalog.workspaces), 2)
        cite, topp = catalog.workspaces
        self.assertEqual(cite.name, "cite")
        self.assertIs(cite.isolated, True)
        self.assertEqual(cite.data_stores, ["buildings", "roads"])
        self.assertEqual(topp.name, "topp")
        self.assertIsNone(topp.isolated)
        self.assertEqual(topp.isolated_text, "—")
        self.assertEqual(topp.created, "")
        self.assertEqual(topp.data_stores, [])
        self.assertEqual(topp.error, "")
        self.assertIn(
            "Подробности получены для первых 1 из 2 рабочих областей",
            catalog.warnings[0],
        )

    def test_fetch_workspaces_empty(self):
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            {"workspaces": ""}
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_workspaces()

        self.assertEqual(catalog.total, 0)
        self.assertEqual(catalog.workspaces, [])
        self.assertEqual(catalog.warnings, [])

    def test_fetch_stores(self):
        server = self._start(self._store_routes())

        catalog = GeoServerClient(server.url).fetch_stores()

        self.assertEqual(catalog.total, 5)
        self.assertEqual(
            [(store.workspace, store.name) for store in catalog.stores],
            [
                ("cite", "roads"),
                ("cite", "dem"),
                ("cite", "remote"),
                ("cite", "tiles"),
                ("topp", "states_shapefile"),
            ],
        )
        stores = {
            (store.workspace, store.name): store
            for store in catalog.stores
        }

        roads = stores[("cite", "roads")]
        self.assertEqual(roads.kind, "Хранилище данных")
        self.assertEqual(roads.type, "PostGIS")
        self.assertIs(roads.enabled, True)
        self.assertEqual(roads.enabled_text, "Да")
        self.assertEqual(roads.description, "Дороги региона")
        self.assertEqual(roads.host, "db.example.org")
        self.assertEqual(roads.port, "5432")
        self.assertEqual(roads.database, "catalog")
        self.assertEqual(roads.schema, "public")
        self.assertEqual(roads.user, "gis_reader")
        self.assertEqual(roads.url, "")
        self.assertEqual(roads.modified, "2024-03-01 12:00:00.000 UTC")
        self.assertEqual(roads.error, "")

        dem = stores[("cite", "dem")]
        self.assertEqual(dem.kind, "Хранилище покрытий")
        self.assertEqual(dem.type, "GeoTIFF")
        self.assertIs(dem.enabled, False)
        self.assertEqual(dem.enabled_text, "Нет")
        self.assertEqual(dem.url, "file:dem.tif")
        self.assertEqual(dem.description, "Цифровая модель рельефа")

        remote = stores[("cite", "remote")]
        self.assertEqual(remote.kind, "WMS-хранилище")
        self.assertEqual(remote.type, "WMS")
        self.assertEqual(remote.user, "wms_user")
        self.assertEqual(remote.url, "https://example.org/wms?service=WMS")
        self.assertEqual(remote.host, "")

        tiles = stores[("cite", "tiles")]
        self.assertEqual(tiles.kind, "WMTS-хранилище")
        self.assertEqual(tiles.type, "WMTS")
        self.assertEqual(tiles.url, "https://example.org/wmts")

        states = stores[("topp", "states_shapefile")]
        self.assertEqual(states.kind, "Хранилище данных")
        self.assertEqual(states.type, "Shapefile")
        self.assertIs(states.enabled, True)
        self.assertEqual(states.url, "file:data/states.shp")
        self.assertEqual(states.description, "")
        self.assertEqual(states.modified, "")
        self.assertEqual(catalog.warnings, [])
        self.assertIn(
            "/geoserver/rest/workspaces/topp/datastores.json",
            server.requests,
        )
        self.assertIn(
            "/geoserver/rest/workspaces/topp/datastores/"
            "states_shapefile.json",
            server.requests,
        )
        self.assertIn(
            "/geoserver/rest/workspaces/cite/datastores/roads.json",
            server.requests,
        )

    def test_fetch_stores_detail_failure_keeps_row(self):
        routes = self._store_routes()
        del routes[
            "/geoserver/rest/workspaces/cite/datastores/roads.json"
        ]
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_stores()

        self.assertEqual(len(catalog.stores), 5)
        roads = catalog.stores[0]
        self.assertEqual(roads.name, "roads")
        self.assertIn("HTTP 404", roads.error)
        self.assertIsNone(roads.enabled)
        self.assertEqual(roads.enabled_text, "—")
        self.assertEqual(roads.type, "")
        self.assertEqual(catalog.stores[1].error, "")
        self.assertIn(
            "Не удалось получить сведения о 1 хранилищах.",
            catalog.warnings,
        )

    def test_fetch_stores_limit(self):
        server = self._start(self._store_routes())

        catalog = GeoServerClient(server.url).fetch_stores(limit=2)

        self.assertEqual(catalog.total, 5)
        self.assertEqual(len(catalog.stores), 5)
        detailed = catalog.stores[:2]
        self.assertEqual(
            [store.name for store in detailed], ["roads", "dem"]
        )
        self.assertTrue(all(store.enabled is not None for store in detailed))
        remote = catalog.stores[2]
        self.assertEqual(remote.name, "remote")
        self.assertEqual(remote.kind, "WMS-хранилище")
        self.assertIsNone(remote.enabled)
        self.assertEqual(remote.enabled_text, "—")
        self.assertEqual(remote.error, "")
        self.assertIn(
            "Подробности получены для первых 2 из 5 хранилищ.",
            catalog.warnings[0],
        )
        self.assertNotIn(
            "/geoserver/rest/workspaces/cite/wmsstores/remote.json",
            server.requests,
        )

    def test_fetch_stores_ignores_list_failure(self):
        routes = self._store_routes()
        del routes["/geoserver/rest/workspaces/cite/wmsstores.json"]
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_stores()

        self.assertEqual(catalog.total, 4)
        self.assertEqual(catalog.warnings, [])
        self.assertNotIn(
            "remote", [store.name for store in catalog.stores]
        )

    def test_fetch_stores_empty(self):
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            {"workspaces": ""}
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_stores()

        self.assertEqual(catalog.total, 0)
        self.assertEqual(catalog.stores, [])
        self.assertEqual(catalog.warnings, [])

    def test_fetch_styles(self):
        routes = self._routes()
        routes["/geoserver/rest/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "line",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/line.json"
                            ),
                        },
                        {
                            "name": "burg",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/burg.json"
                            ),
                        },
                    ]
                }
            }
        )
        routes["/geoserver/rest/styles/burg.json"] = _json_route(
            {
                "style": {
                    "name": "burg",
                    "format": "sld",
                    "languageVersion": {"version": "1.0.0"},
                    "filename": "burg.sld",
                    "dateModified": "2024-03-01 12:00:00.000 UTC",
                }
            }
        )
        routes["/geoserver/rest/styles/line.json"] = _json_route(
            {
                "style": {
                    "name": "line",
                    "format": "sld",
                    "languageVersion": {"version": "1.1.0"},
                    "filename": "line.sld",
                }
            }
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles()

        self.assertEqual(catalog.total, 2)
        self.assertEqual(
            [style.name for style in catalog.styles], ["burg", "line"]
        )
        burg, line = catalog.styles
        self.assertEqual(burg.workspace, "")
        self.assertEqual(burg.workspace_text, "—")
        self.assertEqual(burg.format, "sld")
        self.assertEqual(burg.language_version, "1.0.0")
        self.assertEqual(burg.filename, "burg.sld")
        self.assertEqual(burg.modified, "2024-03-01 12:00:00.000 UTC")
        self.assertEqual(burg.error, "")
        self.assertEqual(line.language_version, "1.1.0")
        self.assertEqual(line.filename, "line.sld")
        self.assertEqual(catalog.warnings, [])
        self.assertIn("/geoserver/rest/styles.json", server.requests)
        self.assertIn("/geoserver/rest/styles/burg.json", server.requests)

    def test_fetch_styles_includes_workspace_styles(self):
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            {
                "workspaces": {
                    "workspace": [
                        {
                            "name": "cite",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes["/geoserver/rest/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "burg",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/burg.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes["/geoserver/rest/styles/burg.json"] = _json_route(
            {"style": {"name": "burg", "format": "sld"}}
        )
        routes["/geoserver/rest/workspaces/cite/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "roads",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite/styles/roads.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes[
            "/geoserver/rest/workspaces/cite/styles/roads.json"
        ] = _json_route(
            {
                "style": {
                    "name": "roads",
                    "workspace": {"name": "cite"},
                    "format": "sld",
                    "languageVersion": "1.1.0",
                    "filename": "roads.sld",
                }
            }
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles()

        self.assertEqual(catalog.total, 2)
        self.assertEqual(
            [style.name for style in catalog.styles], ["burg", "roads"]
        )
        roads = catalog.styles[1]
        self.assertEqual(roads.workspace, "cite")
        self.assertEqual(roads.workspace_text, "cite")
        self.assertEqual(roads.language_version, "1.1.0")
        self.assertEqual(roads.filename, "roads.sld")
        self.assertEqual(catalog.warnings, [])
        self.assertIn(
            "/geoserver/rest/workspaces/cite/styles.json", server.requests
        )
        self.assertIn(
            "/geoserver/rest/workspaces/cite/styles/roads.json",
            server.requests,
        )

    def test_fetch_styles_detail_failure_keeps_row(self):
        routes = self._routes()
        routes["/geoserver/rest/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "burg",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/burg.json"
                            ),
                        },
                        {
                            "name": "line",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/line.json"
                            ),
                        },
                    ]
                }
            }
        )
        routes["/geoserver/rest/styles/burg.json"] = _json_route(
            {"style": {"name": "burg", "format": "sld"}}
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles()

        self.assertEqual(catalog.total, 2)
        self.assertEqual(len(catalog.styles), 2)
        burg, line = catalog.styles
        self.assertEqual(burg.format, "sld")
        self.assertEqual(burg.error, "")
        self.assertIn("HTTP 404", line.error)
        self.assertTrue(
            any(
                "подробности для 1 стилей" in warning
                for warning in catalog.warnings
            ),
            catalog.warnings,
        )

    def test_fetch_styles_limit_keeps_rows_without_details(self):
        routes = self._routes()
        routes["/geoserver/rest/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "burg",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/burg.json"
                            ),
                        },
                        {
                            "name": "line",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/line.json"
                            ),
                        },
                    ]
                }
            }
        )
        routes["/geoserver/rest/styles/burg.json"] = _json_route(
            {"style": {"name": "burg", "format": "sld"}}
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles(limit=1)

        self.assertEqual(catalog.total, 2)
        self.assertEqual(
            [style.name for style in catalog.styles], ["burg", "line"]
        )
        self.assertEqual(catalog.styles[0].format, "sld")
        self.assertEqual(catalog.styles[1].format, "")
        self.assertEqual(catalog.styles[1].error, "")
        self.assertNotIn("/geoserver/rest/styles/line.json", server.requests)
        self.assertTrue(
            any(
                "первых 1 из 2 стилей" in warning
                for warning in catalog.warnings
            ),
            catalog.warnings,
        )

    def test_fetch_styles_empty_and_unavailable_workspaces(self):
        routes = self._routes()
        routes["/geoserver/rest/styles.json"] = _json_route({"styles": ""})
        routes.pop("/geoserver/rest/workspaces.json")
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles()

        self.assertEqual(catalog.total, 0)
        self.assertEqual(catalog.styles, [])
        self.assertEqual(catalog.warnings, [])

    def test_fetch_styles_fallback_path_and_cp1251(self):
        routes = self._routes()
        raw = (
            '{"styles":{"style":[{"name":"Стиль карты"}]}}'.encode("cp1251")
        )
        routes["/geoserver/rest/styles.json"] = (
            200,
            raw,
            "application/json",
        )
        routes[
            "/geoserver/rest/styles/%D0%A1%D1%82%D0%B8%D0%BB%D1%8C%20"
            "%D0%BA%D0%B0%D1%80%D1%82%D1%8B.json"
        ] = (200, raw, "application/json")
        server = self._start(routes)
        client = GeoServerClient(server.url)

        catalog = client.fetch_styles()

        self.assertEqual(len(catalog.styles), 1)
        self.assertEqual(catalog.styles[0].name, "Стиль карты")
        self.assertEqual(catalog.styles[0].format, "")
        # Описание тоже пришло в cp1251, но без поля style — ошибка формата.
        self.assertEqual(
            catalog.styles[0].error,
            "Неожиданный формат описания стиля.",
        )

    def test_fetch_styles_workspace_without_json_suffix(self):
        routes = self._routes()
        routes["/geoserver/rest/styles.json"] = _json_route({"styles": ""})
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            {
                "workspaces": {
                    "workspace": [
                        {
                            "name": "cite",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes["/geoserver/rest/workspaces/cite/styles"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "workspace_only",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite/styles/"
                                "workspace_only.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes[
            "/geoserver/rest/workspaces/cite/styles/workspace_only.json"
        ] = _json_route(
            {
                "style": {
                    "name": "workspace_only",
                    "workspace": "cite",
                    "format": "sld",
                    "languageVersion": {"version": "1.1.0"},
                    "filename": "workspace_only.sld",
                }
            }
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles()

        self.assertEqual(catalog.total, 1)
        self.assertEqual(catalog.warnings, [])
        style = catalog.styles[0]
        self.assertEqual(style.name, "workspace_only")
        self.assertEqual(style.workspace, "cite")
        self.assertEqual(style.language_version, "1.1.0")
        self.assertEqual(style.filename, "workspace_only.sld")
        self.assertIn(
            "/geoserver/rest/workspaces/cite/styles.json", server.requests
        )
        self.assertIn(
            "/geoserver/rest/workspaces/cite/styles", server.requests
        )

    def test_fetch_styles_keeps_global_and_workspace_with_same_name(self):
        routes = self._routes()
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            {
                "workspaces": {
                    "workspace": [
                        {
                            "name": "cite",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes["/geoserver/rest/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "shared",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "styles/shared.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes["/geoserver/rest/styles/shared.json"] = _json_route(
            {"style": {"name": "shared", "format": "sld"}}
        )
        routes["/geoserver/rest/workspaces/cite/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "shared",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite/styles/shared.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes[
            "/geoserver/rest/workspaces/cite/styles/shared.json"
        ] = _json_route(
            {
                "style": {
                    "name": "shared",
                    "workspace": {"name": "cite"},
                    "format": "sld",
                    "filename": "workspace_shared.sld",
                }
            }
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles()

        self.assertEqual(catalog.total, 2)
        self.assertEqual(
            [(style.name, style.workspace) for style in catalog.styles],
            [("shared", ""), ("shared", "cite")],
        )
        self.assertEqual(catalog.styles[0].filename, "")
        self.assertEqual(catalog.styles[1].filename, "workspace_shared.sld")
        self.assertEqual(catalog.warnings, [])

    def test_fetch_styles_uses_workspace_styles_when_global_list_fails(self):
        routes = self._routes()
        routes["/geoserver/rest/styles.json"] = (
            500,
            "internal error",
            "text/plain",
        )
        routes["/geoserver/rest/workspaces.json"] = _json_route(
            {
                "workspaces": {
                    "workspace": [
                        {
                            "name": "cite",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes["/geoserver/rest/workspaces/cite/styles.json"] = _json_route(
            {
                "styles": {
                    "style": [
                        {
                            "name": "only_workspace",
                            "href": (
                                "http://example.org/geoserver/rest/"
                                "workspaces/cite/styles/"
                                "only_workspace.json"
                            ),
                        }
                    ]
                }
            }
        )
        routes[
            "/geoserver/rest/workspaces/cite/styles/only_workspace.json"
        ] = _json_route(
            {
                "style": {
                    "name": "only_workspace",
                    "workspace": "cite",
                    "format": "sld",
                }
            }
        )
        server = self._start(routes)

        catalog = GeoServerClient(server.url).fetch_styles()

        self.assertEqual(catalog.total, 1)
        style = catalog.styles[0]
        self.assertEqual(style.name, "only_workspace")
        self.assertEqual(style.workspace, "cite")
        self.assertEqual(style.format, "sld")
        self.assertTrue(
            any("глобальные стили" in warning for warning in catalog.warnings),
            catalog.warnings,
        )
        self.assertTrue(
            any("HTTP 500" in warning for warning in catalog.warnings),
            catalog.warnings,
        )

    def test_fetch_styles_missing_all_lists_raises_response_error(self):
        server = self._start({})

        with self.assertRaises(GeoServerResponseError):
            GeoServerClient(server.url).fetch_styles()

    def test_fetch_style_sld_global_and_workspace(self):
        global_sld = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<StyledLayerDescriptor version="1.0.0">'
            "<NamedLayer><Name>burg</Name></NamedLayer>"
            "</StyledLayerDescriptor>"
        ).encode("utf-8")
        workspace_sld = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<StyledLayerDescriptor version="1.0.0">'
            "<NamedLayer><Name>test111</Name></NamedLayer>"
            "</StyledLayerDescriptor>"
        ).encode("utf-8")
        routes = self._routes()
        routes["/geoserver/rest/styles/burg.sld"] = (
            200,
            global_sld,
            "application/vnd.ogc.sld+xml",
        )
        routes[
            "/geoserver/rest/workspaces/test1/styles/test111.sld"
        ] = (200, workspace_sld, "application/vnd.ogc.sld+xml")
        server = self._start(routes)
        client = GeoServerClient(server.url)

        self.assertEqual(client.fetch_style_sld("burg"), global_sld)
        self.assertEqual(
            client.fetch_style_sld("test111", "test1"), workspace_sld
        )
        self.assertIn("/geoserver/rest/styles/burg.sld", server.requests)
        self.assertIn(
            "/geoserver/rest/workspaces/test1/styles/test111.sld",
            server.requests,
        )

    def test_fetch_style_sld_encodes_name(self):
        content = b"<StyledLayerDescriptor/>"
        routes = self._routes()
        routes["/geoserver/rest/styles/my%20style.sld"] = (
            200,
            content,
            "application/vnd.ogc.sld+xml",
        )
        server = self._start(routes)

        result = GeoServerClient(server.url).fetch_style_sld(" my style ")

        self.assertEqual(result, content)
        self.assertIn(
            "/geoserver/rest/styles/my%20style.sld", server.requests
        )

    def test_fetch_style_sld_rejects_empty_html_and_plain_text(self):
        routes = self._routes()
        routes["/geoserver/rest/styles/empty.sld"] = (
            200,
            b" \n",
            "application/vnd.ogc.sld+xml",
        )
        routes["/geoserver/rest/styles/html.sld"] = (
            200,
            b"<!DOCTYPE html><html><body>login</body></html>",
            "text/html",
        )
        routes["/geoserver/rest/styles/plain.sld"] = (
            200,
            "not xml",
            "text/plain",
        )
        server = self._start(routes)
        client = GeoServerClient(server.url)

        for name in ("empty", "html", "plain"):
            with self.subTest(name=name):
                with self.assertRaises(GeoServerResponseError):
                    client.fetch_style_sld(name)
        with self.assertRaises(ValueError):
            client.fetch_style_sld("  ")

    def test_fetch_style_sld_missing_raises_response_error(self):
        server = self._start(self._routes())

        with self.assertRaises(GeoServerResponseError) as context:
            GeoServerClient(server.url).fetch_style_sld("missing")

        self.assertIn("SLD-стиль", str(context.exception))
        self.assertIn("HTTP 404", str(context.exception))

    def test_wrong_password_raises_auth_error(self):
        server = self._start({}, login="admin", password="another")
        client = GeoServerClient(server.url, "admin", "geoserver")

        with self.assertRaises(GeoServerAuthError):
            client.fetch_info()

    def test_missing_rest_endpoint_raises_response_error(self):
        server = self._start({})
        client = GeoServerClient(server.url)

        with self.assertRaises(GeoServerResponseError):
            client.fetch_info()

    def test_html_instead_of_json_raises_response_error(self):
        server = self._start(
            {
                "/geoserver/rest/about/version.json": (
                    200,
                    "<html><body>login</body></html>",
                    "text/html",
                )
            }
        )
        client = GeoServerClient(server.url)

        with self.assertRaises(GeoServerResponseError):
            client.fetch_info()

    def test_connection_refused_raises_connection_error(self):
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()

        client = GeoServerClient(
            "http://127.0.0.1:{}/geoserver".format(port), timeout=1
        )

        with self.assertRaises(GeoServerConnectionError):
            client.fetch_info()


if __name__ == "__main__":
    unittest.main()
