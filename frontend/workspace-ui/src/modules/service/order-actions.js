import {archiveDialog,closeArchiveDialog} from './archive-dialog.js'
import {nextTick} from 'vue'
import {apiRequest} from './api.js'
export function startServiceActions(){
const operationsStyle=document.createElement('style');operationsStyle.textContent='.urgent-tag{color:#b42318;background:#fee4e2;padding:3px 8px;border-radius:5px}.repair-update{display:block;color:#b54708}.dispatch-actions{display:flex;gap:12px;flex-wrap:wrap;padding:22px}.repair-revision{border-bottom:1px solid #eee;padding:12px 0}';document.head.appendChild(operationsStyle);
const urgentPending=new Set();
async function toggleUrgent(id){if(urgentPending.has(id))return;const order=data.find(x=>x.id===id);if(!order)return;const urgent=!order.urgent;urgentPending.add(id);try{await apiRequest('/api/orders/'+id+'/urgent',{method:'POST',body:JSON.stringify({urgent})});await refreshCloudOrders();PlatformUI.success(urgent?'已加急置顶':'已取消加急')}catch(e){PlatformUI.error(e.message)}finally{urgentPending.delete(id)}}
function markRepairRevisionSeen(order){
 const id=order.id;
 // Only acknowledge the revision actually shown; a later correction remains unread.
 if(order.repairRevision>order.repairSeenRevision)apiRequest('/api/orders/'+id+'/repair-seen',{method:'POST',feedback:false,body:JSON.stringify({revision:order.repairRevision,ackOnly:true})}).then(updated=>{const current=data.find(x=>x.id===id);if(current){current.repairSeenRevision=Math.max(current.repairSeenRevision||0,updated.repairSeenRevision);render()}}).catch(()=>{});
};
async function confirmRepairChange(order,button){if(button.disabled)return;button.disabled=true;const version=historyViewVersion;try{await apiRequest('/api/orders/'+order.id+'/confirm-repair-change',{method:'POST',body:JSON.stringify({revision:order.repairRevision,repairPlan:document.querySelector('[name="repairPlan"]')?.value||''})});await refreshCloudOrders();if(version===historyViewVersion&&!!archiveDialog.entry)viewOrderHistory(order.id);PlatformUI.success('已确认最新收费判断与报价')}catch(e){PlatformUI.error(e.message)}finally{button.disabled=false}}
const dispatchBusy=new Set();
function askDispatchById(id){const order=data.find(x=>x.id===id);if(!order)return;archiveDialog.dispatchId=order.id;}
function askDispatch(no){const order=data.find(x=>x.tracking===no);if(order)askDispatchById(order.id)}
window.ship=askDispatch;
window.completeExternal=function(no){const order=data.find(x=>x.tracking===no);if(order)return confirmExternalCompletion(order.id)};
async function confirmExternalCompletion(id){
 const order=data.find(x=>x.id===id);if(!order||order.status!==11||dispatchBusy.has(id))return;
 if(!confirm('确认该售后单已处理完成？'))return;
 dispatchBusy.add(id);const version=historyViewVersion;
 try{await apiRequest('/api/orders/'+id+'/complete-external',{method:'POST',body:'{}'});await refreshCloudOrders();if(version===historyViewVersion&&!!archiveDialog.entry)viewOrderHistory(id);PlatformUI.success('维修订单已完结')}
 catch(e){PlatformUI.error(e.message)}finally{dispatchBusy.delete(id)}
}
const cancelDispatch=()=>{archiveDialog.dispatchId=null};
const fillDispatch=async()=>{const id=archiveDialog.dispatchId;archiveDialog.dispatchId=null;if(!id)return;await viewOrderHistory(id);await nextTick();document.getElementById('dispatchTracking')?.scrollIntoView({block:'center'});document.getElementById('dispatchTracking')?.focus()};
const skipDispatch=()=>performDispatch(archiveDialog.dispatchId);
async function dispatchWithTracking(id){const input=document.getElementById('dispatchTracking');const value=input.value.trim();if(!value)return PlatformUI.message('请填写单号；无需填写时可返回选择直接发货');await performDispatch(id,value)}
async function performDispatch(id,tracking){if(!id||dispatchBusy.has(id))return;dispatchBusy.add(id);const version=historyViewVersion;try{await apiRequest('/api/orders/'+id+'/dispatch',{method:'POST',body:JSON.stringify(tracking===undefined?{}:{trackingNo:tracking})});if(archiveDialog.dispatchId===id){archiveDialog.dispatchId=null}await refreshCloudOrders();if(version===historyViewVersion&&!!archiveDialog.entry)viewOrderHistory(id);PlatformUI.success('已确认发货，维修订单已完结')}catch(e){PlatformUI.error(e.message)}finally{dispatchBusy.delete(id)}}

const otherProgressPending=new Set();
async function advanceOtherOrder(id,action){
 if(otherProgressPending.has(id))return;
 const order=data.find(x=>x.id===id);if(!order||repairUnitKind(order)!=='other')return;
 if(!!archiveDialog.entry&&window.serviceBusiness?.orders.historyDirty)return PlatformUI.message('档案里有尚未保存的填写内容，请先保存后再推进进度');
 if(!confirm(action==='receive'?'确认该订单已收件并开始处理？':'确认该订单处理已完成，进入待发货阶段？'))return;
 otherProgressPending.add(id);const version=historyViewVersion;
 try{await apiRequest('/api/orders/'+id+'/other-progress',{method:'POST',body:JSON.stringify({action})});await refreshCloudOrders();if(version===historyViewVersion&&!!archiveDialog.entry)viewOrderHistory(id);PlatformUI.success(action==='receive'?'已确认收件，订单进入处理中':'处理已完成，订单进入待发货')}
 catch(e){PlatformUI.error(e.message)}finally{otherProgressPending.delete(id)}
}

function deleteServiceRepairOrder(id){return RepairOrderDelete.open(id,apiRequest,async()=>{if(!!archiveDialog.entry)closeArchiveDialog();await refreshCloudOrders()})}
Object.assign(window,{cancelDispatch,fillDispatch,skipDispatch,toggleUrgent,markRepairRevisionSeen,confirmRepairChange,askDispatchById,dispatchWithTracking,confirmExternalCompletion,advanceOtherOrder,deleteServiceRepairOrder})
}
