<script setup>
import {orderSync} from '../../core/order-sync.js'
import {provide,computed,ref,watch,onBeforeUnmount} from 'vue'
import {ElConfigProvider,ElMessage} from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import {requestBlob} from '../../core/http.js'
import Settings from '../contracts/Settings.vue'
import Review from '../contracts/Review.vue'
import {useRoute,useRouter} from 'vue-router'
const route=useRoute(),router=useRouter()
const tab=computed(()=>route.query.aiTab==='rules'?'rules':'model')
function selectTab(aiTab){router.replace({query:{...route.query,aiTab},hash:route.hash})}
import '../contracts/original.css'
const props=defineProps({user:Object})
async function api(path,options={}){
 const r=await requestBlob(path.replace('/api/contracts/settings','/api/admin/ai').replace('/api/contracts/rules','/api/admin/ai/rules'),{...options,body:options.form||options.body,method:options.method||((options.body||options.form)?'POST':'GET'),headers:{Authorization:'Bearer '+props.user.token,...(options.form?{}:{'Content-Type':'application/json'})}})
 const data=await r.data.text().then(JSON.parse)
 if(!r.ok)throw Error(data.error||'请求失败')
 return data
}
async function act(fn){try{return await fn()}catch(e){ElMessage.error(e.message);return null}}
const rulesPanel=ref(null)
let sync
watch(()=>[props.user?.token,tab.value],()=>{
 sync?.dispose()
 if(tab.value!=='rules'||!props.user?.token)return
 sync=orderSync.create({scope:'rules',token:()=>props.user.token,realtime:false,interval:60000,
   check:()=>api('/api/contracts/rules/sync'),refresh:()=>rulesPanel.value?.refreshRules()})
 sync.start()
},{immediate:true,flush:'post'})
onBeforeUnmount(()=>sync?.dispose())
provide('contract',{api,act})
</script>
<template><ElConfigProvider :locale="zhCn"><div class="contract-original contract-admin-ai"><div class="original-tabs"><button :class="{on:tab==='model'}" @click="selectTab('model')">模型配置</button><button :class="{on:tab==='rules'}" @click="selectTab('rules')">审核规则</button></div><Settings v-if="tab==='model'" page="ai"/><Review ref="rulesPanel" v-else rules-only/></div></ElConfigProvider></template>
