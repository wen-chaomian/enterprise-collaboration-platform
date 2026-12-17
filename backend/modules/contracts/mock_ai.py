"""Offline demonstration provider: same rule-name matching as the original."""
import re
from datetime import date,timedelta
from .pricing import from_chinese_upper,cents

def review(context):
 issues=[];passed=[];ps=context['paragraphs']
 for rule in context['rules']:
  found=[];name=rule['name']
  def add(p,problem,suggestion):
   p=p or {};found.append(dict(rule_id=rule['id'],level=rule['level'],clause_ref=p.get('clauseRef') or '合同全文',original_text=p.get('text',''),problem=problem,suggestion=suggestion))
  if '违约金' in name:
   for p in ps:
    if '违约金' not in p['text']:continue
    m=re.search(r'(\d+(?:\.\d+)?)\s*%',p['text']) or re.search(r'百分之([\d.]+)',p['text'])
    if m and float(m[1])>30:add(p,f'违约金为合同金额的 {m[1]}%,超出我方上限 30%,违约时对我方不利','改为:“违约方应向守约方支付合同金额 20% 的违约金”')
  elif '单方解' in name:
   for p in ps:
    m=re.search(r'(?:[甲乙]方)?可(?:以)?随时(?:单方)?(?:解除|终止)[^。;]*',p['text'])
    if m:add(p,f'约定“{m[0].strip()}”,权利不对等','改为:“经双方协商一致,可书面解除合同”')
  elif '无限责任' in name:
   for p in ps:
    m=re.search(r'承担(?:一切|全部|所有)(?:损失|责任|费用)[^。;]*',p['text'])
    if m:add(p,f'出现“{m[0].strip()}”等不限额表述,责任无上限','改为:“赔偿责任以本合同金额为限”')
  elif '必备条款' in name:
   def find(pattern):return next((p for p in ps if re.search(pattern,p['text'])),None)
   if not find('付款|支付|结算'):add(None,'没有写明付款方式','补充:“签订后 3 日内一次性付清”')
   delivery=find('交付|发货|送货')
   if not delivery or not re.search(r'(\d+|[一二三四五六七八九十]+)\s*(个)?(工作)?(日|天)',delivery['text']):add(delivery,'没有写明交付或发货时间','补充:“乙方在收到全款后 7 个工作日内发货”')
   if not find('违约'):add(None,'没有约定违约责任','补充:“违约方应赔偿守约方因此遭受的直接损失”')
  elif '底线' in name:
   for p in ps:
    if re.search('争议|诉讼|管辖',p['text']) and '甲方所在地' in p['text']:add(p,'争议解决地为甲方所在地,我方诉讼成本高','改为:“协商不成,提交乙方所在地人民法院诉讼解决”')
  elif '保密' in name and not any('保密' in p['text'] for p in ps):add(None,'未约定保密义务','补充:“双方对合同内容及商业信息负有保密义务”')
  if found:issues.extend(found)
  else:passed.append(name)
 return dict(issues=issues,passed=passed)

def auto_revise(context):
 result=[]
 for i in context['items']:
  m=re.search('[“"]([^”"]+)[”"]',i['suggestion'])
  revised=m[1] if m else re.sub(r'^(改为|补充)[:：]','',i['suggestion'])
  result.append(dict(clause_ref=i['clause_ref'],original_text=i['original_text'],revised_text=revised if revised.endswith('。') else revised+'。'))
 return {'revisions':result}

DATE_RE=r'(\d{4})\s*[年\-./]\s*(\d{1,2})\s*[月\-./]\s*(\d{1,2})\s*日?'
def find_date(text):
 m=re.search(DATE_RE,text)
 if m:return f'{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}'
 m=re.search(r'([〇一二三四五六七八九]{4})年([一二三四五六七八九十]{1,3})月([一二三四五六七八九十]{1,3})日',text)
 if not m:return None
 ds='〇一二三四五六七八九'
 def num(s):
  if len(s)==1:return 10 if s=='十' else ds.index(s)
  if s.startswith('十'):return 10+(ds.index(s[1]) if len(s)>1 else 0)
  return ds.index(s[0])*10+(ds.index(s[2]) if len(s)>2 else 0)
 return ''.join(str(ds.index(c)) for c in m[1])+f'-{num(m[2]):02d}-{num(m[3]):02d}'

def extract_info(ctx):
 lines=[p['text'] for p in ctx['paragraphs']];text=ctx.get('text') or '\n'.join(lines);penalty=.12 if 'ocr' in ctx.get('method','') else 0
 def field(value,confidence=0,source=''):return dict(value=value,confidence=max(0,round(confidence-penalty,2)) if value is not None else 0,source_text=source)
 def after(pattern):
  for line in lines:
   m=re.search(pattern,line)
   if m:return re.sub(r'\s+','',re.split(r'[,;。]|统一社会|地址',line[m.end():])[0]).strip(),line
  return None
 a=after(r'甲方(?:\(.*?\))?[:：]');b=after(r'乙方(?:\(.*?\))?[:：]')
 upper=re.search(r'[零壹贰叁肆伍陆柒捌玖拾佰仟万亿元圆角分整]{3,}',re.sub(r'\s','',text));arabic=re.search(r'[¥￥]\s*([\d,]+(?:\.\d+)?)|([\d,]+(?:\.\d+)?)\s*元',text)
 big=from_chinese_upper(upper[0]) if upper else None;small=float((arabic[1] or arabic[2]).replace(',','')) if arabic else None
 if big is not None and small is not None and cents(small)==big:amount=field(small,.97,arabic[0])
 elif big is not None:amount=field(big/100,.9,upper[0])
 elif small is not None:amount=field(small,.85,arabic[0])
 else:amount=field(None)
 sign=field(None)
 for line in lines:
  if re.search('签订|签署|签约',line) and find_date(line):sign=field(find_date(line),.95,line);break
 if not sign['value']:
  line=next((l for l in lines if find_date(l)),None)
  if line:sign=field(find_date(line),.72,line)
 end=field(None);line=next((l for l in lines if re.search('有效期|期限|至.*止',l)),None)
 if line:
  d=find_date(re.sub(r'^.*?(有效期至|至)','',line));yr=re.search(r'(?:有效期|期限)(?:为)?(一|二|三|1|2|3)\s*年',line)
  if d and '至' in line:end=field(d,.92,line)
  elif yr and sign['value']:
   n='一二三'.index(yr[1])+1 if yr[1] in '一二三' else int(yr[1]);v=date.fromisoformat(sign['value']);value=date(v.year+n,v.month,1)+timedelta(days=v.day-2);end=field(value.isoformat(),.88,line)
 title=lines[0] if lines and len(lines[0])<=30 else None
 return dict(title=field(title,.9,lines[0] if lines else ''),party_a=field(a[0] or None,.98,a[1]) if a else field(None),party_b=field(b[0] or None,.97,b[1]) if b else field(None),amount=amount,sign_date=sign,start_date=field(sign['value'],min(sign['confidence']+penalty,.9),sign['source_text']) if sign['value'] else field(None),end_date=end)

def complete(task,context):
 return {'review':review,'auto_revise':auto_revise,'extract_info':extract_info}[task](context)
