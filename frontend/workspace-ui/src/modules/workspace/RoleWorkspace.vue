<script setup>
import NavIcon from "../../components/NavIcon.vue"
import {useModuleRefresh} from '../../core/module-refresh.js'
import {recordConfigs} from '../records/config.js'
import {computed,ref,shallowRef,nextTick,watch,onMounted,onBeforeUnmount} from 'vue'
import {useRoute,useRouter,onBeforeRouteUpdate} from 'vue-router'
import PasswordDialog from '../login/PasswordDialog.vue'
import ReleaseNotes from '../shared/ReleaseNotes.vue'
import PaymentDesk from '../payments/Desk.vue'
import OrderControls from '../orders/OrderControls.vue'
import FinanceOrders from '../orders/FinanceOrders.vue'
import Tasks from '../finance/Tasks.vue'
import PurchaseWeekly from '../purchase/Weekly.vue'
import Guides from '../shared/Guides.vue'
import Memos from '../shared/Memos.vue'
import Knowledge from '../shared/Knowledge.vue'
import Weekly from '../finance/Weekly.vue'
import Records from '../records/Records.vue'
import Projects from '../research/Projects.vue'
import {useWorkspaceSession} from '../../core/workspace-session.js'

const props=defineProps(['role','startPaymentDesk'])
const tax=props.role==='tax', financial=['finance','purchase','cashier'].includes(props.role)
const prefix={research:'研发',tax:'财税',finance:'财务',purchase:'采购',cashier:'出纳'}[props.role]
const icon={research:'研',tax:'税',finance:'财',purchase:'采',cashier:'出'}[props.role]
const accountLabel=props.role==='finance'?'财务人员':prefix+'人员'
const orderControls=shallowRef(null)
const paymentDesk=shallowRef(null),orderHost=ref(null),financeAccess=ref(null)
const controls=computed(()=>tax?orderControls.value:paymentDesk.value)
const financeKeys=['payments','units','repair_orders','return_orders','offline_orders','tasks','weekly']
const purchaseKeys=['payments','issues','changes','supplier_changes','purchase_weekly']
const route=useRoute(),router=useRouter()
const {user,logout,request,client,sessionError}=useWorkspaceSession(props.role,props.role+'_workspace_session',prefix+'人员')
const mobileMenu=ref(false)
const accountHost=ref(null), memoEditing=ref(false), error=ref('')
const labels={payments:props.role==='purchase'?'付款申请':'付款管理',units:props.role==='purchase'?'付款申请':'单位管理',repair_orders:'维修订单',return_orders:'退货订单',offline_orders:'线下订单',tasks:'工作事项清单',issues:'物料问题记录',changes:'采购变动记录',supplier_changes:'供应商变动记录',purchase_weekly:'采购工作周报',production:'生产问题记录与改进',projects:'项目进度管控',weekly:'工作周报与计划','job-guides':'岗位工作指引','knowledge-library':'知识库',memos:'备忘录'}
const shared=['job-guides','knowledge-library','memos']
const productionConfig=recordConfigs.production
const menu=computed(()=>{
 if(!user.value)return []
 const hasGuides=user.value.jobGuideEnabled
 if(financial){
   const own=props.role==='finance'?financeKeys.filter(k=>(financeAccess.value??user.value.financeModules??financeKeys.filter(k=>k!=='offline_orders')).includes(k)):props.role==='cashier'?['payments']:purchaseKeys
   return [...own,...(user.value.knowledgeEnabled?['knowledge-library']:[]),...(hasGuides?['job-guides']:[]),'memos']
 }
 const modules=user.value.researchModules||[]
 const ordered=tax?[...(user.value.taxModules??['repair_orders','offline_orders']).filter(k=>['repair_orders','offline_orders'].includes(k)),'job-guides','knowledge-library','weekly','memos']:['production','projects','knowledge-library','job-guides','memos']
 return ordered.filter(k=>k==='job-guides'?user.value.jobGuideEnabled:k==='knowledge-library'?user.value.knowledgeEnabled:k==='memos'||tax||modules.includes(k))
})
const bridges=new Map(), notes={}
const bridge=computed(()=>{const key=active.value;if(!bridges.has(key))bridges.set(key,{});return bridges.get(key)})
const reader={user:()=>user.value, request}
const releaseTaxAttachments=tax?window.AttachmentFiles.useRequest(request):null
if(tax)window.OrderVideos.configure({token:()=>user.value?.token||''})
onBeforeUnmount(()=>releaseTaxAttachments?.())
function activeFor(url){
 const requested=url.query.module || url.hash.slice(1)
 if(financial&&!url.query.module&&['suppliers','companies','units'].includes(requested)&&(menu.value.includes('units')||props.role==='purchase'))return 'units'
 if(!tax && requested==='knowledge'&&menu.value.includes('knowledge-library'))return 'knowledge-library'
 if(menu.value.includes(requested))return requested
 return !requested&&props.role==='finance'&&!menu.value.some(k=>financeKeys.includes(k))?'':menu.value[0]||''
}
const active=computed(()=>activeFor(route))
const kind=url=>['processes','contacts'].includes(url.query.guide)?url.query.guide:'duties'
function navigate(key){
 if(key===active.value)mobileMenu.value=false
 const query=Object.fromEntries(new URL(location.href).searchParams)
 delete query.guide;delete query.guideScope;delete query.module
 if(shared.includes(key))query.module=key
 if(key==='job-guides')query.guide='duties'
 return router.push({path:route.path,query,hash:shared.includes(key)?route.hash:key==='units'?'#suppliers':'#'+key})
}
function setUnitTab(tab){router.replace({path:route.path,query:route.query,hash:'#'+tab})}
function setFinanceAccess(list){if(JSON.stringify(list)!==JSON.stringify(financeAccess.value))financeAccess.value=list}
watch(()=>user.value?.financeModules,list=>{
 if(props.role==='finance' && Array.isArray(list))setFinanceAccess(list)
})
function paymentReady(controller){paymentDesk.value=controller}
function routeGuide({kind}){
 return router.replace({path:route.path,query:{...route.query,module:'job-guides',guide:kind},hash:route.hash})
}
async function leave(){
 if(active.value==='memos'){
   try{await bridge.value.flush?.();return true}catch(e){bridge.value.message?.(e.message,true);return false}
 }
 return bridge.value.beforeLeave?.()??true
}
onBeforeRouteUpdate(async(to,from)=>activeFor(to)===activeFor(from)||await leave())
async function exitWorkspace(){if(await leave())logout()}
function unload(event){if(bridge.value.isDirty?.()){event.preventDefault();event.returnValue=''}}
watch([()=>user.value?.token,active,()=>route.query.guide,paymentDesk,orderHost],async()=>{
 if(!user.value){financeAccess.value=null;return}
 const next=active.value
 error.value='';memoEditing.value=false
 await nextTick()
 if(next!==active.value)return
 if(tax && !route.query.module && !route.hash && next==='job-guides'){await routeGuide({kind:'duties'});return}
 if(next==='job-guides')await bridge.value.load?.({kind:kind(route),scope:props.role})
 else if(next)await bridge.value.load?.()
},{flush:'post'})
watch(()=>user.value?.jobGuideEdit,async(granted,previous)=>{
 if(previous!==undefined && granted!==previous && active.value==='job-guides'){
   await nextTick()
   await bridge.value.load?.({kind:kind(route),scope:props.role})
 }
})
useModuleRefresh(()=>({token:user.value?.token,scope:['payments','units'].includes(active.value)?null:active.value,
 request,realtime:['repair_orders','return_orders','offline_orders'].includes(active.value),
 interval:['weekly','purchase_weekly','knowledge-library','job-guides'].includes(active.value)?60000:30000,
 dirty:()=>bridge.value.isDirty?.()||bridge.value.editing?.(),
 refresh:()=>bridge.value.refresh?bridge.value.refresh():bridge.value.load?bridge.value.load():false}))
