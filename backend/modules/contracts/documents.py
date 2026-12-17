"""Original paragraph handling and contract HTML; PDF uses the same HTML."""
import re,unicodedata,io,base64
from html import escape
from pathlib import Path
from datetime import datetime,date
from .pricing import calc_totals,special_invoice,chinese_upper

CLAUSE=r'^\s*(第[一二三四五六七八九十百零〇\d]+条)'
def paragraphs(text):
 out=[];clause=None
 for raw in unicodedata.normalize('NFKC',text).splitlines():
  t=re.sub(r'[ \t　]+',' ',raw).strip()
  if not t:continue
  m=re.match(CLAUSE,t)
  if m:clause=m[1]
  out.append(dict(idx=len(out)+1,text=t,clauseRef=clause))
 return out

def clauses(text):
 lines=[p['text'] for p in paragraphs(text)];start=next((i for i,p in enumerate(lines) if re.match(CLAUSE,p)),0)
 return [p for p in lines[start:] if not re.match(r'^签署日期|^签订日期|^\(?模板版本',p)]

def fmt_date(v):return v.strftime('%Y-%m-%d') if isinstance(v,(date,datetime)) else str(v or '')[:10]
def money(v):return f'{v/100:,.2f}'
def fill_template(lines,c):
 values={'客户名称':c['partyAName'],'客户地址':c.get('partyAAddress') or '','联系人':c.get('partyAContact') or '','合同金额':money(c['totalAmountCents']),'金额大写':c.get('amountInWords') or '','签署日期':fmt_date(c.get('signDate')),'有效期':fmt_date(c.get('startDate'))+' 至 '+fmt_date(c.get('endDate')),'产品内容':'详见下表','付款方式':c.get('payMethod') or '','发票类型':c.get('invoiceType') or '','发货时间':(c.get('deliveryTime') or '').strip() or '收到全款后 7 个工作日内','收货地址':(c.get('deliveryAddress') or '').strip() or '双方另行约定','争议管辖':'甲方(需方)所在地' if c.get('disputeParty')=='buyer' else '乙方(供方)所在地'}
 out=[];table_after=-1
 for i,p in enumerate(lines):
  if '{{产品内容}}' in p:table_after=i
  had_delivery='{{发货时间}}' in p
  text=re.sub(r'\{\{\s*([^}\s]+)\s*\}\}',lambda m:values.get(m[1],''),p)
  if c.get('disputeParty') and re.search('争议|诉讼|管辖',text):text=re.sub('(甲方|乙方)所在地',values['争议管辖'],text,count=1)
  if not had_delivery and (c.get('deliveryTime') or '').strip() and re.search('交付|发货',text):text=re.sub(r'(?:在)?收到[^。;,]{0,10}?后\s*\d+\s*个?(?:工作)?日内','在'+c['deliveryTime'].strip(),text,count=1)
  out.append(text)
 return out,table_after

def apply_revisions(lines,revisions):
 out=list(lines)
 for r in revisions:
  original=r['original_text'];revised=r['revised_text'];idx=next((i for i,p in enumerate(out) if original and original in p),-1)
  if idx<0:out.append(revised if revised.startswith('第') else ((r.get('clause_ref')+' ') if r.get('clause_ref') else '')+revised);continue
  if out[idx].strip()==original.strip() and not revised.startswith('第'):
   m=re.match(r'^第[^\s:：]{1,6}条[^:：]{0,20}[:：]?',out[idx]);prefix=m[0] if m else '';out[idx]=prefix+('' if prefix.endswith((':','：')) else ' ')+revised
  else:out[idx]=out[idx].replace(original,revised,1)
 return out

def docx_text(data):
 from docx import Document
 from docx.oxml.ns import qn
 doc=Document(io.BytesIO(data));out=[]
 for child in doc.element.body:
  if child.tag==qn('w:p'):out.append(''.join(t.text or '' for t in child.iter(qn('w:t'))))
  elif child.tag==qn('w:tbl'):
   for row in child.iter(qn('w:tr')):
    for cell in row.iter(qn('w:tc')):out.append(''.join(t.text or '' for t in cell.iter(qn('w:t'))))
 return '\n'.join(out)

CSS="""body{font-family:'Noto Serif SC','Songti SC',serif;font-size:13px;line-height:1.9;color:#111;margin:0}
h1{font-family:'Noto Sans SC','PingFang SC',sans-serif;text-align:center;font-size:22px;margin:0 0 10px}
.meta{display:flex;justify-content:space-between;margin-bottom:8px}
.party{margin:6px 0}.pn{font-weight:700}.pl{color:#333;font-size:12px}.k{color:#666}
.pt{width:100%;border-collapse:collapse;margin:10px 0}.pt th,.pt td{border:1px solid #888;padding:4px 8px;font-size:12px;text-align:left}.pt th{background:#f1f1f1}.pt .r{text-align:right}
.remark{margin:2px 0 8px}
p{margin:4px 0;text-align:justify}
.sign{display:flex;justify-content:space-between;gap:24px;margin-top:28px;page-break-inside:avoid}
.sh{font-weight:700;margin-bottom:4px}.sl{font-size:12px;line-height:1.8}.sl .k{color:#555}
.sign>div{width:48%;position:relative}
.seal{position:absolute;right:-6px;top:78px;width:110px;height:110px;transform:rotate(-8deg);opacity:.88;mix-blend-mode:multiply}"""

