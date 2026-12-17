import {goLogin,endLogin} from '../../core/login-entry.js'
import './desk.css'
import {repairUnreadCount} from './unread.js'
import {nextTick,reactive} from 'vue'
import {orderSync} from '../../core/order-sync.js'
export function startRepairDesk(view){
const lifetime=new AbortController();
const releaseAttachments=window.AttachmentFiles.useRequest(api);
const API=localStorage.getItem('after_sales_api_base')||''
const STATUS=['客服预录待收件','待检测','内部维修中','内部维修待发货','已完结','无法维修','内部费用待确认','外修待收件','外修检测中','外修报价待确认','外修维修中','外修已寄回']
const statusName=x=>x.statusLabel|| (isShipping(x)?'待发货':x.status===9&&x.supplierResult?'待客服补地址':STATUS[x.status]||'处理中')
let session=JSON.parse(sessionStorage.getItem('repair_session')||'null'), data=[], owners=[], actionBusy=false
let selectedStatus=null,refreshVersion=0

const $=id=>document.getElementById(id), esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))

async function api(path,opt={}){
  if((!opt.method||opt.method==='GET')&&/^\/api\/(orders|offline-orders|payment-requests|refunds|admin\/offline-orders)(?:\?|$)/.test(path))path+=(path.includes('?')?'&':'?')+'compact=1'+(path.startsWith('/api/admin/')?'':'&pageSize=100');
const send=()=>PlatformUI.request(API+path,{...opt,headers:{'Content-Type':'application/json',...(session?.token?{Authorization:`Bearer ${session.token}`}:{}) ,...(orderSync.headers(path,opt,window.orderVersionFor||(()=>null))||{}),...(opt.headers||{})}});try{return await (orderSync.writing(opt,send))}catch(error){if(path!=='/api/login'&&/请先登录/.test(error.message)){session=null;sessionStorage.removeItem('repair_session');closeSheet();boot()}throw error}}
function repairModuleAllowed(key){return !!session&&(Array.isArray(session.repairModules)?session.repairModules.includes(key):key!=='production')}
let sheetVersion=0

async function boot(){window.RepairNavigation?.publish(session);if(session){$('appView').hidden=false;$('userName').textContent=session.name;await loadRepairTimeColumns();await refresh();if(session)window.mobileOrderSync?.start()}else{goLogin();window.mobileOrderSync?.stop();$('appView').hidden=true}}
function logoutRepair(){window.mobileOrderSync?.stop();view.list=null;refreshVersion++;closeSheet();void endLogin('repair_session');session=null}
function listClick(e){if(e.target.closest('[data-plan-sort]')){toggleRepairSort('repairPlanAt');render();return;}if(e.target.closest('[data-repair-time-sort]')){toggleRepairSort(e.target.closest('[data-repair-time-sort]').dataset.repairTimeSort);render();return;}const button=e.target.closest('[data-open-order]');if(button)openOrder(button.dataset.openOrder);deleteClick(e)}
async function refresh(silent=false){const version=++refreshVersion;try{await window.refreshRepairConfig?.();if(!repairModuleAllowed('repair')){data=[];owners=[];return}const result=await Promise.all([api('/api/orders'),api('/api/service-users')]);if(version!==refreshVersion)return;const changed=!!view.listError||JSON.stringify(data)!==JSON.stringify(result[0]);view.listError='';[data,owners]=result;if(changed||!silent){const x=window.scrollX,y=window.scrollY;render();if(silent)window.scrollTo?.(x,y)}await window.repairOrdersSynced?.()}catch(e){if(silent)throw e;if(version===refreshVersion)view.listError=e.message||'订单读取失败'}}
const WORKSPACE_GROUPS=[['pre','待收件'],['inspection','待检测'],['waiting','待客服处理'],['repair','维修中'],['shipping','待发货'],['done','已完结']];
function isShipping(order){return order.status===3||(order.status===10&&!!order.supplierResult&&!!order.address)}
function matchesHistory(order,mode){
  if(mode==='active')return ![4,11].includes(order.status)
  if(mode==='pre')return [0,7].includes(order.status)
  if(mode==='inspection')return [1,8].includes(order.status)
  if(mode==='repair')return [2,10].includes(order.status)&&!isShipping(order)
  if(mode==='shipping')return isShipping(order)
  if(mode==='waiting')return [5,6,9].includes(order.status)||!!order.feeReconfirm
  if(mode==='done')return [4,11].includes(order.status)
  return true
}
function inRepairPeriod(order,days=view.filters.period||'all'){
  if(days==='all')return true;
  const time=BeijingTime.parse(order.createdAt),today=BeijingTime.parse(BeijingTime.date());
  if(!Number.isFinite(time))return false;
  if(days==='month')return !!view.filters.month&&BeijingTime.date(time).slice(0,7)===view.filters.month;
  return Number.isFinite(time)&&time>=today-(Number(days)-1)*86400000&&time<today+86400000;
}
const repairSortRules=[];
let repairTimeColumns=view.timeColumns;
const repairTimeNames={createdAt:'建单时间',supplierReceivedAt:'收货时间'};
function applyTimeChoices(){view.timeColumns={...repairTimeColumns};for(let i=repairSortRules.length-1;i>=0;i--)if(repairSortRules[i].key in repairTimeColumns&&!repairTimeColumns[repairSortRules[i].key])repairSortRules.splice(i,1)}
async function loadRepairTimeColumns(){const token=session?.token;repairTimeColumns={createdAt:true,supplierReceivedAt:true};applyTimeChoices();try{const value=await api('/api/me/repair-time-columns');if(session?.token!==token)return;repairTimeColumns=value;applyTimeChoices()}catch(error){if(session?.token===token)PlatformUI.error('显示字段设置读取失败：'+error.message)}}
async function changeTimeColumn(event){const key=event.target.dataset.timeColumn;if(!key)return;const token=session?.token,previous={...repairTimeColumns},next={...previous,[key]:event.target.checked};view.timeColumns={...next};view.timeColumnsBusy=true;try{await api('/api/me/repair-time-columns',{method:'POST',body:JSON.stringify(next)});if(session?.token!==token)return;repairTimeColumns=next;applyTimeChoices();render()}catch(error){if(session?.token===token){repairTimeColumns=previous;applyTimeChoices();PlatformUI.error('显示字段保存失败：'+error.message)}}finally{view.timeColumnsBusy=false}}
function visibleRepairTimes(){return Object.keys(repairTimeNames).filter(key=>repairTimeColumns[key])}


