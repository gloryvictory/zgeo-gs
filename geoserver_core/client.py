"""Сборный класс GeoServerClient из доменных mixin-модулей."""

from __future__ import annotations

from .base import (
    DEFAULT_LOGIN,
    DEFAULT_PASSWORD,
    DEFAULT_TIMEOUT,
    normalize_server_url,
)
from .core import _CoreMixin
from .gwc import _GwcMixin
from .layer_groups import _LayerGroupsMixin
from .layers import _LayersMixin
from .resources import _ResourcesMixin
from .stores import _StoresMixin
from .styles import _StylesMixin
from .workspaces import _WorkspacesMixin


class GeoServerClient(
    _CoreMixin,
    _WorkspacesMixin,
    _LayersMixin,
    _LayerGroupsMixin,
    _StoresMixin,
    _ResourcesMixin,
    _GwcMixin,
    _StylesMixin,
):
    """Клиент GeoServer REST API (слои, стили, GWC, ресурсы)."""

    def __init__(
        self,
        server: str,
        login: str = DEFAULT_LOGIN,
        password: str = DEFAULT_PASSWORD,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.server_url = normalize_server_url(server)
        self.login = (login or "").strip()
        self.password = password or ""
        self.timeout = timeout
        self.rest_url = self.server_url + "/rest"
