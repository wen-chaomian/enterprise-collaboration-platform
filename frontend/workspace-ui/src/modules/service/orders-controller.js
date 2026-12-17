import {repairFilters,billingFilters} from './filter-state.js'
import {nextTick} from 'vue'
import {draft,resetDraft} from './order-draft.js'
import {archiveDialog,closeArchiveDialog,showArchiveDialog} from './archive-dialog.js'
import {companyFilter} from './company-filter.js'
import {catalogView} from './catalog-state.js'
import {showProof,closeProof} from './charge-proof.js'
import {apiRequest,cloudCall,API_BASE} from './api.js'
export function startServiceOrders(){
const lifetime=new AbortController()
let render,save,confirmPay,ship
// The shared detail and pagination handlers wrap these actions during mounting.
const bindings={
  startPendingOrder:{get:()=>startPendingOrder},
  openForm:{get:()=>openForm,set:value=>{openForm=value}},
  closeForm:{get:()=>closeForm,set:value=>{closeForm=value}},
  edit:{get:()=>edit,set:value=>{edit=value}},
  render:{get:()=>render,set:value=>{render=value}},
  save:{get:()=>save,set:value=>{save=value}},
  confirmPay:{get:()=>confirmPay,set:value=>{confirmPay=value}},
  ship:{get:()=>ship,set:value=>{ship=value}},
  completeExternal:{get:()=>completeExternal,set:value=>{completeExternal=value}},
  renderBilling:{get:()=>renderBilling,set:value=>{renderBilling=value}},
  renderStatistics:{get:()=>renderStatistics,set:value=>{renderStatistics=value}},
  viewOrderHistory:{get:()=>viewOrderHistory,set:value=>{viewOrderHistory=value}},
  openChargeForm:{get:()=>openChargeForm,set:value=>{openChargeForm=value}},
  editInvoiceInfo:{get:()=>editInvoiceInfo,set:value=>{editInvoiceInfo=value}},
  assignSupplier:{get:()=>assignSupplier,set:value=>{assignSupplier=value}},
  savePrivateNote:{get:()=>savePrivateNote,set:value=>{savePrivateNote=value}},
  saveServiceMessage:{get:()=>saveServiceMessage,set:value=>{saveServiceMessage=value}},
  markInvoice:{get:()=>markInvoice,set:value=>{markInvoice=value}},
  switchServicePage:{get:()=>switchServicePage,set:value=>{switchServicePage=value}},
  refreshCloudOrders:{get:()=>refreshCloudOrders,set:value=>{refreshCloudOrders=value}},
  currentUser:{get:()=>currentUser},
  data:{get:()=>data},
  allRepairUnits:{get:()=>allRepairUnits},
  visibleUnitIds:{get:()=>visibleUnitIds},
  visibleChannels:{get:()=>visibleChannels},
  historyViewVersion:{get:()=>historyViewVersion},
  serviceArchive:{get:()=>serviceArchive},
  ownerFilter:{get:()=>ownerFilter},
  dateFilter:{get:()=>dateFilter},
  unitFilter:{get:()=>unitFilter},
  ordersHeader:{get:()=>ordersHeader},
  ordersPanel:{get:()=>ordersPanel},
  ordersStats:{get:()=>ordersStats},
  serviceForm:{get:()=>serviceForm},
  billingSortRules:{get:()=>billingSortRules},
  hEsc:{get:()=>hEsc},
  compressChargeImage:{get:()=>compressChargeImage},
  repairUnitKind:{get:()=>repairUnitKind},
  loadRefunds:{get:()=>loadRefunds},
  fromCloud:{get:()=>fromCloud},
  updateBillingSortHeaders:{get:()=>renderBilling},
  sortBillingOrders:{get:()=>sortBillingOrders},
  viewChargeProof:{get:()=>viewChargeProof},
  selectArchiveTab:{get:()=>selectArchiveTab},
}
for(const [name,binding] of Object.entries(bindings))Object.defineProperty(window,name,{configurable:true,...binding})
const currentUser=JSON.parse(sessionStorage.getItem('after_sales_session_v1')||'{}')
let filter=-1,data=[]
let openForm,edit
function closeForm(){serviceFormVersion++;draft.visible=false}
function repairUnitKind(value){
  if(value&&typeof value==='object')return value.repairUnitKind||(value.supplierId==='OTHER'?'other':value.repairMode==='internal'?'internal':'supplier');
  return window.serviceCatalog?.units.find(x=>x.id===value)?.kind||(value==='INTERNAL'?'internal':value==='OTHER'?'other':'supplier');
}
window.serviceModuleAllowed=key=>!Array.isArray(currentUser.serviceModules)||currentUser.serviceModules.includes(key);
function displayRepairMoney(value){return value!==''&&value!=null?'¥'+hEsc(String(Number(value))):'-'}
const cloudStatusNames = ['客服预录待收件','待损坏判定','内部维修中','内部维修待发货','已完结','无法维修','内部费用待确认','外修待收件','外修检测中','外修报价待确认','外修维修中','外修已寄回']
function serviceOrderShipping(order){return order.status===3||(order.status===10&&!!order.supplierResult&&!!order.address)}
function serviceStatusGroupMatches(order,group){if(group.key==='repair')return group.states.includes(order.status)&&!serviceOrderShipping(order);if(group.key==='return')return group.states.includes(order.status)||serviceOrderShipping(order);return group.states.includes(order.status)}
function cloudStatusName(order){if(order?.statusLabel)return order.statusLabel;const status=typeof order==='number'?order:order.status;if(status===-1)return '待补单号';if(repairUnitKind(order)==='other')return ({0:'待收件 · 客服跟进',2:'处理中 · 客服跟进',3:'待发货 · 客服跟进',4:'已完结'})[status]||'客服跟进中';if(typeof order==='object'&&serviceOrderShipping(order))return '待发货';return status===9&&typeof order==='object'&&order.supplierResult?'待客服补地址':cloudStatusNames[status]||'处理中'}

const allRepairUnits = { INTERNAL: '我司维修部', GD001: '鹏立鑫', GD002: '泰视朗', GD003: '山一伟业', OTHER: '其他供应商' }
const defaultChannels = ['淘宝', '京东', '拼多多', '抖音', '微信', '线下']
const visibleUnitIds = currentUser.allowedRepairUnits && currentUser.allowedRepairUnits.length ? currentUser.allowedRepairUnits : Object.keys(allRepairUnits)
const visibleChannels = [...(currentUser.customerChannels || [])]
catalogView.repairUnits=visibleUnitIds.filter(id=>allRepairUnits[id]).map(value=>({value,label:allRepairUnits[value]}))
catalogView.channels=visibleChannels.map(value=>({value,label:value}))
catalogView.filterUnits=catalogView.repairUnits
catalogView.notice=false

function fromCloud(order) {
  return { ...order, tracking: order.pendingTracking?order.id:order.trackingNo, time: order.updatedAt }
}

const cloudStyle = document.createElement('style')
cloudStyle.textContent = '.legacy-invoice-field{display:none!important} .s6{background:#fff0d5;color:#a45c00}.s5{background:#fee9e8;color:#c43b32}.modal{max-height:90vh;display:flex;flex-direction:column}.form{overflow-y:auto}.form select{display:block;width:100%;margin-top:8px;border:1px solid #e1e7ef;border-radius:10px;padding:11px 12px;background:#fff;color:#172033}.form-section{border-top:1px solid #e9edf3;padding-top:16px;margin-top:2px}.form-section:first-of-type{border-top:0;padding-top:0}.form-section b{font-size:16px}.form-section span{display:block;color:#8a94a6;font-size:12px;margin-top:4px}.stats{grid-template-columns:repeat(auto-fit,minmax(120px,1fr))}.cloud-toolbar{display:grid;grid-template-columns:minmax(260px,1fr) auto;gap:14px 20px;align-items:center}.cloud-toolbar .search{width:100%;max-width:none}.filter-group{display:flex;align-items:center;justify-content:flex-end;gap:9px;flex-wrap:wrap}.filter-group:before{content:"筛选条件";color:#8a94a6;font-size:12px;margin-right:2px}.filter-select{min-width:125px;height:42px;border:1px solid #e1e7ef;border-radius:9px;padding:0 32px 0 11px;background:#fff;color:#435066}.filter-count{white-space:nowrap;color:#7c8798;margin-left:3px}.panel table{table-layout:auto}.panel th,.panel td{vertical-align:top}.panel th[data-platform-column-index="1"]{min-width:135px}.panel th[data-platform-column-index="2"]{min-width:155px}.panel th[data-platform-column-index="3"]{min-width:190px}.panel th[data-platform-column-index="4"]{min-width:150px}.panel th[data-platform-column-index="5"]{min-width:105px}.panel th[data-platform-column-index="6"]{min-width:115px}.panel th[data-platform-column-index="7"]{min-width:170px}.subpage{display:none}.subpage.on{display:block}.metric-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}.metric{background:#fff;border-radius:14px;padding:20px}.metric b{display:block;font-size:28px;color:#1769e0}.directory{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.person{background:#fff;border-radius:14px;padding:17px}.person small{display:block;color:#8490a4;margin-top:6px}.charge-note{padding:0 26px;color:#8a94a6;font-size:12px}.proof-count{color:#1769e0!important}@media(max-width:1180px){.cloud-toolbar{grid-template-columns:1fr}.filter-group{justify-content:flex-start}}@media(max-width:900px){.metric-grid,.directory{grid-template-columns:1fr 1fr}.filter-group{display:grid;grid-template-columns:1fr 1fr}.filter-group:before{grid-column:1/-1}.filter-select{width:100%}.filter-count{margin:4px 0}}'
document.head.appendChild(cloudStyle)
cloudStyle.textContent += '.s7,.s8{background:#e7f0ff;color:#1769e0}.s9{background:#fff0d5;color:#a45c00}.s10{background:#eee9ff;color:#6941c6}.s11{background:#e3f7eb;color:#16824b}'
cloudStyle.textContent += '.shell{grid-template-columns:230px minmax(0,1fr)}main{min-width:0}.cloud-toolbar{grid-template-columns:1fr}.filter-group{justify-content:flex-start}.panel{overflow-x:auto}.orders-panel table{min-width:1050px;table-layout:fixed}.orders-panel th[data-platform-column-index="1"]{width:120px}.orders-panel th[data-platform-column-index="2"]{width:125px}.orders-panel th[data-platform-column-index="3"]{width:210px}.orders-panel th[data-platform-column-index="4"]{width:155px}.orders-panel th[data-platform-column-index="5"]{width:80px}.orders-panel th[data-platform-column-index="6"]{width:80px}.orders-panel th[data-platform-column-index="7"]{width:140px}.orders-panel th[data-platform-column-index="8"],.orders-panel td[data-platform-column-index="8"]{width:140px}.orders-panel td[data-platform-column-index="7"] .badge{display:inline-block;white-space:nowrap}.panel th:last-child,.panel td:last-child{position:sticky;right:0;background:#fff;box-shadow:-8px 0 12px rgba(23,32,51,.04);z-index:2}.panel td:last-child{white-space:normal}.panel th:last-child{background:#fbfcfe;z-index:3}.billing-tools{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px}.billing-tools select{height:42px;border:1px solid #e1e7ef;border-radius:9px;padding:0 32px 0 11px;background:#fff}.billing-summary{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-bottom:18px}.billing-card{background:#fff;border-radius:14px;padding:18px}.billing-card b{display:block;font-size:25px;color:#1769e0}.billing-table{overflow:auto}.billing-table table{min-width:1100px}.proof-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;padding:24px}.proof-grid img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:10px;border:1px solid #e1e7ef}@media(max-width:1400px){main{padding:28px 24px}}@media(max-width:900px){.billing-summary{grid-template-columns:1fr}}'
cloudStyle.textContent += '.stats-hero{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;padding:22px 24px;border-radius:18px;background:linear-gradient(135deg,#1769e0,#5b95ef);color:#fff;box-shadow:0 12px 30px rgba(23,105,224,.18)}.stats-hero h2{margin:0 0 6px;font-size:24px}.stats-hero p{color:#eaf2ff}.stats-period{padding:8px 12px;border:1px solid #ffffff55;border-radius:99px;background:#ffffff18;font-size:13px}.metric-grid{grid-template-columns:repeat(4,minmax(0,1fr));margin-bottom:18px}.metric{position:relative;overflow:hidden;border:1px solid #edf1f6;box-shadow:0 8px 22px rgba(31,54,88,.06)}.metric:after{content:"";position:absolute;width:70px;height:70px;border-radius:50%;right:-24px;top:-24px;background:var(--tone,#1769e0);opacity:.09}.metric .metric-icon{width:36px;height:36px;display:grid;place-items:center;border-radius:10px;margin-bottom:14px;background:color-mix(in srgb,var(--tone,#1769e0) 12%,white);color:var(--tone,#1769e0);font-weight:700}.metric b{color:var(--tone,#1769e0)}.metric span{color:#778399}.unit-panel{padding:22px 24px}.unit-panel h2{margin:0 0 5px}.unit-panel>p{margin-bottom:20px}.unit-row{display:grid;grid-template-columns:130px 1fr 70px;align-items:center;gap:16px;padding:12px 0;border-bottom:1px solid #f0f2f5}.unit-row:last-child{border-bottom:0}.unit-track{height:9px;border-radius:99px;background:#eef2f7;overflow:hidden}.unit-bar{height:100%;border-radius:99px;background:linear-gradient(90deg,#1769e0,#68a3f5)}.unit-value{text-align:right;font-weight:700;color:#435066}@media(max-width:1000px){.metric-grid{grid-template-columns:1fr 1fr}}@media(max-width:650px){.metric-grid{grid-template-columns:1fr}.stats-hero{align-items:flex-start;gap:14px;flex-direction:column}.unit-row{grid-template-columns:100px 1fr 55px}}'
cloudStyle.textContent += '.refund-hero{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;padding:22px 24px;border-radius:18px;background:linear-gradient(135deg,#354d79,#657fae);color:#fff}.refund-hero h2{margin:0 0 6px}.refund-hero p{color:#e9eef8}.refund-layout{display:grid;grid-template-columns:minmax(320px,420px) minmax(0,1fr);gap:18px;align-items:start}.refund-form-card{padding:22px}.refund-form{display:grid;grid-template-columns:1fr 1fr;gap:14px}.refund-form label{font-size:13px;color:#5f6c80}.refund-form .wide{grid-column:1/-1}.refund-form input,.refund-form select,.refund-form textarea,.refund-filter{display:block;width:100%;box-sizing:border-box;margin-top:7px;border:1px solid #dfe5ee;border-radius:10px;padding:11px 12px;background:#fff;color:#172033}.refund-form textarea{min-height:78px;resize:vertical}.refund-submit{width:100%;margin-top:16px}.refund-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:16px}.refund-card{background:#fff;border:1px solid #edf1f6;border-radius:14px;padding:16px}.refund-card b{display:block;font-size:22px;color:#1769e0}.refund-list-card{overflow:auto}.refund-list-head{display:flex;align-items:center;justify-content:space-between;padding:18px 20px 0}.refund-list-head h3{margin:0}.refund-list-card table{min-width:980px}.refund-status{display:inline-block;white-space:nowrap;border-radius:99px;padding:5px 9px;font-size:12px}.refund-status.pending{background:#fff2d7;color:#a25f00}.refund-status.refunded{background:#ddf6e9;color:#148452}.refund-status.rejected{background:#fee9e8;color:#be3f39}.refund-actions button{margin:2px}.finance-only{display:none}@media(max-width:1200px){.refund-layout{grid-template-columns:1fr}.refund-summary{grid-template-columns:1fr 1fr}}@media(max-width:650px){.refund-form,.refund-summary{grid-template-columns:1fr}.refund-form .wide{grid-column:auto}}'
cloudStyle.textContent += '.refund-status.approved{background:#e8efff;color:#315fb6}.refund-status.scheduled{background:#efe8ff;color:#7041b1}.refund-status.paid{background:#ddf6e9;color:#148452}'
cloudStyle.textContent += '.history-modal{width:min(980px,94vw);max-height:92vh;overflow:auto}.history-body{padding:22px 26px}.history-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:20px}.history-item{padding:13px 14px;border:1px solid #e7ebf2;border-radius:12px;background:#fafbfd}.history-item b{display:block;margin-bottom:5px}.history-item span{color:#667085;white-space:pre-wrap;word-break:break-word}.history-section{border-top:1px solid #e8ecf2;padding-top:18px;margin-top:18px}.history-section h3{margin:0 0 12px}.history-images{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.history-images img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:10px;border:1px solid #e1e7ef}.history-note{width:100%;min-height:90px;border:1px solid #dfe5ee;border-radius:10px;padding:12px;resize:vertical}.history-log{padding:10px 0;border-bottom:1px solid #f0f2f5}.history-log small{display:block;color:#8a94a6;margin-top:4px}@media(max-width:800px){.history-grid{grid-template-columns:1fr}.history-images{grid-template-columns:1fr 1fr}}'
const serviceNav=document.querySelector('aside nav')

function openChargeForm(order){
 if(!order)return
 viewOrderHistory(order,{billingOnly:true})
}
function compressChargeImage(file){return AttachmentFiles.prepare(file)}

const toolbar = document.querySelector('.toolbar')
const orderCount = document.getElementById('count')
const ownerFilter=document.getElementById('ownerFilter'), dateFilter=document.getElementById('dateFilter'), unitFilter=document.getElementById('unitFilter')
const monthFilter=document.getElementById('monthFilter'),flagFilter=document.getElementById('flagFilter'),filterGroup=toolbar.querySelector('.filter-group')
repairFilters.month=BeijingTime.date().slice(0,7)
const ordersHeader = document.querySelector('main header'), ordersStats = document.getElementById('stats'), ordersPanel = document.querySelector('.panel');ordersPanel.classList.add('orders-panel')
const orderHeaderRow = ordersPanel.querySelector('thead tr')
const serviceTimeSort=OrderCommunication.timeSorter('createdAt');
const serviceListSort=ListSort.create({createdAt:{label:'建单时间',column:'建单时间 ↑↓',time:true},tracking:{label:'快递单号'},address:{label:'收件人信息'},product:{label:'产品与问题'},ownerService:{label:'负责人'},supplierName:{label:'维修单位'},status:{label:'状态'}},()=>{window.ServiceOrderPage?.sortChanged();render()});
serviceListSort.bind(rows.closest('table'));



let billingCustomDates={start:'',end:''}
window.applyServiceBillingRange=(dates,mode)=>{billingCustomDates=dates;billingFilters.range=mode;renderBilling()}
function billingDateBounds(mode,today=BeijingTime.date()){
  if(mode==='all')return {start:'',end:''};
  if(mode==='custom')return billingCustomDates;
  let start=new Date(today+'T00:00:00Z'),end=new Date(start);
  if(mode==='30')start.setUTCDate(start.getUTCDate()-29);
  if(mode==='yesterday'){start.setUTCDate(start.getUTCDate()-1);end=new Date(start)}
  if(mode==='week'||mode==='lastWeek'){start.setUTCDate(start.getUTCDate()-(start.getUTCDay()+6)%7-(mode==='lastWeek'?7:0));end=new Date(start);end.setUTCDate(end.getUTCDate()+6)}
  if(mode==='month'||mode==='lastMonth'){start.setUTCDate(1);if(mode==='lastMonth')start.setUTCMonth(start.getUTCMonth()-1);end=new Date(start);end.setUTCMonth(end.getUTCMonth()+1);end.setUTCDate(0)}
  return {start:start.toISOString().slice(0,10),end:end.toISOString().slice(0,10)}
}
function billingScopedOrders(orders,account,invoice,bounds,payment='all'){
  return orders.filter(x=>{
    if(x.deleted||!x.paymentConfirmed||x.ownerServiceAccount!==account)return false;
    if(!(Number(x.customerChargeAmount??x.customerFinalFee)>0))return false;
    if(payment!=='all'&&x.paymentMethod==='线上支付')return false;
    const issued=['issued','delivered'].includes(x.invoiceStatus);
    const state=x.invoiceStatus==='none'?'none':issued?'issued':'pending';
    if(invoice!=='all'&&state!==invoice)return false;
    if(!bounds.start&&!bounds.end)return true;
    const time=BeijingTime.parse(x.chargedAt);if(!Number.isFinite(time))return false;
    const day=BeijingTime.date(time);return (!bounds.start||day>=bounds.start)&&(!bounds.end||day<=bounds.end)
  })
}


function inDateRange(order) {
  const timestamp=BeijingTime.parse(order.createdAt);
  if(!Number.isFinite(timestamp))return false;
  if(repairFilters.range==='month')return !!repairFilters.month&&BeijingTime.date(timestamp).slice(0,7)===repairFilters.month;
  const today=BeijingTime.parse(BeijingTime.date());
  return timestamp>=today-(Number(repairFilters.range)-1)*86400000&&timestamp<today+86400000;
}
function canManageOrder(order){return !!order&&currentUser.role==='service'}
function hEsc(value){return String(value==null?'':value).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))}
function historyItem(label,value){return `<div class="history-item"><b>${label}</b><span>${hEsc(value||'-')}</span></div>`}
let historyViewVersion=0
let serviceArchive=null;
function viewOrderHistory(value,{billingOnly=false}={}){
 const order=typeof value==='object'?value:data.find(x=>x.id===value);if(!order)return;
 const id=order.id;
 const scrollTop=archiveDialog.entry?.order?.id===id?historyBody.scrollTop:0;
 window.OrderVideos?.release(historyBody);serviceArchive?.destroy();const version=++historyViewVersion;
 if(archiveSelectedOrder!==id){archiveSelectedOrder=id;archiveSelectedTab='order'}
 archiveDialog.hint=(order.pendingTracking?'待补单号 · 客服内部记录':'快递单号：'+(order.trackingNo||order.tracking||'-'))+' · '+cloudStatusName(order);

 serviceArchive=showArchiveDialog({order,billingOnly,user:currentUser,initialTab:archiveSelectedTab,scrollTop,
  actions:{
   edit:id=>edit(id),billingOptions,unitKind:repairUnitKind,confirmChange:confirmRepairChange,advance:advanceOtherOrder,askDispatch:askDispatchById,
   dispatch:dispatchWithTracking,complete:confirmExternalCompletion,draft:id=>RepairDrafts.open(id),draftArchive:id=>RepairDrafts.archive(id),
   addNote:savePrivateNote,manage:canManageOrder,message:saveServiceMessage,remember:key=>{archiveSelectedTab=key},scroll:()=>{historyBody.scrollTop=0},
   async editNote(index,text){
    await cloudCall('updateOrder',{id,expectedVersion:order.version,changes:{servicePrivateNoteEdit:{index,text}}});
    await refreshCloudOrders();if(version===historyViewVersion&&!!archiveDialog.entry)viewOrderHistory(id);
    PlatformUI.success('内部备注已修改');
   }
  }
 });
 markRepairRevisionSeen(order);
}
async function savePrivateNote(id){const version=historyViewVersion;const note=document.getElementById('historyPrivateNote')?.value.trim()||'';if(!note)return PlatformUI.message('请输入内部备注内容');try{await cloudCall('updateOrder',{id,changes:{servicePrivateNote:note},log:{text:'客服新增内部备注'}});await refreshCloudOrders();if(version===historyViewVersion&&!!archiveDialog.entry)viewOrderHistory(id);PlatformUI.success('内部备注已保存并记录时间')}catch(error){PlatformUI.error(error.message||'备注保存失败')}}
async function saveServiceMessage(id){const version=historyViewVersion;const message=document.getElementById('serviceMessageInput')?.value.trim();if(!message)return PlatformUI.message('请输入沟通内容');try{await cloudCall('updateOrder',{id,changes:{serviceMessage:message}});await refreshCloudOrders();if(version===historyViewVersion&&!!archiveDialog.entry)viewOrderHistory(id);PlatformUI.success('沟通内容已发送给维修方')}catch(e){PlatformUI.error(e.message||'发送失败')}}