async function passwordChanged(){logout();await nextTick();if(financial){const status=document.getElementById('loginError');if(status)status.textContent='密码已修改，请重新登录'}}
watch(active,()=>{mobileMenu.value=false})
function closeMobileMenu(){mobileMenu.value=false}
function collapse(){document.body.classList.toggle('collapsed')}
watch(active,key=>{if(props.role==='purchase')document.body.classList.toggle('purchase-weekly-view',key==='purchase_weekly')})
onMounted(()=>{if(!financial)document.body.classList.add('research-workspace');window.addEventListener('beforeunload',unload);window.addEventListener('platform-dismiss-popover',closeMobileMenu)})
onBeforeUnmount(()=>{window.removeEventListener('beforeunload',unload);window.removeEventListener('platform-dismiss-popover',closeMobileMenu)})
</script>
<template>

  <p v-if="!user && sessionError" role="alert">{{sessionError}}</p>
  <div v-if="user" id="workspace" class="role-workspace" :data-mobile-navigation="mobileMenu?'open':'closed'">
    <header class="role-mobile-header"><strong>{{prefix}}工作台</strong><button type="button" aria-controls="roleNavigation" :aria-expanded="mobileMenu" @click="mobileMenu=!mobileMenu">{{mobileMenu?'收起栏目':'展开栏目'}}</button></header>
    <button v-if="mobileMenu" class="role-mobile-backdrop" aria-label="关闭栏目" @click="mobileMenu=false"/>
    <aside id="roleNavigation">
    <div id="brand"><span class="payment-brand-mark">{{icon}}</span><div class="payment-brand-copy"><b>{{prefix}}工作台</b><small>企业协同平台</small></div></div>
    <nav id="nav"><button v-for="key in menu" :key="key" :class="{active:key===active||(role==='purchase'&&key==='payments'&&active==='units')}" :aria-current="key===active?'page':undefined"
      :data-section="shared.includes(key)?undefined:key" :data-job-guide="key==='job-guides'?'':undefined" :data-memos="key==='memos'?'':undefined"
      :data-service-knowledge="key==='knowledge-library'?'':undefined" @click="navigate(key)"><NavIcon :name="key"/>{{labels[key]}}</button></nav>
    <div class="update-log-entry"><ReleaseNotes :context="reader" :bridge="notes"/></div>
    <footer id="accountFooter" ref="accountHost" class="payment-account"><div class="payment-account-row"><span class="payment-avatar">{{icon}}</span><div class="payment-account-name"><b id="user">{{user.name}}</b><small>{{accountLabel}}</small></div><button id="logout" @click="exitWorkspace">退出</button></div></footer>
    <PasswordDialog v-if="accountHost" :host="accountHost" :request="request" :on-changed="passwordChanged"/>
  </aside>
  <OrderControls v-if="tax" @ready="orderControls=$event"/>
  <main :class="{'job-guide-main':active==='job-guides','memo-main':active==='memos','memo-editing':active==='memos'&&memoEditing,'service-knowledge-host research-workspace':active==='knowledge-library'}">
    <div class="top"><button id="collapse" @click="collapse">收起/展开栏目</button></div>
    <template v-if="financial"><div v-show="!shared.includes(active)" class="title"><h1 id="heading">{{labels[active]||'暂无已分配模块'}}</h1></div><p v-show="!shared.includes(active)" id="error" class="error"></p></template>
    <div v-if="role==='purchase'" id="purchasePaymentTabs" class="record-module-tabs" v-show="['payments','units'].includes(active)">
      <button v-for="(label,key) in {payments:'付款申请',units:'供应商管理'}" :key="key" :data-payment-tab="key" :class="{active:key===active}" @click="navigate(key)">{{label}}</button>
    </div>
    <div v-if="financial" v-show="['payments','units'].includes(active)"><PaymentDesk :start="startPaymentDesk" :user="user" :role="role" :section="active" :unit-tab="role==='finance'&&route.hash==='#companies'?'companies':'suppliers'"
      :route-unit="setUnitTab" :expired="logout" :permissions="setFinanceAccess" @ready="paymentReady"/></div>
    <template v-if="active==='job-guides'"><section data-guide-vue><Guides :client="client" :bridge="bridge" :role="role" :route="routeGuide" :user-id="()=>user.id"/></section></template>
    <template v-else-if="active==='memos'"><section data-memo-vue><Memos :client="client" :bridge="bridge" :editing="on=>memoEditing=on"/></section></template>
    <template v-else-if="active==='knowledge-library'"><h1>知识库</h1><Knowledge :client="client" :bridge="bridge" :role="role"/></template>
    <template v-else><div v-if="!financial" class="title"><h1 id="heading">{{labels[active]||'暂无已分配模块'}}</h1></div><p v-if="!financial" id="error" class="error">{{error}}</p>
      <section v-if="active==='weekly'" :id="financial?'weeklySection':'weekly'"><Weekly :client="client" :bridge="bridge"/></section>
      <section v-if="active==='tasks'" id="taskSection"><Tasks :client="client" :bridge="bridge"/></section>
      <section v-if="['repair_orders','return_orders','offline_orders'].includes(active)" :key="active" ref="orderHost" :id="active+'Section'" class="finance-orders"><FinanceOrders v-if="controls&&orderHost" :client="client" :bridge="bridge" :kind="active" :account="()=>user?.account||''" :preset-range="controls.presetRange" :modal="controls.modal" :input="controls.input" :role="role" :host="orderHost"/></section>
      <section v-if="['issues','changes','supplier_changes'].includes(active)" :id="active+'Section'" :key="active" class="record-table purchase-records"><Records :client="client" :bridge="bridge" :config="recordConfigs[active]"/></section>
      <section v-if="active==='purchase_weekly'" id="purchase_weeklySection"><PurchaseWeekly :client="client" :bridge="bridge"/></section>
      <section v-if="active==='projects'" id="projects"><Projects :client="client" :bridge="bridge"/></section>
      <section v-if="active==='production'" id="production" class="record-table purchase-records"><Records :client="client" :bridge="bridge" :config="productionConfig"/></section>
    </template>
  </main></div>
