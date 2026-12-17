import {requestId} from '../../core/request-id.js'
import {presetRange} from '../orders/date-range.js'
/* Role-specific payment workspaces sharing one audited workflow. */
import {requestJSON} from '../../core/http.js'
import {supplierTypes} from './supplier-types.js'
import {orderSync} from '../../core/order-sync.js'

export function startPaymentDesk(context){
const $=id=>document.getElementById(id), esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])), money=v=>'¥'+Number(v||0).toLocaleString('zh-CN',{maximumFractionDigits:2});
const role=context.role, states={pending:'待审核',rejected:'已退回',approved:'待付款',returned:'出纳退回',paid:'已付款'}, invoices={none:'无需开票',pending:'未开票',issued:'已开票'};
let session=context.user, rows=[], master={suppliers:[],companies:[]}, section=context.section,page=1,unitTab=context.unitTab,busy=false,ready=false;
const lifetime=new AbortController();
async function api(path,{method='GET',body,version,idempotency}={}){
 if(method==='GET'&&path==='/api/payment-requests')path+='?compact=1';
 const requestToken=session?.token;
 if(!requestToken)throw Error('请重新登录');
 const response=await requestJSON(path,{method,headers:{'Content-Type':'application/json',Authorization:'Bearer '+requestToken,...(version?{'If-Match':version}:{}),...(idempotency?{'Idempotency-Key':idempotency}:{})},...(body?{body:JSON.stringify(body)}:{})});
 const result=response.data;if(!response.ok||!result.ok){if(response.status===401&&session?.token===requestToken)context.expired();throw Error(result.message||'请求失败')}return result.data;
}
function paymentToday(){return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())}