render = function () {
  if(window.ServiceOrderPage&&!ServiceOrderPage.ready())return;
  const page=window.ServiceOrderPage
  if(!page)return
  const statusGroups=[{key:'draft',name:'待补单号',states:[-1]},{key:'receive',name:'待收件',states:[0,7]},{key:'inspect',name:'待检测',states:[1,8]},{key:'service',name:'待客服处理',states:[6,9]},{key:'repair',name:'维修／处理中',states:[2,10]},{key:'return',name:'待发货/待完结',states:[3,11]},{key:'done',name:'已完结',states:[4]}]
  const list=page.items()
  window.ServiceRepairList.update({
    rows:list,filter,groups:statusGroups.map(group=>({...group,count:page.count(group.key),unread:page.unreadCount(group.key)})),
    choose:key=>{filter=filter===key?-1:key;render()},date:BeijingTime.display,flag:value=>window.OrderFlags?.icon(value)||'',
    unit:x=>allRepairUnits[x.supplierId]||x.supplierName||'-',status:x=>serviceOrderShipping(x)?3:x.status,statusLabel:cloudStatusName,
    canManage:canManageOrder,other:x=>repairUnitKind(x)==='other',history:id=>viewOrderHistory(id),
    edit:no=>edit(no),draft:id=>RepairDrafts.open(id),urgent:id=>toggleUrgent(id),mark:(id,btn)=>OrderFlags.open(id,btn),
    remove:id=>deleteServiceRepairOrder(id),advance:(id,next)=>advanceOtherOrder(id,next),pay:no=>confirmPay(no),
    approve:no=>approveExternal(no),complete:no=>completeExternal(no),ship:no=>ship(no)
  })
  orderCount.textContent = `共 ${page.total} 条工单`
  empty.hidden = !!list.length
}

