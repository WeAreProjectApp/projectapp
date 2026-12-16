"""Draw validated editorial HTML using ReportLab's wrapping and splitting.

The existing canvas/page-state infrastructure keeps covers and footers. Only
the rich block is handed to Platypus; it never fetches files or remote assets.
"""
import copy
import re
import xml.etree.ElementTree as ET
from html import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT, TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Flowable, Paragraph, LongTable, TableStyle, Spacer

from content.services.editorial_format import FORMAT, parse_html, render_source, style_properties


_CONTENT_BLOCK_TAGS = frozenset({
    'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'blockquote', 'div', 'hr', 'ol', 'ul', 'pre', 'table',
})


class _QuotedFlowable(Flowable):
    """Paint a themed left rule on each fragment of an editorial quote."""

    def __init__(self, content, rules):
        super().__init__()
        self.content = content
        self.rules = rules
        self.trailing_space = None

    @classmethod
    def decorate(cls, flow, rule):
        if isinstance(flow, cls):
            return cls(flow.content, (*flow.rules, rule))
        return cls(flow, (rule,))

    def wrap(self, width, height):
        self.width, self.height = self.content.wrapOn(getattr(self, 'canv', None), width, height)
        return self.width, self.height

    def split(self, width, height):
        parts = self.content.splitOn(getattr(self, 'canv', None), width, height)
        return [_QuotedFlowable(part, self.rules) for part in parts]

    def minWidth(self):
        return self.content.minWidth()

    def getSpaceBefore(self):
        return self.content.getSpaceBefore()

    def getSpaceAfter(self):
        return self.content.getSpaceAfter()

    def draw(self):
        self.content.drawOn(self.canv, 0, 0)
        space = self.getSpaceAfter() if self.trailing_space is None else self.trailing_space
        self.canv.saveState()
        for left, color, continues in self.rules:
            gap = space if continues else 0
            self.canv.setFillColor(color)
            self.canv.rect(left, -gap, 3, self.height + gap, fill=1, stroke=0)
        self.canv.restoreState()


def _inline(element):
    result = escape(element.text or '')
    for child in element:
        tag = child.tag
        inside = _inline(child)
        attrs = style_properties(child.attrib.get('style', ''))
        if tag in ('strong', 'b'): value = f'<b>{inside}</b>'
        elif tag in ('em', 'i'): value = f'<i>{inside}</i>'
        elif tag in ('s', 'del', 'strike'): value = f'<strike>{inside}</strike>'
        elif tag == 'u': value = f'<u>{inside}</u>'
        elif tag == 'br': value = '<br/>'
        elif tag == 'a' and child.attrib.get('href'): value = f'<link href="{escape(child.attrib["href"], quote=True)}" color="#059669"><u>{inside}</u></link>'
        elif tag == 'code': value = f'<font name="Courier">{inside}</font>'
        else: value = inside
        if attrs.get('color'): value = f'<font color="{_pdf_color(attrs["color"])}">{value}</font>'
        if attrs.get('background-color'): value = f'<font backColor="{_pdf_color(attrs["background-color"])}">{value}</font>'
        result += value + escape(child.tail or '')
    return result


def _pdf_color(value):
    if value == 'transparent': return '#ffffff'
    rgb = re.fullmatch(r'rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)', value)
    if rgb: return '#%02x%02x%02x' % tuple(min(255, int(part)) for part in rgb.groups())
    return value


def _style(element, font, size, color, indent=0, align='left'):
    align = style_properties(element.attrib.get('style', '')).get('text-align', align)
    return ParagraphStyle('editorial', fontName=font, fontSize=size, leading=size * 1.5,
                          textColor=color, alignment={'left': TA_LEFT, 'center': TA_CENTER, 'right': TA_RIGHT, 'justify': TA_JUSTIFY}[align],
                          leftIndent=indent, spaceAfter=6, allowWidows=0, allowOrphans=0)


