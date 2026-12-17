<script setup>
import NavIcon from "../../components/NavIcon.vue"
import RepairList from './RepairList.vue'
import Intake from './Intake.vue'
import Detail from './Detail.vue'
import Correction from './Correction.vue'
import {reactive,shallowReactive} from 'vue'
const filters=reactive({query:'',status:'active',period:'all',month:window.BeijingTime.date().slice(0,7)})
const view=shallowReactive({list:null,sheet:null,listError:'',count:'',filters,timeColumns:{createdAt:true,supplierReceivedAt:true},timeColumnsBusy:false})
import {recordConfigs} from '../records/config.js'
import * as ReturnOrdersUI from '../orders/returns.js'
import {useModuleRefresh} from '../../core/module-refresh.js'
import {orderSync} from '../../core/order-sync.js'
import {ref,shallowRef,computed,watch,onMounted,nextTick,onBeforeUnmount} from 'vue'
import {useRoute,useRouter,onBeforeRouteUpdate} from 'vue-router'
import {startRepairDesk} from './desk-controller.js'
import PasswordDialog from '../login/PasswordDialog.vue'
import Guides from '../shared/Guides.vue'
import Knowledge from '../shared/Knowledge.vue'
import Records from '../records/Records.vue'
import {createClient} from '../../core/client.js'

const router=useRouter(),route=useRoute(), user=shallowRef(null), returnHost=ref(null), accountHost=ref(null), ready=ref(false),loadError=ref('')
const request=(...args)=>window.repairBusiness.api(...args)
const client=createClient((path,options)=>request(path,{...options,...(options.body?{body:JSON.stringify(options.body)}:{})}))
const modules={production:{},knowledge:{},guides:{}},productionConfig=recordConfigs.production
const rights=computed(()=>user.value?.repairModules||['repair','returns','history'])
const canRepair=computed(()=>rights.value.includes('repair'))
const entries=computed(()=>{
  if(!user.value)return []
  const keys=[['work','workNav','维修工作台','repair'],['returns','returnNav','退货订单管理','returns'],['history','historyNav','历史订单','history'],['production','productionNav','生产问题记录与改进','production']]
  const nav=keys.filter(e=>rights.value.includes(e[3]))
  if(user.value.role==='repair'&&rights.value.includes('knowledge'))nav.push(['knowledge-library',undefined,'知识库'])
  if(user.value.jobGuideEnabled&&user.value.role==='repair')nav.push(['job-guides',undefined,'岗位工作指引'])
  return nav.map(([key,id,label])=>({key,id,label}))
})
function chosen(url){const requested=url.query.module||url.hash.slice(1)||'work';return entries.value.some(x=>x.key===requested)?requested:entries.value.find(x=>!['job-guides','knowledge-library'].includes(x.key))?.key||''}
const active=computed(()=>chosen(route)), returnsActive=computed(()=>active.value==='returns'||active.value==='history'&&!canRepair.value)
const guideKind=()=>['contacts','processes'].includes(route.query.guide)?route.query.guide:'duties'
function guideRoute({kind}){router.replace({path:route.path,query:{...route.query,module:'job-guides',guide:kind},hash:route.hash})}
function navigate(key){
 const q={...route.query};delete q.module;delete q.guide;delete q.guideScope
 if(key==='job-guides'||key==='knowledge-library')q.module=key
 if(key==='job-guides')q.guide='duties'
 return router.push({path:route.path,query:q,hash:q.module?route.hash:'#'+key})
}
function guard(){return active.value==='production'?modules.production.beforeLeave?.()!==false:active.value==='job-guides'?modules.guides.beforeLeave?.()!==false:active.value==='knowledge-library'?modules.knowledge.beforeLeave?.()!==false:true}
onBeforeRouteUpdate((to,from)=>chosen(to)===chosen(from)||guard())
function publish(next){
 const previous=user.value
 if(previous?.token!==next?.token||previous?.name!==next?.name||JSON.stringify([previous?.repairModules,previous?.jobGuideEnabled,previous?.jobGuideEdit])!==JSON.stringify([next?.repairModules,next?.jobGuideEnabled,next?.jobGuideEdit]))user.value=next
}
const syncLabel=ref('')
let repairDesk,returns
onMounted(async()=>{
 window.OrderSync=orderSync
 window.mobileOrderSync={start(){},stop(){},dispose(){},acknowledge(){}}
  window.RepairNavigation={publish}
  try{
    repairDesk=startRepairDesk(view)
    returns=ReturnOrdersUI.mount({host:returnHost.value,service:false,base:window.repairBusiness.base,user:()=>user.value,readOnly:()=>active.value==='history'})
    ready.value=true
  }catch(e){loadError.value=e.message}
})
watch([ready,active,()=>user.value?.token,returnsActive,()=>route.query.guide],async(_,before)=>{
 if(!ready.value)return
 await nextTick()
 if(before&&before[1]!==active.value)window.repairBusiness.closeSheet()
 if(!user.value){returns.reset();return}
 const target=active.value
 if(target && !route.query.module && route.hash!=='#'+target){
   await router.replace({path:route.path,query:route.query,hash:'#'+target})
 }
 if(returnsActive.value){returnHost.value.querySelector('h2').textContent=active.value==='history'?'历史订单 · 退货单':'退货订单管理';returns.show({history:active.value==='history'})}
 else{
   returns.hide()
   if(active.value==='work'||active.value==='history')window.repairBusiness.work(active.value==='history')
   if(active.value==='production')await modules.production.load?.()
   if(active.value==='job-guides')await modules.guides.load?.({kind:guideKind(),scope:'repair'})
   if(active.value==='knowledge-library')await modules.knowledge.load?.()
 }
},{flush:'post'})
useModuleRefresh(()=>({token:ready.value?user.value?.token:null,
 scope:returnsActive.value?null:['work','history'].includes(active.value)?'repair':active.value,
 request,base:localStorage.getItem('after_sales_api_base')||'',realtime:['work','history'].includes(active.value),
 interval:['knowledge-library','job-guides'].includes(active.value)?60000:30000,
 onSync:sync=>{window.mobileOrderSync?.dispose();window.mobileOrderSync=sync},
 dirty:()=>{const b=modules[{'job-guides':'guides','knowledge-library':'knowledge'}[active.value]||active.value];return b?.isDirty?.()},
 refresh:()=>['work','history'].includes(active.value)?window.repairBusiness.refreshOrders(true):modules[{'job-guides':'guides','knowledge-library':'knowledge'}[active.value]||active.value]?.refresh?.()}))