function switchServicePage(index) {
  document.querySelectorAll('aside nav button').forEach((x,i)=>x.classList.toggle('on',i===index))
  const orderMode = index === 0
  ordersHeader.style.display = orderMode ? 'flex' : 'none'; ordersStats.style.display = orderMode ? 'grid' : 'none'; ordersPanel.style.display = orderMode ? 'block' : 'none'
  billingPage.classList.toggle('on',index===1); statisticsPage.classList.toggle('on',index===2); refundPage.classList.toggle('on',index===3)
  if (index===1) renderBilling()
  if (index===2) renderStatistics()
  if (index===3) loadRefunds()
}

function billingPeriodKey(order,mode){return BeijingTime.period(order.chargedAt,mode)}
const billingSortRules=[];
const billingSortCollator=new Intl.Collator('zh-CN',{numeric:true,sensitivity:'base'});
function billingCollectionTime(order){
 const amount=order.customerChargeAmount??order.customerFinalFee;
 return amount!==''&&amount!=null?order.chargedAt||'':'';
}
function sortBillingOrders(orders){
 return orders.slice().sort((a,b)=>{
  for(const rule of billingSortRules){
   const value=x=>rule.key==='chargedAt'?billingCollectionTime(x):x[rule.key];
   const normalize=x=>String(value(x)??'').normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase();
   const av=normalize(a),bv=normalize(b);
   if(!av||!bv){if(av||bv)return av?-1:1;continue}
   const result=rule.key==='chargedAt'?BeijingTime.parse(av)-BeijingTime.parse(bv):billingSortCollator.compare(av,bv);
   if(result)return rule.direction==='desc'?-result:result;
  }
  return ListSort.recent(a,b);
 });
}
function changeBillingSort(key){
 const current=billingSortRules[0]
 if(current?.key!==key)billingSortRules.splice(0,billingSortRules.length,{key,direction:key==='chargedAt'?'desc':'asc'})
 else if(key==='chargedAt'&&current.direction==='desc')current.direction='asc'
 else billingSortRules.length=0
 renderBilling()
}
const billingNumber=n=>n.toFixed(2).replace(/\.?0+$/,'');
function renderBilling(loading=false){
 const companyOf=x=>String(x.collectionEntity||x.billingRecord?.company||x.chargeCompany||'').trim();
 const companyModel=companyFilter(window.serviceCatalog?.companyFilters,billingScopedOrders(data,currentUser.account,'all',{},'all').map(companyOf));
 const companies=companyModel.options;
 if(billingFilters.company!=='all')billingFilters.company=companyModel.selected(billingFilters.company)||'all';
 const scoped=billingScopedOrders(data,currentUser.account,billingFilters.invoice,billingDateBounds(billingFilters.range),billingFilters.payment).filter(x=>billingFilters.company==='all'||companyModel.matches(companyOf(x),billingFilters.company));
 const list=scoped.filter(x=>x.customerFinalFee!==''&&x.customerFinalFee!=null);
 const total=list.reduce((n,x)=>n+Number(x.customerFinalFee||0),0);
 const pending=list.filter(x=>x.invoiceStatus!=='none'&&!['issued','delivered'].includes(x.invoiceStatus)).length;
 const groups=new Map();
 for(const x of list){
  const key=billingPeriodKey(x,billingFilters.group);
  groups.set(key,(groups.get(key)||0)+Number(x.customerFinalFee||0));
 }
 window.ServiceSummary.billing({companies,sort:{...billingSortRules[0]},changeSort:changeBillingSort,rows:loading===true?[]:sortBillingOrders(scoped),loading:loading===true,
   summary:[['¥'+billingNumber(total),'客户维修费 / 维修业绩'],[list.length,'资料完整的收款订单'],[pending,'未开票']],
   periods:[...groups].sort((a,b)=>b[0].localeCompare(a[0])).map(([k,n])=>[k,billingNumber(n)]),date:BeijingTime.display,
   supplement:x=>openChargeForm(x,false,true),invoice:id=>markInvoice(id),proof:id=>viewChargeProof(id)});
}
function viewChargeProof(id){
 return showProof(id,async()=>{
   let order=data.find(x=>x.id===id)
   if(order?.listSummary){
     order=fromCloud(await apiRequest('/api/orders/'+encodeURIComponent(id)))
     const index=data.findIndex(x=>x.id===id)
     if(index>=0)data[index]=order
   }
   return order?.chargeProofImages||[]
 })
}
async function markInvoice(id){const order=data.find(x=>x.id===id);if(!canManageOrder(order))return PlatformUI.message('当前账号无权处理工单');if(!confirm('确认该订单已经完成开票？'))return;try{await cloudCall('updateOrder',{id,changes:{invoiceStatus:'issued'},log:{text:'客服确认已完成开票'}});await refreshCloudOrders();renderBilling()}catch(error){PlatformUI.error(error.message||'更新开票状态失败')}}
async function editInvoiceInfo(id){const order=data.find(x=>x.id===id);if(!canManageOrder(order))return PlatformUI.message('当前账号无权处理工单');openChargeForm(order)}