function input(name,label,value='',type='text',required=false){return {name,label,value,type,required}}
let dialogTicket=0
function modal(title,fields,submit,mode='fields',props={},message=''){
  context.view.error=''
  context.view.dialog={id:++dialogTicket,title,fields:Array.isArray(fields)?fields:[fields],submit,mode,props,message}
}
function close(){
  if(busy)return
  dialogTicket++
  context.view.dialog=null
}
async function submitDialog(event){
  const dialog=context.view.dialog
  if(!dialog?.submit||busy)return
  busy=true;context.view.busy=true
  try{
    await dialog.submit(new FormData(event.target))
    if(dialogTicket!==dialog.id||!session)return
    busy=false;close();await reload()
  }catch(error){
    if(context.view.dialog===dialog)context.view.error=error.message
    else if(session)PlatformUI.error(error.message)
  }finally{busy=false;context.view.busy=false}
}
const releaseAttachments=window.AttachmentFiles.useRequest(api);
if(role==='finance')window.OrderVideos?.configure({token:()=>session?.token||''});
async function mutate(row,body){return api('/api/payment-requests/'+encodeURIComponent(row.id),{method:'PUT',body,version:row.version})}
async function files(form,name){const values=form.getAll(name).filter(f=>f?.size);if(values.length>50)throw Error('最多上传50个附件');return Promise.all(values.map(f=>AttachmentFiles.prepare(f)))}
async function paymentDialog(title,action,row,submit){
 const ticket=++dialogTicket,token=session?.token;
 try{
  if(reloadFlight)await reloadFlight;
  if(ticket!==dialogTicket||!token||session?.token!==token)return;
  modal(title,[],submit,'payment',{action,row,role,master,invoices,today:paymentToday(),money});
 }catch(e){PlatformUI.error(e.message)}
}
async function formApplication(row,edit=false){
 const account=session?.token;try{const latest=await api('/api/payment-master-data');if(!account||account!==session?.token)return;master=latest}catch(e){PlatformUI.error(e.message);return}
 const requestKey=requestId();
 return paymentDialog(row?(edit?(row.status==='paid'||row.paid_at?'修改已付款订单':'修改付款申请（保存后重新审核）'):'修改并重新提交'):'新建付款申请','application',row,async form=>{
  const data=Object.fromEntries(form);delete data.files;
  data.attachments=await files(form,'files');
  if(!data.attachments.length&&row)data.attachments=row.attachments;
  if((row?row.applicant_role:role)!=='finance'&&!data.attachments?.length)throw Error('请上传付款凭证');
  if(row)await mutate(row,{...data,action:edit?'edit':'resubmit'});
  else await api('/api/payment-requests',{method:'POST',body:data,idempotency:requestKey});
 });
}
function actualPaymentTime(row){return row.status==='paid'?String(row.paid_at||''):''}
function paymentView(title,mode,props,submit){modal(title,[],submit,mode,props)}
function detail(row){return paymentView('付款申请详情','detail',{row,lines:[['申请单号',row.request_no],...(role==='finance'?[['订单日期',row.order_date]]:[]),['状态',states[row.status]],['申请人',row.applicant_name],['供应商',row.payee_name],['收款账户',row.payee_account_info],['金额',money(row.amount)],['用途',row.purpose],['申请付款日期',row.expected_date],['付款单位/账户',row.payer_snapshot||master.companies.find(x=>x.id===row.company_entity_id)?.name],['付款时间',actualPaymentTime(row)],['开票状态',invoices[row.invoice_status]],['发票号码',row.invoice_no],['备注',row.application_note]]})}
function actionForm(action,row){
 if(action==='receipt'){const items=row.attachments||[];if(items.length)AttachmentFiles.openGallery(items,0,'付款凭证');else modal('付款凭证',[],null,'message',{},'暂无付款凭证');return;}
 if(action==='edit')return formApplication(row,true);
 if(action==='detail')return detail(row);if(action==='resubmit')return formApplication(row);
 const titles={delete:'删除付款申请',restore:'恢复付款申请',review:'审核付款申请',pay:'确认已付款',return:'退回财务',invoice:'开票信息'};
 if(!Object.hasOwn(titles,action))return;
 return paymentDialog(titles[action],action,row,async form=>{
  const data=Object.fromEntries(form);delete data.files;
  if(action==='pay'){
   data.paymentProof=await files(form,'files');
   if(!confirm('确认已完成实际转账付款？'))throw Error('已取消确认，尚未标记付款');
  }
  await mutate(row,{...data,action});
 });
}
function masterForm(kind,id,supplierId){
 const account=kind==='account',company=kind==='company';const list=account?master.suppliers.flatMap(x=>x.accounts):company?master.companies:master.suppliers;const row=list.find(x=>x.id===id);
 const definitions=account?[['accountName','账户名称','account_name',true],['accountNo','收款账号','account_no',true],['bankName','开户银行','bank_name',true],['bankBranch','开户支行','bank_branch'],['companyType','公司类型','company_type']]:company?[['name','付款方单位','name',true],['shortName','简称','short_name'],['bankName','开户银行','bank_name'],['bankAccount','付款账号','bank_account'],['taxNo','税号','tax_no'],['notes','备注','notes']]:[['supplierType','类型','supplier_type'],['name','供应商公司名','name',true],['contact','联系人','contact'],['phone','联系电话','phone'],['notes','备注','notes']];
 return paymentView((row?'编辑':'新增')+(account?'收款账户':company?'付款方单位':'供应商'),'master',{kind,row,fields:definitions,accountFields},async form=>{const data=Object.fromEntries(form);if('enabled'in data)data.enabled=data.enabled==='1';if(account)data.supplierId=supplierId;if(!account&&!company&&!id)data.accounts=JSON.parse(form.get('accounts')||'[]');await api('/api/'+(account?'supplier-accounts':company?'company-entities':'payment-suppliers')+(id?'/'+encodeURIComponent(id):''),{method:id?'PUT':'POST',body:data,version:row?.version});});

}
const accountFields=[['accountName','账户名称','account_name'],['accountNo','收款账号','account_no'],['bankName','开户银行','bank_name'],['bankBranch','开户支行','bank_branch'],['companyType','公司类型','company_type']];
let disposeAccounts=null;
async function manageAccounts(supplierId){
 const token=session?.token;
 const {openPaymentAccounts}=await import('../../main.js');
 if(!token||session?.token!==token)return;
 const getSupplier=()=>master.suppliers.find(x=>x.id===supplierId);
 const supplier=getSupplier();
 if(!supplier)return;
 disposeAccounts?.();
 const closeAccounts=()=>{disposeAccounts?.();disposeAccounts=null};
 disposeAccounts=openPaymentAccounts({supplier,fields:accountFields,close:closeAccounts,
  async save(row,fields){
   await api('/api/supplier-accounts'+(row?'/'+encodeURIComponent(row.id):''),{method:row?'PUT':'POST',body:{...fields,supplierId},version:row?.version});
   await reload();return getSupplier();
  },
  async remove(row){
   await api('/api/supplier-accounts/'+encodeURIComponent(row.id),{method:'PUT',body:{action:'delete'},version:row.version});
   await reload();return getSupplier();
  }
 });
}

