"""Shared image/PDF limits measured in decoded file bytes."""
import re
import base64
import binascii

DATA = re.compile(r'^data:(image/[a-zA-Z0-9.+-]+|application/pdf);base64,[A-Za-z0-9+/]+={0,2}$')


MAX_FILE_BYTES = 20 * 1024 * 1024

def valid(data, limit=MAX_FILE_BYTES):
    if not isinstance(data, str) or len(data) > 4*((limit+2)//3)+128 or DATA.fullmatch(data) is None: return False
    try:
        if len(base64.b64decode(data.split(',', 1)[1], validate=True)) > limit: return False
    except (ValueError, binascii.Error): return False
    return True


def clean(items, label='附件', maximum=50):
    if not isinstance(items, list) or len(items) > maximum:
        raise ValueError(f'{label}最多{maximum}份')
    result = []
    for item in items:
        if not isinstance(item, dict) or not valid(item.get('data')):
            raise ValueError(f'{label}仅支持图片/PDF，文件格式不正确/过大')
        result.append({'name': str(item.get('name', label))[:160], 'data': item['data']})
    return result