function toggleRepairSort(key){
 const i=repairSortRules.findIndex(x=>x.key===key),rule=repairSortRules[i],first=['createdAt','supplierReceivedAt','repairPlanAt'].includes(key)?-1:1;
 if(!rule)repairSortRules.splice(0,repairSortRules.length,{key,direction:first});else if(first===-1&&rule.direction===first)rule.direction=-first;else repairSortRules.splice(i,1);
}
const repairTimeSort={get active(){return repairSortRules.some(x=>x.key==='supplierReceivedAt')},get direction(){return repairSortRules.find(x=>x.key==='supplierReceivedAt')?.direction||-1},toggle(){toggleRepairSort('supplierReceivedAt')}};
function urgentOrderSort(a,b){
 
 const urgent=Number(!!b.urgent)-Number(!!a.urgent);if(urgent)return urgent;
 for(const rule of repairSortRules){const av=rule.key==='status'?statusName(a):a[rule.key]??'',bv=rule.key==='status'?statusName(b):b[rule.key]??'';if(!av||!bv){if(av||bv)return av?-1:1;continue}const result=ListSort.compare(av,bv)*rule.direction;if(result)return result;}
 return ListSort.recent(a,b);
}

function selectGroup(mode){const active=selectedStatus===null&&view.filters.status===mode;selectedStatus=null;view.filters.status=active?'active':mode;render()}
function selectStatus(status){selectedStatus=status;view.filters.status='all';render()}
function switchWorkspace(historyMode){const history=historyMode;selectedStatus=null;view.filters.query='';view.filters.status=history?'done':'active';view.filters.period='all';render()}
function repairNotice(order){
  if(order.feeReconfirm)return '等待客服重新确认报价';
  if(order.status===9&&order.supplierResult)return '等待客服补充地址';
  if([6,9].includes(order.status))return '等待客服确认报价';
  if(order.status===11)return '待客服确认完结';
  if(order.status===5)return '等待客服确认无法维修';
  if(order.status===3)return '等待客服安排发货';
  if(order.status===10&&!order.address)return '可先维修，寄出前需补地址';
  return '';
}
function repairActionLabel(order){
  if(order.deleted)return '查看详情';
  if(order.feeReconfirm)return '查看确认进度';
  if([0,7].includes(order.status))return '确认收件';
  if([1,8].includes(order.status))return '填写检测';
  if(isShipping(order))return order.status===3?'查看发货进度':'填写发货';
  if([2,10].includes(order.status))return '继续维修';
  return '查看详情';
}
function filteredRepairOrders(){
  const q=view.filters.query.trim().toLowerCase(),mode=view.filters.status;
  // Status cards share the search/date scope; selecting one must not zero the others.
  const scoped=data.filter(x=>inRepairPeriod(x)&&[x.trackingNo,x.product,x.customer,x.ownerService,x.supplierName,x.reason].join(' ').toLowerCase().includes(q));
  const list=scoped.filter(x=>matchesHistory(x,mode)&&(selectedStatus===null||x.status===selectedStatus)).sort(urgentOrderSort);
  return {scoped,list,mode};
}

