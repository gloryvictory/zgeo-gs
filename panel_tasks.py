"""Фоновые задачи QGIS для запросов к GeoServer."""

from __future__ import annotations

from typing import List, Optional

from qgis.core import QgsTask

from .geoserver_client import (
    GeoServerClient,
    GeoServerError,
    GeoServerInfo,
    GwcCatalog,
    LayerCatalog,
    LayerGroupCatalog,
    ResourceCatalog,
    StoreCatalog,
    StyleCatalog,
    WorkspaceCatalog,
)
from .i18n import tr_text


class InfoTask(QgsTask):
    """Фоновый запрос информации из REST API GeoServer."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: запрос к GeoServer"))
        self.client = client
        self.info: Optional[GeoServerInfo] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.info = self.client.fetch_info()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class LayersTask(QgsTask):
    """Фоновая загрузка слоёв и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка слоёв"))
        self.client = client
        self.catalog: Optional[LayerCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_layers()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class FontsTask(QgsTask):
    """Фоновая загрузка списка шрифтов GeoServer."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка шрифтов"))
        self.client = client
        self.fonts: Optional[List[str]] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.fonts = self.client.fetch_fonts()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class StylesTask(QgsTask):
    """Фоновая загрузка стилей GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка стилей"))
        self.client = client
        self.catalog: Optional[StyleCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_styles()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class WorkspacesTask(QgsTask):
    """Фоновая загрузка рабочих областей GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка рабочих областей"))
        self.client = client
        self.catalog: Optional[WorkspaceCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_workspaces()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class StoresTask(QgsTask):
    """Фоновая загрузка хранилищ GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка хранилищ"))
        self.client = client
        self.catalog: Optional[StoreCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_stores()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class LayerGroupsTask(QgsTask):
    """Фоновая загрузка групп слоёв GeoServer и сведений о них."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка групп слоёв"))
        self.client = client
        self.catalog: Optional[LayerGroupCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_layer_groups()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class ResourcesTask(QgsTask):
    """Фоновая загрузка ресурсов GeoServer (типов объектов и покрытий)."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка ресурсов"))
        self.client = client
        self.catalog: Optional[ResourceCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_resources()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True


class GwcCacheTask(QgsTask):
    """Фоновая загрузка слоёв, gridsets и квоты GeoWebCache."""

    def __init__(self, client: GeoServerClient) -> None:
        super().__init__(tr_text("ZGeo-GS: загрузка кэша GWC"))
        self.client = client
        self.catalog: Optional[GwcCatalog] = None
        self.error = ""

    def run(self) -> bool:
        try:
            self.catalog = self.client.fetch_gwc_cache()
        except GeoServerError as error:
            self.error = str(error)
            return False
        except Exception as error:  # noqa: BLE001 - задача не должна падать
            self.error = "Непредвиденная ошибка: {}".format(error)
            return False
        return True
