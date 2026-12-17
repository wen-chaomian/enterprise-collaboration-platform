"""Integer entry rules; legacy fractional values are never rounded on read/save."""
import re
from decimal import Decimal


def amount(value, *, previous=None, legacy=False, positive=False):
    if value is None or value == '':
        if positive:
            raise ValueError('金额须为大于0的整数')
        return ''
    text = str(value).strip()
    if not re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,3})?', text):
        raise ValueError('金额须为非负整数，最多9位')
    number = Decimal(text)
    unchanged = previous not in (None, '') and number == Decimal(str(previous))
    if number != number.to_integral_value() and not (legacy or unchanged):
        raise ValueError('金额只允许填写整数，不支持小数')
    if positive and number <= 0:
        raise ValueError('金额须为大于0的整数')
    return format(number, 'f').rstrip('0').rstrip('.') if '.' in text else str(int(number))
