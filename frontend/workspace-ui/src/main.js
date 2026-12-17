import {startPlatform} from './platform/install.js'
import Projects from './modules/research/Projects.vue'
import PurchaseWeekly from './modules/purchase/Weekly.vue'
import Memos from './modules/shared/Memos.vue'
import Guides from './modules/shared/Guides.vue'
import Knowledge from './modules/shared/Knowledge.vue'
import {createApp, h} from 'vue'
import {createRouter, createMemoryHistory, RouterView} from 'vue-router'
import Weekly from './modules/finance/Weekly.vue'
import Records from './modules/records/Records.vue'
import Tasks from './modules/finance/Tasks.vue'
import {createClient} from './core/client.js'
import './style.css'
// Standalone component mounts use memory history; the role workspace owns
// public URLs, so embedded modules never compete with its router.
import BossOrders from './modules/orders/BossOrders.vue'
import FinanceOrders from './modules/orders/FinanceOrders.vue'

// Each role still has its public URL. Keep the active workspace in control of
// the mount if a user switches pages while a module is loading.
function routedModule(path, component, classNames = []) {
  return async ({host, api, isCurrent = () => true, ...options}) => {
    const bridge = {}
    const props = {...options, bridge, client: createClient(api)}
    if (component === FinanceOrders) props.host = host
    const router = createRouter({history: createMemoryHistory(), routes: [{path, component, props}]})
    const app = createApp({render: () => h(RouterView)})
    app.use(router)
    await router.push(path)
    await router.isReady()
    if (!isCurrent()) return null
    if (classNames.length) host.classList.add(...classNames)
    app.mount(host)
    return {...bridge, destroy() {
      bridge.reset?.()
      app.unmount()
    }}
  }
}

export const mountTasks = routedModule('/tasks', Tasks)
export const mountRecords = routedModule('/records', Records, ['record-table', 'purchase-records'])
export const mountWeekly = routedModule('/weekly', Weekly)
export const mountKnowledge = routedModule('/knowledge', Knowledge)
export const mountGuides = routedModule('/guides', Guides)
export const mountMemos = routedModule('/memos', Memos)
export const mountPurchaseWeekly = routedModule('/purchase-weekly', PurchaseWeekly)
export const mountProjects = routedModule('/projects', Projects)
export const mountBossOrders = routedModule('/orders', BossOrders)
export const mountFinanceOrders = routedModule('/orders', FinanceOrders, ['finance-orders'])

import PasswordDialog from './modules/login/PasswordDialog.vue'
export function mountPasswordDialog(options) {
  const app = createApp(PasswordDialog, options)
  app.mount(document.createElement('div'))
  return () => app.unmount()
}

import UnifiedLogin from './modules/login/Unified.vue'
import {applyWorkspaceLayout} from './core/work-layout.js'
import {activeArea,resumeArea,goLogin} from './core/login-entry.js'
export function mountUnifiedLogin(host){createApp(UnifiedLogin).mount(host)}
export async function mountWorkEntry(host){
  const role=resumeArea()
  if(!role)return mountUnifiedLogin(host)
  window.addEventListener('pageshow',event=>{
    if(event.persisted && activeArea()!==role)location.reload()
  })
  try{
    await applyWorkspaceLayout(role)
    host.id='workspaceRoot'
    await startRoleWorkspace(host,role)
  }catch(error){host.textContent='工作台加载失败，请刷新重试';console.error(error)}
}
export function mountLogin(){goLogin()}

import CatalogFields from './modules/admin/CatalogFields.vue'
export function mountCatalogFields(host,options){
 const app=createApp(CatalogFields,options)
 app.mount(host)
 return ()=>app.unmount()
}

import {shallowReactive} from 'vue'
function mountStateView(component, host, state) {
  const model = shallowReactive({state})
  const app = createApp(component, {model})
  app.mount(host)
  return {
    update(next) { model.state = next },
    destroy() { app.unmount() }
  }
}

import CatalogList from './modules/admin/CatalogList.vue'
export const mountCatalogList = (host, state) => mountStateView(CatalogList, host, state)

import PaymentTable from './modules/payments/PaymentTable.vue'
export const mountPaymentTable = (host, state) => mountStateView(PaymentTable, host, state)

import Units from './modules/payments/Units.vue'
export const mountUnitTable = (host, state) => mountStateView(Units, host, state)

import RepairCustomers from './modules/service/RepairCustomers.vue'
export function mountRepairCustomers(host,request,options){
 const client=createClient(request),bridge={}
 const app=createApp(RepairCustomers,{client,bridge,...options})
 app.mount(host)
 return {...bridge,destroy(){app.unmount()}}
}

import PaymentFields from './modules/payments/PaymentFields.vue'
export function mountPaymentFields(host,props){
 const app=createApp(PaymentFields,props)
 app.mount(host)
 return ()=>app.unmount()
}

import OfflineTable from './modules/service/OfflineTable.vue'
export const mountOfflineTable = (host, state) => mountStateView(OfflineTable, host, state)