function latestPrivateNoteCell(order){
  const notes=Array.isArray(order.servicePrivateNotes)?order.servicePrivateNotes:[];
  const note=notes.length?notes[notes.length-1]:null,text=note?.text||order.servicePrivateNote||'';
  if(!text)return '';
  return `<div class="communication-cell private-note-cell"><span class="communication-text" title="${hEsc(text)}">${hEsc(text)}</span>${note?`<small>${hEsc(note.operator||'')} · ${hEsc(BeijingTime.display(note.time)||'')}</small>`:''}</div>`;
}
function renderStatistics() {
  const scoped = data.filter(x => !x.deleted && !x.pendingTracking && (repairFilters.owner === 'all' || x.ownerServiceAccount === currentUser.account || (!x.ownerServiceAccount && x.ownerService === (currentUser.name || currentUser.account))) && (repairFilters.unit === 'all' || x.supplierId === repairFilters.unit) && inDateRange(x)), supplierCost = scoped.reduce((n,x)=>n+Number(x.repairCost??x.supplierQuote??0),0), customerIncome = scoped.reduce((n,x)=>n+Number(x.customerFinalFee||0),0),completed=scoped.filter(x=>x.status===4).length,rate=scoped.length?Math.round(completed/scoped.length*100):0
  statisticsPeriod.textContent = `${repairFilters.owner==='all'?'全部客服':'我的订单'} · ${dateFilter.options[dateFilter.selectedIndex].text}`
  const counts=new Map();
  for(const x of scoped)counts.set(x.supplierId,(counts.get(x.supplierId)||0)+1);
  const max=Math.max(1,...Object.keys(allRepairUnits).map(id=>counts.get(id)||0));
  window.ServiceSummary.statistics({metrics:[
    ['#1769e0','单',scoped.length,'筛选周期工单'],['#18a66a','✓',completed,'已完结 · 完结率 '+rate+'%'],
    ['#8a5bd3','支','¥'+billingNumber(supplierCost),'维修方收费'],['#e58a19','收','¥'+billingNumber(customerIncome),'客户维修费']],
    units:Object.entries(allRepairUnits).map(([id,label])=>({id,label,count:counts.get(id)||0,percent:(counts.get(id)||0)/max*100}))});

}