let trashRows=[],showTrash=false;
function needsAction(row){
 if(row.deleted_at)return false;
 if(role==='finance'&&['pending','returned'].includes(row.status))return true;
 if(role==='cashier')return row.status==='approved';
 return row.status==='rejected'&&row.applicant_account===session.account;
}
const applicationDateLabel=role==='finance'?'订单日期':'申请日期';
const dateFilters={application:{mode:'all',start:'',end:''},paid:{mode:'all',start:'',end:''}};
const datePresets={all:'全部日期',today:'今日',yesterday:'昨日',lastWeek:'上周',week:'本周',month:'本月',lastMonth:'上个月',custom:'手动指定范围'};

function editDateRange(key){
 const range=dateFilters[key],label=key==='application'?applicationDateLabel:'付款日期';
 modal(label+'：指定日期范围',[input('dateStart','开始日期',range.start||paymentToday(),'date',true),input('dateEnd','结束日期',range.end||paymentToday(),'date',true)],async form=>{
  const start=form.get('dateStart'),end=form.get('dateEnd');if(start>end)throw Error('结束日期不能早于开始日期');useFinanceFilters();dateFilters[key]={mode:'custom',start,end};page=1;render();
 });
}
function dateMatches(value,key){const filter=dateFilters[key].mode==='custom'?dateFilters[key]:presetRange(dateFilters[key].mode);if(!filter.start&&!filter.end)return true;const day=String(value||'').slice(0,10);return !!day&&day>=filter.start&&day<=filter.end;}
const filterValues={search:'',status:'',invoice:'',supplierFilter:'',payerFilter:'',supplierType:''}
const savedFilterFields=Object.keys(filterValues)
function renderFilters(){
 const selects=[
  {id:'status',label:'付款状态',options:{'':'全部状态',...Object.fromEntries(Object.entries(states).filter(([key])=>role!=='cashier'||['approved','paid','returned'].includes(key)))}},
  {id:'invoice',label:'开票状态',options:{'':'全部开票状态',...invoices}}
 ]
 const orders=[...rows,...trashRows]
 for(const [id,label,entries] of [
  ['supplierFilter','供应商',[...master.suppliers.map(x=>[x.id,x.name]),...orders.map(x=>[x.supplier_id,x.payee_name])]],
  ['payerFilter','付款单位',[...master.companies.map(x=>[x.id,x.name]),...orders.map(x=>[x.company_entity_id,x.payer_snapshot?.split(' / ')[0]])]]
 ]){
  const options={'':['全部',label].join(''),...Object.fromEntries(entries.filter(([key,name])=>key&&name))}
  const value=filterValues[id]
  if(value&&!options[value])options[value]=context.view.paymentFilters?.selects.find(field=>field.id===id)?.options[value]||value
  selects.push({id,label:label+'筛选',options})
 }
 selects.splice(3,0,{id:'supplierType',label:'供应商类型',options:{'':'供应商类型',...Object.fromEntries(supplierTypes.map(x=>[x,x]))}})
 context.view.paymentFilters={applicationDateLabel,selects,values:{...filterValues},dates:{...dateFilters},presets:datePresets}
}
function filterStorageKey(){return 'paymentSavedFilters:v1:'+role+':'+session.account;}
function readSavedFilters(){try{const values=JSON.parse(localStorage.getItem(filterStorageKey())||'[]');return Array.isArray(values)?values.filter(x=>x&&typeof x.id==='string'&&typeof x.name==='string'&&x.values&&x.dates):[];}catch{return [];}}
function currentFilters(){return {values:{...filterValues},dates:JSON.parse(JSON.stringify(dateFilters)),trash:showTrash};}
let activeSavedFilter='',activeSavedSnapshot='';
function renderSavedFilters(){const saved=readSavedFilters();if(activeSavedSnapshot!==JSON.stringify(currentFilters())||!saved.some(item=>item.id===activeSavedFilter)){activeSavedFilter='';activeSavedSnapshot='';}context.view.filters=saved;context.view.selected=activeSavedFilter}