import Backups from './modules/admin/Backups.vue'
export function mountBackups(host,context){
 const bridge={}
 createApp(Backups,{context,bridge}).mount(host)
 return bridge
}

import ReleaseNotes from './modules/shared/ReleaseNotes.vue'
export function mountReleaseNotes(host,context,admin){
 const bridge={}
 createApp(ReleaseNotes,{context,admin,bridge}).mount(host)
 return bridge
}

import AdminReadout from './modules/admin/AdminReadout.vue'
export const mountAdminReadout = (host, state) => mountStateView(AdminReadout, host, state)

import ReturnList from './modules/orders/ReturnList.vue'
export const mountReturnList = (host, state) => mountStateView(ReturnList, host, state)

import RepairList from './modules/repair/RepairList.vue'
export const mountRepairList = (host, state) => mountStateView(RepairList, host, state)

import ServiceRepairRows from './modules/service/RepairRows.vue'
export const mountServiceRepairRows = (host, state) => mountStateView(ServiceRepairRows, host, state)

import BillingRows from './modules/service/BillingRows.vue'
import Statistics from './modules/service/Statistics.vue'
export function mountServiceSummary(host,type,state){
 return mountStateView(type === 'billing' ? BillingRows : Statistics, host, state)
}

import Intake from './modules/repair/Intake.vue'
import TrackingCorrection from './modules/repair/TrackingCorrection.vue'
export function mountRepairIntake(host, props) {
  const app = createApp(Intake, props)
  app.mount(host)
  return () => app.unmount()
}
export function openTrackingCorrection(props) {
  const app = createApp(TrackingCorrection, {...props, dispose: () => app.unmount()})
  app.mount(document.createElement('div'))
}

import ReturnArchive from './modules/orders/ReturnArchive.vue'
export function mountReturnArchive(host, props) {
  const app = createApp(ReturnArchive, props)
  app.mount(host)
  return () => app.unmount()
}

import ReturnEditor from './modules/orders/ReturnEditor.vue'
export function mountReturnEditor(host, props) {
  const app = createApp(ReturnEditor, props)
  app.mount(host)
  return () => app.unmount()
}

import RepairDetail from './modules/repair/Detail.vue'
export function mountRepairDetail(host, props) {
  const app = createApp(RepairDetail, props)
  app.mount(host)
  return () => app.unmount()
}

import RepairCorrection from './modules/repair/Correction.vue'
export function mountRepairCorrection(host, props) {
  const app = createApp(RepairCorrection, props)
  app.mount(host)
  return () => app.unmount()
}

import BillingEditor from './modules/service/BillingEditor.vue'
export function mountBillingEditor(host, props) {
  const bridge={}
  const app=createApp(BillingEditor,{...props,bridge})
  app.mount(host)
  return {...bridge,destroy(){app.unmount()}}
}

import MasterFields from './modules/payments/MasterFields.vue'
import PaymentDetail from './modules/payments/PaymentDetail.vue'
import Accounts from './modules/payments/Accounts.vue'
export function mountPaymentView(host, mode, props) {
  const app=createApp(mode==='detail'?PaymentDetail:MasterFields,props)
  app.mount(host)
  return ()=>app.unmount()
}
export function openPaymentAccounts(props) {
  const app=createApp(Accounts,props)
  app.mount(document.createElement('div'))
  return ()=>app.unmount()
}

import OfflineProducts from './modules/service/OfflineProducts.vue'
export function mountOfflineProducts(host, props) {
  const bridge={}
  const app=createApp(OfflineProducts,{...props,bridge})
  app.mount(host)
  return {...bridge,destroy(){app.unmount()}}
}

import OfflineForms from './modules/service/OfflineForms.vue'
export function mountOfflineForms(actions) {
  const app=createApp(OfflineForms,{actions})
  app.mount(document.createElement('div'))
  return ()=>app.unmount()
}

import {createWebHistory} from 'vue-router'
import {installContractComponents} from './modules/contracts/install.js'
import BossWorkspace from './modules/boss/Workspace.vue'
import ServiceWorkspace from './modules/service/Workspace.vue'
import RepairWorkspace from './modules/repair/Workspace.vue'
import AdminWorkspace from './modules/admin/Workspace.vue'
import RoleWorkspace from './modules/workspace/RoleWorkspace.vue'
import {startPaymentDesk} from './modules/payments/desk-controller.js'
export async function startRoleWorkspace(host, role, options={}) {
  if(document.body.dataset.workspace!==role)return
  startPlatform(role)
  const router=createRouter({history:createWebHistory('/'),routes:[{path:'/work',component:role==='service'?ServiceWorkspace:role==='repair'?RepairWorkspace:role==='admin'?AdminWorkspace:role==='boss'?BossWorkspace:RoleWorkspace,props:['boss','admin','repair','service'].includes(role)?false:{role,startPaymentDesk,...options}}]})
  const app=createApp({render:()=>h(RouterView)})
  if(['service','admin'].includes(role))installContractComponents(app)
  app.use(router)
  await router.isReady()
  app.mount(host)
}

export * as ReturnOrdersUI from './modules/orders/returns.js'