function loadRefunds(){}
let cloudRefreshVersion=0,cloudLoaded=false
async function refreshCloudOrders(silent=false,revision=null) {
  if(window.ServiceOrderPage)return ServiceOrderPage.refresh(silent,revision);
  const version=++cloudRefreshVersion
  if(!silent)orderCount.textContent = '正在读取云端工单…'
  try {
    const configChanged=await window.refreshServiceConfig?.()
    const orders = (!window.serviceModuleAllowed||['repair','billing','statistics'].some(window.serviceModuleAllowed))?(await cloudCall('listOrders')).map(fromCloud):[]
    if(version!==cloudRefreshVersion)return
    const changed=JSON.stringify(data)!==JSON.stringify(orders)
    data=orders
    if(changed||configChanged||!silent||!cloudLoaded){
      cloudLoaded=true;
      const scrollX=window.scrollX,scrollY=window.scrollY
      render()
      if(changed&&document.getElementById('billingPage')?.classList.contains('on'))renderBilling()
      if((changed||configChanged)&&document.getElementById('statisticsPage')?.classList.contains('on'))renderStatistics()
      if(silent)window.scrollTo?.(scrollX,scrollY)
    }
    await window.serviceOrdersSynced?.()
  } catch (error) {
    if(version!==cloudRefreshVersion)return
    if(silent&&cloudLoaded)throw error
    orderCount.textContent = `云端连接失败：${error.message}`
    if(data.length)return
    empty.hidden = false
    empty.textContent = '请确认本地售后服务器已经启动'
    if(silent)throw error
  }
}




