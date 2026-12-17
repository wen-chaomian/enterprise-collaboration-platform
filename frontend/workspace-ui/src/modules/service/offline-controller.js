import {offlineNet,offlineInPeriod,isRefunded} from '../orders/offline-receipts.js'
import {companyFilter} from './company-filter.js'
import {closeArchiveDialog} from './archive-dialog.js'
import {reactive,shallowReactive,nextTick} from 'vue'
import {closeProof} from './charge-proof.js'
import {mount as mountReturns} from '../orders/returns.js'
export function startOfflineOrders(view){
  const page=document.getElementById('offlinePage')
  const returnWorkspace=mountReturns({
    host:document.getElementById('returnOrdersPage'),service:true,base:API_BASE,
    user:()=>JSON.parse(sessionStorage.getItem('after_sales_session_v1')||'null')
  })
  const fields=reactive({orderDate:'',company:'',channel:'',wechat:'',customerId:'',recipient:'',method:'',receiptShop:'',reference:'',entity:'',scanPayment:'',payer:'',invoiceType:'',invoiceEntity:'',invoiceDetails:'',notes:'',contractStart:'',contractEnd:'',invoiceStatus:''})
  const formView=shallowReactive({proofs:[],contracts:[],legacy:[],invoices:[],legacyImages:[],invoiceHeading:'',fields,open:false,invoicesOpen:false,editing:false,shopEdited:false,conflict:'',timeline:[],channels:[],invoiceTypes:[],companies:[],entities:[],invoiceEntities:[],legacyOnline:false})
  let formsPromise
  function ensureOfflineForms(){
    if(!formsPromise)formsPromise=view.showForms({
      formView,removeProof,save:saveOrder,close:closeOrder,saveNote:saveOrderNote,addNote:()=>saveOrderNote(fields.notes),
      closeInvoices:()=>{formView.invoicesOpen=false},
      receiptFields:syncReceiptFields,markShop:()=>{formView.shopEdited=true},
      channel:()=>{syncReceiptFields()},markPayer:()=>{payerEdited=true},markInvoiceEntity:()=>{invoiceEntityEdited=true},
      syncPayer:syncCompanyPayer,selectCustomer:()=>{chooseCompany(customers.find(x=>x.enabled&&key(x.company_name)===key(fields.company)));syncCompanyPayer()},
      addProduct:()=>productEditor?.add(),
      companyChanged:()=>{if(!invoiceEntityEdited&&fields.entity)fields.invoiceEntity=fields.entity},
      upload:()=>$('offlineFiles').click(),addFiles:event=>addFiles(event.target),
      uploadContract:()=>$('offlineContractFiles').click(),addContractFiles:event=>addFiles(event.target,true),validateDates:validateContractDates,
      editInvoice:event=>{const button=event.target.closest('[data-invoice-order]');if(button){formView.invoicesOpen=false;openOrder(orders.find(x=>x.id===button.dataset.invoiceOrder),'',true)}}
    }).catch(error=>{formsPromise=null;throw error})
    return formsPromise
  }


  const $ = id => document.getElementById(id)
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))
  const money = value => value === '' || value == null ? '未登记' : '¥' + String(Number(Number(value).toFixed(2)))
  const key = value => String(value || '').replace(/\s/g, '').toLowerCase()
  const invoiceNames = {none:'无需开票',pending:'未开票',applied:'未开票',issued:'已开票',delivered:'已开票'}
  const invoiceState = value => (value==='none'?'none':(['issued','delivered'].includes(value)?'issued':'pending'))
  const invoiceDetails = item => item?.billing_record?.invoiceDetails ?? ''
  const payerName = item => item?.billing_record?.payer ?? (item?.company_name || item?.contact_name || '')
  const sumPaid = (list,inPeriod=dateInRange) => offlineNet(list,inPeriod)
  const hasInvoice = x => ['issued','delivered'].includes(x.invoice_status)
  function invoiceDate(order){
    if(!hasInvoice(order))return '';
    const entry=(order.timeline||[]).slice().reverse().find(e=>{const change=e.changes?.invoice_status;return change&&['issued','delivered'].includes(change.after)&&!['issued','delivered'].includes(change.before)});
    return /^\d{4}-\d{2}-\d{2}/.exec(entry?.date||'')?.[0]||'—';
  }
  let customers=[], orders=[], master={companies:[],customerChannels:[],brands:[]}, tab=location.hash==='#offline-customers'?'customers':'orders', selectedCompany='', invoiceCompany=''
  let payerEdited=false,invoiceEntityEdited=false,editing=null, proofs=[], contractImages=[], orderVersion=0, loading=0, processing=false, saving=false, ready=false

  async function loadOffline(quiet=false) {
    if(window.serviceModuleAllowed&&!window.serviceModuleAllowed('offline'))return
    const version=++loading
    if(!quiet)paintTable('orders',[],'正在读取…')
    try {
      const result=await Promise.all([apiRequest('/api/offline-customers'),apiRequest('/api/offline-orders'),apiRequest('/api/offline-master-data')])
      if(version!==loading)return
      ;[customers,orders,master]=result;ready=true;renderOffline()
      if(formView.open)formView.channels=optionNames(master.customerChannels,fields.channel)
      if(editing && formView.open) {
        const latest=orders.find(x=>x.id===editing.id)
        if(!latest || latest.version!==editing.version) {
          formView.conflict='本订单已有更新，当前输入已保留。请关闭后重新打开最新资料核对。'

        }
      }
      if(invoiceCompany && formView.invoicesOpen)renderInvoices()
    } catch(error) {
      if(version!==loading)return
      if(!quiet||!ready)paintTable('orders',[],error.message||'读取失败')
      if(quiet)throw error
    }
  }
  window.refreshOfflineOrders=()=>page.classList.contains('on') ? loadOffline(true) : Promise.resolve()

  const filterState=reactive({q:'',status:'all',invoice:'all',company:'',mode:'all',start:'',end:''})
  let exportOrderIds=[]
  const customerSort=ListSort.create({customer_no:{label:'客户编号'},company_name:{label:'客户公司名/客户名'},contact_channel:{label:'联系渠道 / 收件信息'}},()=>renderOffline());

  const sortRules=[]
  let dateMode='all',dateRange={start:'',end:''}
  let refundTarget=null,refunding=false,summaryFilter=''
  const offlinePresets=ServiceSavedFilters.mount({host:page.querySelector('.offline-tools'),module:'offline',account:()=>currentUser.account,
    get:()=>({q:filterState.q,status:filterState.status,invoice:filterState.invoice,company:filterState.company,mode:dateMode,range:dateMode==='custom'?{...dateRange}:null}),
    apply:applyOfflinePreset,clear:()=>applyOfflinePreset({q:'',invoice:'all',company:'',mode:'all'})});
  function applyOfflinePreset(value){
    filterState.status=value.status||'all';filterState.q=value.q||'';filterState.invoice=value.invoice||'all';filterState.company=value.company||'';summaryFilter='';selectedCompany='';
    if(value.mode==='custom'){dateMode='custom';dateRange={...value.range};renderOffline()}else setDateRange(value.mode||'all');
    offlinePresets.paint();
  }
  const compareText=(a,b)=>String(a||'').trim().localeCompare(String(b||'').trim(),'zh-CN',{numeric:true,sensitivity:'base'})
  const orderTime=x=>{const time=BeijingTime.parse(x.order_date||x.created_at);return Number.isFinite(time)?time:0}
  function compareProducts(a,b){
    const compare=(x,y)=>compareText(x.info??x.brand,y.info??y.brand)||compareText(x.model,y.model)
    const left=[...(a.products||[])].sort(compare),right=[...(b.products||[])].sort(compare)
    for(let i=0;i<Math.min(left.length,right.length);i++){const value=compare(left[i],right[i]);if(value)return value}
    return left.length-right.length
  }
  function sortedOrders(list){
    return [...list].sort((a,b)=>{
      for(const {field,direction} of sortRules){
        const value=field==='date'?orderTime(a)-orderTime(b):field==='customer'?compareText(a.company_name||a.contact_name,b.company_name||b.contact_name):field==='product'?compareProducts(a,b):field==='receiver'?compareText(a.billing_record?.company,b.billing_record?.company):compareText(invoiceNames[invoiceState(a.invoice_status)],invoiceNames[invoiceState(b.invoice_status)])
        if(value)return value*direction
      }
      return ListSort.recent(a,b)||compareText(b.local_order_no,a.local_order_no)||compareText(a.id,b.id)
    })
  }
  const dateMatches=order=>offlineInPeriod(order,dateInRange)
  function dateInRange(value){
    const {start,end}=dateRange
    if(start&&end&&start>end)return false
    if(!start&&!end)return true
    const time=BeijingTime.parse(value);if(!Number.isFinite(time))return false
    const day=BeijingTime.date(time)
    return (!start||day>=start)&&(!end||day<=end)
  }
  function setDateRange(mode){
    const today=BeijingTime.date(),base=new Date(today+'T00:00:00Z'),iso=date=>date.toISOString().slice(0,10)
    let start=new Date(base),end=new Date(base)
    if(mode==='yesterday'){start.setUTCDate(start.getUTCDate()-1);end=new Date(start)}
    if(mode==='week'||mode==='lastWeek'){start.setUTCDate(start.getUTCDate()-(start.getUTCDay()+6)%7-(mode==='lastWeek'?7:0));end=new Date(start);end.setUTCDate(end.getUTCDate()+6)}
    if(mode==='month'||mode==='lastMonth'){start.setUTCDate(1);if(mode==='lastMonth')start.setUTCMonth(start.getUTCMonth()-1);end=new Date(start);end.setUTCMonth(end.getUTCMonth()+1);end.setUTCDate(0)}
    dateMode=mode;dateRange={start:mode==='all'?'':iso(start),end:mode==='all'?'':iso(end)}
    renderOffline()
  }
  let statsModel=[];
  function paintTable(kind,rows,message=''){
    const sort=kind==='orders'?sortRules[0]:customerSort.rules[0];
    const state={kind,rows,message,stats:statsModel,summaryFilter,money,date:BeijingTime.display,channel:channelValue,
      invoiceState,invoiceNames,hasInvoice,invoiceDate,invoiceDetails,sortCustomer:key=>customerSort.toggle(key),
      sort:sort?.field||sort?.key,direction:sort?.direction,
      filterKey:JSON.stringify([kind,selectedCompany,filterState.q,filterState.company,filterState.invoice,filterState.status,dateRange,summaryFilter,sort])};
    view.showTable(state)
  }
  function orderRows(list){paintTable('orders',sortedOrders(list.filter(dateMatches)))}
  function renderSummary(list,customerCount=new Set(list.map(x=>x.customer_id||x.company_name||x.contact_name).filter(Boolean)).size,inPeriod=dateInRange) {
    statsModel=[
      ['customers','我的客户',customerCount],['orders','线下订单',list.length],
      ['paid','实际收款总额',money(sumPaid(list,inPeriod))],
      ['pending','未开票订单',list.filter(x=>invoiceState(x.invoice_status)==='pending').length],
      ['refunded','退款订单',list.filter(x=>x.refunded||x.refunded_at).length]
    ];
  }
  function renderOffline() {
    offlinePresets.paint();offlinePresets.actions.hidden=tab!=='orders';if(tab!=='orders')offlinePresets.box.hidden=true;
    exportOrderIds=[]
    const q=filterState.q.trim().toLowerCase(),filter=filterState.invoice
    $('offlineDateTools').hidden=tab==='customers'&&!selectedCompany
    filterState.mode=dateMode;$('offlineDateEdit').hidden=dateMode!=='custom'
    $('offlineDateTools').title=dateRange.start?dateRange.start+' 至 '+dateRange.end:''
    const companyModel=companyFilter(master.companyFilters,orders.map(order=>order.billing_record?.company))
    if(filterState.company)filterState.company=companyModel.selected(filterState.company)
    view.setCompanies(companyModel.options,tab==='customers')
    const company=filterState.company
    page.querySelectorAll('[data-off-tab]').forEach(x=>x.classList.toggle('on',x.dataset.offTab===tab))
    $('offlineStatusFilter').hidden=tab==='customers';$('offlineInvoiceFilter').hidden=tab==='customers';$('offlineCompanySummary').hidden=true
    if(tab==='customers') {
      const matches=customers.filter(x=>[x.customer_no,x.company_name,x.contact_name,x.contact_phone,x.contact_info,x.contact_channel,x.wechat_id,x.platform_customer_id,x.shop_name].join(' ').toLowerCase().includes(q))
      const customer=customers.find(x=>x.id===selectedCompany)||(q&&matches.length===1?matches[0]:null)
      if(customer) {
        $('offlineDateTools').hidden=false
        const list=orders.filter(x=>x.customer_id===customer.id&&dateMatches(x))
        renderSummary(list,1)
        $('offlineCompanySummary').hidden=false
        view.setCustomerSummary({customer,channel:channelValue(customer),contact:customer.contact_channel==='微信'?customer.wechat_id:customer.platform_customer_id,total:money(sumPaid(list)),invoices:list.filter(hasInvoice).length})
        exportOrderIds=sortedOrders(list).map(x=>x.id)
        orderRows(list);return
      }
      const ids=new Set(matches.map(x=>x.id))
      exportOrderIds=sortedOrders(orders.filter(x=>ids.has(x.customer_id))).map(x=>x.id)
      renderSummary(orders.filter(x=>ids.has(x.customer_id)),matches.length,()=>true)
      const grouped=new Map();
      for(const order of orders){
        if(!grouped.has(order.customer_id))grouped.set(order.customer_id,[]);
        grouped.get(order.customer_id).push(order);
      }
      paintTable('customers',customerSort.sort(matches).map(customer=>{
        const list=grouped.get(customer.id)||[];
        return {...customer,count:list.length,paidTotal:sumPaid(list,()=>true)};
      }));
      return
    }
    const scoped=orders.filter(x=>dateMatches(x)&&(filterState.status==='all'||(filterState.status==='refunded'?isRefunded(x):!isRefunded(x)))&&(!company||companyModel.matches(x.billing_record?.company,company))&&[x.company_name,x.contact_name,x.contact_channel,x.platform_customer_id,x.contact_snapshot,x.local_order_no,x.erp_order_no,x.notes,...(x.products||[]).map(p=>[p.info,p.brand,p.model,p.product,p.notes].join(' '))].join(' ').toLowerCase().includes(q)&&(filter==='all'||(filter==='issued'?hasInvoice(x):filter==='pending'?invoiceState(x.invoice_status)==='pending':x.invoice_status===filter)))
    // Card selection narrows rows only; counters retain the other active filters.
    const list=scoped.filter(x=>summaryFilter==='pending'?invoiceState(x.invoice_status)==='pending':summaryFilter==='refunded'?!!(x.refunded||x.refunded_at):true)
    exportOrderIds=sortedOrders(list).map(x=>x.id)
    renderSummary(scoped);orderRows(list)
  }

  function optionNames(values,selected){
    return [...new Set([...values,selected].filter(Boolean))]
  }
  function populateOptions(item){
    const companies=master.companies.map(x=>x.short_name||x.name)
    formView.channels=optionNames(master.customerChannels,channelValue(item))
    formView.invoiceTypes=optionNames(['普票','专票'],item?.invoice_type)
    formView.companies=customers.filter(x=>x.enabled).map(x=>x.company_name)
    formView.entities=optionNames(companies,item?.billing_record?.company)
    formView.invoiceEntities=optionNames(companies,item?.billing_record?.invoiceEntity)
  }
  let productEditor=null
  function readProducts(){return productEditor?.read()||[]}


  function viewContract(item) {
    if(item)view.showContract(item)
  }
  function renderProofs(contract=false){
    formView[contract?'contracts':'proofs']=(contract?contractImages:proofs).slice()
  }
  function removeProof(contract,index){
    if(processing||saving)return
    const items=contract?contractImages:proofs
    items.splice(index,1)
    renderProofs(contract)
  }
  async function addFiles(input,contract=false) {
    const files=[...input.files],version=orderVersion,items=contract?contractImages:proofs;input.value=''
    if(processing||saving||!files.length)return
    if(files.some(f=>!AttachmentFiles.supports(f)))return PlatformUI.message('请选择图片/PDF文件')
    if(items.length+files.length>50)return PlatformUI.message(contract?'合同附件最多50份':'最多50份凭证')
    processing=true;$('offlineOrderSave').disabled=true
    try {
      const added=await Promise.all(files.map(compressChargeImage))
      if(version===orderVersion){items.push(...added);renderProofs(contract)}
    }catch(e){PlatformUI.error(e.message)}finally{processing=false;if(!saving)$('offlineOrderSave').disabled=false}
  }
  function validateContractDates() {
    const start=fields.contractStart,end=fields.contractEnd
    $('offlineContractEnd').setCustomValidity(start&&end&&start>end?'合同结束日期不能早于开始日期':'')
  }
  function closeOrder() {orderVersion++;view.hideProducts();productEditor=null;formView.open=false;editing=null}
  function syncCompanyPayer() {
    const company=fields.company.trim()
    if(!payerEdited)fields.payer=company
  }
  const channelValue = item => item?.contact_channel==='店铺' ? item.shop_name||'店铺' : item?.contact_channel||''
  async function chooseCompany(customer) {
    if(!customer)return
    fields.company=customer.company_name;syncCompanyPayer()
    fields.recipient=customer.contact_info||''
    const channel=channelValue(customer)
    const version=orderVersion
    formView.channels=optionNames(master.customerChannels,channel)
    await nextTick()
    if(version!==orderVersion||fields.company!==customer.company_name)return
    fields.channel=channel
    fields.wechat=customer.wechat_id||'';fields.customerId=customer.platform_customer_id||'';syncReceiptFields()
  }

  function defaultContractPeriod(){const start=BeijingTime.date(),[y,m,d]=start.split('-').map(Number),last=new Date(Date.UTC(y+1,m,0)).getUTCDate();return [start,`${y+1}-${String(m).padStart(2,'0')}-${String(Math.min(d,last)).padStart(2,'0')}`]}
  const auditLabels={refunded_at:'退款确认时间',refund_amount:'退款金额',reference_type:'单号类型',invoice_images:'发票凭证',contact_phone:'手机号',wechat_id:'微信号',platform_customer_id:'客户 ID',shop_name:'店铺',contract_images:'合同图片',contract_start_date:'合同开始日期',contract_end_date:'合同结束日期',company_name:'客户公司名/客户名',customer_id:'客户关联',contact_name:'联系人',contact_channel:'联系渠道',contact_snapshot:'收件信息',source_channel:'客户来源',record_mode:'产品记录方式',products:'产品明细',erp_order_no:'ERP订单号/快递单号',total_amount:'产品合计',paid_amount:'实际收款',billing_record:'收款与发票资料',invoice_status:'开票状态',invoice_type:'发票类型',invoice_title:'发票抬头',invoice_no:'发票号码',notes:'备注'}
  function auditParsed(value) {
    if(typeof value==='string'&&/^[\[{]/.test(value.trim())){try{return JSON.parse(value)}catch{}}
    return value
  }
  function auditDisplay(key,value) {
    value=auditParsed(value)
    if(value==null||value==='')return '未填写'
    if(['contract_images','invoice_images','proofs'].includes(key)){
      const files=Array.isArray(value)?value:[]
      return files.length?`${files.length} 份：${files.map((file,index)=>typeof file==='object'?file?.name||`附件${index+1}`:`附件${index+1}`).join('、')}`:'无附件'
    }
    if(key==='invoice_status'||key==='invoiceStatus')return invoiceNames[value]||'未填写'
    if(key==='record_mode')return {products:'产品明细',erp:'ERP订单'}[value]||'未填写'
    if(key==='reference_type')return {erp:'ERP订单号',tracking:'快递单号'}[value]||'未选择'
    if(key==='customer_id')return value?'已关联客户档案':'未关联客户档案'
    if(['total_amount','paid_amount','customerAmount','supplierAmount','unitPrice'].includes(key))return money(value)
    return typeof value==='object'?'已填写':String(value)
  }
  function auditLine(label,key,before,after) {
    const oldText=auditDisplay(key,before),newText=auditDisplay(key,after)
    return {label,text:oldText===newText?'内容已更新（'+newText+'）':oldText+' → '+newText}
  }
  function auditChange(key,change) {
    const before=auditParsed(change?.before),after=auditParsed(change?.after)
    if(key==='billing_record'){
      const labels={company:'收款主体',payer:'付款公司／客户',proofs:'收款凭证',invoiceEntity:'我司开票主体',invoiceDetails:'客户开票资料',customerAmount:'客户收取金额',supplierAmount:'维修成本',method:'收款方式',reference:'收款单号',shopName:'店铺名称',scanPayment:'是否扫码支付',invoiceStatus:'开票状态',invoiceType:'发票类型'}
      return Object.entries(labels).filter(([field])=>JSON.stringify(before?.[field]??'')!==JSON.stringify(after?.[field]??'')).map(([field,label])=>auditLine(label,field,before?.[field],after?.[field]))
    }
    if(key==='products'){
      const oldItems=Array.isArray(before)?before:[],newItems=Array.isArray(after)?after:[]
      const labels={info:'产品信息',amount:'金额',brand:'品牌',product:'产品',model:'型号规格',quantity:'数量',unitPrice:'单价',notes:'产品备注'}
      return Array.from({length:Math.max(oldItems.length,newItems.length)},(_,index)=>{
        const oldItem=oldItems[index],newItem=newItems[index],title=`第${index+1}项产品`
        if(!oldItem||!newItem){const item=newItem||oldItem;return {label:(newItem?'新增':'删除')+title,text:Object.entries(labels).filter(([field])=>item?.[field]!=null&&item[field]!=='').map(([field,label])=>label+'：'+auditDisplay(field,item[field])).join('\n')}}
        return Object.entries(labels).filter(([field])=>String(oldItem[field]??'')!==String(newItem[field]??'')).map(([field,label])=>auditLine(title+' · '+label,field,oldItem[field],newItem[field]))
      })
    }
    return auditLine(auditLabels[key],key,before,after)
  }
  function renderHistory(item) {
    $('offlineHistory').hidden=!item;$('offlineHistory').open=false
    formView.timeline=(item?.timeline||[]).slice().reverse().map(t=>({
      summary:BeijingTime.display(t.date)+' · '+t.operator+(t.account?'（'+t.account+'）':'')+' · '+t.text,
      changes:Object.entries(t.changes||{}).filter(([key])=>auditLabels[key]).map(([key,change])=>auditChange(key,change)).flat(2)
    }))
  }
  function receiptMethod(value){return ({'微信支付':'微信／支付宝支付','支付宝支付':'微信／支付宝支付','支付宝':'微信／支付宝支付','对公收款':'对公支付'}[value]||value||'')}
  function syncReceiptFields(){
    if(fields.method==='线上支付'&&!formView.shopEdited)fields.receiptShop=fields.channel==='微信'?'':fields.channel
  }
  function copyOrderValues(source) {
    const b=source.billing_record||{};
    return {
      company_name:source.company_name||source.contact_name,contact_channel:channelValue(source),
      contact_snapshot:source.contact_snapshot,wechat_id:source.wechat_id,platform_customer_id:source.platform_customer_id,
      products:(source.products||[]).map(p=>({
        info:p.info??[p.brand,p.product,p.model,p.quantity?`× ${p.quantity}件`:''].filter(Boolean).join(' '),
        amount:p.amount??'',notes:p.notes||''
      })),
      invoice_type:source.invoice_type,invoice_status:invoiceState(source.invoice_status)==='none'?'none':'pending',
      billing_record:{method:receiptMethod(b.method||source.customer_payment_method)==='线上支付'?'':receiptMethod(b.method||source.customer_payment_method),
        company:b.company,payer:b.payer,invoiceEntity:b.invoiceEntity,invoiceDetails:b.invoiceDetails}
    };
  }
  async function openOrder(item=null,company='',billing=false,copySource=null) {
    if(window.serviceModuleAllowed&&!window.serviceModuleAllowed('offline'))return PlatformUI.message('管理员未分配此模块的使用权限')
    if(saving||processing)return PlatformUI.message('正在处理，请稍候')
    if(!ready){await loadOffline();if(!ready)return}
    const version=++orderVersion
    try{const latest=await apiRequest('/api/offline-master-data');if(version!==orderVersion)return;master=latest}catch(e){PlatformUI.error(e.message);return}
    await ensureOfflineForms()
    if(version!==orderVersion)return
    view.hideProducts();productEditor=null
    editing=item;formView.editing=!!item
    if(copySource)item=copyOrderValues(copySource)
    formView.conflict=''
    const b=item?.billing_record||{},values={orderDate:editing?(item?.order_date||item?.created_at?.slice(0,10)):BeijingTime.date(),company:item?.company_name||item?.contact_name,channel:channelValue(item),recipient:item?.contact_snapshot,wechat:item?.wechat_id,customerId:item?.platform_customer_id,invoiceType:item?.invoice_type,method:receiptMethod(b.method||item?.customer_payment_method),reference:b.reference,receiptShop:b.shopName,entity:b.company,scanPayment:b.scanPayment||'否',payer:b.payer,invoiceEntity:b.invoiceEntity,invoiceDetails:invoiceDetails(item),notes:'',contractStart:item?.contract_start_date,contractEnd:item?.contract_end_date}
    populateOptions(item)
    formView.legacyOnline=values.method==='线上支付'
    await nextTick()
    if(version!==orderVersion)return
    for(const [key,value] of Object.entries(values))fields[key]=value??''
    renderOrderNotes(editing);
    if(!editing){const [start,end]=defaultContractPeriod();fields.contractStart=start;fields.contractEnd=end}
    formView.shopEdited=b.method==='线上支付'&&!!b.shopName&&b.shopName!==fields.channel
    syncReceiptFields()
    payerEdited=!!item&&Object.hasOwn(b,'payer')&&b.payer!==fields.company
    invoiceEntityEdited=!!b.invoiceEntity&&b.invoiceEntity!==b.company
    syncCompanyPayer()

    fields.invoiceStatus=invoiceState(item?.invoice_status)

    $('offlineProductTotal').textContent=''
    const editor=await view.showProducts(item?.products?.length?item.products:[{}],money)
    if(version!==orderVersion)return
    productEditor=editor
    contractImages=(item?.contract_images||[]).map(x=>({...x}));renderProofs(true);validateContractDates()
    $('offlineBrandHint').hidden=true;
    $('offlineProductHint').hidden=true;proofs=(b.proofs||[]).map(x=>({...x}));renderProofs();renderHistory(editing)
    const legacy=[['原客户联系人',item?.contact_name],['原手机号',item?.contact_phone],['原关联单号',item?.erp_order_no],['订单日期',item?.order_date],['退款时间',item?.refunded_at],['合同日期',item?.contract_date],['客户打款日期',item?.payment_date],['发货日期',item?.delivery_date],['原收款方式',!b.method&&item?.customer_payment_method],['原我司收款方式',!b.method&&item?.collection_method]].filter(x=>x[1])
    formView.legacy=legacy.map(([label,value])=>({label,value:(label.endsWith('日期')||label==='退款时间')?BeijingTime.display(value):value}))
    formView.legacyImages=(item?.invoice_images||[]).filter(AttachmentFiles.valid)
    if(company)await chooseCompany(customers.find(x=>x.id===company))
    if(version!==orderVersion)return
    formView.open=true;await nextTick()
    const body=$('offlineOrderForm').parentElement;body.scrollTop=0
    if(billing)requestAnimationFrame(()=>{$('offlineBillingSection').scrollIntoView({block:'start'});$('offlineMethod').focus({preventScroll:true})})
  }
  function renderOrderNotes(item){
    $('offlineNoteAdd').hidden=!item;$('offlineNoteFeedback').textContent='';
    view.setNotes(item?.note_entries||[])
  }
  async function saveOrderNote(text,noteId){
    if(saving||!editing)return;if(!text.trim())return PlatformUI.message('请输入备注内容');
    saving=true;const version=orderVersion;const noteButtons=[...$('offlineNoteHistory').querySelectorAll('button'),$('offlineNoteAdd'),$('offlineOrderSave')];noteButtons.forEach(b=>b.disabled=true);
    try{const result=await apiRequest('/api/offline-orders/'+encodeURIComponent(editing.id)+'/notes',{method:'POST',body:JSON.stringify({text,noteId,version:editing.version})});if(version!==orderVersion)return;editing=result;fields.notes='';renderOrderNotes(result);await loadOffline(true);PlatformUI.success('备注已保存')}catch(e){$('offlineNoteFeedback').textContent=e.message}finally{saving=false;noteButtons.forEach(b=>b.disabled=false)}
  }
  async function saveOrder() {
    if(processing||saving)return
    syncReceiptFields();validateContractDates();if(!$('offlineOrderForm').reportValidity())return
    const method=fields.method
    if(method==='微信／支付宝支付'&&!proofs.length)return PlatformUI.message('请上传收款凭证')
    if(method==='线上支付'&&!fields.reference.trim()&&!proofs.length)return PlatformUI.message('单号和凭证至少提供一项')
    const b={method,reference:['对公支付','微信／支付宝支付'].includes(method)?'':fields.reference.trim(),shopName:method==='线上支付'?fields.receiptShop.trim():'',company:['线上支付','微信／支付宝支付'].includes(method)?'':fields.entity,scanPayment:method==='对公支付'?fields.scanPayment:'',payer:fields.payer.trim(),proofs,invoiceEntity:fields.invoiceEntity,invoiceDetails:fields.invoiceDetails.trim()}
    const company=fields.company.trim(),match=customers.find(x=>x.enabled&&key(x.company_name)===key(company))
    const payload={...(!editing?{orderDate:fields.orderDate}:{}),companyName:company,customerId:match?.id||'',contactChannel:fields.channel.trim(),contactSnapshot:fields.recipient.trim(),wechatId:fields.channel==='微信'?fields.wechat.trim():'',platformCustomerId:fields.channel&&fields.channel!=='微信'?fields.customerId.trim():'',shopName:fields.channel==='微信'?'':fields.channel,invoiceType:fields.invoiceType,recordMode:'products',products:readProducts(),billingRecord:b,invoiceStatus:fields.invoiceStatus,notes:fields.notes.trim(),contractImages:contractImages.map(x=>({...x})),contractStartDate:fields.contractStart,contractEndDate:fields.contractEnd}
    if(editing){delete payload.notes;if(fields.notes.trim())return PlatformUI.message('请先点击新增备注保存填写的内容');}
    const version=orderVersion,item=editing;saving=true;$('offlineOrderSave').disabled=true
    try {
      await apiRequest(item?'/api/offline-orders/'+encodeURIComponent(item.id):'/api/offline-orders',{method:item?'PUT':'POST',headers:item?{'If-Match':item.version}:{},body:JSON.stringify(payload)})
    }catch(e){
      PlatformUI.error(e.message||'保存失败')
      return
    }finally{
      saving=false
      if(!processing)$('offlineOrderSave').disabled=false
    }
    if(version===orderVersion)closeOrder()
    try{await loadOffline(true);PlatformUI.success('订单已保存')}
    catch{PlatformUI.message('订单已保存，列表暂时未更新，请稍后重新读取。')}
  }
  function renderInvoices() {
    const c=customers.find(x=>x.id===invoiceCompany);formView.invoiceHeading=(c?.company_name||'客户')+' · 发票记录'
    const list=orders.filter(x=>x.customer_id===invoiceCompany&&dateMatches(x)&&hasInvoice(x))
    formView.invoices=list.map(x=>({...x,statusLabel:invoiceNames[x.invoice_status],dateLabel:BeijingTime.display(x.order_date),details:invoiceDetails(x),images:(x.invoice_images||[]).filter(AttachmentFiles.valid)}))
  }
  function listClick(e){
    const b=e.target.closest('button');if(!b)return
    if(b.dataset.offSummary){const next=summaryFilter===b.dataset.offSummary?'':b.dataset.offSummary;summaryFilter=next;tab='orders';selectedCompany='';rememberServicePage(3);renderOffline()}
    if(b.dataset.offRefund)openRefund(orders.find(x=>x.id===b.dataset.offRefund))
    if(b.dataset.offContract)viewContract(orders.find(x=>x.id===b.dataset.offContract))
    if(b.dataset.offSort){
      const field=b.dataset.offSort
      const index=sortRules.findIndex(x=>x.field===field)
      if(index<0)sortRules.splice(0,sortRules.length,{field,direction:field==='date'?-1:1})
      else if(field==='date'&&sortRules[index].direction===-1)sortRules[index].direction=1
      else sortRules.splice(index,1)
      renderOffline()
    }
    if(b.dataset.offTab){summaryFilter='';tab=b.dataset.offTab;selectedCompany='';filterState.q='';rememberServicePage(3);renderOffline()}
    if(b.dataset.offCompany){selectedCompany=b.dataset.offCompany;renderOffline()}
    if(b.id==='offlineBackCompanies'){selectedCompany='';filterState.q='';renderOffline()}
    if(b.dataset.offEdit||b.dataset.offBill)openOrder(orders.find(x=>x.id===(b.dataset.offEdit||b.dataset.offBill)),'',!!b.dataset.offBill)
    if(b.dataset.offCopy){const source=orders.find(x=>x.id===b.dataset.offCopy);if(source)openOrder(null,'',false,source)}
    if(b.dataset.offNew)openOrder(null,b.dataset.offNew)
    if(b.dataset.offInvoices){invoiceCompany=b.dataset.offInvoices;ensureOfflineForms().then(()=>{renderInvoices();formView.invoicesOpen=true}).catch(e=>PlatformUI.error(e.message))}
  }
  function openRefund(order){
    if(!order||order.refunded||order.refunded_at||refunding)return
    refundTarget={...order};$('offlineRefundError').textContent=''
    $('offlineRefundDescription').textContent=`订单：${order.local_order_no} · ${order.company_name||order.contact_name||''}，退款金额：${money(order.actual_received_amount??(order.record_mode==='erp'?0:order.total_amount))}`
    $('offlineRefundDialog').showModal()
  }
  function cancelRefund(){if(!refunding){$('offlineRefundDialog').close();refundTarget=null}}
  async function confirmRefund(){
    if(!refundTarget||refunding)return
    refunding=true;$('offlineRefundConfirm').disabled=$('offlineRefundCancel').disabled=true;$('offlineRefundError').textContent=''
    try{
      const result=await apiRequest('/api/offline-orders/'+encodeURIComponent(refundTarget.id)+'/refund',{method:'POST',headers:{'If-Match':refundTarget.version},body:JSON.stringify({confirm:true})})
      orders=orders.map(x=>x.id===result.id?result:x);$('offlineRefundDialog').close();refundTarget=null;renderOffline();PlatformUI.success('已登记退款，实际收款总额已更新')
    }catch(error){$('offlineRefundError').textContent=error.message||'登记失败，请稍后重试'}
    finally{refunding=false;$('offlineRefundConfirm').disabled=$('offlineRefundCancel').disabled=false}
  }
  async function exportOrders() {
    const button=$('offlineExport');if(button.disabled)return
    button.disabled=true;button.textContent='正在导出…'
    let link=null,url=''
    try {
      if(!ready)throw Error('请等待订单列表加载完成')
      renderOffline()
      const result=await apiRequest('/api/offline-orders-export',{method:'POST',body:JSON.stringify({ids:exportOrderIds})})
      const bytes=Uint8Array.from(atob(result.content),char=>char.charCodeAt(0))
      url=URL.createObjectURL(new Blob([bytes],{type:result.mimeType}))
      link=document.createElement('a');link.href=url;link.download=result.filename
      document.body.appendChild(link);link.click()
      PlatformUI.success(`已生成 ${result.orderCount} 条订单的表格，下载已开始`)
    } catch(error){PlatformUI.error(error.message||'导出失败，请稍后重试')}
    finally {
      link?.remove();if(url)setTimeout(()=>URL.revokeObjectURL(url),60000)
      button.disabled=false;button.textContent='导出订单表'
    }
  }
  function openDateRange(){
    filterState.start=dateRange.start||BeijingTime.date();filterState.end=dateRange.end||BeijingTime.date()
    $('offlineDateError').textContent='';$('offlineDateDialog').showModal()
  }
  function selectDate(){const mode=filterState.mode;if(mode==='custom')openDateRange();else setDateRange(mode)}
  function cancelDate(){$('offlineDateDialog').close();filterState.mode=dateMode}
  function saveDate(event){
    event.preventDefault();const start=filterState.start,end=filterState.end
    if(!start||!end)return $('offlineDateForm').reportValidity()
    if(start>end){$('offlineDateError').textContent='开始日期不能晚于结束日期';return}
    dateMode='custom';dateRange={start,end};$('offlineDateDialog').close();renderOffline()
  }
  view.bindControls({state:filterState,click:listClick,export:exportOrders,create:()=>openOrder(),cancelRefund,refund:confirmRefund,openDate:openDateRange,cancelDate,saveDate,selectDate,search:()=>{selectedCompany='';if(filterState.q.trim()){filterState.invoice='all';filterState.company='';summaryFilter='';setDateRange('all')}else renderOffline()},filter:renderOffline})
  window.editOfflineOrder=id=>openOrder(orders.find(x=>x.id===id))
  window.newOfflineOrder=company=>openOrder(null,company)
  window.viewOfflineOrder=window.editOfflineOrder
  const servicePageHashes=['repair','billing','statistics','offline','payments','returns']
  const pageAllowed=index=>(!window.serviceModuleAllowed||window.serviceModuleAllowed(servicePageHashes[index]))&&index!==4
  let activeServicePage=null,repairCustomerTab=false
  const noModules=document.createElement('section');noModules.className='panel';noModules.hidden=true;noModules.textContent='暂未分配可用模块';document.querySelector('main').appendChild(noModules)
  function rememberServicePage(index) {
    const hash='#'+(index===0&&repairCustomerTab?'repair-customers':index===3&&tab==='customers'?'offline-customers':servicePageHashes[index])
    if(location.hash!==hash&&window.ServiceNavigation)window.ServiceNavigation.remember(hash)
  }
  window.switchServicePage = function(index,customerTab=false) {
    if(!Number.isInteger(index)||index<0||index>=servicePageHashes.length)return
    if(!pageAllowed(index))index=[0,3,5,1,2,4].find(i=>pageAllowed(i))??-1
    repairCustomerTab=index===0&&customerTab;
    window.RepairCustomers.show(repairCustomerTab);
    activeServicePage=index;noModules.hidden=index!==-1
    const orderMode=index===0
    ordersHeader.style.display=orderMode?'flex':'none';ordersStats.style.display=orderMode?'grid':'none';ordersPanel.style.display=orderMode&&!repairCustomerTab?'block':'none'
    billingPage.classList.toggle('on',index===1);statisticsPage.classList.toggle('on',index===2);page.classList.toggle('on',index===3);refundPage.classList.toggle('on',index===4)
    if(index===5)returnWorkspace.show();else returnWorkspace.hide()
    if(index!==-1)rememberServicePage(index)
    if(index===1)renderBilling();if(index===2)renderStatistics();if(index===3)loadOffline();if(index===4)loadRefunds()
  }
  window.applyServiceModules=()=>{
    window.ServiceNavigation?.publish(currentUser)
    if(!pageAllowed(3)){loading++;ready=false;orders=[];customers=[];closeOrder();formView.invoicesOpen=false;$('offlineRefundDialog').close();refundTarget=null}
    if(window.serviceModuleAllowed&&!window.serviceModuleAllowed('repair')){if(typeof closeForm==='function')closeForm()}
    if(window.serviceModuleAllowed&&!['repair','billing','statistics'].some(window.serviceModuleAllowed)){if(typeof historyOverlay!=='undefined')closeArchiveDialog();closeProof()}
    if(activeServicePage===null||!pageAllowed(activeServicePage))restoreServicePage()
  }
  function restoreServicePage() {
    const hash=location.hash.slice(1)
    let index=hash==='repair-customers'?0:hash==='offline-customers'?3:servicePageHashes.indexOf(hash)
    if(index<0||(index===4&&!(window.PlatformWebApps||[]).includes('finance')))index=0
    if(index===3)tab=hash==='offline-customers'?'customers':'orders'
    window.switchServicePage(index,hash==='repair-customers')
  }
  window.restoreServicePage=restoreServicePage
  window.suspendServicePage=()=>{returnWorkspace.hide();activeServicePage=null}
  window.applyServiceModules()
  return ()=>{loading++;orderVersion++;returnWorkspace.dispose();noModules.remove()}
}
