"""Validated single-field sorting before pagination; only real dates are directional."""
import json
import re
import unicodedata
from functools import cmp_to_key


def clean(value):
    return ' '.join(unicodedata.normalize('NFKC', str(value if value is not None else '')).casefold().split())


def compare(a, b):
    a, b = clean(a), clean(b)
    if not a or not b:
        return -1 if a else 1 if b else 0
    def key(s):
        return [(1, int(t)) if t.isdigit() else (0, t.encode('gb18030', errors='replace')) for t in re.split(r'(\d+)', s)]
    av, bv = key(a), key(b)
    return (av > bv) - (av < bv)


def parse(raw, fields, times=()):
    try:
        rules = json.loads(raw or '[]')
    except (ValueError, TypeError):
        raise ValueError('排序格式不正确')
    if not isinstance(rules, list) or len(rules) > len(fields):
        raise ValueError('排序格式不正确')
    seen = set()
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) != {'key', 'direction'} or not isinstance(rule['key'],str) or rule['key'] not in fields or rule['direction'] not in ('asc', 'desc') or rule['key'] in seen:
            raise ValueError('排序字段不正确')
        if rule['key'] not in times and rule['direction'] != 'asc':
            raise ValueError('非时间字段仅支持相似排序')
        seen.add(rule['key'])
    # Older cached clients may still send several rules: only the last selection applies.
    return rules[-1:]


def ordering(conn, raw, fields, times=(), fallback="COALESCE(NULLIF(updated_at,''),created_at) DESC,created_at DESC,id DESC"):
    postgres=getattr(conn,'dialect','sqlite')=='postgresql'
    if not postgres: conn.create_collation('LIST_NATURAL', compare)
    rules = parse(raw, fields, times)
    parts = []
    for rule in rules:
        expr = fields[rule['key']]
        parts.extend([f"CASE WHEN trim(COALESCE(CAST(({expr}) AS TEXT),''))='' THEN 1 ELSE 0 END ASC", (f"list_natural_key(CAST(({expr}) AS TEXT)) {rule['direction'].upper()}" if postgres else f"CAST(({expr}) AS TEXT) COLLATE LIST_NATURAL {rule['direction'].upper()}")])
    return ','.join(parts + [fallback])
