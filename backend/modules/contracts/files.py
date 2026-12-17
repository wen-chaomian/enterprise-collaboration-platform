"""Contract assets, extraction and document output."""
import hashlib,io,json,mimetypes,os,re,secrets,subprocess,tempfile,threading,zipfile
from pathlib import Path
from datetime import datetime
from .service import ApiError,put,get,rows
from .storage import tables,assets
from sqlalchemy import select,insert,text as sql_text
from .documents import paragraphs,docx_text,clauses,fill_template,apply_revisions,render_html
from .pricing import special_invoice,calc_totals,chinese_upper

MAX_SIZE=20*1024*1024
MAGIC={'pdf':b'%PDF','png':b'\x89PNG\r\n\x1a\n','jpg':b'\xff\xd8','jpeg':b'\xff\xd8','docx':b'PK','xlsx':b'PK','doc':b'\xd0\xcf\x11\xe0'}
def validate(name,data,allowed=None):
 ext=Path(name).suffix[1:].lower()
 if ext not in (allowed or MAGIC) or not data or len(data)>MAX_SIZE or not data.startswith(MAGIC[ext]):raise ApiError('文件类型不支持或文件超过20MB，请上传PDF、Word、Excel或图片')
 return ext
class Store:
 def __init__(self,root):self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
 def path(self,name):
  p=(self.root/name).resolve()
  if not p.is_relative_to(self.root.resolve()):raise ApiError('文件路径无效')
  return p
 def read(self,conn,name):
  self.path(name)
  row=conn.execute(select(assets).where(assets.c.path==name)).mappings().first()
  if row is None:raise FileNotFoundError(name)
  data=bytes(row['content'])
  if len(data)!=row['size'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ApiError('合同文件校验失败')
  return data
 def put(self,conn,name,data):
  self.path(name)
  conn.execute(insert(assets).values(path=name,content=data,size=len(data),sha256=hashlib.sha256(data).hexdigest(),mime=mimetypes.guess_type(name)[0] or 'application/octet-stream'))
  return name
 def save(self,conn,name,data,kind,user_id,contract_id=None):
  ext=validate(name,data);sha=hashlib.sha256(data).hexdigest();rel=f'contracts/{datetime.now().year}/{sha[:16]}-{secrets.token_hex(4)}.{ext}';self.put(conn,rel,data)
  id=put(conn,'ContractFile',dict(contractId=contract_id,kind=kind,fileName=Path(name).name,storagePath=rel,size=len(data),sha256=sha,createdBy=user_id));return get(conn,'ContractFile',id)

_ocr=None;_ocr_lock=threading.Lock()
def ocr(data):
 global _ocr
 with _ocr_lock:
  if _ocr is None:
   from rapidocr import RapidOCR
   _ocr=RapidOCR()
  result=_ocr(data)
 return '\n'.join(result.txts or [])
def extract(data,name):
 ext=Path(name).suffix.lower()
 if ext=='.docx':text=docx_text(data);method='docx'
 elif ext=='.pdf':
  import fitz
  with fitz.open(stream=data,filetype='pdf') as doc:
   text='\n'.join(page.get_text() for page in doc);method='pdf-text'
   if len(re.sub(r'\s','',text))<20*min(len(doc),3):text='\n'.join(ocr(page.get_pixmap(matrix=fitz.Matrix(2,2)).tobytes('png')) for page in list(doc)[:10]);method='pdf-ocr'
 elif ext in ('.png','.jpg','.jpeg'):text=ocr(data);method='image-ocr'
 elif ext=='.doc':raise ApiError('暂不支持旧版 .doc,请另存为 .docx 后重新上传')
 else:raise ApiError('不支持的文件类型')
 ps=paragraphs(text)
 return dict(text='\n'.join(p['text'] for p in ps),paragraphs=ps,numberedText='\n'.join(f'[{p["idx"]}] {p["text"]}' for p in ps),method=method)

def stored_text(conn,store,file):
 """Reuse extracted source text in the same private asset store as the original."""
 path=file['storagePath']
 digest=conn.execute(select(assets.c.sha256).where(assets.c.path==path)).scalar_one()
 ext=Path(file['fileName']).suffix.lower()
 key=f'extracted/v1/{digest}{ext}.json'
 def cached():
  try:return json.loads(store.read(conn,key))
  except FileNotFoundError:return None
 result=cached()
 if result is not None:return result,True
 schema=conn.get_execution_options().get('schema_translate_map',{}).get('contract_private')
 conn.execute(sql_text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':f'{schema}:{key}'})
 result=cached()
 if result is not None:return result,True
 extraction=extract(store.read(conn,path),file['fileName'])
 result={'paragraphs':extraction['paragraphs'],'method':extraction['method']}
 if result['paragraphs']:
  store.put(conn,key,json.dumps(result,ensure_ascii=False,separators=(',',':')).encode())
 return result,False

def template_text(conn,store,id=None):
 t=tables['ContractTemplateVersion'];vs=[get(conn,'ContractTemplateVersion',id)] if id else rows(conn,'ContractTemplateVersion',order=t.c.versionNo.desc(),limit=1)
 return docx_text(store.read(conn,vs[0]['filePath'])) if vs else ''
def contract_document(conn,store,id,stamp=True,font_css=''):
 c=get(conn,'Contract',id);it=tables['ContractItem'];items=rows(conn,'ContractItem',it.c.contractId==id,order=it.c.sort);co=get(conn,'OurCompany',c['ourCompanyId']) if c['ourCompanyId'] else {}
 if c['source']=='customer':
  ft=tables['ContractFile'];fs=rows(conn,'ContractFile',ft.c.contractId==id,ft.c.kind=='original_customer',order=ft.c.id.desc(),limit=1)
  ps=clauses('\n'.join(p['text'] for p in stored_text(conn,store,fs[0])[0]['paragraphs'])) if fs else []
  state=json.loads(c['draftJson'] or '{}');body=apply_revisions(ps,state.get('revisions') or []);index=-1
 else:body,index=fill_template(clauses(template_text(conn,store,c['templateVersionId'])),c)
 seal=None
 if stamp and c['sealId']:
  s=get(conn,'CompanySeal',c['sealId']);seal=store.read(conn,s['imagePath'])
 return render_html(c,items,co,body,index,seal,font_css),c,items,co,seal

def pdf(html,fonts,node_modules):
 fonts=Path(fonts);css='\n'.join(f"@font-face{{font-family:'Noto {kind} SC';font-weight:{weight};src:url('{(fonts/file).as_uri()}') format('opentype')}}" for kind,file,weight in [('Sans','NotoSansSC-Regular.otf',400),('Sans','NotoSansSC-Bold.otf',700),('Serif','NotoSerifSC-Regular.otf',400),('Serif','NotoSerifSC-Bold.otf',700)])
 html=html.replace('<style>','<style>'+css,1)
 with tempfile.TemporaryDirectory(prefix='contract-pdf-') as td:
  source=Path(td)/'contract.html';target=Path(td)/'contract.pdf';source.write_text(html)
  helper=Path(__file__).with_name('pdf.cjs')
  result=subprocess.run(['node',str(helper),str(source),str(target),str(node_modules)],capture_output=True,timeout=90)
  if result.returncode:raise ApiError('生成PDF失败，请检查Chrome浏览器是否可用')
  return target.read_bytes()

def xlsx(c,items,co,seal):
 from openpyxl import Workbook
 from openpyxl.styles import Font,Alignment,PatternFill,Border,Side
 from openpyxl.drawing.image import Image
 from openpyxl.utils import get_column_letter
 from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor,AnchorMarker
 from openpyxl.drawing.xdr import XDRPositiveSize2D
 from .documents import fmt_date
 cached={};wb=Workbook();ws=wb.active;ws.title='销售合同';ws.page_setup.orientation='landscape';ws.sheet_properties.pageSetUpPr.fitToPage=True;ws.page_setup.fitToWidth=1
 special=special_invoice(c['invoiceType']);mode=(c['priceMode'] or 'incl') if special else None;excl=special and mode=='excl';nc=8 if excl else 7;t=calc_totals(items,mode,special)
 for i,w in enumerate([14,22,22,8,10,16,14,16],1):ws.column_dimensions[get_column_letter(i)].width=w
 def merge(r,value,bold=False):
  ws.merge_cells(start_row=r,start_column=1,end_row=r,end_column=nc);cell=ws.cell(r,1,value);cell.alignment=Alignment(vertical='center',wrap_text=True)
  if bold:cell.font=Font(bold=True)
  return cell
 h=merge(1,'产品销售合同');h.font=Font(bold=True,size=18);h.alignment=Alignment(horizontal='center',vertical='center');ws.row_dimensions[1].height=32
 merge(2,f'合同编号:{c["contractNo"]}        签署日期:{fmt_date(c["signDate"])}');merge(4,'甲方(买方):'+c['partyAName'],True);merge(5,'乙方(卖方):'+(co.get('name') or ''),True)
 headers=['品牌','产品名称','型号/规格','单位','数量','未税单价(元)' if excl else '单价(元,含税)' if special else '单价(元)']+(['税额(13%)','价税合计'] if excl else ['金额(元)']);border=Border(**{k:Side(style='thin') for k in ('top','bottom','left','right')})
 for i,name in enumerate(headers,1):cell=ws.cell(7,i,name);cell.font=Font(bold=True);cell.fill=PatternFill('solid',fgColor='FFEAF1FF');cell.border=border
 for idx,item in enumerate(items):
  r=8+idx;fixed=item['fixedTotalCents'] is not None;values=[item.get('brand') or '',item['productName'],' / '.join(item[k] for k in ('model','spec') if item.get(k)),item.get('unit') or '',item['quantity'],item['unitPriceCents']/100]
  values+=([t['rows'][idx]['taxCents']/100 if fixed else f'=ROUND(F{r}*E{r}*0.13,2)',t['rows'][idx]['lineTotalCents']/100 if fixed else f'=F{r}*E{r}+G{r}'] if excl else [item['amountCents']/100 if fixed else f'=F{r}*E{r}'])
  for n,v in enumerate(values,1):
   cell=ws.cell(r,n,v);cell.border=border;cell.number_format='#,##0.00' if n>=6 else 'General'
   if isinstance(v,str) and v.startswith('='):cached[cell.coordinate]=(t['rows'][idx]['taxCents'] if excl and n==7 else t['rows'][idx]['lineTotalCents'])/100
 tr=8+len(items);ws.merge_cells(start_row=tr,start_column=1,end_row=tr,end_column=nc-1);ws.cell(tr,1,'合计金额:'+chinese_upper(t['total'])).font=Font(bold=True);last=get_column_letter(nc);cell=ws.cell(tr,nc,f'=SUM({last}8:{last}{tr-1})');cell.number_format='#,##0.00';cell.font=Font(bold=True);cached[cell.coordinate]=t['total']/100
 for i in range(1,nc+1):ws.cell(tr,i).border=border
 rr=tr+1
 if c.get('productRemark'):
  merge(rr,'备注:'+c['productRemark'])
  for n in range(1,nc+1):ws.cell(rr,n).border=border
  rr+=1
 rr+=1;merge(rr,f'发票类型:{c.get("invoiceType") or ""}        付款方式:{c.get("payMethod") or ""}');rr+=1;merge(rr,f'发货时间:{c.get("deliveryTime") or ""}        收货地址:{c.get("deliveryAddress") or ""}');rr+=1;merge(rr,'争议解决:'+('甲方(需方)' if c.get('disputeParty')=='buyer' else '乙方(供方)')+'所在地人民法院');sr=rr+2;half=nc//2
 def lines(p,title):return [title+':'+(p.get('name') or '')]+[label+':'+(p.get(key) or '') for label,key in [('统一社会信用代码','code'),('法定代表人','legal'),('地址','address'),('联系人','contact'),('联系电话','phone'),('开户银行','bank'),('银行账号','account')]]+['签署日期:'+fmt_date(c['signDate'])]
 a={k:c.get(v) for k,v in dict(name='partyAName',code='partyACreditCode',address='partyAAddress',contact='partyAContact',phone='partyAPhone',bank='partyABank',account='partyAAccount').items()};b={k:co.get(v) for k,v in dict(name='name',code='creditCode',legal='legalPerson',address='address',contact='contact',phone='phone',bank='bankName',account='bankAccount').items()}
 for i,(left,right) in enumerate(zip(lines(a,'甲方(盖章)'),lines(b,'乙方(盖章)'))):
  ws.merge_cells(start_row=sr+i,start_column=1,end_row=sr+i,end_column=half);ws.merge_cells(start_row=sr+i,start_column=half+1,end_row=sr+i,end_column=nc);ws.cell(sr+i,1,left);ws.cell(sr+i,half+1,right)
  if i==0:ws.cell(sr,1).font=Font(bold=True);ws.cell(sr,half+1).font=Font(bold=True)
 if seal:
  image=Image(io.BytesIO(seal));image.width=image.height=100;image.anchor=OneCellAnchor(_from=AnchorMarker(col=nc-2,row=sr+1),ext=XDRPositiveSize2D(952500,952500));ws.add_image(image)
 buf=io.BytesIO();wb.save(buf)
 # Keep ExcelJS-compatible cached formula results, including read-only previews.
 import xml.etree.ElementTree as ET
 ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'};out=io.BytesIO()
 with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as source,zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as dest:
  for entry in source.infolist():
   data=source.read(entry.filename)
   if entry.filename=='xl/worksheets/sheet1.xml':
    tree=ET.fromstring(data)
    for cell in tree.findall('.//s:c',ns):
     if cell.get('r') in cached:
      v=cell.find('s:v',ns)
      if v is None:v=ET.SubElement(cell,'{'+ns['s']+'}v')
      v.text=str(cached[cell.get('r')])
    data=ET.tostring(tree,encoding='utf-8')
   dest.writestr(entry,data)
 return out.getvalue()

def note_docx(title,note):
 from docx import Document
 from docx.shared import Pt
 from docx.enum.text import WD_ALIGN_PARAGRAPH
 doc=Document();h=doc.add_heading(title+' 修改意见',1);h.alignment=WD_ALIGN_PARAGRAPH.CENTER
 for line in note.split('\n'):p=doc.add_paragraph(line);p.paragraph_format.space_after=Pt(6);[setattr(r.font,'name','Microsoft YaHei') for r in p.runs]
 out=io.BytesIO();doc.save(out);return out.getvalue()