function saveFilters(){
 const snapshot=currentFilters();modal('保存筛选条件',input('filterName','名称','','text',true),async form=>{
  const name=String(form.get('filterName')||'').trim();if(!name)throw Error('请填写名称');if(name.length>40)throw Error('名称最多40个字');const saved=readSavedFilters();if(saved.some(item=>item.name===name))throw Error('已有同名筛选，请换个名称');
  saved.push({id:requestId(),name,...snapshot});localStorage.setItem(filterStorageKey(),JSON.stringify(saved));renderSavedFilters();
 });
};
function savedFilterClick(e){
 const remove=e.target.closest('[data-delete-filter]'),use=e.target.closest('[data-use-filter]');if(!remove&&!use)return;
 const saved=readSavedFilters();
 if(remove){try{localStorage.setItem(filterStorageKey(),JSON.stringify(saved.filter(item=>item.id!==remove.dataset.deleteFilter)));renderSavedFilters();}catch{$('error').textContent='未能保存删除结果，请重试';}return;}
 const item=saved.find(x=>x.id===use.dataset.useFilter);if(!item)return;
 for(const id of savedFilterFields)filterValues[id]=String(item.values[id]||'');
 for(const key of ['application','paid']){const range=item.dates[key];dateFilters[key]=range&&Object.hasOwn(datePresets,range.mode)?{mode:range.mode,start:String(range.start||''),end:String(range.end||'')}:presetRange('all');}
 useFinanceFilters();showTrash=role==='finance'&&!!item.trash;activeSavedFilter=item.id;activeSavedSnapshot=JSON.stringify(currentFilters());page=1;render();
};
const paymentSort=[],unitSort={suppliers:[],companies:[]};
const nameOrder=new Intl.Collator('zh-CN',{numeric:true,sensitivity:'base'});
const normalizeSort=value=>String(value??'').normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase();
function sortedList(list,state,getValue){
 const rules=state;
 return list.map((value,index)=>({value,index})).sort((a,b)=>{
  for(const rule of rules){
   const av=normalizeSort(getValue(a.value,rule.key)),bv=normalizeSort(getValue(b.value,rule.key));
   if(!av||!bv){if(av||bv)return av?-1:1;continue}
   const result=nameOrder.compare(av,bv);
   if(result)return rule.direction==='desc'?-result:result;
  }
  return ListSort.recent(a.value,b.value)||a.index-b.index;
 }).map(x=>x.value);
}

