import {repairFilters} from './filter-state.js'
import {draft} from './order-draft.js'
import {archiveDialog,closeArchiveDialog} from './archive-dialog.js'
import {nextTick} from 'vue'
import {chargeProof,closeProof} from './charge-proof.js'
export function mountOrderDetailsSync({orders,api}){
 const lifetime=new AbortController(),el=id=>document.getElementById(id)
 const [overlay,historyOverlay,historyBody,search,ownerFilter,dateFilter,monthFilter,unitFilter,flagFilter,orderCount]=['overlay','historyOverlay','historyBody','search','ownerFilter','dateFilter','monthFilter','unitFilter','flagFilter','count'].map(el)
 const form=overlay.querySelector(".form");const toolbar=orders.panel.querySelector('.toolbar'),filterGroup=toolbar.querySelector('.filter-group')
 let serviceHistorySnapshot=null, serviceHistoryDirty=false;
 Object.defineProperties(orders,{historySnapshot:{configurable:true,get:()=>serviceHistorySnapshot},historyDirty:{configurable:true,get:()=>serviceHistoryDirty}})
const syncHistoryBase=window.viewOrderHistory;
window.viewOrderHistory=function(id,markRead=true,options={}){
  if(typeof markRead==='object'){options=markRead;markRead=!options.billingOnly;}
  serviceHistorySnapshot=orders.records.find(x=>x.id===id)||null;
  serviceHistoryDirty=false;
  syncHistoryBase(id,options);
  if(markRead&&!!archiveDialog.entry)OrderCommunication.read(serviceHistorySnapshot,api,id=>orders.records.find(x=>x.id===id),window.render);
};
const syncEditBase=window.edit;
window.edit=function(no){syncEditBase(no);if(draft.visible&&orders.editing)OrderCommunication.read(orders.editing,api,id=>orders.records.find(x=>x.id===id),window.render);};
for(const event of ['input','change']) historyBody.addEventListener(event,()=>{serviceHistoryDirty=true;},{signal:lifetime.signal});
window.orderVersionFor=id=>{
  if(draft.visible && orders.editing?.id===id) return orders.editing;
  if(!!archiveDialog.entry && serviceHistorySnapshot?.id===id) return serviceHistorySnapshot;
  return orders.records.find(x=>x.id===id);
};
const syncOpenFormBase=window.openForm;
window.openForm=function(){document.querySelector('#overlay .sync-notice')?.remove();return syncOpenFormBase();};
window.serviceOrdersSynced=async()=>{
  await window.refreshOfflineOrders?.();
  const open=[];
  if(draft.visible&&orders.editing)open.push(orders.editing);
  if(!!archiveDialog.entry&&serviceHistorySnapshot)open.push(serviceHistorySnapshot);
  if(chargeProof.id)open.push({id:chargeProof.id});
  const removed=new Set(),outsideList=new Map();
  for(const order of open){
    if(!orders.records.some(x=>x.id===order.id)){
      const latest=await api('/api/orders/'+encodeURIComponent(order.id));
      outsideList.set(order.id,latest);
      if(!latest||latest.deleted||latest.mergedInto)removed.add(order.id);
    }
  }
  let closed=false;
  if(draft.visible&&removed.has(orders.editing?.id)){window.closeForm();orders.editing=null;closed=true;}
  if(!!archiveDialog.entry&&removed.has(serviceHistorySnapshot?.id)){
    window.OrderVideos?.release(historyBody);orders.closeArchive();closeArchiveDialog();serviceHistorySnapshot=null;serviceHistoryDirty=false;closed=true;
  }
  if(removed.has(chargeProof.id)){closeProof();closed=true;}
  if(closed)PlatformUI.message('该订单已被管理员删除');
  if(draft.visible && orders.editing){
    const latest=orders.records.find(x=>x.id===orders.editing.id)||outsideList.get(orders.editing.id);
    if(latest && latest.version!==orders.editing.version) OrderSync.notice(form);
  }
  if(!archiveDialog.entry || !serviceHistorySnapshot)return;
  const listed=orders.records.find(x=>x.id===serviceHistorySnapshot.id);
  const latest=listed||outsideList.get(serviceHistorySnapshot.id);
  window.syncBillingShop?.(latest);
  // Keep an open billing draft intact during background order refreshes.
  if(document.getElementById('feeForm'))return;
  if(!latest || latest.version===serviceHistorySnapshot.version)return;
  if(!listed || serviceHistoryDirty || OrderSync.busy){
    const content=historyBody.querySelector('.repair-archive-content');
    if(content)OrderSync.notice(content);
    return;
  }
  const scroll=historyBody.scrollTop, modalScroll=historyBody.parentElement.scrollTop;
  const expanded=[...historyBody.querySelectorAll('details')].map(x=>x.open);
  window.viewOrderHistory(latest.id,false);
  await nextTick();
  if(archiveDialog.entry?.order.id!==latest.id)return;
  historyBody.querySelectorAll('details').forEach((x,i)=>{if(expanded[i]!==undefined)x.open=expanded[i];});
  historyBody.scrollTop=scroll;historyBody.parentElement.scrollTop=modalScroll;
};
function applyRepairPreset(values){Object.assign(repairFilters,{q:'',owner:'mine',range:'30',month:BeijingTime.date().slice(0,7),unit:'all',flag:'all'},values);orders.group=-1;window.ServiceOrderPage?.filtersApplied();window.render()}
const repairPresets=ServiceSavedFilters.mount({host:toolbar.querySelector('.repair-preset-line'),actionsHost:filterGroup,module:'repair',account:()=>orders.account,get:()=>({...repairFilters}),apply:applyRepairPreset,clear:()=>applyRepairPreset({q:'',owner:'mine',range:'30',month:BeijingTime.date().slice(0,7),unit:'all',flag:'all'})});
filterGroup.insertBefore(repairPresets.actions,orderCount);
toolbar.addEventListener('input',()=>repairPresets.paint(),{signal:lifetime.signal});toolbar.addEventListener('change',()=>repairPresets.paint(),{signal:lifetime.signal});

 return ()=>{lifetime.abort();window.viewOrderHistory=syncHistoryBase;window.edit=syncEditBase;window.openForm=syncOpenFormBase;delete window.serviceOrdersSynced;delete window.orderVersionFor}
}
