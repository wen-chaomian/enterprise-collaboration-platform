from shared.export_selection import select
"""Owner-scoped offline ledger export, using a dependency-free XLSX writer."""
import base64
import io
import json
import math
import re
import zipfile
import unicodedata
from shared import export_layout
from decimal import Decimal
from xml.etree.ElementTree import Element, SubElement, tostring

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
STATUS = {'none': '无需开票', 'pending': '未开票', 'applied': '未开票', 'issued': '已开票', 'delivered': '已开票'}
HEADERS = ['订单号', '客户公司名/客户名', '联系渠道', '客户收件信息', '产品记录', '订单金额（元）',
           '收款方式', '店铺名称', '收款单号', '收款方', '是否扫码支付', '付款方', '开票状态', '发票类型', '我司开票主体', '客户开票资料', '订单备注', '订单状态', '订单日期', '退款时间']
WIDTHS = dict(zip(HEADERS, [20, 22, 20, 26, 38, 16, 20, 20, 24, 20, 16, 22, 12, 10, 18, 28, 24, 12, 14, 22]))


def contact_info(order):
    channel = order.get('contact_channel', '')
    if channel == '微信':
        return '微信：' + str(order.get('wechat_id') or '')
    if channel == '店铺':
        return '店铺：' + str(order.get('shop_name') or '') + (' / '+str(order['platform_customer_id']) if order.get('platform_customer_id') else '')
    return channel + (' / '+str(order['platform_customer_id']) if order.get('platform_customer_id') else '')  # Preserve the original contact information of older orders.


def reference_info(order):
    number = order.get('erp_order_no') or ''
    label = {'erp': 'ERP订单号', 'tracking': '快递单号'}.get(order.get('reference_type'))
    return f'{label}：{number}' if label and number else number


def product_info(order):
    lines = []
    products = json.loads(order['products'] or '[]')
    for index, product in enumerate(products, 1):
        if 'info' in product:
            lines.append('产品信息：'+product['info']+('；备注：'+product['notes'] if product.get('notes') else ''))
            continue
        quantity = product.get('quantity', '')
        quantity = format(Decimal(str(quantity)), 'f').rstrip('0').rstrip('.') if '.' in str(quantity) else str(quantity)
        prefix = f'{index}. ' if len(products) > 1 else ''
        lines.append(prefix + f"品牌：{product.get('brand', '')}；型号规格：{product.get('model', '')}；数量：{quantity}")
        if product.get('notes'):
            lines.append('产品备注：' + str(product['notes']))
    return '\n'.join(lines)


def wrap_export_text(value, width, font_size=14):
    """Estimate visual lines for oversized-cell continuation columns only."""
    if not isinstance(value, str):
        return value
    capacity = max(1, (width - 2) * 14 / font_size)
    output = []
    for line in value.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        current, used = '', 0
        for char in line:
            size = 0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in ('W', 'F') else 1
            if current and used + size > capacity:
                output.append(current)
                current, used = '', 0
            current += char
            used += size
        output.append(current)
    return '\n'.join(output)


def row_height(values, widths, font_size=14):
    lines = 1
    for value, width in zip(values, widths):
        count = 0
        for line in str(value or '').split('\n'):
            units = sum(2 if unicodedata.east_asian_width(char) in ('W', 'F') else 1 for char in line)
            count += max(1, math.ceil(units * (font_size / 14) / max(1, width - 2)))
        lines = max(lines, count)
    return min(409, max(26, lines * math.ceil(font_size * 1.35) + 6))


def column_name(index):
    result = ''
    while index:
        index, digit = divmod(index - 1, 26)
        result = chr(65 + digit) + result
    return result


def xml(element):
    return tostring(element, encoding='utf-8', xml_declaration=True)


def single_line(header):
    return export_layout.single_line(header)

