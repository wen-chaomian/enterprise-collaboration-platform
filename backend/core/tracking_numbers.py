"""Compare waybills without Chinese courier labels; preserve letters in real IDs."""
import re
import unicodedata

_LABELS = re.compile(r'[\s\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]+')

def key(value):
    raw=unicodedata.normalize('NFKC',str(value or '')).strip()
    normalized=_LABELS.sub('',raw).casefold()
    # Invalid label-only input must never match every empty/draft tracking value.
    return normalized or raw.casefold()

def find_order(conn, value, suffix=''):
    rows=conn.execute('SELECT * FROM orders WHERE TRACKING_KEY(tracking_no)=TRACKING_KEY(?)'+suffix+' LIMIT 2',(value,)).fetchall()
    if len(rows)>1:
        raise ValueError('该快递单号匹配到多个历史订单，请从订单列表核对后处理')
    return rows[0] if rows else None