function render(){
 const {scoped,list,mode}=filteredRepairOrders();
 view.count=`共 ${list.filter(x=>!x.deleted).length} 单`;
 const state={rows:list,times:visibleRepairTimes(),timeLabels:repairTimeNames,sort:repairSortRules[0]?{...repairSortRules[0]}:null,
  filterKey:JSON.stringify([mode,selectedStatus,view.filters.query,view.filters.period,view.filters.month,repairSortRules]),
  groups:WORKSPACE_GROUPS.map(([key,label])=>{
   const orders=scoped.filter(x=>!x.deleted&&matchesHistory(x,key));
   return {key,label,selected:selectedStatus===null&&mode===key,count:orders.length,unread:orders.reduce((sum,x)=>sum+repairUnreadCount(x),0)};
  }),
  select:selectGroup,date:BeijingTime.display,inspection:inspectionPreview,notice:repairNotice,status:x=>isShipping(x)?3:x.status,statusLabel:statusName,actionLabel:repairActionLabel};
 view.list=state
}
function resetSheet(){
  window.OrderVideos?.release($('sheetBody'))
  window.mobileEditOrder=null;window.mobileCorrectionOpen=false

  view.sheet=null;sheetVersion++
}
function closeSheet(){
  resetSheet()
  $('sheet').hidden=true;$('appView').inert=false
}
function show(message='',kind='status',props=null){
  resetSheet()
  window.resetRepairDraft?.()
  view.sheet={message,kind,props,version:sheetVersion}
  $('sheet').hidden=false;$('appView').inert=true
  $('sheetBody').parentElement.scrollTop=0
  requestAnimationFrame(()=>{if(!$('sheet').hidden)$('closeBtn').focus()})
  return sheetVersion
}

