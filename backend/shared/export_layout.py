"""Content-aware column sizing shared by all active XLSX exports.

Column policies are explicit: a supplier evaluation is prose, not a supplier name.
Legacy width hints only bound prose; they never impose blank space on short data.
"""
import math
import unicodedata
from decimal import Decimal

SINGLE_LINE = frozenset(('编号','负责人','归属客服','申请人','退货申请人','联系人','姓名','联系电话','手机号',
    '维修单位','供应商','原供应商','新供应商','供应商名称','账户名称','收款账号','开户银行','开户支行',
    '付款单位','付款方','收款方','收款主体','收款主体／收款公司','客户／付款公司','付款公司／客户',
    '客户公司名/客户名','客户公司名','我司开票主体','店铺名称','发票号码','退货物流',
    '订单状态','状态 / 待办','状态','开票状态','付款状态',
    '建单时间','申请时间','付款时间','收款时间','收货时间','确认报价时间','日期','时间'))
MONEY = frozenset(('付款金额','到付运费（元）','成本（元）','收客户（元）','扣费金额（元）',
    '向客户收取金额（元）','维修成本（元）','维修报价（元）','金额'))

def single_line(header):
    return header in SINGLE_LINE or '单号' in header

def units(text):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in ('W','F') else 1 for c in str(text))

def display(value, number_format):
    if value is None:return ''
    if isinstance(value,(int,float,Decimal)) and not isinstance(value,bool):
        digits=len(number_format.partition('.')[2])
        result=format(Decimal(str(value)),f',.{digits}f')
        if '#' in number_format.partition('.')[2]:result=result.rstrip('0').rstrip('.')
        return result
    return str(value)

def widths(headers,rows,hints=None,number_format='#,##0.###',policies=None):
    """Inspect every exported row. Prose uses the 90th percentile with a soft cap.

This prevents one exceptional paragraph from widening every row, while ordinary
short columns shrink to fit. Identifiers/names instead use the true maximum.
Explicit policies may specify single_line or text for future business columns.
"""
    result={}
    for index,header in enumerate(headers):
        values=[display(row[index],number_format) for row in rows]
        policy=(policies or {}).get(header)
        nowrap=policy=='single_line' or (policy!='text' and single_line(header))
        # Long titles may wrap instead of widening a short-data column.
        # Header font is 15 pt against the 14 pt normal font.
        minimum=min(12,math.ceil(units(header)*15/14)+3)
        if nowrap:
            longest=max([0]+[units(v.replace('\r',' ').replace('\n',' ')) for v in values])
            width=max(minimum,longest+3,8)
        else:
            lengths=sorted(units(line) for v in values for line in v.replace('\r\n','\n').replace('\r','\n').split('\n') if line)
            numeric=header in MONEY or (any(v not in ('',None) for v in (r[index] for r in rows)) and all(r[index] in ('',None) or isinstance(r[index],(int,float,Decimal)) for r in rows))
            if numeric:
                # Short numeric data should not inherit the full unit-bearing title width.
                # The header may wrap; values remain complete on one line.
                width=max(min(minimum,12),max(lengths,default=0)+2,8)
            else:
                typical=lengths[min(len(lengths)-1,math.ceil(len(lengths)*.9)-1)] if lengths else 0
                # A wide narrative gets space, but a short field does not inherit
                # its old fixed column width. No column shrinks below its header.
                cap=max(56,min(72,float((hints or {}).get(header,44))*1.6))
                width=max(minimum,min(cap,typical+3),8)
        result[header]=round(min(255,width),2)
    return result
