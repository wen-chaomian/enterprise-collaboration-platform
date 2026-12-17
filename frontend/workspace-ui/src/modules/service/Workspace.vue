<script setup>
import NavIcon from "../../components/NavIcon.vue"
import {repairFilters} from './filter-state.js'
import {catalogView} from './catalog-state.js'
import OfflinePage from './OfflinePage.vue'
import ContractWorkspace from '../contracts/Workspace.vue'
import {startOfflineOrders} from './offline-controller.js'
import RepairRows from './RepairRows.vue'
import RepairCustomers from './RepairCustomers.vue'
import {apiRequest,cloudCall,API_BASE} from './api.js'
import {startServiceActions} from './order-actions.js'
import {startServiceBilling} from './billing-actions.js'
import {startServiceConfig} from './catalog.js'
import {startServiceOrders} from './orders-controller.js'
import OrderFlag from './OrderFlag.vue'
import {icon as flagIcon} from './order-flag.js'
import {useModuleRefresh} from '../../core/module-refresh.js'
import {orderSync} from '../../core/order-sync.js'
import {createReturnDates} from './return-date.js'
import {createPresetHost} from './filter-presets.js'
import {mountServicePage} from './order-page.js'
import {mountOrderDetailsSync} from './detail-sync.js'
import BillingPanel from './BillingPanel.vue'
import OrderDialogs from './OrderDialogs.vue'
import OrderForm from './OrderForm.vue'
import {ref,shallowRef,computed,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import {useRoute,useRouter,onBeforeRouteUpdate} from 'vue-router'
import {endLogin} from '../../core/login-entry.js'
import PasswordDialog from '../login/PasswordDialog.vue'
import ReleaseNotes from '../shared/ReleaseNotes.vue'
import Memos from '../shared/Memos.vue'
import Guides from '../shared/Guides.vue'
import Knowledge from '../shared/Knowledge.vue'
import {createClient} from '../../core/client.js'

const route=useRoute(),router=useRouter()
const flagDialog=ref(null), businessApi=()=>window.serviceBusiness
const offlineView=ref(null)
const billingList=shallowRef(null),statisticsList=shallowRef(null)
const repairList=shallowRef(null)
const customersVisible=ref(false)
const customerDirectory={}
function switchCustomerTab(customers){window.switchServicePage(0,customers)}
function showCustomers(show){
  customersVisible.value=!!show
  if(show)customerDirectory.load()
  else customerDirectory.hide()
}
function openCustomerOrder(value){
  const orders=businessApi().orders
  const order=orders.normalize(value)
  const index=orders.records.findIndex(item=>item.id===order.id)
  if(index===-1)orders.records.push(order)
  else orders.records[index]=order
  window.viewOrderHistory(order.id)
}
const syncLabel=ref('')
const user=shallowRef(JSON.parse(sessionStorage.getItem('after_sales_session_v1')||'null'))
const ready=ref(false), loadError=ref(''),accountHost=ref(null), memoEditing=ref(false)
const business=['repair','offline','returns','billing','statistics']
const exportRepairs=button=>window.ServiceOrderPage?.export(button)
const labels={repair:'维修管理',offline:'线下客户与订单',returns:'退货订单管理',billing:'维修收款与开票',statistics:'数据统计','job-guides':'岗位工作指引','knowledge-library':'知识库',memos:'备忘录',contracts:'合同管理'}
const menu=computed(()=>[...business.filter(k=>!Array.isArray(user.value?.serviceModules)||user.value.serviceModules.includes(k)),...(user.value?.serviceModules?.includes('knowledge')?['knowledge-library']:[]),'memos',...(user.value?.serviceModules?.includes('contracts')?['contracts']:[]),...(user.value?.jobGuideEnabled?['job-guides']:[])])
function identify(url){const raw=url.query.module||url.hash.slice(1).replace(/-customers$/,'');return menu.value.includes(raw)?raw:menu.value.find(k=>business.includes(k))||''}
const active=computed(()=>identify(route)),shared=computed(()=>['job-guides','knowledge-library','memos','contracts'].includes(active.value))
const contractExpanded=ref(false)
watch(active,key=>{if(key==='contracts')contractExpanded.value=true},{immediate:true})
const contractPages={dashboard:'合同概览',contracts:'全部合同',review:'AI 合同审核',import:'历史合同导入',company:'合同模板',logs:'操作日志'}
function openContract(page){contractExpanded.value=true;router.push({path:route.path,query:{module:'contracts',contractPage:page},hash:'#contracts'})}
const modules={guides:{},knowledge:{},memos:{}},notes={}
const request=(...args)=>window.serviceBusiness.api(...args)
const client=createClient((path,options)=>request(path,{...options,...(options.body?{body:JSON.stringify(options.body)}:{})}))
const reader={user:()=>user.value,request}
function publish(next){if(JSON.stringify(next)!==JSON.stringify(user.value))user.value={...next}}
function remember(hash){
 if(!ready.value||shared.value||route.hash===hash)return
 router.replace({path:route.path,query:route.query,hash})
}
function navigate(key){
 const query={...route.query};delete query.guide;delete query.guideScope;delete query.module;delete query.contractPage;delete query.id;delete query.from
 if(!business.includes(key))query.module=key
 if(key==='job-guides')query.guide='duties'
 router.push({path:route.path,query,hash:query.module?route.hash:'#'+key})
}
function guideRoute({kind}){router.replace({path:route.path,query:{...route.query,module:'job-guides',guide:kind},hash:route.hash})}
async function leave(){
 if(active.value==='memos'){
   try{await modules.memos.flush?.()}catch(e){modules.memos.message?.(e.message,true);return false}
 }else if(active.value==='job-guides')return modules.guides.beforeLeave?.()!==false
 else if(active.value==='knowledge-library')return modules.knowledge.beforeLeave?.()!==false
 return true
}
onBeforeRouteUpdate((to,from)=>identify(to)===identify(from)||leave())
function endSession(){window.serviceBusiness?.stop();void endLogin('after_sales_session_v1')}
async function logout(){if(await leave())endSession()}
function invoke(name){if(ready.value)window[name]?.()}
let disposePage,disposeDetails,disposeOffline,disposeOrders,releaseAttachments
onMounted(async()=>{
 releaseAttachments=window.AttachmentFiles.useRequest(apiRequest)
 Object.assign(window,{apiRequest,cloudCall,API_BASE})
 window.ServiceSummary={billing(state){billingList.value=state},billingError(error,retry){billingList.value={...billingList.value,rows:[],loading:false,error,retry}},statistics(state){statisticsList.value=state}}
 window.ServiceRepairList={update(state){repairList.value=state}}
 window.RepairCustomers={show:showCustomers,refresh:()=>customersVisible.value?customerDirectory.load():undefined}
 window.ServiceDateFilter=createReturnDates()
 window.ServiceSavedFilters=createPresetHost()
 window.OrderFlags={icon:flagIcon,open:(id,button)=>flagDialog.value?.open(id,button)}
 window.OrderSync=orderSync
 window.serviceOrderSync={start(){},stop(){},dispose(){},acknowledge(){}}
 window.ServiceNavigation={publish,remember,get ready(){return ready.value}}
 try{
   disposeOrders=startServiceOrders()
   startServiceConfig()
   startServiceBilling()
   startServiceActions()
   disposeOffline=startOfflineOrders(offlineView.value)
   disposeDetails=mountOrderDetailsSync(window.serviceBusiness)
   disposePage=mountServicePage(window.serviceBusiness)
   window.serviceBusiness.mountDrafts()
   ready.value=true
 }catch(e){loadError.value=e.message}
})
watch([ready,active,()=>route.hash,()=>route.query.guide],async()=>{
 if(!ready.value)return
 await nextTick()
 if(shared.value){
   window.suspendServicePage()
   if(active.value==='job-guides')await modules.guides.load?.({kind:['processes','contacts'].includes(route.query.guide)?route.query.guide:'duties',scope:'service'})
   if(active.value==='knowledge-library')await modules.knowledge.load?.()
   if(active.value==='memos')await modules.memos.load?.()
 }else window.restoreServicePage()
},{flush:'post'})
useModuleRefresh(()=>({token:ready.value?user.value?.token:null,
 scope:['returns','contracts'].includes(active.value)?null:active.value==='repair'&&customersVisible.value?'customers':active.value,
 request,base:localStorage.getItem('after_sales_api_base')||'',
 realtime:['repair','billing','offline'].includes(active.value)&&!customersVisible.value,
 interval:active.value==='statistics'?15000:['knowledge-library','job-guides'].includes(active.value)?60000:30000,
 onSync:sync=>{window.serviceOrderSync?.dispose();window.serviceOrderSync=sync},
 dirty:()=>{const key={'job-guides':'guides','knowledge-library':'knowledge',memos:'memos'}[active.value];return key&&modules[key]?.isDirty?.()},
 refresh:revision=>{
  if(active.value==='offline')return window.refreshOfflineOrders?.();
  if(active.value==='repair'&&customersVisible.value)return customerDirectory.load?.();
  const key={'job-guides':'guides','knowledge-library':'knowledge',memos:'memos'}[active.value];
  return key?(modules[key]?.refresh?modules[key].refresh():modules[key]?.load?.()):window.serviceBusiness.refreshOrders(true,revision);
 }}))
watch(active,()=>{if(active.value==='returns')window.serviceOrderSync?.stop()})
function unload(event){if(Object.values(modules).some(x=>x.isDirty?.())){event.preventDefault();event.returnValue=''}}
onMounted(()=>window.addEventListener('beforeunload',unload))
onBeforeUnmount(()=>window.removeEventListener('beforeunload',unload))
onBeforeUnmount(()=>{releaseAttachments?.();disposeOffline?.();window.ServiceDateFilter?.dispose();disposePage?.();disposeDetails?.();window.serviceOrderSync?.dispose();window.ServiceSavedFilters?.dispose();disposeOrders?.()})
</script>
<template>
<OrderFlag ref="flagDialog" :business="businessApi"/>
<div class="shell"><aside><div class="brand"><span class="logo">客</span><b>客服工作台<span class="small">企业协同平台</span></b></div>
<nav><template v-for="key in menu" :key="key"><button :class="{on:key===active}" :aria-current="key===active?'page':undefined"
 :data-job-guide="key==='job-guides'?'':undefined" :data-service-knowledge="key==='knowledge-library'?'':undefined" :data-memos="key==='memos'?'':undefined" :aria-expanded="key==='contracts'?contractExpanded:undefined" @click="key==='contracts'?(contractExpanded=!contractExpanded):navigate(key)"><NavIcon :name="key"/>{{labels[key]}}<span v-if="key==='contracts'" class="contract-toggle" aria-hidden="true"></span></button>
 <div v-if="key==='contracts'&&contractExpanded" class="contract-subnav"><button v-for="(label,id) in contractPages" :key="id" :class="{on:active==='contracts'&&(route.query.contractPage||'dashboard')===id}" @click="openContract(id)"><NavIcon :name="id"/>{{label}}</button></div></template></nav>
<div v-if="ready" class="update-log-entry"><ReleaseNotes :context="reader" :bridge="notes"/></div>
<div ref="accountHost" class="user"><span class="account-avatar">客</span><div><b>{{user?.name}}</b><span class="small">客服业务组</span></div><button class="link" @click="logout">退出</button></div>
<PasswordDialog v-if="ready&&accountHost" :host="accountHost" :request="request" :on-changed="endSession"/>
</aside>
<main v-show="!shared"><header><div><h1>售后工单</h1><p></p></div><div class="service-order-actions"><button type="button" id="serviceExportRepairs" class="service-order-outline" @click="exportRepairs($event.currentTarget)">导出维修单</button><button type="button" class="primary" :disabled="!ready" @click="invoke('openForm')">＋ 新建售后单</button></div></header><section class="stats" id="stats"></section><section class="panel"><div class="repair-customer-tabs"><button type="button" data-repair-tab="orders" :class="{on:!customersVisible}" @click="switchCustomerTab(false)">维修订单</button><button type="button" data-repair-tab="customers" @click="switchCustomerTab(true)">客户档案</button></div><div class="toolbar cloud-toolbar"><input class="search" id="search" v-model="repairFilters.q" placeholder="搜索单号、产品、客户来源、客户ID、客服/寄回信息" @input="invoke('render')"><div class="filter-group"><select id="ownerFilter" v-model="repairFilters.owner" @change="invoke('render')" class="filter-select"><option value="mine">我的订单</option><option value="all">全部客服订单</option></select><select id="dateFilter" v-model="repairFilters.range" @change="invoke('render')" class="filter-select"><option value="7">最近7天</option><option value="30">最近一个月</option><option value="90">最近3个月</option><option value="month">指定月份</option></select><input id="monthFilter" v-model="repairFilters.month" @change="invoke('render')" type="month" aria-label="指定订单创建月份" :hidden="repairFilters.range!=='month'"><select id="unitFilter" v-model="repairFilters.unit" @change="invoke('render')" class="filter-select"><option value="all">全部维修单位</option><option v-for="unit in catalogView.filterUnits" :key="unit.value" :value="unit.value">{{unit.label}}</option></select><select id="flagFilter" v-model="repairFilters.flag" @change="invoke('render')" class="filter-select" aria-label="订单标记筛选"><option value="all">全部标记</option><option value="none">未标记</option><option value="red">红旗</option><option value="yellow">黄旗</option><option value="green">绿旗</option><option value="purple">紫旗</option></select><span id="count" class="filter-count"></span></div><div class="repair-preset-line"><span role="status" class="sync-status">{{syncLabel}}</span></div></div><table data-vue-rows><thead><tr><th aria-sort="none"><button type="button" class="order-time-sort" id="repairTimeSort">建单时间 ↑↓</button></th><th>快递单号</th><th>收件人信息</th><th>产品与问题</th><th class="platform-nowrap-cell">成本/收客户</th><th>负责人</th><th>沟通信息</th><th>内部备注</th><th>维修单位</th><th>状态</th><th>操作</th></tr></thead><tbody id="rows"><RepairRows v-if="repairList" :model="{state:repairList}"/></tbody></table><div class="empty" id="empty" hidden>没有找到符合条件的售后单</div></section><section id="repairCustomers" class="panel" :hidden="!customersVisible"><RepairCustomers :client="client" :bridge="customerDirectory" :switch-tab="switchCustomerTab" :open-order="openCustomerOrder"/></section><BillingPanel :billing="billingList" :statistics="statisticsList"/><OfflinePage ref="offlineView"/></main>
<main v-if="ready&&active==='job-guides'" class="job-guide-main"><section data-guide-vue><Guides :client="client" role="service" :user-id="()=>user?.id" :route="guideRoute" :bridge="modules.guides"/></section></main>
<main v-if="ready&&active==='knowledge-library'" class="service-knowledge-host research-workspace"><h1>知识库</h1><Knowledge :client="client" role="service" :bridge="modules.knowledge"/></main>
<main v-if="ready&&active==='contracts'" class="service-contract-host"><ContractWorkspace :session="user" :on-logout="endSession"/></main>
<main v-if="ready&&active==='memos'" class="memo-main" :class="{'memo-editing':memoEditing}"><section data-memo-vue><Memos :client="client" :editing="on=>memoEditing=on" :bridge="modules.memos"/></section></main>
</div>
<p v-if="loadError" role="alert">{{loadError}}</p>
<OrderDialogs :invoke="invoke"/>
<OrderForm :user="user" :invoke="invoke"/>
</template>

<style scoped>
.service-contract-host{min-width:0;padding:0!important}
.contract-subnav button{padding-left:30px;font-size:13px;height:40px}
.shell nav button[aria-expanded]{position:relative;padding-right:32px!important}
.contract-toggle{position:absolute;right:11px;top:50%;width:12px;height:12px;display:grid;place-items:center;transform:translateY(-50%);pointer-events:none}
.contract-toggle::before{content:"";box-sizing:border-box;width:7px;height:7px;border-right:1.5px solid currentColor;border-bottom:1.5px solid currentColor;transform:translateY(-1.5px) rotate(45deg)}
[aria-expanded="true"]>.contract-toggle::before{transform:translateY(1.5px) rotate(225deg)}

.service-order-actions{display:flex;align-items:center;justify-content:flex-end;gap:10px;margin-left:auto;flex-wrap:wrap}
.service-order-actions>button{box-sizing:border-box;height:46px;padding:0 18px;border-radius:10px;font-family:inherit;font-size:14px;font-weight:600;line-height:1.4;white-space:nowrap;cursor:pointer}
.service-order-actions>button.service-order-outline{border:1px solid #d5e0f2;background:#fff;color:#53627c}
.service-order-actions>button.service-order-outline:hover{background:#f3f7ff;border-color:#a9c4ef;color:#1769e0}
.service-order-actions>button:disabled{opacity:.55;cursor:default}

/* Keep search, filters and their actions together; saved plans stay below. */
:deep(.toolbar.cloud-toolbar){display:flex;flex-wrap:wrap;justify-content:flex-start;align-items:center;gap:8px}
:deep(.toolbar.cloud-toolbar>.search){width:240px;max-width:100%;flex:0 1 240px;min-width:180px;box-sizing:border-box}
:deep(.toolbar.cloud-toolbar>.filter-group){display:contents}
:deep(.toolbar.cloud-toolbar>.filter-group::before){display:none}
:deep(.toolbar.cloud-toolbar .filter-select){min-width:110px;max-width:155px}
:deep(.toolbar.cloud-toolbar>.repair-preset-line){flex-basis:100%}
@media(max-width:760px){
 :deep(.toolbar.cloud-toolbar>.search){flex-basis:100%;width:100%}
 :deep(.toolbar.cloud-toolbar .filter-select){flex:1 1 130px;max-width:100%}
}
</style>