let intakeTransferPending=null;
function showIntakeTransfer(order,extras={}){
 intakeTransferPending={order,extras};
 return openIntakeView('',true);
}
function confirmIntakeTransfer(){const pending=intakeTransferPending;if(!pending)return;return runRepairAction(()=>api('/api/orders/intake-transfer',{method:'POST',headers:{'If-Match':pending.order.version},body:JSON.stringify({...pending.extras,trackingNo:pending.order.trackingNo,confirm:true})}),'维修单位已修改，已登记收货')}
function codTag(x){return x.status!==4&&x.codAmount!==''&&x.codAmount!=null?`<span style="color:#b45309;background:#fff3df;padding:2px 5px;border-radius:4px;white-space:nowrap">到付 ¥${esc(x.codAmount)}</span>`:''}
function saveCod(id,codAmount){
  return runRepairAction(()=>api('/api/orders/'+id,{method:'PUT',body:JSON.stringify({codAmount})}),
    '到付运费已保存',{keepDetail:true})
}
function openIntakeView(tracking,transfer){
 show('','intake',{tracking,transfer,save:saveNew,confirm:confirmIntakeTransfer,cancel:closeSheet})
}
function openForm(no=''){return openIntakeView(no,false)}
async function saveNew({tracking,product,serviceMessage,codAmount}){
 if(!tracking)return PlatformUI.message('请填写订单号')
 return runRepairAction(async()=>{
   const old=await api('/api/orders/by-tracking/'+encodeURIComponent(tracking)+'?intake=1')
   if(old?.intakeTransfer){showIntakeTransfer(old,{codAmount,serviceMessage});return null}
   return old||api('/api/orders',{method:'POST',body:JSON.stringify({trackingNo:tracking,product,serviceMessage,codAmount})})
 })
}
const detailActions={
 isShipping,statusName,canCorrect:canCorrectReturnTracking,correctTracking:openReturnTrackingCorrection,
 copyRecipient,submitInspection,saveCorrection,registerInspection:read=>{inspectionPayload=read},notice:repairNotice,finish:finishRepair,
 complete:supplierComplete,ready:supplierReady,noRepair:supplierNoRepair,
 message:sendServiceMessage,saveCod,correct:openCorrection,
 receive(order,codAmount){
   if(order.status===0)return receive(order.id,codAmount);
   return postRepair(order.id,'supplier-receive',{codAmount});
 }
};
function canCorrectReturnTracking(x){return session?.role==='supplier'&&x.status===11&&x.repairMode==='external'&&x.supplierResolution!=='unrepaired_no_return'&&!!x.supplierReturnTracking&&!x.deleted}
async function openReturnTrackingCorrection(){
 const order=window.mobileEditOrder;
 if(!order||!canCorrectReturnTracking(order))return;
 const {openTrackingCorrection}=await import('../../main.js');
 if(window.mobileEditOrder!==order||$('returnTrackingCorrection'))return;
 openTrackingCorrection({order,
  update:returnTracking=>api('/api/orders/'+encodeURIComponent(order.id)+'/supplier-return-tracking',{method:'POST',headers:{'If-Match':order.version},body:JSON.stringify({returnTracking})}),
  saved:async()=>{await openOrder(order.id,false);await refresh();PlatformUI.success('寄回单号已修改，客服端已同步')}
 });
}
async function openOrder(id,markRead=true){
  show('正在读取工单…');const version=sheetVersion;
  try{
    const x=await api('/api/orders/'+encodeURIComponent(id));
    if(version!==sheetVersion)return;
    if(!x)throw Error('工单不存在');
    await displayOrder(x,markRead)
  }
  catch(e){if(version===sheetVersion)show(e.message,'error')}
}
async function displayOrder(x,markRead){
  const mounted=show('','detail',{order:reactive(x),user:session,actions:detailActions})
  await nextTick()
  if(mounted!==sheetVersion)return
  window.OrderVideos?.mount($('sheetBody'));window.mobileEditOrder=x;
  if(markRead&&!x.deleted)OrderCommunication.read(x,api,id=>data.find(order=>order.id===id),render);
}
async function runRepairAction(task,successMessage='订单已更新',{keepDetail=false}={}){
  if(actionBusy){PlatformUI.message('上一项操作仍在处理，请稍候');return}
  actionBusy=true;const version=sheetVersion;
  const buttons=[...document.querySelectorAll('#sheetBody button')].map(button=>({button,disabled:button.disabled}));
  buttons.forEach(({button})=>{button.disabled=true;button.setAttribute('aria-busy','true')});
  try{
    const updated=await task();
    if(updated && keepDetail && version===sheetVersion && window.mobileEditOrder?.id===updated.id){
      Object.assign(view.sheet.props.order,updated);
      window.mobileEditOrder=updated;
    }
    await refresh();
    if(updated && !keepDetail && version===sheetVersion && !$('sheet').hidden)await openOrder(updated.id);
    if(updated)PlatformUI.success(typeof successMessage==='function'?successMessage(updated):successMessage);
  }
  catch(e){PlatformUI.error(e.message)}
  finally{actionBusy=false;buttons.forEach(({button,disabled})=>{button.disabled=disabled;button.removeAttribute('aria-busy')})}
}
async function update(id,body,message){return runRepairAction(()=>api('/api/orders/'+id,{method:'PUT',body:JSON.stringify(body)}),message)}
function receive(id,codAmount){return update(id,{status:1,codAmount,logText:'维修组登记收件，等待检测'},'已确认收货，订单进入待检测')}
function compressImage(file){return AttachmentFiles.prepare(file)}
function finishRepair(id){update(id,{status:3,logText:'维修已完成，等待客服发货'},'维修已完成，等待客服发货')}
function supplierComplete(id,tracking=''){const returnTracking=tracking.trim();if(!returnTracking)return PlatformUI.message('请填写寄回单号');postRepair(id,'supplier-complete',{returnTracking})}
function supplierNoRepair(id,resolution,tracking=''){const returnTracking=tracking.trim();if(resolution==='unrepaired_returned'&&!returnTracking)return PlatformUI.message('请填写寄回单号');if(!confirm(resolution==='unrepaired_no_return'?'确认客户不维修，且无需寄回？确认后等待客服完结。':'确认未维修并已寄回客户？'))return;return postRepair(id,'supplier-complete',{resolution,returnTracking,confirmed:true})}
function supplierReady(id){postRepair(id,'supplier-ready',{})}
async function postRepair(id,action,body){const messages={'supplier-receive':'已确认收货，订单进入待检测','supplier-complete':'处理结果已提交，等待客服确认完结','supplier-ready':'维修已完成，等待客服补录地址'};return runRepairAction(()=>api(`/api/orders/${id}/${action}`,{method:'POST',body:JSON.stringify(body)}),messages[action])}
async function sendServiceMessage(id,text=''){
 const message=text.trim();if(!message)return PlatformUI.message('请输入沟通内容');
 if(actionBusy)return;actionBusy=true;const version=sheetVersion;
 const button=$('sheetBody').querySelector('[data-send-message]');if(button)button.disabled=true;
 try{
  const updated=await api('/api/orders/'+id,{method:'PUT',body:JSON.stringify({serviceMessage:message})});
  if(version===sheetVersion&&!$('sheet').hidden){
   // If-Match checked the original snapshot; only our own successful write advances it.
   window.mobileEditOrder=updated;
   view.sheet.props.order.serviceMessages=updated.serviceMessages||[]
  }
  await refresh();PlatformUI.success('已发送给客服');return true;
 }catch(e){PlatformUI.error(e.message)}finally{actionBusy=false;if(button)button.disabled=false}
}