function applicationDate(row){return role==='finance'?(row.order_date||row.created_at?.slice(0,10)):row.created_at}
function paymentSortValue(row,key){if(key==='created_at')return applicationDate(row);if(key==='paid_at')return actualPaymentTime(row);if(key==='payer')return row.payer_snapshot?.split(' / ')[0]||master.companies.find(c=>c.id===row.company_entity_id)?.name||'';return row[key]}
function unitSortValue(row,key){return ['account_name','bank_branch','account_no','company_type'].includes(key)||(key==='bank_name'&&unitTab!=='companies')?row.accounts?.[0]?.[key]||'':row[key]}
let sortDragAt=0;
function dragSort(){sortDragAt=Date.now()}
function sortClick(e){
 const button=e.target.closest('[data-sort-key]');if(!button||Date.now()-sortDragAt<250)return;
 const {sortKey:key,sortScope:scope}=button.dataset,state=scope==='payments'?paymentSort:unitSort[scope],twoWay=['created_at','paid_at','unit_code'].includes(key);
 const index=state.findIndex(x=>x.key===key),initial=key==='unit_code'?'asc':twoWay?'desc':'asc';
 if(index<0)state.splice(0,state.length,{key,direction:initial});else if(twoWay&&state[index].direction===initial)state[index].direction=initial==='asc'?'desc':'asc';else state.splice(index,1);
 if(scope==='payments'){page=1;render()}else renderUnits();
}
let financeCardStatus='';
function useFinanceFilters(){if(role==='finance'){financeCardStatus='';showTrash=false;}}
function filtered(){const query=filterValues.search.trim().toLowerCase(),status=financeCardStatus||filterValues.status,inv=filterValues.invoice,supplier=filterValues.supplierFilter,payer=filterValues.payerFilter;return (showTrash?trashRows:rows).filter(x=>(!status||x.status===status)&&(!inv||x.invoice_status===inv)&&(!supplier||x.supplier_id===supplier)&&(!filterValues.supplierType||x.supplier_type===filterValues.supplierType)&&(!payer||x.company_entity_id===payer)&&dateMatches(applicationDate(x),'application')&&dateMatches(actualPaymentTime(x),'paid')&&[x.request_no,x.payee_name,x.purpose,x.applicant_name].join(' ').toLowerCase().includes(query));}
let financeModules=session.financeModules??['payments','units','repair_orders','return_orders','tasks','weekly'];
function render(){
 if(!session||!ready||!['payments','units'].includes(section))return;
 context.view.showTrash=showTrash;
 if(section!=='payments'){renderUnits();return;}
 renderFilters();renderSavedFilters();

 const list=sortedList(filtered(),paymentSort,paymentSortValue);const pages=Math.max(1,Math.ceil(list.length/100));page=Math.min(page,pages);
 const selectedStatus=role==='finance'?financeCardStatus:filterValues.status
 const cards=Object.entries(states).filter(([key])=>role!=='cashier'||['approved','paid','returned'].includes(key))
   .map(([key,label])=>({key,label,count:rows.filter(row=>row.status===key).length,active:selectedStatus===key}))
 if(role==='finance')cards.push({key:'trash',label:'回收站',count:trashRows.length,active:showTrash,trash:true})
 context.view.cards=cards
 context.view.count=(showTrash?'回收站 · ':'')+`共 ${list.length} 条 · 合计 ${money(list.reduce((s,x)=>s+Math.round(Number(x.amount)*100),0)/100)}`;
 context.view.payment={rows:list.slice((page-1)*100,page*100),page,pages,trash:showTrash,role,account:session.account,
  sort:paymentSort.map(x=>({...x})),states,invoices,money,needsAction,paidTime:actualPaymentTime,applicationDate,
  payer:x=>x.payer_snapshot?.split(' / ')[0]||master.companies.find(c=>c.id===x.company_entity_id)?.name||'—',
  turn:delta=>{page+=delta;render()}};

}
let supplierExportIds=[];
const unitFilters={suppliers:'',companies:''};
const supplierFields={account_name:'账户名称',account_no:'收款账号',company_type:'公司类型'};
let supplierStatus='enabled';
const unitSearches={suppliers:'',companies:''};
function unitMatches(item,query){const norm=value=>String(value??'').normalize('NFKC').toLowerCase().replace(/[\s\-‐‑–—]/g,'');const fields=[item.unit_code,item.name,item.contact,item.phone,item.bank_name,item.bank_account,item.tax_no,item.notes,item.enabled?'启用':'已停用',...(item.accounts||[]).flatMap(a=>[a.account_name,a.account_no,a.bank_name,a.bank_branch,a.company_type])].map(norm);return query.trim().split(/\s+/).filter(Boolean).every(term=>fields.some(value=>value.includes(norm(term))))}
const supplierQueries=Object.fromEntries(Object.keys(supplierFields).map(k=>[k,'']));
let activeUnitFilter='',activeUnitSnapshot='';
function unitSnapshot(){return {supplier:unitFilters.suppliers,search:unitSearches.suppliers,status:supplierStatus,queries:{...supplierQueries}}}
function unitStorageKey(){return 'supplierSavedFilters:v1:'+role+':'+session.account}
function readUnitFilters(){try{const data=JSON.parse(localStorage.getItem(unitStorageKey())||'[]');return Array.isArray(data)?data.filter(x=>x&&typeof x.id==='string'&&typeof x.name==='string'&&x.queries):[]}catch{return []}}
function renderUnitSaved(){
 const saved=readUnitFilters();if(activeUnitSnapshot!==JSON.stringify(unitSnapshot())||!saved.some(x=>x.id===activeUnitFilter)){activeUnitFilter='';activeUnitSnapshot=''}
 context.view.unitFilters=unitTab==='companies'?[]:saved;context.view.unitSelected=activeUnitFilter
}
function filterUnit(key,value){
 if(key==='search')unitSearches[unitTab]=value
 else if(key==='unit')unitFilters[unitTab]=value
 else if(key==='status')supplierStatus=value
 else if(Object.hasOwn(supplierQueries,key))supplierQueries[key]=value
 renderUnits()
}
function saveUnitFilters(){const snapshot=unitSnapshot();modal('保存供应商筛选',input('filterName','名称','','text',true),async form=>{const name=String(form.get('filterName')||'').trim();if(!name||name.length>40)throw Error('名称请填写1至40个字');const saved=readUnitFilters();if(saved.some(x=>x.name===name))throw Error('已有同名筛选，请换个名称');saved.push({id:requestId(),name,...snapshot});localStorage.setItem(unitStorageKey(),JSON.stringify(saved));renderUnitSaved()});};
function clearUnitFilters(){supplierStatus='enabled';unitFilters.suppliers='';unitSearches.suppliers='';for(const key in supplierQueries)supplierQueries[key]='';activeUnitFilter='';activeUnitSnapshot='';renderUnits()};
function savedUnitFilterClick(e){const remove=e.target.closest('[data-delete-unit-filter]'),use=e.target.closest('[data-use-unit-filter]');if(!remove&&!use)return;const saved=readUnitFilters();if(remove){try{localStorage.setItem(unitStorageKey(),JSON.stringify(saved.filter(x=>x.id!==remove.dataset.deleteUnitFilter)));renderUnitSaved()}catch{$('error').textContent='未能保存删除结果，请重试'}return}const item=saved.find(x=>x.id===use.dataset.useUnitFilter);if(!item)return;supplierStatus=['','enabled','disabled'].includes(item.status)?item.status:'enabled';unitFilters.suppliers=String(item.supplier||'');unitSearches.suppliers=String(item.search||'');for(const key in supplierQueries)supplierQueries[key]=String(item.queries[key]||'');activeUnitFilter=item.id;activeUnitSnapshot=JSON.stringify(unitSnapshot());renderUnits()};
function clearFilters(){useFinanceFilters();for(const id of savedFilterFields)filterValues[id]='';for(const key of ['application','paid'])dateFilters[key]=presetRange('all');showTrash=false;activeSavedFilter='';activeSavedSnapshot='';page=1;render()};
let batchActive=false,batchIds=[],batchType='';
function batchChange(action,value){
 if(action==='toggle'){batchActive=!batchActive;batchIds=[];batchType=''}
 if(action==='select')batchIds=value;
 if(action==='type')batchType=value;
 if(action==='save'){
  if(!batchIds.length||!batchType){PlatformUI.error('请勾选供应商并选择类型');return}
  const items=master.suppliers.filter(x=>batchIds.includes(x.id)).map(x=>({id:x.id,version:x.version}));
  modal('批量分类',[],async()=>{await api('/api/payment-suppliers/batch-type',{method:'PUT',body:{items,supplierType:batchType}});batchActive=false;batchIds=[]},'message',{},`将 ${items.length} 家供应商设为“${batchType}”`);return
 }
 renderUnits();
}
function removeSupplier(id){
 const row=master.suppliers.find(x=>x.id===id);if(!row)return;
 modal('删除供应商',[],()=>api('/api/payment-suppliers/'+encodeURIComponent(id),{method:'PUT',body:{action:'delete'},version:row.version}),'message',{},`确认删除“${row.name}”？历史付款订单及凭证保留。`);
}
function renderUnits(){
 const companies=unitTab==='companies'&&role==='finance',tab=companies?'companies':'suppliers',list=companies?master.companies:master.suppliers;

 context.view.companyMode=companies;
 if(!list.some(unit=>String(unit.id)===String(unitFilters[tab])))unitFilters[tab]='';
 const fields=[];
 const filterValues={};
 for(const [key,label] of Object.entries(supplierFields)){
  const values=key==='company_type'?['一般纳税人','小规模']:[...new Set(master.suppliers.flatMap(x=>['contact','phone'].includes(key)?[x[key]]:(x.accounts||[]).map(a=>a[key])).map(x=>String(x||'').trim()).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'zh-CN'));
  filterValues[key]=values;
  const selected=supplierQueries[key];
  const entries=Object.fromEntries(values.map(value=>[value,value]));
  if(selected&&!values.includes(selected))entries[selected]=selected+'（已保存条件）';
  fields.push({key,label,selected,entries});
 }
 context.view.unitControls={companies,selected:unitFilters[tab],search:unitSearches[tab],units:list,fields,status:supplierStatus,batch:{active:batchActive,ids:batchIds,type:batchType,change:batchChange}};
 renderUnitSaved();
 const match=(value,key)=>!supplierQueries[key]||(filterValues[key].includes(supplierQueries[key])?String(value||'').trim()===supplierQueries[key]:String(value||'').toLowerCase().includes(supplierQueries[key].trim().toLowerCase()));
 const accountKeys=Object.keys(supplierFields);
 const filtered=list.filter(x=>(companies||!supplierStatus||!!x.enabled===(supplierStatus==='enabled'))&&unitMatches(x,unitSearches[tab])&&(!unitFilters[tab]||x.id===unitFilters[tab])&&(companies||((!accountKeys.some(key=>supplierQueries[key].trim())||(x.accounts||[]).some(a=>accountKeys.every(key=>match(a[key],key)))))));
 const unitRows=sortedList(filtered,unitSort[tab],unitSortValue);
 supplierExportIds=companies?[]:unitRows.map(x=>x.id);
 const state={companies,scope:tab,rows:unitRows,batch:{active:batchActive,ids:batchIds,type:batchType,change:batchChange},sort:unitSort[tab].map(x=>({...x}))};
 context.view.units=state

}