def _layout_table(rows):
    """Place cells on the logical grid before selecting column widths."""
    placements = []
    occupied = set()
    for row_index, row in enumerate(rows):
        column = 0
        for cell in row:
            colspan = int(cell.attrib.get('colspan', 1))
            rowspan = int(cell.attrib.get('rowspan', 1))
            while any((index, row_index) in occupied for index in range(column, column + colspan)):
                column += 1
            placements.append((column, row_index, colspan, rowspan, cell))
            occupied.update(
                (x, y)
                for x in range(column, column + colspan)
                for y in range(row_index, row_index + rowspan)
            )
            column += colspan
    return placements


def _wrap_inline_content(element):
    """Group direct inline content without dropping text between blocks."""
    container = ET.Element(element.tag, element.attrib)
    inline_run = ET.Element('p')
    inline_run.text = element.text
    for child in element:
        node = copy.deepcopy(child)
        if node.tag in _CONTENT_BLOCK_TAGS:
            if len(inline_run) or (inline_run.text or '').strip():
                container.append(inline_run)
            inline_run = ET.Element('p')
            inline_run.text, node.tail = node.tail, None
            container.append(node)
        else:
            inline_run.append(node)
    if len(inline_run) or (inline_run.text or '').strip():
        container.append(inline_run)
    return container


def _editorial_table(element, width, font, size, color, theme, align):
    from content.services.pdf_utils import _font, _table_col_widths

    rows = [
        row for group in element
        for row in ([group] if group.tag == 'tr' else list(group))
        if row.tag == 'tr'
    ]
    placements = _layout_table(rows)
    if not placements:
        return None
    count = max(column + colspan for column, _, colspan, _, _ in placements)
    header_count = sum(len(group) for group in element if group.tag == 'thead')
    if not header_count and any(cell.tag == 'th' for cell in rows[0]):
        header_count = 1
    widths = [width / count] * count
    if theme:
        labels = [[''] * count for _ in rows]
        for column, row, colspan, _, cell in placements:
            if colspan == 1:
                labels[row][column] = ' '.join(''.join(cell.itertext()).split())
        widths = _table_col_widths(labels[0], labels[1:], width, 6)

    data = [[''] * count for _ in rows]
    spans = []
    for column, row, colspan, rowspan, cell in placements:
        header = theme is not None and row < header_count
        cell_font = _font('bold') if header else font
        cell_color = (theme.table_header_text if header else theme.table_body_text) if theme else color
        cell_size = (9 if header else 8) if theme else size - 1
        cell_width = max(1, sum(widths[column:column + colspan]) - 12)
        content = _flowables(_wrap_inline_content(cell), cell_width, cell_font, cell_size, cell_color,
                             table_theme=theme, align=align)
        data[row][column] = content or [
            Paragraph(_inline(cell) or ' ', _style(cell, cell_font, cell_size, cell_color, align=align)),
        ]
        if colspan > 1 or rowspan > 1:
            spans.append(('SPAN', (column, row), (column + colspan - 1, min(row + rowspan, len(rows)) - 1)))

    padding = 4 if theme else 5
    styles = [
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), padding),
        ('BOTTOMPADDING', (0, 0), (-1, -1), padding),
    ]
    if theme:
        if header_count:
            styles.append(('BACKGROUND', (0, 0), (-1, header_count - 1), theme.table_header_bg))
        for row in range(header_count, len(rows)):
            background = theme.table_stripe_bg if (row - header_count) % 2 == 0 else theme.table_row_bg
            styles.extend([
                ('BACKGROUND', (0, row), (-1, row), background),
                ('LINEBELOW', (0, row), (-1, row), 0.4, theme.table_border_color),
            ])
    else:
        styles.append(('GRID', (0, 0), (-1, -1), .5, colors.HexColor('#94a3b8')))
    table = LongTable(
        data, colWidths=widths, repeatRows=header_count, hAlign='LEFT', splitInRow=int(theme is not None),
    )
    table.setStyle(TableStyle(styles + spans))
    return table