window.openOrder=openOrder;window.saveNew=()=>document.querySelector('#sheetBody button.submit')?.click();window.receive=receive;window.finishRepair=finishRepair;window.supplierComplete=supplierComplete;window.supplierReady=supplierReady;window.sendServiceMessage=sendServiceMessage

let inspectionPayload=null,correctionOrder=null;
async function submitInspection(id){let inspection;try{inspection=inspectionPayload()}catch(e){return PlatformUI.error(e.message)}const {fields:payload,files}=inspection,draft=window.OrderVideos?.capture($('sheetBody'));return runRepairAction(async()=>{const images=await Promise.all(files.map(compressImage)),videos=await window.OrderVideos?.prepare(draft,id);return api('/api/orders/'+id+'/inspection',{method:'POST',body:JSON.stringify({...payload,images,...(videos?{videos}:{})})})},payload.chargeRequired?'检测与报价已提交，等待客服确认':'检测已提交，订单进入维修')}
async function openCorrection(id){
 show('正在读取…');
 const version=sheetVersion;
 try{
  const x=await api('/api/orders/'+encodeURIComponent(id));
  if(version!==sheetVersion)return;
  correctionOrder=x;
  const mounted=show('','correction',{order:x,actions:detailActions})
  await nextTick()
  if(mounted!==sheetVersion)return
  window.mobileEditOrder=x;window.mobileCorrectionOpen=true;
  window.OrderVideos?.mount($('sheetBody'));
  OrderCommunication.read({...x,repairPlanRevision:0,repairPlanUnread:false},api,id=>data.find(order=>order.id===id),render);
 }catch(e){if(version===sheetVersion)show(e.message,'error')}
}
async function saveCorrection(fields){const order=correctionOrder;if(!order||!fields)return;const payload={revision:order.repairRevision,serviceMessage:fields.serviceMessage.trim()};if(!order.deleted&&order.status!==4){payload.trackingNo=fields.trackingNo.trim();payload.product=fields.product.trim();if(!payload.trackingNo)return PlatformUI.message('订单号不能为空')}let files=[],retained=[];if(order.diagnosis||order.supplierDiagnosis){try{const inspection=inspectionPayload();Object.assign(payload,inspection.fields);files=inspection.files;retained=inspection.retained}catch(e){return PlatformUI.error(e.message)}if(files.length+retained.length>50)return PlatformUI.message('新旧照片合计最多50张')}const draft=window.OrderVideos?.capture($('sheetBody'));return runRepairAction(async()=>{if('diagnosis' in payload)payload.images=[...retained,...await Promise.all(files.map(compressImage))];const videos=await window.OrderVideos?.prepare(draft,order.id);if(videos)payload.videos=videos;return api('/api/orders/'+order.id+'/repair-correction',{method:'POST',body:JSON.stringify(payload)})},'更正已保存，客服端可查看最新信息')}