watch(returnsActive,value=>{if(value)window.mobileOrderSync?.stop()})
function passwordChanged(){window.repairBusiness.logout()}
function logout(event){if(!guard()){event.stopImmediatePropagation();return}window.repairBusiness.logout()}
onBeforeUnmount(()=>{returns?.dispose();repairDesk?.dispose()})
onBeforeUnmount(()=>window.mobileOrderSync?.dispose())
</script>
<template>

  <p v-if="!user && loadError" role="alert">{{loadError}}</p>
<section id="appView" :hidden="!user">
<aside class="workspace-sidebar"><div class="workspace-brand"><span>修</span><div>维修工作台<small>企业协同平台</small></div></div><div class="nav-caption">业务管理</div><nav class="workspace-nav" aria-label="维修导航">
  <button v-for="entry in entries" :key="entry.key" :id="entry.id" :data-job-guide="entry.key==='job-guides'?'':undefined" :data-service-knowledge="entry.key==='knowledge-library'?'':undefined" :class="{active:active===entry.key}" :aria-current="active===entry.key?'page':undefined" @click="navigate(entry.key)"><svg v-if="entry.id" viewBox="0 0 24 24" aria-hidden="true"><template v-if="entry.key==='work'"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></template><template v-else-if="entry.key==='history'"><circle cx="12" cy="12" r="9"/><path d="M12 7v6l4 2"/></template><path v-else-if="entry.key==='returns'" d="M4 10V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7M9 3v5h6V3M3 16h10m-6-4-4 4 4 4"/><path v-else d="M5 3h10l4 4v14H5zM9 11h6M9 15h6M9 7h3"/></svg><NavIcon :name="entry.key"/>{{entry.label}}</button>
