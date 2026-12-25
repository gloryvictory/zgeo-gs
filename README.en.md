# ZGeo-GS

QGIS plugin for administering and using GeoServer through its REST API and OWS
services. [Русская версия README](README.md) The plugin has no third-party Python dependencies and works with
QGIS 3.16+ and QGIS 4.x. The interface is available in Russian and English;
the language button on the panel shows the target language (`En` while Russian
is active, `Ru` while English is active).

![Language toggle Ru/En](docs/screenshots/language-toggle-ru-en.gif)

## Features

- **Connection**: GeoServer URL, Basic authentication, saved credentials, live
  status, and the plugin version at the end of the panel title:
  `ZGeo-GS — GeoServer 0.17.0`.
- **Information**: GeoServer version, Git revision, build time, Java/OS
  details, status warnings.
- **Layers**: catalog with workspace, type, SRS, native SRS, title, native
  name, default style and styles, store/DB details, GWC presence, search,
  sorting, Excel/HTML export.
- **Layer preview**: `Preview (GetMap)` for layers, layer groups and styles.
  It builds a WMS `GetMap` URL from the object's bounding box and CRS, with a
  world fallback in EPSG:4326. An OpenLayers web preview URL helper is also
  available (`preview.openlayers_preview_url`).
- **Adding layers**: WMS, WFS and WMTS can be added directly or through the
  `With options…` dialog. The dialog selects CRS, format, version, and one or
  more layers at once; parameters are persisted per OWS kind in QSettings
  (`zgeogs/layer_add/<kind>/...`). WMTS uses GeoWebCache capabilities and can
  prefer a CRS/format when choosing a TileMatrixSet.
- **Fonts**: GeoServer font list with search and Excel/HTML export.
- **Styles**: list, download SLD (`Export → SLD`), import an SLD file, edit
  and overwrite SLD XML, copy a style under a new name, assign a default style
  to a layer, and preview a style. Uploads use
  `POST /rest/styles?name=...` or
  `PUT /rest/workspaces/{ws}/styles/{name}` with
  `application/vnd.ogc.sld+xml`; default-style assignment uses
  `PUT /rest/layers/{layer}`.
- **Workspaces, Stores, Layer Groups, Resources**: detailed catalogs with
  search, sorting and Excel/HTML exports.
- **GWC Cache**: tile layers, gridsets, disk quota, MIME formats, enabled
  state, cache size, last truncate, and `Seed cache…`/`Clear layer cache`
  actions through `/gwc/rest`.
- **Exports**: Excel (`.xlsx` with multiple sheets) and HTML tables, plus SLD
  for styles. All list tabs support quick search and sorting.
- **Live language switch**: every widget, menu, header, status line and
  message switches between Russian and English without reloading the plugin.

## Project structure

- `geoserver_client.py` — compatibility facade.
- `geoserver_core/` — REST client split by domain: `base`, `models`, `core`,
  `workspaces`, `stores`, `layers`, `layer_groups`, `resources`, `gwc`,
  `styles`, `client`.
- `panel.py`, `panel_tasks.py`, `panel_actions.py`, `panel_builders.py` —
  dock panel, background QgsTasks, action controllers and HTML builders.
- `layers_tab.py`, `layer_add.py`, `layer_add_dialog.py`, `preview.py` —
  layer catalog, OWS URI builders, options dialog, preview URLs.
- `styles_tab.py`, `style_dialogs.py`, `style_export.py` — style operations.
- `gwc_tab.py`, `wmts.py`, `table_tab.py`, `i18n.py`, `ui_i18n.py` — cache,
  WMTS parser, shared table UI and localization.
- `scripts/build_zip.py` — builds `dist/zgeo-gs-<version>.zip`.
- `scripts/capture_docs.py` — regenerates documentation screenshots/GIF from a
  running GeoServer using QGIS Python and Pillow from QGIS.

## Screenshots

![Connection](docs/screenshots/01-connection.png)
![Layers](docs/screenshots/03-layers.png)
![Styles](docs/screenshots/05-styles.png)
![GWC cache](docs/screenshots/10-gwc.png)

All tab screenshots are in `docs/screenshots/`.

## Installation

Download `zgeo-gs-<version>.zip` from the latest GitHub Release, or build it:

```powershell
cd zgeo-gs
python scripts/build_zip.py
```

Install the ZIP in QGIS via **Plugins → Manage and Install Plugins → Install
from ZIP**, or unpack `zgeo_gs/` into the QGIS plugins directory. The folder
name in the profile must be `zgeo_gs`.

## Development and tests

```powershell
cd zgeo-gs
python -m ruff check .
python -m compileall -q .
python -m coverage run --source=. -m unittest discover -s tests -p "test_*.py"
python -m coverage report -m
python scripts/build_zip.py
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QPA_FONTDIR = "C:\Windows\Fonts"
& "C:\Program Files\QGIS 4.2.3\bin\python-qgis.bat" .\tests\qgis_smoke.py
```

CI (`.github/workflows/ci.yml`) runs on every push/PR: ruff, compileall, unit
tests with coverage, offscreen smoke for QGIS 3.44 and QGIS 4.4 in Docker, and
ZIP build/upload. `.github/workflows/integration.yml` starts GeoServer 2.25.2
in Docker and runs optional integration tests.

Optional integration tests are skipped unless `ZGEOGS_INTEGRATION_URL` is set:

```powershell
$env:ZGEOGS_INTEGRATION_URL = "http://127.0.0.1:8080/geoserver"
$env:ZGEOGS_INTEGRATION_LOGIN = "admin"
$env:ZGEOGS_INTEGRATION_PASSWORD = "geoserver"
python -m unittest tests.test_geoserver_integration -v
```

## Known limitations

- GWC REST `/layers/{layer}.json` may not include the actual cache size on disk
  or a full seed/truncate history; unavailable fields are shown as `—`.
- Detail fetching in catalogs is limited to the first `MAX_*_DETAILS` objects by
  default (`limit=0` disables the limit), which can be slow for large catalogs.
- WMS GetMap preview opens in the system browser and uses WMS 1.1.1 axis order.
  Layers without `latLonBoundingBox` use native bounds/SRS; without any bounds
  it falls back to the whole world in EPSG:4326.
- Style preview requires a layer using that style to be loaded in the Layers
  tab.
- Default-style assignment modifies GeoServer configuration and requires admin
  or workspace-admin rights; the plugin keeps no undo/history.
- SLD upload does not pre-validate the style locally; GeoServer validation
  errors are returned as REST error messages.
- XML SLD editing works with text SLD styles returned by GeoServer; raster
  styles (e.g. GeoTIFF) and style deletion are not exposed in the UI.
- Live localization translates plugin UI strings; error details returned by
  GeoServer in HTTP bodies are shown as received.
- WFS `outputFormat` and WMTS preferred format/CRS are best-effort selections
  and depend on GeoServer/QGIS capabilities.

## License

MIT. See `LICENSE`.