async function copyRecipient(){
  const text=$('shippingRecipient')?.textContent?.trim();if(!text)return;
  try{if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(text);else{const input=document.createElement('textarea');input.value=text;input.style.cssText='position:fixed;opacity:0';$('sheetBody').appendChild(input);input.select();try{if(!document.execCommand('copy'))throw Error('复制失败，请手动选择收件信息复制')}finally{input.remove()}}PlatformUI.success('收件信息已复制')}catch(e){PlatformUI.error(e.message||'复制失败，请手动选择收件信息复制')}
}

window.OrderVideos?.configure({base:API,token:()=>session?.token||'',orderVersion:id=>window.orderVersionFor?.(id)?.version});

function deleteClick(event){const button=event.target.closest('[data-delete-order]');if(button)RepairOrderDelete.open(button.dataset.deleteOrder,api,async()=>{closeSheet();await refresh()})}

function exportRepairs(button){return RepairWorkspaceExport(button,api,'repairs',{ids:filteredRepairOrders().list.filter(x=>!x.deleted).map(x=>x.id)})}




function inspectionPreview(x){const items=x.inspectionItems;if(items?.length>1)return items.map((text,i)=>(i+1)+'.'+text.trim().replace(/\s+/g,' ')).join('\n');return (x.diagnosis||x.supplierDiagnosis||x.damageNote||'—').replace(/(^|\n)(\d+)\.\s+/g,'$1$2.');}




window.refreshRepairConfig=async()=>{
  const config=await api('/api/workspace-config');
  if(!['repair','supplier'].includes(config.user.role)){
    session=null;sessionStorage.removeItem('repair_session');closeSheet();boot();throw Error('账号权限已调整，请重新登录');
  }
  if(session){session={...session,...config.user};sessionStorage.setItem('repair_session',JSON.stringify(session));$('userName').textContent=session.name;$('unitName').textContent=config.units.find(x=>x.id===session.supplierId)?.name||'未绑定维修单位';$('scopeHint').textContent=session.role==='supplier'?'所属维修单位 · 最近两个月 · 最多500条':'所属维修单位 · 最多500条';}
  window.RepairNavigation?.publish(session);
};

let repairFormDirty=false;
function markDraft(event){
  // Independently saved fields are compared with their current value below.
  if(!['serviceMessage','codAmount'].includes(event?.target.id))repairFormDirty=true;
}
function sheetClick(event){if(event.target.closest('[data-draft-change]'))markDraft();deleteClick(event)}
window.orderVersionFor=id=>window.mobileEditOrder?.id===id?window.mobileEditOrder:data.find(x=>x.id===id);
window.repairOrdersSynced=async()=>{
  const original=window.mobileEditOrder;
  if($('sheet').hidden || !original || actionBusy)return;
  const listed=data.find(order=>order.id===original.id);
  if(listed?.version===original.version)return;
  const revision=refreshVersion;
  const latest=await api('/api/orders/'+encodeURIComponent(original.id));
  if(revision!==refreshVersion || window.mobileEditOrder!==original || actionBusy)return;
  if(!latest){closeSheet();PlatformUI.message('该订单已被管理员删除');return;}
  if(latest.version===original.version)return;
  const urgent=$('detailUrgent');if(urgent)urgent.hidden=!latest.urgent;
  const freight=$('codAmount');
  const freightChanged=freight && (freight.validity.badInput || freight.value!==String(original.codAmount??''));
  if(repairFormDirty || freightChanged || $('serviceMessage')?.value || window.mobileCorrectionOpen){
    if(!view.sheet.conflict)view.sheet={...view.sheet,conflict:true};
    return;
  }
  const scroll=$('sheetBody').parentElement.scrollTop;
  await displayOrder(latest,false);
  if(window.mobileEditOrder===latest)$('sheetBody').parentElement.scrollTop=scroll;
};
window.resetRepairDraft=()=>{repairFormDirty=false;};

const controller={listClick,changeTimeColumn,markDraft,sheetClick,exportRepairs,api,base:API,refreshOrders:refresh,closeSheet,work:switchWorkspace,logout:logoutRepair,
 render, changeStatus(){selectedStatus=null;render()},newOrder:()=>openForm(''),
 dispose(){releaseAttachments();lifetime.abort();refreshVersion++;view.list=null;resetSheet()}
};
window.repairBusiness=controller;
boot();
return controller;
}