</nav><div ref="accountHost" class="workspace-account"><span class="account-avatar">修</span><div><b id="userName"></b><small id="unitName">维修单位</small></div><button id="logoutBtn" @click="logout" aria-label="退出登录" title="退出登录">退出</button></div><PasswordDialog v-if="accountHost" :host="accountHost" :request="request" :on-changed="passwordChanged"/></aside>
<main v-show="active==='work'||(active==='history'&&canRepair)" class="workspace-main"><header class="workspace-header"><div><div class="eyebrow">AFTER-SALES SERVICE</div><h1 id="workspaceTitle">{{active==='history'?'历史订单':'维修工作台'}}</h1><p>集中处理售后订单，及时响应客服协作</p></div><div class="workspace-actions"><button id="exportRepairBtn" @click="repairDesk?.exportRepairs($event.currentTarget)" class="outline" title="导出当前筛选的全部维修订单，不限当前页，不含图片视频">导出维修单</button><button id="newBtn" @click="repairDesk?.newOrder()"><span aria-hidden="true">＋</span> 手工登记</button></div></header>
<div class="stats" id="stats" aria-label="订单状态统计"></div>
<section class="orders-panel"><div class="panel-title"><div><h2 id="ordersHeading" tabindex="-1">售后订单</h2><span id="orderCount" class="muted">{{view.count}}</span></div><div id="syncStatusHost"><span role="status" class="sync-status">{{syncLabel}}</span></div></div>
<div class="filterbar"><div class="toolbar"><input id="search" v-model="filters.query" @input="repairDesk?.render()" aria-label="搜索订单" placeholder="搜索快递单号、产品/归属客服"><button id="refreshBtn" @click="repairDesk?.render()">查询</button></div><label>订单状态<select id="historyFilter" v-model="filters.status" @change="repairDesk?.changeStatus()"><option value="active">处理中记录</option><option value="pre">待收件</option><option value="inspection">待检测</option><option value="repair">维修中</option><option value="shipping">待发货</option><option value="waiting">待客服处理</option><option value="done">已完结</option><option value="all">全部可见记录</option></select></label><label>建单时间<select id="dateFilter" v-model="filters.period" @change="repairDesk?.render()"><option value="all" selected>全部时间</option><option value="7">最近7天</option><option value="30">最近一个月</option><option value="90">最近3个月</option><option value="month">指定月份</option></select><input type="month" id="repairMonthFilter" v-model="filters.month" @change="repairDesk?.render()" aria-label="维修建单月份" :hidden="filters.period!=='month'"></label><details id="repairTimeChoices" @change="repairDesk?.changeTimeColumn($event)" class="repair-time-choices"><summary>显示字段</summary><div><label><input type="checkbox" data-time-column="createdAt" :checked="view.timeColumns.createdAt" :disabled="view.timeColumnsBusy">建单时间</label><label><input type="checkbox" data-time-column="supplierReceivedAt" :checked="view.timeColumns.supplierReceivedAt" :disabled="view.timeColumnsBusy">收货时间</label></div></details></div>
<div id="orders" class="orders" @click="repairDesk?.listClick($event)"><div v-if="view.listError" class="empty">{{view.listError}}</div><RepairList v-else-if="view.list" :model="{state:view.list}"/></div><footer class="list-footer"><span>加急订单优先显示 · 时间均为北京时间</span><span id="scopeHint">仅显示所属维修单位订单</span></footer></section></main>
  <main ref="returnHost" class="workspace-main" :hidden="!returnsActive"></main>
  <main v-if="active==='production'" class="workspace-main"><h1>生产问题记录与改进</h1><section class="record-table purchase-records"><Records :client="client" :bridge="modules.production" :config="productionConfig"/></section></main>
  <main v-if="active==='knowledge-library'" class="workspace-main service-knowledge-host research-workspace"><h1>知识库</h1><Knowledge role="repair" :client="client" :bridge="modules.knowledge"/></main>
  <main v-if="active==='job-guides'" class="workspace-main job-guide-main"><section data-guide-vue><Guides role="repair" :client="client" :bridge="modules.guides" :user-id="()=>user.id" :route="guideRoute"/></section></main>
  <main v-if="!active" class="workspace-main"><div class="empty">管理员尚未分配可用模块，请联系管理员。</div></main>
</section>
<div id="sheet" class="mask" hidden><section class="sheet" role="dialog" aria-modal="true" aria-label="维修订单详情" tabindex="-1"><button type="button" class="close" id="closeBtn" @click.prevent.stop="repairDesk?.closeSheet()" aria-label="关闭详情">×</button><div id="sheetBody" @input="repairDesk?.markDraft($event)" @change="repairDesk?.markDraft($event)" @click="repairDesk?.sheetClick($event)"><template v-if="view.sheet">
<p v-if="view.sheet.conflict" class="sync-notice" role="status">这张维修单已有更新。请保留当前填写的内容，重新打开订单核对后再提交。</p>
<Intake v-if="view.sheet.kind==='intake'" :key="view.sheet.version" v-bind="view.sheet.props"/>
<Detail v-else-if="view.sheet.kind==='detail'" :key="view.sheet.version" v-bind="view.sheet.props"/>
<Correction v-else-if="view.sheet.kind==='correction'" :key="view.sheet.version" v-bind="view.sheet.props"/>
<p v-else :role="view.sheet.kind==='error'?'alert':'status'">{{view.sheet.message}}</p>
</template></div></section></div></template>