def esc(value):return escape(str(value if value is not None else ''),quote=True).replace('&#x27;',"'")
def sign_block(title,p,sd,legal=False):
 out=f'<div class="sh">{title}:{esc(p.get("name"))}</div>'
 for label,key in [('统一社会信用代码','code')]+([('法定代表人','legal')] if legal else [])+[('地址','address'),('联系人','contact'),('联系电话','phone'),('开户银行','bank'),('银行账号','account')]:out+=f'<div class="sl"><span class="k">{label}:</span>{esc(p.get(key) or "")}</div>'
 return out+f'<div class="sl"><span class="k">签署日期:</span>{esc(fmt_date(sd))}</div>'

def render_html(c,items,company,body,table_after=-1,seal=None,font_css=''):
 special=special_invoice(c.get('invoiceType'));mode=(c.get('priceMode') or 'incl') if special else None;t=calc_totals(items,mode,special);excl=special and mode=='excl';ncol=8 if excl else 7
 price_head='未税单价(元)' if excl else '单价(元,含税)' if special else '单价(元)'
 table='<table class="pt"><tr><th>品牌</th><th>产品名称</th><th>型号/规格</th><th>单位</th><th class="r">数量</th><th class="r">'+price_head+'</th>'+('<th class="r">税额(13%)</th><th class="r">价税合计</th>' if excl else '<th class="r">金额(元)</th>')+'</tr>\n'
 for n,i in enumerate(items):
  quantity=f"{i['quantity']:g}";model=' / '.join(str(i[k]) for k in ('model','spec') if i.get(k))
  table+='<tr>'+''.join('<td>'+esc(v)+'</td>' for v in [i.get('brand'),i['productName'],model,i.get('unit')])+f'<td class="r">{quantity}</td><td class="r">{money(i["unitPriceCents"])}</td>'
  table+=(f'<td class="r">{money(t["rows"][n]["taxCents"])}</td><td class="r">{money(t["rows"][n]["lineTotalCents"])}</td>' if excl else f'<td class="r">{money(i["amountCents"])}</td>')+'</tr>'
 table+=f'\n<tr><td colspan="{ncol}"><b>合计金额:¥{money(t["total"])}({chinese_upper(t["total"])})</b></td></tr>'
 if c.get('productRemark'):table+=f'<tr><td colspan="{ncol}"><b>备注:</b>{esc(c["productRemark"])}</td></tr>'
 table+='</table>'
 clause_html=''.join('<p>'+esc(p)+'</p>'+(table if i==table_after else '') for i,p in enumerate(body))
 extra=f'<p>发票:{esc(c.get("invoiceType") if c.get("invoiceType") is not None else "—")}。付款方式:{esc(c.get("payMethod") if c.get("payMethod") is not None else "—")}。</p>'
 if c['source']=='customer':extra+=f'<p>发货时间:{esc(c.get("deliveryTime") or "按合同约定")}。收货地址:{esc(c.get("deliveryAddress") or "双方另行约定")}。</p>'
 title=c['title'] if '合同' in c['title'] and c['partyAName'] not in c['title'] else '产品销售合同'
 a={k:c.get(v) for k,v in dict(name='partyAName',code='partyACreditCode',address='partyAAddress',contact='partyAContact',phone='partyAPhone',bank='partyABank',account='partyAAccount').items()}
 o=company or {};b={k:o.get(v) for k,v in dict(name='name',code='creditCode',address='address',contact='contact',phone='phone',bank='bankName',account='bankAccount',legal='legalPerson').items()}
 seal_html='<img class="seal" src="data:image/png;base64,'+base64.b64encode(seal).decode()+'">' if seal else ''
 return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
{font_css}
{CSS}
</style></head><body>
<h1>{esc(title)}</h1>
<div class="meta"><span>合同编号:{esc(c['contractNo'])}</span><span>签署日期:{esc(fmt_date(c.get('signDate')))}</span></div>
<div class="party"><div class="pn">甲方(买方):{esc(c['partyAName'])}</div></div>
<div class="party"><div class="pn">乙方(卖方):{esc(o.get('name') or '')}</div></div>
{table if table_after<0 else ''}{extra}{clause_html}
<div class="sign"><div>{sign_block('甲方(盖章)',a,c.get('signDate'))}</div><div style="position:relative">{sign_block('乙方(盖章)',b,c.get('signDate'),legal='legalPerson' in o)}{seal_html}</div></div>
</body></html>'''
