<script setup>
import NavIcon from "../../components/NavIcon.vue"
import {useModuleRefresh} from '../../core/module-refresh.js'
import {ref,shallowRef,computed,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import {useRoute,useRouter,onBeforeRouteUpdate} from 'vue-router'
import Guides from '../shared/Guides.vue'
import ReleaseNotes from '../shared/ReleaseNotes.vue'
import Backups from './Backups.vue'
import AiSettings from './AiSettings.vue'
import AdminReadout from './AdminReadout.vue'
import CatalogList from './CatalogList.vue'
import CatalogFields from './CatalogFields.vue'
import {useWorkspaceSession} from '../../core/workspace-session.js'
import {PAGES,ROLES,SERVICE_MODULES,REPAIR_MODULES,RESEARCH_MODULES,FINANCE_MODULES,UNIT_KINDS,permissionSummary,auditRecords,catalogPayload} from './catalog-model.js'

const route=useRoute(), router=useRouter()
const {user,logout,request,client,sessionError}=useWorkspaceSession('admin','admin_session','管理员')
const catalogNames={users:'用户',sources:'来源',units:'维修单位',brands:'产品品牌',companies:'公司主体'}
const descriptions={sources:'统一维护来源，再到用户管理为客服分配。停用后旧订单仍保留原来源。',units:'停用单位后禁止分配新订单，原账号可继续处理存量订单。我司维修部与其他供应商为保留入口。',companies:'收款与开票共用公司档案；新增公司后，到「用户管理 → 编辑资料／权限」为客服分配可用主体。',brands:'维护品牌后，在用户管理中勾选分配给客服。停用后不能用于新订单，历史订单保留。'}
const moduleTypes={service:SERVICE_MODULES,finance:FINANCE_MODULES,repair:REPAIR_MODULES,research:RESEARCH_MODULES}
const page=computed(()=>route.query.module==='job-guides'&&user.value?.jobGuideEnabled?'guides':Object.hasOwn(PAGES,route.hash.slice(1))?route.hash.slice(1):'dashboard')
const catalog=shallowRef(null), overview=shallowRef(null),visited=ref(new Set()),editor=ref(null),saving=ref(false)
const message=ref(''),editorError=ref(''),guide={},notes={},backups={}
const state=category=>({state:{category,catalog:catalog.value,roles:ROLES,unitKinds:UNIT_KINDS,permissionSummary,moduleTypes}})
const ctx={request,token:()=>user.value?.token,user:()=>user.value}
let sequence=0
const cache=new Map()
function cancelReads(all=false){
 for(const [key,entry] of cache)if(all||entry.pending){entry.controller.abort();cache.delete(key)}
}
async function read(key,url){
 const token=user.value?.token,old=cache.get(key)
 if(old?.token===token){if(old.pending)return old.pending;if(Date.now()-old.time<15000)return old.value}
 const entry={token,controller:new AbortController()}
 cache.set(key,entry)
 const timer=setTimeout(()=>entry.controller.abort(),30000)
 entry.pending=request(url,{signal:entry.controller.signal}).then(value=>{
   if(cache.get(key)!==entry||user.value?.token!==token)throw new DOMException('已切换请求','AbortError')
   entry.time=Date.now();entry.value=value;return value
 }).finally(()=>{entry.pending=null;clearTimeout(timer)})
 return entry.pending
}
function guideLocation(){return {kind:['contacts','processes'].includes(route.query.guide)?route.query.guide:'duties',scope:route.query.guideScope||'purchase'}}
async function load(strict=false){
 const key=page.value,ticket=++sequence
 if(!user.value)return
 message.value='正在读取…';visited.value.add(key)
 try{
   if(key==='dashboard'){
     const value=await read('overview','/api/admin/overview');if(ticket!==sequence)return
     overview.value={state:{type:'overview',stats:[[value.users,'系统用户'],[value.enabled,'启用账号'],[value.orders,'售后订单'],[value.active,'处理中']]}}
   }else if(key==='audit'||Object.hasOwn(catalogNames,key)){
     const value=await read('catalog','/api/admin/catalog');if(ticket!==sequence)return
     catalog.value=value
   }else{
     await nextTick();if(ticket!==sequence)return
     if(key==='guides')await guide.load?.(guideLocation())
     if(key==='updates')await notes.load?.()
     if(key==='backups')backups.refresh?.()
   }
   if(ticket===sequence)message.value='资料已读取，保存修改后将自动同步到业务端'
 }catch(e){if(strict)throw e;if(ticket===sequence)message.value=e.name==='AbortError'?'读取已中断，请重试':e.message}
}
function navigate(key){
 const q={...route.query};delete q.module;delete q.guide;delete q.guideScope;delete q.contractTab
 if(key==='guides')Object.assign(q,{module:'job-guides',guide:'duties',guideScope:'purchase'})
 router.replace({path:route.path,query:q,hash:key==='guides'?route.hash:'#'+key})
}
function guideRoute({kind,scope}){router.replace({path:route.path,query:{...route.query,module:'job-guides',guide:kind,guideScope:scope},hash:route.hash})}
function openEditor(id){
 if(!catalog.value)return
 const category=page.value,row=catalog.value[category].find(x=>String(x.id)===String(id))||null
 editor.value={category,row,id:row?.id,recordVersion:row?.recordVersion,revision:catalog.value.revision}
 editorError.value=''
}
function closeEditor(){if(!saving.value)editor.value=null}
async function save(event){
 if(saving.value||!editor.value)return
 const target=editor.value, payload=catalogPayload(event.currentTarget,target)
 saving.value=true
 try{
   const url=target.category==='users'?'/api/admin/users':'/api/admin/catalog/'+target.category
   await request(url+(target.id?'/'+target.id:''),{method:target.id?'PUT':'POST',body:payload})
   if(editor.value===target)editor.value=null
   cancelReads(true);await load();message.value='已保存，相关业务端将自动更新配置'
 }catch(e){editorError.value=e.message}finally{saving.value=false}
}
async function catalogAction(event){
 const button=event.target.closest('button')
 if(button?.dataset.edit){openEditor(button.dataset.id);return}
 if(!button?.dataset.deleteRetired||!confirm('确认删除该角色已失效的账号？历史业务记录将保留。'))return
 await window.PlatformUI.run(button,async()=>{
   await request('/api/admin/users/delete-retired',{method:'POST',body:{id:Number(button.dataset.deleteRetired)}})
   cancelReads(true);await load()
 })
}
function exit(){if(page.value==='guides'&&guide.beforeLeave?.()===false)return;logout()}
onBeforeRouteUpdate(()=>{if(saving.value)return false;if(page.value==='guides'&&guide.beforeLeave?.()===false)return false;closeEditor()})
useModuleRefresh(()=>({token:user.value?.token,scope:['backups','ai'].includes(page.value)?null:'admin',request,interval:60000,
 dirty:()=>!!editor.value||saving.value||!!guide.editing?.(),refresh:()=>{cancelReads(true);return load(true)}}))
function focus(){if(user.value&&!editor.value && !(page.value==='guides'&&guide.editing?.()))load()}
function unload(event){if(guide.isDirty?.()){event.preventDefault();event.returnValue=''}}
onMounted(()=>{window.addEventListener('beforeunload',unload)})
onBeforeUnmount(()=>{cancelReads(true);window.removeEventListener('focus',focus);window.removeEventListener('beforeunload',unload)})
watch([user,page],()=>{cancelReads(!user.value);if(!user.value){visited.value.clear();editor.value=null;catalog.value=null;overview.value=null}load()},{flush:'post'})
watch(()=>[route.query.guide,route.query.guideScope],()=>{if(page.value==='guides')load()})
</script>
<template>

  <p v-if="!user && sessionError" role="alert">{{sessionError}}</p>
  <section v-if="user" id="appView"><aside><div class="brand"><span>管</span><b>管理后台<small>企业协同平台</small></b></div>
    <nav><button v-for="(label,key) in PAGES" :key="key" :class="{on:page===key}" :data-page="key" @click="navigate(key)"><NavIcon :name="key"/>{{label}}</button>
      <button v-if="user.jobGuideEnabled" data-job-guide :class="{on:page==='guides'}" @click="navigate('guides')"><NavIcon name="job-guides"/>岗位工作指引</button>
    </nav><div class="aside-user"><b id="adminName">{{user.name}}</b><button id="logoutBtn" @click="exit">退出</button></div></aside>
    <main :class="{'job-guide-main':page==='guides'}">
      <section v-if="page==='guides'" data-guide-vue><Guides role="admin" :bridge="guide" :client="client" :route="guideRoute" :user-id="()=>user.id"/></section>
      <template v-else><header><div><h1 id="pageTitle">{{PAGES[page]}}</h1><p>维护资料后自动同步到客服端和维修端</p></div><div><button class="primary" id="addBtn" :hidden="!catalogNames[page]" @click="openEditor()">＋ 新增{{catalogNames[page]}}</button></div></header><p id="pageMessage" role="status">{{message}}</p></template>
      <section id="dashboardPage" :hidden="page!=='dashboard'"><div class="stats" id="stats"><AdminReadout v-if="overview" :model="overview"/></div><div class="panel"><h2>使用说明</h2><p>客服可互相代办；维修账号只处理绑定单位的订单。新客服需先分配客户来源，才能新建售后单。</p><p>基础资料使用停用方式管理，历史订单与操作记录保留。</p></div></section>
      <section v-for="(_,key) in catalogNames" :key="key" :id="key+'Page'" :hidden="page!==key" @click="catalogAction">
        <p v-if="descriptions[key]">{{descriptions[key]}}</p><div :id="key+'Catalog'"><CatalogList v-if="visited.has(key)&&catalog" :model="state(key)"/></div>
      </section>
      <AiSettings v-if="page==='ai'" :user="user"/>
      <section id="auditPage" :hidden="page!=='audit'"><p>展示最近100次资料修改和订单删除记录，不显示密码内容。</p><div class="panel" id="auditRows"><AdminReadout v-if="page==='audit'&&catalog" :model="{state:{type:'audit',records:auditRecords(catalog)}}"/></div></section>
      <section id="updatesPage" :hidden="page!=='updates'"><ReleaseNotes v-if="visited.has('updates')" :admin="true" :bridge="notes" :context="ctx"/></section>
      <section id="backupsPage" :hidden="page!=='backups'"><Backups v-if="visited.has('backups')" :bridge="backups" :context="ctx"/></section>
    </main>
    <div id="editor" class="mask" :hidden="!editor"><section v-if="editor" class="modal"><button type="button" class="close" id="closeEditor" aria-label="关闭" @click="closeEditor">×</button>
      <h2 id="editorTitle">{{editor.row?'编辑':'新增'}}{{editor.category==='users'?'用户资料':PAGES[editor.category]}}</h2>
      <form id="editorForm" @submit.prevent="save"><div id="editorFields"><CatalogFields :key="editor.category+':'+editor.id" :category="editor.category" :item="editor.row" :catalog="catalog" :roles="ROLES" :unit-kinds="UNIT_KINDS" :module-types="moduleTypes"/></div>
        <div class="editor-actions"><button type="button" class="mini" id="cancelEditor" :disabled="saving" @click="closeEditor">取消</button><button type="submit" class="primary" :disabled="saving">保存</button></div><p id="editorMessage" class="error" role="status">{{editorError}}</p>
      </form></section></div>
  </section>
</template>