async function exportWorkspace(kind,button){
 if(button.disabled)return;const label=button.textContent;button.disabled=true;button.textContent='正在导出…';let link,url;
 try{
  if(kind==='suppliers')renderUnits();
  const ids=kind==='payments'?sortedList(filtered(),paymentSort,paymentSortValue).map(x=>x.id):supplierExportIds;
  const result=await api('/api/payment-workspace-export',{method:'POST',body:{kind,ids,trash:kind==='payments'&&showTrash}});
  const bytes=Uint8Array.from(atob(result.content),c=>c.charCodeAt(0));url=URL.createObjectURL(new Blob([bytes],{type:result.mimeType}));link=document.createElement('a');link.href=url;link.download=result.filename;document.body.append(link);link.click();PlatformUI.success(`已导出 ${result.recordCount} 条记录，下载已开始`);
 }catch(error){PlatformUI.error(error.message||'导出失败，请重试')}finally{link?.remove();if(url)setTimeout(()=>URL.revokeObjectURL(url),60000);button.disabled=false;button.textContent=label}
}

let reloadFlight=null;
async function reload(force=true){
 if(!session?.token||session.role!==role)return;
 if(reloadFlight){
  if(!force)return reloadFlight;
  // A successful mutation needs a read begun after that mutation, not an older read.
  try{await reloadFlight}catch{}
  return reload(false);
 }
 const token=session.token;
 const work=(async()=>{
  if(role==='finance'){const me=await api('/api/me');financeModules=me.financeModules??['payments','units','repair_orders','return_orders','tasks','weekly'];if(session?.token!==token)return;context.permissions(financeModules);}
  const revision=await api('/api/order-sync');
  const [orders,units,trash]=await Promise.all([(role!=='finance'||financeModules.includes('payments'))?api('/api/payment-requests'):Promise.resolve([]),(role!=='finance'||financeModules.some(x=>['payments','units'].includes(x)))?api('/api/payment-master-data'):Promise.resolve({suppliers:[],companies:[]}),role==='finance'&&financeModules.includes('payments')?api('/api/payment-requests?trash=1&compact=1'):Promise.resolve([])]);
  if(session?.token!==token)return;
  const next=Array.isArray(orders)?orders:orders.items||orders.data||[];
  const nextTrash=Array.isArray(trash)?trash:trash.items||[];
  const changed=JSON.stringify(trashRows)!==JSON.stringify(nextTrash)||JSON.stringify(rows)!==JSON.stringify(next)||JSON.stringify(master)!==JSON.stringify(units);
  rows=next;trashRows=nextTrash;master=units;ready=true;$('error').textContent='';
  paymentSync.acknowledge(revision.revision);
  // Only list/summary DOM changes. Open forms retain their inputs and version guard.
  if(changed||!context.view.count||role==='finance')render();
 })();
 reloadFlight=work;
 try{await work}finally{if(reloadFlight===work)reloadFlight=null}
}
function newUnit(){return masterForm(unitTab==='companies'&&role==='finance'?'company':'supplier')}
function summaryClick(e){const trash=e.target.closest('[data-trash]'),b=e.target.closest('[data-state]');if(!trash&&!b)return;if(role==='finance'){const next=b?(financeCardStatus===b.dataset.state?'':b.dataset.state):'',nextTrash=!!trash&&!showTrash;for(const id of savedFilterFields)filterValues[id]='';for(const key of ['application','paid'])dateFilters[key]=presetRange('all');financeCardStatus=next;showTrash=nextTrash;activeSavedFilter='';activeSavedSnapshot='';}else if(b){showTrash=false;filterValues.status=filterValues.status===b.dataset.state?'':b.dataset.state;}page=1;render()};
function filtersChanged(){useFinanceFilters();page=1;render()}
function setFilter(key,value){filterValues[key]=value;filtersChanged()}
function chooseDate(key,mode){
 if(mode==='custom')return editDateRange(key)
 useFinanceFilters();dateFilters[key]=presetRange(mode);page=1;render()
}