</template>

<style scoped>
.role-mobile-header,.role-mobile-backdrop{display:none}
@media(max-width:800px){
 #workspace.role-workspace{display:block;min-width:0;width:100%}
 .role-mobile-header{display:flex;align-items:center;justify-content:space-between;height:52px;box-sizing:border-box;padding:8px 14px;background:#fff;border-bottom:1px solid #e2e8f0;position:sticky;top:0;z-index:46}
 .role-mobile-header strong{font-size:16px;color:#172033}
 .role-mobile-header button{min-height:36px;padding:6px 12px;font-size:14px}
 #workspace.role-workspace>aside{display:none!important}
 #workspace.role-workspace[data-mobile-navigation="open"]>aside{display:flex!important;flex-direction:column;position:fixed!important;top:52px!important;bottom:0!important;left:0!important;width:min(280px,85vw)!important;height:calc(100dvh - 52px)!important;box-sizing:border-box;padding:20px!important;overflow-y:auto;z-index:48;background:white;box-shadow:4px 0 16px #17203320}
 #workspace.role-workspace>main{margin-left:0!important;width:100%!important;max-width:none!important;padding:14px!important;min-width:0;box-sizing:border-box}
 #workspace.role-workspace>main>.top{display:none!important}
 #workspace.role-workspace #nav{display:flex!important;flex-direction:column;gap:6px;margin:20px 0!important}
 #workspace.role-workspace #nav button{display:block;width:100%;min-height:42px;padding:10px 14px;text-align:left;white-space:normal;font-size:15px}
 #workspace.role-workspace #brand{justify-content:flex-start}
 #workspace.role-workspace .payment-brand-copy{display:block!important}
 #workspace.role-workspace .update-log-entry{margin-top:auto}
 #workspace.role-workspace .payment-account-row{flex-wrap:nowrap;justify-content:flex-start}
 #workspace.role-workspace .payment-account-name{flex:1;text-align:left}
 #workspace.role-workspace .payment-account>.account-password-button{margin-left:43px;width:auto;text-align:left}
 .role-mobile-backdrop{display:block;position:fixed;inset:52px 0 0;width:100%;height:calc(100dvh - 52px);border:0;border-radius:0;background:#17203366;z-index:47}
}
</style>