const faultDetailsHost=document.getElementById('serviceFaultDetails')
let serviceLookupOrder, serviceFormVersion=0, serviceDraftMode=false
const serviceForm=document.querySelector('#overlay .form')
function focusField(id){nextTick(()=>document.getElementById(id)?.focus())}
function startPendingOrder(){
 serviceDraftMode=true;serviceLookupOrder=null
 Object.assign(draft,{tracking:'',trackingLocked:true,showDraft:false,details:true,hint:'客服内部预登记，补填单号后进入维修流程',button:'保存预登记'})
 focusField('product')
}
openForm=function(){
 serviceFormVersion++;serviceDraftMode=false;serviceLookupOrder=undefined
 window.ServiceCustomerLookup?.reset()
 resetDraft(visibleUnitIds[0]||'')
 ServiceFaultDetails.reset(faultDetailsHost)
 focusField('tracking')
}
edit=function(no){
 const order=data.find(item=>item.tracking===no||item.id===no)
 if(!order)return PlatformUI.message('工单不存在，请刷新列表')
 if(!canManageOrder(order))return PlatformUI.message('当前账号无权处理工单')
 if(order.status===4)return PlatformUI.message('该售后单已完结，不允许再编辑')
 window.openServiceEditForm()
 ServiceFaultDetails.reset(faultDetailsHost,order)
 serviceLookupOrder=order;serviceDraftMode=!!order.pendingTracking
 for(const [list,value,label] of [['repairUnits',order.supplierId,order.supplierName],['channels',order.customerChannel,order.customerChannel]]){
   if(value&&!catalogView[list].some(item=>item.value===value))catalogView[list]=[...catalogView[list],{value,label:label||value}]
 }
 Object.assign(draft,{
   tracking:serviceDraftMode?'':order.tracking,trackingLocked:serviceDraftMode,details:true,showDraft:false,
   product:order.product||'',reason:order.reason||'',purchaseDate:order.purchaseDate||'',
   serviceCodAmount:String(order.codAmount??''),serviceCustomerAmount:String(order.customerChargeAmount??order.customerFinalFee??''),
   customerChannel:order.customerChannel||'',customerId:order.customerId||'',recipientInfo:order.address||'',repairUnitId:order.supplierId||'INTERNAL',
   invoiceStatus:order.invoiceStatus==='none'?'none':['issued','delivered'].includes(order.invoiceStatus)?'issued':'pending',
   invoiceDetails:order.invoiceDetails||'',invoiceEntity:order.invoiceEntity||'',
   hint:serviceDraftMode?'客服内部预登记，待补快递单号':'已加载原售后单，可补充/修改资料。',
   button:serviceDraftMode?'保存预登记':'更新原售后单'
 })
}

