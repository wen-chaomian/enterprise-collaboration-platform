"""Validation/projection shared by the domain services."""
from core import concurrency
from core.values import json_load


def invoice_state(value):
    if value not in ('none','pending','applied','issued','delivered'): raise ValueError('开票状态不正确')
    return 'none' if value=='none' else ('issued' if value in ('issued','delivered') else 'pending')

def payment_public(row):
    data=dict(row)
    data['version']=concurrency.version(row)
    for key in ('attachments','payment_proof','logs'):
        data[key]=json_load(data.get(key),[])
    data['invoice_required']=bool(data.get('invoice_required'))
    return data
