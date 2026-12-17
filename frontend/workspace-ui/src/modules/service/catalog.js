import {goLogin} from '../../core/login-entry.js'
import {repairFilters} from './filter-state.js'
import {draft} from './order-draft.js'
import {nextTick} from 'vue'
import {catalogView,keepSelected} from './catalog-state.js'
import {apiRequest} from './api.js'
export function startServiceConfig(){
// Keep editable drafts intact when the administrator updates shared choices.
window.serviceCatalog=null;
let serviceConfigRevision=null;
function updateBillingCatalog(){window.refreshBillingCompanies?.()}
let configRequest=null;
window.refreshServiceConfig=()=>{
  if(!configRequest)configRequest=loadConfig().finally(()=>{configRequest=null});
  return configRequest;
};
async function loadConfig(){
  const config=await apiRequest('/api/workspace-config');
  if(config.user.role!=='service'){sessionStorage.removeItem('after_sales_session_v1');goLogin();throw Error('账号角色已调整，请重新登录');}
  const previous=serviceConfigRevision;
  const signature=config.revision+JSON.stringify(config.user);
  if(signature===serviceConfigRevision)return;
  window.serviceCatalog=config;serviceConfigRevision=signature;
  Object.assign(currentUser,config.user);
  const stored=JSON.parse(sessionStorage.getItem('after_sales_session_v1')||'{}');
  sessionStorage.setItem('after_sales_session_v1',JSON.stringify({...stored,...config.user}));
  document.querySelector('.user b').textContent=config.user.name;
  for(const key of Object.keys(allRepairUnits))delete allRepairUnits[key];
  for(const item of config.units)allRepairUnits[item.id]=item.name;
  const allowed=config.user.allowedRepairUnits;
  visibleUnitIds.splice(0,visibleUnitIds.length,...config.units.filter(x=>x.enabled&&(!allowed.length||allowed.includes(x.id))).map(x=>x.id));
  visibleChannels.splice(0,visibleChannels.length,...config.sources.map(x=>x.name));
  const editing=draft.visible;
  const unit=editing?draft.repairUnitId:'', channel=editing?draft.customerChannel:'', filter=repairFilters.unit
  catalogView.repairUnits=keepSelected(visibleUnitIds.map(value=>({value,label:allRepairUnits[value]})),repairUnitId,unit)
  catalogView.channels=keepSelected(config.sources.map(x=>({value:x.name,label:x.name})),customerChannel,channel)
  catalogView.filterUnits=config.units.map(x=>({value:x.id,label:x.name+(x.enabled?'':'（已停用）')}))
  await nextTick()
  repairFilters.unit=catalogView.filterUnits.some(x=>x.value===filter)?filter:'all'
  window.applyServiceModules?.();
  updateBillingCatalog();
  window.renderBilling?.();
  await window.refreshOfflineOrders?.();
  if(previous&&editing)catalogView.notice=true
  return true;
};
const catalogOpenForm=openForm;
window.openServiceEditForm=()=>{catalogOpenForm();catalogView.notice=false;};
window.openForm=function(){
  const refresh=window.refreshServiceConfig();
  if(!serviceCatalog)return refresh.then(()=>{
    if(!window.ServiceNavigation?.ready||!['','#repair'].includes(location.hash))return false;
    return openConfiguredForm();
  }).catch(e=>{PlatformUI.error(e.message);return false});
  refresh.catch(e=>PlatformUI.error(e.message));
  return openConfiguredForm();
};
function openConfiguredForm(){
  if(!serviceModuleAllowed('repair'))return false;
  if(!serviceCatalog.sources.length){PlatformUI.message('尚未分配客户来源，请联系管理员配置后新建订单');return false}
  catalogOpenForm();
  catalogView.notice=false;
  draft.customerChannel=serviceCatalog.sources.find(x=>x.id===currentUser.defaultSourceId)?.name||'';
  return true;
};

}