save = async function () {
  const version=serviceFormVersion,internalNote=draft.formInternalNote.trim()
  const trackingNo=draft.tracking.trim()
  if(!trackingNo&&!serviceDraftMode)return PlatformUI.message('请填写退回快递单号')
  if(serviceLookupOrder===undefined){
    try{
      const found=await cloudCall('findByTracking',{trackingNo})
      if(version!==serviceFormVersion)return
      if(found){
        const index=data.findIndex(x=>x.id===found.id);if(index<0)data.unshift(fromCloud(found));else data[index]=fromCloud(found)
        if(found.status===4){closeForm();viewOrderHistory(found.id);return}
        if(!canManageOrder(found))return PlatformUI.message('当前账号无权处理该工单')
        edit(found.trackingNo)
      }else{
        serviceLookupOrder=null;draft.showDraft=false
        draft.trackingLocked=true
        draft.details=true
        draft.hint='未查询到该快递单号，请填写完整资料后创建新售后单。'
        draft.button='创建新售后单'
        focusField('product')
      }
    }catch(error){PlatformUI.error(error.message||'快递单号查询失败');return false}
    return
  }
  const selectedProduct=draft.product.trim(),recipientText=draft.recipientInfo.trim()
  try{
    if(!document.getElementById('serviceCustomerAmount').reportValidity()||!document.getElementById('serviceCodAmount').reportValidity())return;
    if(serviceLookupOrder){
      const changes=serviceDraftMode?{}:{trackingNo},channel=draft.customerChannel.trim(),customerIdText=draft.customerId.trim(),reasonText=draft.reason.trim(),invoiceDetailsText=draft.invoiceDetails.trim(),invoiceEntityText=draft.invoiceEntity.trim()
      if(channel)changes.customerChannel=channel
      if(customerIdText)changes.customerId=customerIdText
      if(recipientText){changes.recipientInfo=recipientText;changes.customer=recipientText.split(/[\n，,]/)[0]}

      if(draft.serviceCodAmount!==String(serviceLookupOrder.codAmount??''))changes.codAmount=draft.serviceCodAmount;
      if(draft.purchaseDate!==(serviceLookupOrder.purchaseDate||''))changes.purchaseDate=draft.purchaseDate
      if(draft.serviceCustomerAmount!==String(serviceLookupOrder.customerChargeAmount??''))changes.customerChargeAmount=draft.serviceCustomerAmount
      if(selectedProduct!==(serviceLookupOrder.product||''))changes.product=selectedProduct
      if(reasonText)changes.reason=reasonText


      if(draft.repairUnitId&&draft.repairUnitId!==serviceLookupOrder.supplierId)changes.repairUnitId=draft.repairUnitId
      if(draft.formInternalNote.trim())changes.servicePrivateNote=draft.formInternalNote.trim()
      const fault=await ServiceFaultDetails.prepare(ServiceFaultDetails.capture(faultDetailsHost),compressChargeImage)
      if(version!==serviceFormVersion)return
      if(fault.faultDetail!==(serviceLookupOrder.faultDetail||''))changes.faultDetail=fault.faultDetail
      if(JSON.stringify(fault.faultVideos.map(x=>x.id))!==JSON.stringify((serviceLookupOrder.faultVideos||[]).map(x=>x.id)))changes.faultVideos=fault.faultVideos
      if(JSON.stringify(fault.faultImages)!==JSON.stringify((serviceLookupOrder.faultImages||[]).map(x=>({name:x.name,data:x.data}))))changes.faultImages=fault.faultImages
      if(!Object.keys(changes).length)return PlatformUI.message('请填写需要补充/修改的信息')
      await cloudCall('updateOrder',{id:serviceLookupOrder.id,changes,expectedVersion:serviceLookupOrder.version,log:{text:'客服通过快递单号匹配原工单并补充资料'}})
      PlatformUI.success(repairUnitKind(draft.repairUnitId)==='other'?'订单已保存，由客服继续跟进进度':'已更新原售后单，没有重复建单')
    }else{
      const fields={codAmount:draft.serviceCodAmount,customerChargeAmount:draft.serviceCustomerAmount,trackingNo,pendingTracking:serviceDraftMode,purchaseDate:draft.purchaseDate,customerChannel:draft.customerChannel.trim(),customerId:draft.customerId.trim(),customer:recipientText.split(/[\n，,]/)[0],phone:'',recipientInfo:recipientText,repairUnitId:draft.repairUnitId,product:selectedProduct,reason:draft.reason.trim(),invoiceStatus:draft.invoiceStatus,invoiceDetails:draft.invoiceDetails.trim(),invoiceEntity:draft.invoiceEntity.trim(),ownerService:currentUser.name||currentUser.account||'售后客服'}
      const faultDraft=ServiceFaultDetails.capture(faultDetailsHost)
      const fault=await ServiceFaultDetails.prepare(faultDraft,compressChargeImage)
      if(version!==serviceFormVersion)return
      const created=await cloudCall('createOrder',{order:{...fields,...fault,status:0},operator:'售后客服'})
      if(internalNote)await cloudCall('updateOrder',{id:created.id,changes:{servicePrivateNote:internalNote}})
      PlatformUI.success(serviceDraftMode?'预登记已保存，仅客服可见':created.status===4?'其他供应商订单已登记并完结':'已创建新的售后单')
    }
    const archiveId=archiveDialog.entry?.order?.id
    if(version===serviceFormVersion)closeForm();await refreshCloudOrders()
    if(archiveId&&archiveDialog.entry?.order?.id===archiveId)viewOrderHistory(archiveId)
  }catch(error){PlatformUI.error(error.message||'保存失败')}
}
confirmPay = async function (no) {
  const order = data.find(v => v.tracking === no)
  openChargeForm(order,false)
}

