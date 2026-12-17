<script setup>
import NavIcon from "../../components/NavIcon.vue"
import {computed, ref, nextTick, watch, onBeforeUnmount} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import PasswordDialog from '../login/PasswordDialog.vue'
import ReleaseNotes from '../shared/ReleaseNotes.vue'
import Knowledge from '../shared/Knowledge.vue'
import BossOrders from '../orders/BossOrders.vue'
import {orderSync} from '../../core/order-sync.js'
import {useWorkspaceSession} from '../../core/workspace-session.js'

const router=useRouter(), route=useRoute(), accountHost=ref(null)
const orders={}, knowledge={}, notes={}, menuOpen=ref(true)
const names={repairs:'维修订单',offline:'线下订单',returns:'退货订单'}
const activeKind=computed(()=>Object.hasOwn(names,route.hash.slice(1))?route.hash.slice(1):'repairs')
const showKnowledge=computed(()=>!!user.value?.knowledgeEnabled&&route.query.module==='knowledge-library')
let sync
const {user,request,logout,client,sessionError}=useWorkspaceSession('boss','boss_session','Boss')
const reader={user:()=>user.value,request}
function goOrders(kind){
  const query={...route.query};delete query.module
  return router.push({path:route.path,query,hash:'#'+kind})
}
function toggleOrders(){
  if(showKnowledge.value){menuOpen.value=true;return goOrders(activeKind.value)}
  menuOpen.value=!menuOpen.value
}
function goKnowledge(){return router.push({path:route.path,query:{...route.query,module:'knowledge-library'},hash:route.hash})}
watch([user,activeKind,showKnowledge],async()=>{
  if(!user.value)return
  await nextTick()
  if(showKnowledge.value)await knowledge.load?.()
  else{menuOpen.value=true;await orders.selectKind?.(activeKind.value)}
},{flush:'post'})
watch([()=>user.value?.token,activeKind,showKnowledge],async()=>{
 sync?.dispose();sync=null
 if(!user.value)return
 await nextTick()
 const scope=showKnowledge.value?'knowledge-library':{repairs:'repair_orders',returns:'return_orders',offline:'offline_orders'}[activeKind.value]
 sync=orderSync.scoped({request,scope,token:()=>user.value?.token,realtime:false,interval:showKnowledge.value?60000:15000,
 refresh:()=>showKnowledge.value?knowledge.load?.():orders.refresh?.()})
 sync.start()
},{flush:'post'})
onBeforeUnmount(()=>sync?.dispose())
</script>
<template>

  <p v-if="!user && sessionError" role="alert">{{sessionError}}</p>
  <section v-if="user" id="app"><aside>
    <div class="brand"><b class="logo">B</b><div>Boss工作台<small>企业协同平台</small></div></div>
    <nav>
      <button id="ordersToggle" :aria-expanded="menuOpen" aria-controls="bossOrderModules" @click="toggleOrders"><NavIcon name="contracts"/>订单管理<span class="boss-nav-chevron" aria-hidden="true">⌄</span></button>
      <div id="bossOrderModules" class="boss-order-modules" :hidden="!menuOpen"><button v-for="(label,key) in names" :key="key" :data-kind="key" :class="{selected:!showKnowledge&&activeKind===key}" @click="goOrders(key)"><NavIcon :name="key"/>{{label}}</button></div>
      <button v-if="user.knowledgeEnabled" data-service-knowledge :class="{active:showKnowledge,selected:showKnowledge}" @click="goKnowledge"><NavIcon name="knowledge-library"/>知识库</button>
    </nav>
    <div class="update-log-entry"><ReleaseNotes :context="reader" :bridge="notes"/></div>
    <div ref="accountHost" class="account"><span class="account-avatar">B</span><div><b id="userName">{{user.name}}</b><small>Boss</small></div><button id="logout" @click="logout">退出</button></div>
    <PasswordDialog v-if="accountHost" :host="accountHost" :request="request" :on-changed="logout"/>
  </aside>
  <main v-if="showKnowledge" class="service-knowledge-host research-workspace"><h1>知识库</h1><Knowledge :client="client" :bridge="knowledge" role="boss"/></main>
  <main v-show="!showKnowledge" id="bossOrders"><BossOrders :key="user.account" :client="client" :bridge="orders" :account="user.account"/></main>
  </section>
</template>
