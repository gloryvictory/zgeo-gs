"""Экспорт таблиц слоёв, шрифтов и стилей в Excel и HTML без внешних зависимостей.

Модуль не зависит от QGIS: его можно тестировать обычным интерпретатором.
Файл ``.xlsx`` собирается вручную из XML-частей внутри ZIP-контейнера, а HTML
представляет собой автономную страницу с оформленной таблицей.
"""

from __future__ import annotations

import re
import zipfile
from datetime import datetime
from html import escape as html_escape
from typing import Optional, Sequence

try:
    from .i18n import is_english, tr_format, tr_text
except ImportError:  # автономный импорт в тестах без пакета
    from i18n import is_english, tr_format, tr_text

__all__ = ["suggested_filename", "write_html", "write_xlsx"]

# Символы, недопустимые в XML 1.0. Excel отказывается открывать книгу,
# если такие символы попали в ячейку.
_INVALID_XML = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]"
)

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

_WORKBOOK_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="2">
<font><sz val="11"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><name val="Calibri"/></font>
</fonts>
<fills count="3">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE8EEF7"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="2">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def suggested_filename(extension: str, prefix: str = "layers") -> str:
    """Имя файла экспорта с отметкой времени.

    ``prefix`` задаёт часть имени после ``geoserver-`` (``layers`` для слоёв,
    ``fonts`` для шрифтов, ``styles`` для стилей).
    """

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    clean_prefix = prefix.strip("-") or "layers"
    return "geoserver-{}-{}.{}".format(
        clean_prefix, stamp, extension.lstrip(".")
    )


def _xml_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = _INVALID_XML.sub("", text)
    return html_escape(text, quote=False)


def _column_letter(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _column_width(
    headers: Sequence[str], rows: Sequence[Sequence[str]], index: int
) -> int:
    longest = len(str(headers[index])) if index < len(headers) else 0
    for row in rows:
        if index < len(row):
            longest = max(longest, len(str(row[index])))
    return min(50, max(10, longest + 2))


def _cell(reference: str, value: object, style: int = 0) -> str:
    style_attr = ' s="{}"'.format(style) if style else ""
    return (
        '<c r="{}"{} t="inlineStr">'
        '<is><t xml:space="preserve">{}</t></is></c>'
    ).format(reference, style_attr, _xml_text(value))


def _sheet_xml(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
) -> str:
    column_count = len(headers)
    last_column = _column_letter(max(column_count - 1, 0))
    total_rows = len(rows) + 1

    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main">',
        '<dimension ref="A1:{}{}"/>'.format(last_column, total_rows),
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
        'state="frozen"/></sheetView></sheetViews>',
        '<sheetFormatPr defaultRowHeight="15"/>',
        "<cols>",
    ]
    for index in range(column_count):
        parts.append(
            '<col min="{0}" max="{0}" width="{1}" customWidth="1"/>'.format(
                index + 1, _column_width(headers, rows, index)
            )
        )
    parts.append("</cols>")
    parts.append("<sheetData>")

    parts.append('<row r="1" ht="20" customHeight="1">')
    for column, header in enumerate(headers):
        parts.append(_cell("{}{}".format(_column_letter(column), 1), header, 1))
    parts.append("</row>")

    for row_number, values in enumerate(rows, start=2):
        parts.append('<row r="{}">'.format(row_number))
        for column in range(column_count):
            value = values[column] if column < len(values) else ""
            parts.append(
                _cell(
                    "{}{}".format(_column_letter(column), row_number),
                    value,
                )
            )
        parts.append("</row>")

    parts.append("</sheetData>")
    if column_count:
        parts.append(
            '<autoFilter ref="A1:{}{}"/>'.format(last_column, total_rows)
        )
    parts.append("</worksheet>")
    return "".join(parts)


def _workbook_xml(sheet_name: str) -> str:
    raw = _INVALID_XML.sub("", sheet_name or "")[:31] or tr_text("Лист1")
    name = html_escape(raw, quote=True)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/'
        '2006/relationships">'
        '<sheets><sheet name="{}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    ).format(name)


def write_xlsx(
    path: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    sheet_name: Optional[str] = None,
) -> None:
    """Сохранить таблицу в книгу Excel (``.xlsx``)."""

    if sheet_name is None:
        sheet_name = tr_text("Слои")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("xl/workbook.xml", _workbook_xml(sheet_name))
        archive.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        archive.writestr("xl/styles.xml", _STYLES)
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            _sheet_xml(headers, rows),
        )


def write_html(
    path: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    title: Optional[str] = None,
) -> None:
    """Сохранить таблицу в автономную HTML-страницу."""

    if title is None:
        title = tr_text("Слои GeoServer")
    parts = [
        "<!DOCTYPE html>",
        '<html lang="{}">'.format("en" if is_english() else "ru"),
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>{}</title>".format(html_escape(title)),
        "<style>",
        "body { font-family: 'Segoe UI', Arial, sans-serif; "
        "margin: 24px; color: #222; background: #fff; }",
        "h1 { font-size: 20px; margin: 0 0 6px; }",
        ".meta { color: #777; font-size: 12px; margin: 0 0 16px; }",
        "table { border-collapse: collapse; width: 100%; font-size: 13px; }",
        "th, td { border: 1px solid #d6dbe1; padding: 6px 9px; "
        "text-align: left; vertical-align: top; }",
        "thead th { background: #eef2f7; position: sticky; top: 0; }",
        "tbody tr:nth-child(even) { background: #fafbfc; }",
        "</style>",
        "</head>",
        "<body>",
        "<h1>{}</h1>".format(html_escape(title)),
        '<p class="meta">{}</p>'.format(
            html_escape(
                tr_format(
                    "Сформировано {} · строк: {}",
                    datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
                    len(rows),
                )
            )
        ),
        "<table>",
        "<thead><tr>",
    ]
    for header in headers:
        parts.append("<th>{}</th>".format(html_escape(str(header))))
    parts.append("</tr></thead>")
    parts.append("<tbody>")
    for values in rows:
        parts.append("<tr>")
        for column in range(len(headers)):
            value = values[column] if column < len(values) else ""
            parts.append("<td>{}</td>".format(html_escape(str(value))))
        parts.append("</tr>")
    parts.append("</tbody>")
    parts.append("</table>")
    parts.append("</body>")
    parts.append("</html>")

    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(parts))