ship = async function (no) {
  const order = data.find(v => v.tracking === no)
  if (!confirm('确认该售后单已处理完成？')) return
  try {
    await cloudCall('shipOrder', { id: order.id, operator: '售后客服' })
    await refreshCloudOrders()
    PlatformUI.success('售后工单已完结')
  } catch (error) { PlatformUI.error(error.message || '发货保存失败') }
}

async function assignSupplier(no) {
  const order = data.find(v => v.tracking === no)
  if (!order.customer) return PlatformUI.message('外修前请先填写客户姓名')
  const address = prompt('请输入供应商维修完成后直接寄回客户的地址')
  if (!address) return
  const supplierOutTracking = prompt('请输入寄往广东供应商的快递单号')
  if (!supplierOutTracking) return
  try { await cloudCall('assignSupplier', { id: order.id, supplierId: 'GD001', address, supplierOutTracking }); await refreshCloudOrders(); PlatformUI.success('已派给鹏立鑫') } catch (error) { PlatformUI.error(error.message || '转外修失败') }
}

async function approveExternal(no) {
  const order = data.find(v => v.tracking === no)
  openChargeForm(order,true)
}

async function completeExternal(no) {
  const order = data.find(v => v.tracking === no)
  if (!confirm('确认该售后单已处理完成？')) return
  try { await cloudCall('completeExternal', { id: order.id }); await refreshCloudOrders() } catch (error) { PlatformUI.error(error.message || '完结失败') }
}


// Keep close controls reachable when long content scrolls.
cloudStyle.textContent += '.overlay{z-index:100}.modal .mh{position:sticky;top:0;background:#fff;z-index:2;flex-shrink:0;border-radius:20px 20px 0 0}.modal .mh button{min-width:44px;min-height:44px;cursor:pointer}.modal .mf{flex-shrink:0}.modal .form{min-height:0}';

let serviceActionButton=null;
document.addEventListener('click',event=>{serviceActionButton=event.target.closest('button')},{capture:true,signal:lifetime.signal});
// Guard each full operation, including file processing, against repeated clicks.
for(const name of ['save','savePrivateNote','saveServiceMessage','ship','assignSupplier','completeExternal','markInvoice','editInvoiceInfo']){
 const original=window[name];if(typeof original!=='function')continue;
 let running=false;
 window[name]=async function(...args){
  if(running){PlatformUI.message('上一项操作仍在处理，请稍候');return}
  running=true;
  try{return await PlatformUI.run(serviceActionButton,()=>original.apply(this,args))}
  catch(error){PlatformUI.error(error.message||'操作失败，请刷新后重试')}
  finally{running=false}
 };
}

window.OrderVideos?.configure({base:API_BASE,token:()=>JSON.parse(sessionStorage.getItem('after_sales_session_v1')||'{}').token||''});

// Keep existing archive editors and their listeners while grouping the detail view.
let archiveSelectedTab='order',archiveSelectedOrder='';
function selectArchiveTab(tab){serviceArchive?.selectTab(tab)}
const archiveStyle=document.createElement('style');archiveStyle.textContent=`
#historyOverlay .history-modal{display:flex;flex-direction:column;overflow:hidden}
#historyOverlay .history-body{min-height:0;overflow:auto;padding:20px 24px 24px}
#historyOverlay #feeDetails{scroll-margin-top:64px}
@media(max-width:600px){#historyOverlay .history-body{padding:16px 14px 18px}#historyOverlay .history-grid{grid-template-columns:1fr}}
`;document.head.append(archiveStyle);

window.serviceBusiness={api:apiRequest,refreshOrders:refreshCloudOrders,stop:()=>window.serviceOrderSync?.stop(),mountDrafts:()=>RepairDrafts.mount({request:apiRequest,user:()=>currentUser,changed:refreshCloudOrders})};

// Only the legacy order renderer owns these mutable values during its migration.
window.serviceBusiness.orders = {
 canManage:canManageOrder,
 get formVersion(){return serviceFormVersion},
 get records(){return data},set records(value){data=value},
 get group(){return filter},set group(value){filter=value},
 get loaded(){return cloudLoaded},set loaded(value){cloudLoaded=value},
 get editing(){return serviceLookupOrder},set editing(value){serviceLookupOrder=value},
 closeArchive(){historyViewVersion++;serviceArchive?.destroy();serviceArchive=null},
 sort:serviceListSort,normalize:fromCloud,listAll:()=>cloudCall('listOrders'),
 get account(){return currentUser.account},
 get panel(){return ordersPanel}
};

return ()=>{closeArchiveDialog();archiveDialog.dispatchId=null;closeProof();delete window.applyServiceBillingRange;lifetime.abort();cloudStyle.remove();archiveStyle.remove();for(const name of Object.keys(bindings))delete window[name]}
}
