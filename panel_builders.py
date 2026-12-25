"""Строители HTML-представлений для панели ZGeo-GS."""

from __future__ import annotations

from html import escape

from .geoserver_client import GeoServerInfo
from .i18n import tr_format, tr_text

CONNECTED_COLOR = "#2e9e44"
ERROR_COLOR = "#d9534f"
WARNING_COLOR = "#b8860b"
MUTED_COLOR = "#888888"


def format_info_html(info: GeoServerInfo, updated_text: str) -> str:
    parts = [
        "<html><body style='font-family: sans-serif; font-size: 10pt;'>",
        "<h2 style='margin-top:0;'>GeoServer</h2>",
        "<table cellspacing='0' cellpadding='4' "
        "style='border-collapse: collapse;'>",
    ]

    rows = (
        (tr_text("Сервер"), info.server_url),
        (tr_text("Версия GeoServer"), info.version.get("Version", "")),
        (tr_text("Git-ревизия"), info.version.get("Git-Revision", "")),
        (tr_text("Сборка"), info.version.get("Build-Timestamp", "")),
        ("Java", info.version.get("Java-Version", "")),
        (
            tr_text("Операционная система"),
            info.version.get("Operating-System", ""),
        ),
        (tr_text("Обновлено"), updated_text),
    )
    for label, value in rows:
        if not value:
            continue
        parts.append(
            "<tr><td style='color:{}; padding-right:14px;'>{}</td>"
            "<td><b>{}</b></td></tr>".format(
                MUTED_COLOR, escape(label), escape(value)
            )
        )
    parts.append("</table>")

    parts.append("<h3>{}</h3>".format(tr_text("Компоненты и состояние")))
    if info.status:
        if all(status == "—" for _, status in info.status):
            shown = [name for name, _ in info.status[:50]]
            parts.append(
                "<p>{}</p>".format(
                    ", ".join(escape(name) for name in shown)
                )
            )
            if len(info.status) > len(shown):
                parts.append(
                    "<p style='color:{}'>{}</p>".format(
                        MUTED_COLOR,
                        escape(
                            tr_format(
                                "… и ещё {}.",
                                len(info.status) - len(shown),
                            )
                        ),
                    )
                )
            parts.append(
                "<p style='color:{}'>{}</p>".format(
                    MUTED_COLOR,
                    escape(
                        tr_text(
                            "Сервер вернул список компонентов "
                            "без детального статуса."
                        )
                    ),
                )
            )
        else:
            parts.append(
                "<table cellspacing='0' cellpadding='4' "
                "style='border-collapse: collapse;'>"
            )
            for name, status in info.status:
                normalized = status.strip().upper()
                if normalized in (
                    "OK",
                    "AVAILABLE",
                    "RUNNING",
                    "READY",
                    "STARTED",
                ):
                    color = CONNECTED_COLOR
                elif normalized in (
                    "ERROR",
                    "FAILED",
                    "DOWN",
                    "UNAVAILABLE",
                    "STOPPED",
                ):
                    color = ERROR_COLOR
                else:
                    color = MUTED_COLOR
                parts.append(
                    "<tr><td style='padding-right:14px;'>{}</td>"
                    "<td style='color:{}'><b>{}</b></td></tr>".format(
                        escape(name), color, escape(status)
                    )
                )
            parts.append("</table>")
    else:
        parts.append(
            "<p style='color:{}'>{}</p>".format(
                MUTED_COLOR, escape(tr_text("Состояние не получено."))
            )
        )

    parts.append(
        "<h3>{} "
        "<span style='color:{}; font-weight:normal;'>({})</span></h3>".format(
            escape(tr_text("Рабочие области")),
            MUTED_COLOR,
            len(info.workspaces),
        )
    )
    if info.workspaces:
        shown = info.workspaces[:100]
        parts.append(
            "<p>{}</p>".format(
                ", ".join(escape(name) for name in shown)
            )
        )
        if len(info.workspaces) > len(shown):
            parts.append(
                "<p style='color:{}'>{}</p>".format(
                    MUTED_COLOR,
                    escape(
                        tr_format(
                            "… и ещё {}.",
                            len(info.workspaces) - len(shown),
                        )
                    ),
                )
            )
    else:
        parts.append(
            "<p style='color:{}'>{}</p>".format(
                MUTED_COLOR,
                escape(tr_text("Рабочие области не найдены.")),
            )
        )

    parts.append(
        "<h3>{} "
        "<span style='color:{}; font-weight:normal;'>({})</span></h3>".format(
            escape(tr_text("Слои")), MUTED_COLOR, len(info.layers)
        )
    )
    if info.layers:
        shown = info.layers[:200]
        parts.append(
            "<p style='font-family: monospace;'>{}</p>".format(
                "<br>".join(escape(name) for name in shown)
            )
        )
        if len(info.layers) > len(shown):
            parts.append(
                "<p style='color:{}'>{}</p>".format(
                    MUTED_COLOR,
                    escape(
                        tr_format(
                            "… и ещё {}.",
                            len(info.layers) - len(shown),
                        )
                    ),
                )
            )
    else:
        parts.append(
            "<p style='color:{}'>{}</p>".format(
                MUTED_COLOR, escape(tr_text("Слои не найдены."))
            )
        )

    if info.warnings:
        parts.append(
            "<h3>{}</h3><ul>".format(escape(tr_text("Предупреждения")))
        )
        for warning in info.warnings:
            parts.append(
                "<li style='color:#b8860b;'>{}</li>".format(
                    escape(tr_text(warning))
                )
            )
        parts.append("</ul>")

    parts.append(
        "<p style='color:{}; font-size:9pt;'>REST: GET "
        "/rest/about/version.json, /rest/about/status.json, "
        "/rest/workspaces.json, /rest/layers.json</p>".format(
            MUTED_COLOR
        )
    )
    parts.append("</body></html>")
    return "".join(parts)