def workbook(sheets, column_widths=None, number_format='#,##0.###'):
    """Strings are explicit inline text: phone/ID zeros and formula-like text stay literal."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        types = Element('Types', xmlns='http://schemas.openxmlformats.org/package/2006/content-types')
        for ext, kind in [('rels', 'application/vnd.openxmlformats-package.relationships+xml'), ('xml', 'application/xml')]:
            SubElement(types, 'Default', Extension=ext, ContentType=kind)
        for part, kind in [('/xl/workbook.xml', 'sheet.main'), ('/xl/styles.xml', 'styles')]:
            SubElement(types, 'Override', PartName=part, ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.' + kind + '+xml')
        root_rels = Element('Relationships', xmlns='http://schemas.openxmlformats.org/package/2006/relationships')
        SubElement(root_rels, 'Relationship', Id='rId1', Type=REL + '/officeDocument', Target='xl/workbook.xml')
        archive.writestr('_rels/.rels', xml(root_rels))
        book = Element('workbook', xmlns=NS, attrib={'xmlns:r': REL})
        tabs = SubElement(book, 'sheets')
        rels = Element('Relationships', xmlns='http://schemas.openxmlformats.org/package/2006/relationships')
        for idx, (title, headers, rows) in enumerate(sheets, 1):
            if any(len(row)!=len(headers) for row in rows):
                raise ValueError('导出字段与数据列数不一致，请检查字段映射')
            # Keep long text readable within Excel's 409-point row-height limit.
            # Continuation columns preserve the existing one-row-per-order structure.
            width_map = export_layout.widths(headers, rows, column_widths, number_format)
            pieces = []
            for source in rows:
                row_parts = []
                for header, value in zip(headers, source):
                    wrapped = str(value if value is not None else '').replace('\r',' ').replace('\n',' ') if single_line(header) else wrap_export_text(value, width_map.get(header, 38))
                    if isinstance(wrapped, str):
                        lines = wrapped.split('\n')
                        # Ordinary cells must retain only the user's paragraph breaks:
                        # hard-wrapping by character count leaves gaps in proportional fonts.
                        if len(lines) <= 18 and not single_line(header):
                            row_parts.append([value.replace('\r\n', '\n').replace('\r', '\n')])
                        else:
                            row_parts.append(['\n'.join(lines[start:start + 18]) for start in range(0, len(lines), 18)])
                    else:
                        row_parts.append([wrapped])
                pieces.append(row_parts)
            spans = [max([1] + [len(row[i]) for row in pieces]) for i in range(len(headers))]
            expanded_headers = [header + (f'（续{part + 1}）' if part else '') for header, count in zip(headers, spans) for part in range(count)]
            expanded_rows = [[piece for parts, count in zip(row, spans) for piece in parts + [''] * (count - len(parts))] for row in pieces]
            sheet = Element('worksheet', xmlns=NS)
            view = SubElement(SubElement(sheet, 'sheetViews'), 'sheetView', workbookViewId='0', showGridLines='0', zoomScale='100', zoomScaleNormal='100')
            SubElement(view, 'pane', xSplit='1', ySplit='1', topLeftCell='B2', activePane='bottomRight', state='frozen')
            SubElement(view, 'selection', pane='bottomRight', activeCell='B2', sqref='B2')
            SubElement(sheet, 'sheetFormatPr', defaultRowHeight='26')
            cols = SubElement(sheet, 'cols')
            widths = []
            for i, header in enumerate(expanded_headers, 1):
                width = width_map.get(header.split('（续')[0], 38)
                widths.append(width)
                SubElement(cols, 'col', min=str(i), max=str(i), width=str(width), customWidth='1')
            data = SubElement(sheet, 'sheetData')
            for row_number, values in enumerate([expanded_headers] + expanded_rows, 1):
                height_values=[v if row_number == 1 or not single_line(h) else '' for h,v in zip(expanded_headers,values)]
                height = max(30, row_height(height_values, widths, 15)) if row_number == 1 else row_height(height_values, widths)
                row = SubElement(data, 'row', r=str(row_number), ht=str(height), customHeight='1')
                for col, value in enumerate(values, 1):
                    numeric = isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)
                    cell = SubElement(row, 'c', r=column_name(col) + str(row_number), s='1' if row_number == 1 else '3' if single_line(expanded_headers[col-1]) else '2' if numeric else '0')
                    if numeric:
                        SubElement(cell, 'v').text = str(value)
                    else:
                        cell.set('t', 'inlineStr')
                        # XML 1.0 cannot encode control characters other than tab/LF/CR.
                        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', '', str(value or ''))
                        SubElement(SubElement(cell, 'is'), 't', {'xml:space': 'preserve'}).text = text
            SubElement(sheet, 'autoFilter', ref=f'A1:{column_name(len(expanded_headers))}{len(rows) + 1}')
            archive.writestr(f'xl/worksheets/sheet{idx}.xml', xml(sheet))
            SubElement(tabs, 'sheet', name=title, sheetId=str(idx), attrib={'r:id': f'rId{idx}'})
            SubElement(rels, 'Relationship', Id=f'rId{idx}', Type=REL + '/worksheet', Target=f'worksheets/sheet{idx}.xml')
            SubElement(types, 'Override', PartName=f'/xl/worksheets/sheet{idx}.xml', ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml')
        SubElement(rels, 'Relationship', Id='styles', Type=REL + '/styles', Target='styles.xml')
        archive.writestr('xl/workbook.xml', xml(book))
        archive.writestr('xl/_rels/workbook.xml.rels', xml(rels))
        archive.writestr('[Content_Types].xml', xml(types))
        archive.writestr('xl/styles.xml', '''<?xml version="1.0" encoding="UTF-8"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.###"/></numFmts>
<fonts count="2"><font><sz val="14"/><color rgb="FF172033"/><name val="Microsoft YaHei"/></font><font><b/><sz val="15"/><color rgb="FF173F7A"/><name val="Microsoft YaHei"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE8F0FB"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left style="thin"><color rgb="FFDCE3ED"/></left><right style="thin"><color rgb="FFDCE3ED"/></right><top style="thin"><color rgb="FFDCE3ED"/></top><bottom style="thin"><color rgb="FFDCE3ED"/></bottom></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="top" wrapText="1"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="right" vertical="top" wrapText="0"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="left" vertical="top" wrapText="0" shrinkToFit="1"/></xf></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''.replace('#,##0.###',number_format))
    return output.getvalue()


def export(ledger, user, ids=None):
    ledger.authorize(user)
    # Select only the current form fields. Attachments and historical/audit fields
    # are not part of the export schema, including when old records contain them.
    columns = ['id', 'local_order_no', 'company_name', 'contact_name', 'contact_phone',
               'contact_channel', 'wechat_id', 'shop_name', 'contact_snapshot',
               'record_mode', 'erp_order_no', 'reference_type', 'products', 'total_amount', 'billing_record',
               'invoice_status', 'invoice_type', 'notes', 'refunded_at', 'order_date', 'created_at']
    with ledger.db() as conn:
        orders = [dict(row) for row in conn.execute('SELECT ' + ','.join(columns) +
            ' FROM offline_orders WHERE owner_user_id=? ORDER BY created_at DESC,id DESC', (user['id'],))]
    orders = select(orders, ids)
    rows = []
    for order in orders:
        billing = json.loads(order['billing_record'] or '{}')
        rows.append([
            order['local_order_no'], order['company_name'] or order['contact_name'],
            contact_info(order), order['contact_snapshot'], product_info(order), Decimal(str(order['total_amount'])),
            billing.get('method', ''), billing.get('shopName', '') if billing.get('method') == '线上支付' else '', billing.get('reference', '') if billing.get('method') != '对公支付' else '',
            billing.get('company', '') if billing.get('method') not in ('线上支付', '微信／支付宝支付', '微信支付', '支付宝支付', '支付宝') else '',
            (billing.get('scanPayment') or '否') if billing.get('method') == '对公支付' else '', billing.get('payer', order['company_name']),
            STATUS.get(order['invoice_status'], order['invoice_status']), order['invoice_type'] if order['invoice_status'] in ('issued', 'delivered') else '',
            billing.get('invoiceEntity', ''), billing.get('invoiceDetails', ''), order['notes'],
            '已退款' if order['refunded_at'] else '正常',
            order['order_date'] or order['created_at'][:10], order['refunded_at'] or '',
        ])
    timestamp = ledger.now()
    safe_account = re.sub(r'[^\w\-]', '_', user['account'])[:60]
    filename = f'线下订单表_{safe_account}_{timestamp[:16].replace("-", "").replace(":", "").replace(" ", "_")}.xlsx'
    return {'filename': filename, 'mimeType': MIME,
            'content': base64.b64encode(workbook([('线下订单', HEADERS, rows)])).decode(),
            'orderCount': len(orders)}
