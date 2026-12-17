"""Money calculations ported from original src/lib/pricing.ts (integer cents)."""
from decimal import Decimal, ROUND_HALF_UP
import re

def rounded(value):
    return int(Decimal(str(value)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

def cents(value):
    return rounded(Decimal(str(value))*100)

def special_invoice(value):
    return bool(value and '专用发票' in value)

def calc_line(line, mode=None, special=False):
    fixed=line.get('fixedTotalCents')
    if fixed is not None:
        tax=rounded(Decimal(fixed)*13/113) if special and mode=='excl' else 0
        return dict(amountCents=fixed-tax,taxCents=tax,lineTotalCents=fixed)
    amount=rounded(Decimal(str(line['unitPriceCents']))*Decimal(str(line['quantity'])))
    tax=rounded(Decimal(amount)*13/100) if special and mode=='excl' else 0
    return dict(amountCents=amount,taxCents=tax,lineTotalCents=amount+tax)

def calc_totals(lines, mode=None, special=False):
    rows=[calc_line(x,mode,special) for x in lines]
    amount=sum(x['amountCents'] for x in rows);tax=sum(x['taxCents'] for x in rows);total=amount+tax
    if special and mode=='incl':
        amount=rounded(Decimal(total)*100/113);tax=total-amount
    return dict(rows=rows,amount=amount,tax=tax,total=total,split=bool(special and mode in ('incl','excl')))

def unit_from_total(total, quantity, mode=None, special=False):
    base=total-rounded(Decimal(total)*13/113) if special and mode=='excl' else total
    return rounded(Decimal(base)/Decimal(str(quantity))) if quantity>0 else 0

DIG='零壹贰叁肆伍陆柒捌玖'
def chinese_upper(value):
    if value<0:raise ValueError('金额不正确')
    value=rounded(value)
    if value==0:return '零元整'
    yuan,jf=divmod(value,100);j,f=divmod(jf,10);out='';zero=False;group=False
    if yuan:
        s=str(yuan)
        for i,char in enumerate(s):
            d=int(char);pos=len(s)-1-i
            if d==0:
                if out:zero=True
            else:
                if zero:out+='零'
                zero=False;out+=DIG[d]+['','拾','佰','仟'][pos%4];group=True
            if pos%4==0:
                if group:out+=['','万','亿','万亿'][pos//4]
                group=False
        out+='元'
    if not jf:return out+'整'
    if j:out+=DIG[j]+'角'
    elif yuan and f:out+='零'
    if f:out+=DIG[f]+'分'
    return out

def from_chinese_upper(s):
    t=re.sub(r'[\s人民币]','',s)
    if not re.fullmatch(r'[零〇壹贰叁肆伍陆柒捌玖拾佰仟万亿元圆角分整正]+',t) or not re.search('[元圆角分]',t):return None
    digits={v:i for i,v in enumerate(DIG)};digits['〇']=0
    parts=re.split('[元圆]',t);whole,rest=(parts[0],parts[1]) if len(parts)>1 else ('',t)
    total=section=num=0
    for c in whole:
        if c in digits:num=digits[c]
        elif c in '拾佰仟':section+=(num or 1)*{'拾':10,'佰':100,'仟':1000}[c];num=0
        elif c in '万亿':section+=num;num=0;total+=section*(10000 if c=='万' else 100000000);section=0
    result=(total+section+num)*100
    for unit,mul in [('角',10),('分',1)]:
        m=re.search('([零〇壹贰叁肆伍陆柒捌玖])'+unit,rest)
        if m:result+=digits[m[1]]*mul
    return result