function actionClick(e){const b=e.target.closest('[data-action]');if(!b)return;const {action,id}=b.dataset;if(action==='deleteSupplier')return removeSupplier(id);if(action==='editCompany')return masterForm('company',id);if(action==='editSupplier')return masterForm('supplier',id);if(action==='manageAccounts')return manageAccounts(id);if(action==='addAccount')return masterForm('account',null,id);if(action==='editAccount'){const s=master.suppliers.find(x=>x.accounts.some(a=>a.id===id));return masterForm('account',id,s.id)}const row=(showTrash?trashRows:rows).find(x=>x.id===id);if(row)actionForm(action,row);}

let paymentSync={acknowledge(){},dispose(){}};
function startSync(){
 paymentSync.dispose();paymentSync={acknowledge(){},dispose(){}};
 if(!['payments','units'].includes(section)||!session)return;
 paymentSync=orderSync.scoped({request:api,scope:section,token:()=>session?.token,realtime:section==='payments',interval:section==='units'?60000:30000,refresh:()=>reload()});
 const sync=paymentSync;reload().then(()=>{if(session&&paymentSync===sync)sync.start()}).catch(e=>{if(session)$('error').textContent=e.message});
}
renderFilters();startSync();
return {
 savedFilterClick,savedUnitFilterClick,summaryClick,actionClick,sortClick,dragSort,newUnit,newRequest:()=>formApplication(),exportWorkspace,
 modal,input,presetRange,filtersChanged,close,submitDialog,filterUnit,saveUnitFilters,clearUnitFilters,setFilter,chooseDate,editDateRange,saveFilters,clearFilters,
 select(next,tab){const changed=section!==next;section=next;unitTab=tab;if(changed)startSync();render()},
 destroy(){
   releaseAttachments();session=null;ready=false;paymentSync.dispose();lifetime.abort();disposeAccounts?.();

   dialogTicket++;context.view.dialog=null;
 }
};
}
