<script setup>
import {orderSync} from '../../core/order-sync.js'
import {requestBlob} from '../../core/http.js'
import {ref,computed,watch,provide,onBeforeUnmount} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {ElMessage,ElConfigProvider} from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import Dashboard from './Dashboard.vue'
import List from './List.vue'
import Settings from './Settings.vue'
import Review from './Review.vue'
import Import from './Import.vue'
import Detail from './Detail.vue'
import Wizard from './Wizard.vue'
import './original.css'
const props=defineProps({session:Object,onLogout:Function})
const user=computed(()=>props.session),logout=()=>props.onLogout?.()
const route=useRoute(),router=useRouter(),accountHost=ref(null),counts=ref({review:0,import:0})
const pages={dashboard:['合同概览','今天需要处理的合同和最新动态'],contracts:['全部合同','查看、搜索和管理所有合同'],new:['创建合同','用我们的模板或客户提供的合同创建'],review:['AI合同审核','查看合同审核结果'],import:['历史合同导入','把电脑里已有的合同归档,AI 自动识别关键信息'],company:['合同模板','我方公司信息、公章和销售合同模板'],logs:['操作日志','记录谁在什么时候做了什么'],detail:['合同详情','']}
const page=computed(()=>pages[(route.query.contractPage||'dashboard')]?(route.query.contractPage||'dashboard'):'dashboard')
function go(name,id,from){router.push({path:route.path,hash:'#contracts',query:{module:'contracts',contractPage:name,...(id?{id}:{}),...(from?{from}:{})}})}
async function raw(path,options={}){
 const {body,form,...rest}=options,token=user.value?.token||''
 const r=await requestBlob(path,{...rest,method:options.method||(body||form?'POST':'GET'),headers:{Authorization:'Bearer '+token,...(!form&&body?{'Content-Type':'application/json'}:{}),...options.headers},body:form||body})
 if(!r.ok){const j=await r.data.text().then(JSON.parse).catch(()=>({}));if(r.status===401&&user.value?.token===token)logout();throw Error(j.error||j.message||'请求失败')}
 return {json:()=>r.data.text().then(JSON.parse),blob:async()=>r.data,headers:{get:key=>r.headers.get(key)}}
}
async function api(path,options={}){return (await raw(path,options)).json()}
async function download(path,options={},name=''){const r=await raw(path,options),blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;const m=/filename\*=UTF-8''([^;]+)/i.exec(r.headers.get('content-disposition')||'');a.download=name||(m?decodeURIComponent(m[1]):'下载文件');a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
async function act(fn){try{return await fn()}catch(e){ElMessage.error(e.message);return null}}
async function refreshBadges(){if(user.value)await act(async()=>{counts.value=await api('/api/contracts/badges')})}
const visibleList=ref(null)
let sync
watch(()=>[user.value?.token,page.value],()=>{
  sync?.dispose()
  if(!user.value)return
  sync=orderSync.create({scope:'contracts',token:()=>user.value?.token,realtime:false,interval:30000,
    check:()=>api('/api/contracts/sync'),refresh:async()=>{
      await refreshBadges()
      return await visibleList.value?.refresh?.()
    }})
  sync.start()
},{immediate:true,flush:'post'})
onBeforeUnmount(()=>sync?.dispose())
provide('contract',{api,raw,download,act,go,user,refreshBadges})
</script>
<template><ElConfigProvider :locale="zhCn"><div class="contract-original contract-embedded"><div class="contract-main"><header :class="{'dashboard-header':page==='dashboard'}"><div v-if="page==='dashboard'" class="dashboard-title"><h2>{{pages[page][0]}}</h2><span>{{pages[page][1]}}</span></div><template v-else><h2>{{pages[page][0]}}</h2><span>{{pages[page][1]}}</span></template><div v-if="page==='dashboard'" class="dashboard-actions"><el-button @click="go('review')">上传合同做 AI 审核</el-button><el-button @click="go('import')">导入历史合同</el-button><el-button type="primary" @click="go('new',null,'dash')">＋ 创建合同</el-button></div></header><div class="contract-content"><Dashboard ref="visibleList" v-if="page==='dashboard'"/><List ref="visibleList" v-else-if="page==='contracts'"/><Settings v-else-if="['company','logs'].includes(page)" :key="page" :page="page"/><Review ref="visibleList" v-else-if="page==='review'"/><Import ref="visibleList" v-else-if="page==='import'"/><Detail v-else-if="page==='detail'" :id="Number(route.query.id)"/><Wizard v-else-if="page==='new'" :id="Number(route.query.id)||null" :from="route.query.from||'list'"/></div></div></div></ElConfigProvider></template>

<style scoped>
.contract-main>header.dashboard-header{height:auto;min-height:84px;justify-content:space-between;gap:16px;flex-wrap:wrap;padding-top:16px;padding-bottom:16px}
.dashboard-title>span{display:block;font-size:12px;color:#6b768c;margin-top:4px}
.dashboard-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-left:auto}
.dashboard-actions>.el-button{margin-left:0}
@media(max-width:600px){.dashboard-actions{margin-left:0}.contract-main>header.dashboard-header{padding:16px}.dashboard-actions>.el-button{padding:8px 10px}}
</style>