def _flowables(root, width, font, size, color, indent=0, *, table_theme=None, align='left'):
    from content.services.pdf_utils import _font
    align = style_properties(root.attrib.get('style', '')).get('text-align', align)
    result = []
    if root.text and root.text.strip():
        result.append(Paragraph(escape(root.text), _style(root, font, size, color, indent, align)))
    for el in root:
        if el.tag in ('ul', 'ol'):
            start = int(el.attrib.get('start', 1))
            for index, item in enumerate(el):
                item = _wrap_inline_content(item)
                prefix = f'{start + index}. ' if el.tag == 'ol' else '• '
                first = item[0] if len(item) and item[0].tag == 'p' else item
                first.text = prefix + (first.text or '')
                result.extend(_flowables(item, width, font, size, color, indent + 14, table_theme=table_theme, align=align))
        elif el.tag == 'table':
            table = _editorial_table(el, width, font, size, color, table_theme, align)
            if table is not None:
                result.extend([table, Spacer(1, 8)])
        elif el.tag == 'blockquote':
            children = _flowables(el, width, font, size, color, indent + 12,
                                  table_theme=table_theme, align=align)
            if table_theme:
                children = [
                    _QuotedFlowable.decorate(child, (indent, table_theme.quote_accent, index < len(children) - 1))
                    for index, child in enumerate(children)
                ]
            result.extend(children)
        elif el.tag in ('div', 'thead', 'tbody', 'tfoot'):
            if el.attrib.get('data-editor-block') != 'toc':
                result.extend(_flowables(el, width, font, size, color, indent,
                                         table_theme=table_theme, align=align))
        elif el.tag == 'pre':
            result.append(Paragraph(escape(''.join(el.itertext())).replace('\n', '<br/>'), _style(el, 'Courier', size - 1, color, indent, align)))
        elif el.tag == 'hr': result.append(Paragraph('―' * 24, _style(el, font, size, color)))
        else:
            heading = re.fullmatch(r'h([1-6])', el.tag)
            result.append(Paragraph(_inline(el) or ' ', _style(el, _font('bold') if heading else font, size + max(0, 12 - int(heading[1]) * 2) if heading else size, color, indent, align)))
    return result


def draw_editorial_html(canvas, y, html, *, ps=None, width=None, x=None, font=None,
                         size=10, color=None, paragraph_gap=None, table_theme=None,
                         paragraph_baseline=False):
    from content.services.pdf_utils import CONTENT_W, MARGIN_L, MARGIN_B, MARGIN_T, PAGE_H, _font, _new_page, ESMERALD_80
    from content.services.pdf_utils import _register_fonts
    _register_fonts()
    width, x, font, color = width or CONTENT_W, MARGIN_L if x is None else x, font or _font('regular'), color or ESMERALD_80
    queue = _flowables(parse_html(html, strict=False), width, font, size, color, table_theme=table_theme)
    while queue:
        flow = queue.pop(0)
        content = flow.content if isinstance(flow, _QuotedFlowable) else flow
        is_paragraph = isinstance(content, Paragraph)
        # The Document Manager's native text cursor is a baseline. Platypus
        # positions the first baseline one font size below the paragraph top.
        top = y + content.style.fontSize if paragraph_baseline and is_paragraph else y
        available = max(0, top - MARGIN_B - 12)
        _, height = flow.wrap(width, available)
        if height > available:
            parts = flow.split(width, available) if available > size * 2 else []
            if parts:
                flow = parts[0]
                queue = parts[1:] + queue
                _, height = flow.wrap(width, available)
            elif ps:
                if available >= PAGE_H - MARGIN_T - MARGIN_B - 13:
                    raise ValueError('El bloque editorial excede el área imprimible.')
                y = _new_page(canvas, ps)
                queue.insert(0, flow)
                continue
            else: return y
        gap = paragraph_gap if paragraph_gap is not None and is_paragraph else flow.getSpaceAfter()
        if isinstance(flow, _QuotedFlowable):
            flow.trailing_space = gap
        flow.drawOn(canvas, x, top - height)
        y -= height + gap
    return y


def draw_editorial_source(canvas, y, source, *, format=FORMAT, **kwargs):
    html = render_source(source, format=format, strict=False)
    return draw_editorial_html(canvas, y, html, **kwargs)
