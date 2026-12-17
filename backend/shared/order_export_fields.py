"""Shared repair business fields. Both repair export paths use this registry."""
from decimal import Decimal

FIELDS = (
    ('supplier_received_at', '收货时间', 22),
    ('cod_amount', '到付运费（元）', 18),
    ('repair_plan', '维修方案', 32),
    ('repair_plan_at', '确认报价时间', 22),
)
HEADERS = [label for _, label, _ in FIELDS]
WIDTHS = {label: width for _, label, width in FIELDS}

def values(row, receipt_time):
    result=[]
    for key, _, _ in FIELDS:
        value=receipt_time(row) if key=='supplier_received_at' else row[key]
        result.append(Decimal(str(value)) if key=='cod_amount' and value not in ('',None) else value or '')
    return result
