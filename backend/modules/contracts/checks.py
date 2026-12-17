"""Deterministic checks ported from original checks.ts."""
import re
from datetime import datetime,timezone
from .pricing import chinese_upper,from_chinese_upper,cents
from .mock_ai import find_date
from .service import year_after,date_value

def issue(ref,original,problem,suggestion):return dict(clause_ref=ref,original_text=original,problem=problem,suggestion=suggestion)
def amount_case(ps,structured=None):
 out=[];st=structured or {}
 if st.get('totalAmountCents') and st.get('amountInWords') and chinese_upper(st['totalAmountCents'])!=re.sub(r'\s','',st['amountInWords']):out.append(issue('合同金额',st['amountInWords'],'金额大写与合计金额不一致',f'金额大写应为“{chinese_upper(st["totalAmountCents"])}”'))
 for p in ps:
  a=re.search(r'[¥￥]\s*([\d,]+(?:\.\d{1,2})?)|([\d,]+(?:\.\d{1,2})?)\s*元',p['text']);u=re.search(r'[零〇壹贰叁肆伍陆柒捌玖拾佰仟万亿元圆角分整]{3,}',re.sub(r'\s','',p['text']))
  if not a or not u:continue
  raw=a[1] or a[2];small=cents(raw.replace(',',''));big=from_chinese_upper(u[0])
  if big is not None and big!=small:out.append(issue(p.get('clauseRef') or '合同金额',p['text'],f'阿拉伯数字金额({raw})与大写金额“{u[0]}”不一致',f'请核对金额,大写应为“{chinese_upper(small)}”或修改小写金额'))
 return out

def parties(ps,structured=None):
 missing=[]
 if structured is not None:
  for label,key in [('甲方名称','partyAName'),('甲方地址','partyAAddress'),('甲方联系人','partyAContact'),('乙方名称','ourName'),('乙方地址','ourAddress'),('乙方联系人','ourContact')]:
   if not (structured.get(key) or '').strip():missing.append(label)
 else:
  text='\n'.join(p['text'] for p in ps)
  if not re.search(r'甲方[^\n]*?[:：]\s*\S',text):missing.append('甲方名称')
  if not re.search(r'乙方[^\n]*?[:：]\s*\S',text):missing.append('乙方名称')
  if len(re.findall(r'(?:住所|地址)[:：]\s*[^\s,;。]',text))<2:missing.append('双方地址')
  if len(re.findall(r'联系人[:：]\s*[^\s,;。]',text))<2:missing.append('双方联系人')
 return [issue('主体信息','','缺少:'+'、'.join(missing),'请补全'+'、'.join(missing))] if missing else []

def dates(sign,end,at=None):
 out=[];sign=date_value(sign);end=date_value(end);at=date_value((at or datetime.now(timezone.utc)).date())
 if sign and end and sign>end:out.append(issue('签署日期','','签署日期晚于有效期截止日','请核对签署日期和有效期'))
 if sign and sign<year_after(at,-1):out.append(issue('签署日期','','签署日期早于今天前 1 年','请确认签署日期是否填写正确'))
 return out

def dates_from_text(ps):
 sign=next((find_date(p['text']) for p in ps if re.search('签订|签署|签约',p['text']) and find_date(p['text'])),None)
 end=None
 for p in ps:
  if re.search('有效期至|至.*止',p['text']):
   end=find_date(re.sub(r'^.*?(有效期至|至)','',p['text']))
   if end:break
 return sign,end
