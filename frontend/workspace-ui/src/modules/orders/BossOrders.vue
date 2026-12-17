<script setup>
import {offlineNet,offlineInPeriod} from './offline-receipts.js'
import OrderTable from '../../components/OrderTable.vue'
import {ref, computed, watch, reactive, onBeforeUnmount} from 'vue'
import {names, cols, money, fieldValue} from './boss-model.js'

const props = defineProps(['client', 'bridge', 'account'])
const kind = ref('repairs'), rows = ref([]), page = ref(1), error = ref('')
const sort = ref(null), presets = ref([])
const defaults = () => ({
  q:'', mode:'30', month:BeijingTime.date().slice(0,7),
  owner_id:'', unit_id:'', status_id:'', invoice_id:'', company:''
})
const filters = ref(defaults())
const columns = computed(() => cols[kind.value])
const dimensions = computed(() => [
  ['owner_id','负责人','owner'],
  ...(kind.value==='offline' ? [['status_id','订单状态','status'],['invoice_id','开票状态','invoice'],['company','收款公司','company']]
      : [['unit_id',kind.value==='repairs'?'维修单位':'供应商','unit'],['status_id','订单状态','status']])
].map(([key,label,text]) => ({key,label, options:new Map(rows.value.map(r=>[String(r[key]??''),r[text]]).filter(([id,name])=>id&&name))})))
const storageKey = () => 'bossFilters:'+props.account+':'+kind.value
function readPresets(){
  try {const stored=JSON.parse(localStorage.getItem(storageKey())||'[]');presets.value=Array.isArray(stored)?stored:[]}
  catch {presets.value=[]}
}
function savePreset(){
  const name=prompt('筛选方案名称')?.trim()
  if(!name)return
  presets.value.push({name,filters:{...filters.value}})
  localStorage.setItem(storageKey(),JSON.stringify(presets.value))
}
function removePreset(i){
  presets.value.splice(i,1)
  localStorage.setItem(storageKey(),JSON.stringify(presets.value))
}
const withinRange=r=>kind.value==='offline'?offlineInPeriod(r,dateInRange):dateInRange(r.date)
function dateInRange(value){
  const {mode,month}=filters.value
  if(mode==='all')return true
  const date=String(value||'').slice(0,10)
  if(mode==='month')return !!month&&date.slice(0,7)===month
  const today=BeijingTime.parse(BeijingTime.date())
  return date>=BeijingTime.date(today-(Number(mode)-1)*86400000)&&date<=BeijingTime.date(today)
}
const value=(r,k)=>fieldValue(kind.value,r,k)
const matches=computed(()=>{
  const q=filters.value.q.trim().toLowerCase()
  const result=rows.value.filter(r=>withinRange(r)&&dimensions.value.every(({key})=>!filters.value[key]||String(r[key])===filters.value[key])
    &&columns.value.map(([key])=>value(r,key)).join(' ').toLowerCase().includes(q))
  if(sort.value){
    const {key,dir}=sort.value
    result.sort((a,b)=>key==='date'?(dir==='desc'?-1:1)*a.date.localeCompare(b.date):value(a,key).localeCompare(value(b,key),'zh'))
  }
  return result
})
const pages=computed(()=>Math.max(1,Math.ceil(matches.value.length/100)))
let restoring=false
watch(filters,()=>{if(!restoring)page.value=1},{deep:true,flush:'sync'})
watch(pages,n=>{if(!restoring)page.value=Math.min(n,page.value)},{flush:'sync'})
const visible=computed(()=>matches.value.slice((page.value-1)*100,page.value*100))
const stats=computed(()=>{
  const list=matches.value
  const sum=key=>list.reduce((n,r)=>n+Math.round(Number(r[key]||0)*100),0)/100
  if(kind.value==='repairs')return [['维修业绩（收客户）',money(sum('charge'))],['维修成本',money(sum('cost'))],['维修订单总数',list.length]]
  if(kind.value==='offline')return [['客户数量',new Set(list.map(r=>r.customer_id).filter(Boolean)).size],['线下订单数',list.length],['收款总额',money(offlineNet(list,dateInRange))],['退款订单数',list.filter(r=>r.refunded).length]]
  return [['退货订单数',list.length]]
})
function toggleSort(key){
  if(sort.value?.key!==key)sort.value={key,dir:'desc'}
  else if(key==='date'&&sort.value.dir==='desc')sort.value={key,dir:'asc'}
  else sort.value=null
  page.value=1
}
// Keep data and view state per order type for this authenticated component only.
const cache=reactive({})
const pending=new Map(), views=new Map()
let disposed=false, generation=0
const loading=computed(()=>!!cache[kind.value]?.loading)
const loaded=computed(()=>!!cache[kind.value]?.loaded)
function state(key){return cache[key]||(cache[key]={items:[],loaded:false,loading:false,error:'',at:0})}
function display(key){
  if(!disposed&&kind.value===key){rows.value=state(key).items;error.value=state(key).error}
}
async function load(force=false){
  const key=kind.value, entry=state(key), startedGeneration=generation
  if(pending.has(key)){
    await pending.get(key)
    if(!force||disposed)return
    return load(true)
  }
  if(!force&&entry.loaded&&Date.now()-entry.at<30000)return
  entry.loading=true;entry.error='';display(key)
  const task=(async()=>{
    try{
      const result=await props.client.get('/api/boss-orders/'+key)
      if(disposed)return
      if(JSON.stringify(entry.items)!==JSON.stringify(result.items))entry.items=result.items;entry.loaded=true;entry.at=startedGeneration===generation?Date.now():0
    }catch(e){if(!disposed)entry.error=e.message||'加载失败，请重试'}
    finally{entry.loading=false;pending.delete(key);display(key)}
  })()
  pending.set(key,task)
  return task
}
async function selectKind(next){
  if(!Object.hasOwn(names,next))return
  if(next!==kind.value){
    views.set(kind.value,{filters:{...filters.value},sort:sort.value,page:page.value})
    const view=views.get(next)
    restoring=true
    kind.value=next;filters.value=view?.filters||defaults();sort.value=view?.sort||null
    display(next);page.value=Math.min(view?.page||1,pages.value)
    restoring=false
  }
  readPresets();display(next)
  await load()
}
onBeforeUnmount(()=>{disposed=true})
async function refresh(){
  generation++
  for(const entry of Object.values(cache))entry.at=0
  await load(true)
  if(state(kind.value).error)throw new Error(state(kind.value).error)
}
Object.assign(props.bridge,{load,selectKind,refresh})
</script>
<template>
<section data-vue-module="boss-orders">
  <h1 id="orderHeading">{{names[kind]}}</h1>
  <div id="summary"><article v-for="[label,total] in stats" :key="label"><b>{{loaded ? total : '—'}}</b><span>{{label}}</span></article></div>
  <section class="boss-panel"><div id="filters">
    <input type="search" data-filter="q" placeholder="搜索订单内容" aria-label="搜索订单" v-model="filters.q">
    <select data-filter="mode" aria-label="时间筛选" v-model="filters.mode">
      <option v-for="[key,name] in [['all','全部时间'],['7','最近7天'],['30','最近一个月'],['90','最近3个月'],['month','指定月份']]" :value="key" :key="key">{{name}}</option>
    </select>
    <input type="month" data-filter="month" aria-label="指定月份" v-model="filters.month" :hidden="filters.mode!=='month'">
    <select v-for="d in dimensions" :key="d.key" :data-filter="d.key" :aria-label="d.label" :disabled="!loaded" v-model="filters[d.key]"><option value="">{{loaded ? '全部'+d.label : d.label+'加载中…'}}</option><option v-for="[id,name] in d.options" :value="id" :key="id">{{name}}</option></select>
    <button data-save @click="savePreset">保存</button><button data-clear @click="filters=defaults()">清除</button>
  </div>
  <div id="presets"><span v-for="(preset,i) in presets" :key="i"><button :data-preset="i" @click="filters={...defaults(),...preset.filters}">{{preset.name}}</button><button :data-remove="i" aria-label="删除筛选方案" @click="removePreset(i)">×</button></span></div>
  <p id="error" role="status">{{error}} <button v-if="error&&!loading" @click="load(true)">重试</button><span v-if="loading">{{loaded?'正在刷新…':'正在加载订单…'}}</span></p>
  <OrderTable :key="kind"><table data-vue-owned data-pagination="server" :style="{minWidth:columns.reduce((n,c)=>n+c[2],0)+'px'}">
    <colgroup><col v-for="[key,,w] in columns" :key="key" :style="{width:w+'px'}"></colgroup>
    <thead><tr><th v-for="[key,label] in columns" :key="key"><template v-if="key==='money'">{{label}}</template><button v-else :data-sort="key" :aria-pressed="sort?.key===key" @click="toggleSort(key)">{{label}} {{key==='date'?'↑↓':'↓'}}</button></th></tr></thead>
    <tbody><tr v-for="r in visible" :key="r.id"><td v-for="[k] in columns" :key="k" data-full-display="true"><div :title="value(r,k)" tabindex="0" :class="['date','tracking','money'].includes(k)?'single':'clip'"><template v-for="(line,i) in (value(r,k)||'-').split('\n')" :key="i"><br v-if="i"><template v-if="k==='money'&&kind==='repairs'">{{money(r.cost)}}/<span class="order-main-amount">{{money(r.charge)}}</span></template><template v-else-if="k==='money'&&i===1">收客户：<span class="order-main-amount">{{money(r.charge)}}</span></template><template v-else-if="kind==='offline'&&k==='product'&&line==='合计 '+money(r.total)">合计 <span class="order-main-amount">{{money(r.total)}}</span></template><span v-else-if="(k==='tracking'&&i===0)||(kind==='offline'&&k==='date'&&i===1)" class="order-key-text">{{line}}</span><span v-else-if="k==='status'" class="order-status-chip">{{line}}</span><template v-else>{{line}}</template></template></div><small v-if="kind==='offline'&&k==='status'&&r.refunded_at">退款：{{r.refunded_at}}</small></td></tr><tr v-if="!matches.length"><td :colspan="columns.length">{{!loaded?(loading?'正在加载订单…':error?'订单加载失败，请重试':'正在准备订单…'):'暂无符合条件的订单'}}</td></tr></tbody>
  </table>
  <template #pager><div class="pager"><span id="count">共 {{matches.length}} 条 · 第 {{page}} / {{pages}} 页</span><button id="prev" :disabled="page===1" @click="page--">上一页</button><button id="next" :disabled="page===pages" @click="page++">下一页</button></div></template></OrderTable>
  </section>
</section>
</template>
