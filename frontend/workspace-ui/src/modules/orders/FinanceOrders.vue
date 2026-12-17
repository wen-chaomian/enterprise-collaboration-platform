<script setup>
import {requestId} from '../../core/request-id.js'
import * as ReturnOrdersUI from '../orders/returns.js'
import FinanceOfflineArchive from './FinanceOfflineArchive.vue'
import {offlineNet,offlineInPeriod} from './offline-receipts.js'
import OrderTable from '../../components/OrderTable.vue'
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {orderColumns,orderValue,money} from './finance-model.js'
const props=defineProps(['client','bridge','kind','account','presetRange','host','modal','input','role'])
const repair=props.kind==='repair_orders',offline=props.kind==='offline_orders'
const detail=ref(null)
const formatMoney=v=>'¥'+Number(v||0).toLocaleString('zh-CN',{maximumFractionDigits:2})
const columns=offline?[['order_date','订单日期',true],['local_order_no','订单号'],['company_name','客户信息'],['product','产品记录'],['owner_name','归属客服'],['collection_entity','收款主体'],['invoice_label','开票情况'],['total_amount','订单金额',false,true],['status_label','订单状态'],['archive','操作',false,true]]:orderColumns(repair)
const value=(row,key)=>offline?(key==='total_amount'?formatMoney(row[key]):String(row[key]??'')):orderValue(repair,row,key)
const defaults=()=>({q:'',unit:'',status:'',invoice:'',owner:'',company:'',method:'',mode:'all',start:'',end:''})
const filters=ref(defaults()),rows=ref([]),presets=ref([]),selected=ref(''),page=ref(1),error=ref('')
const sortRevision=ref(0),pending=ref(''),exporting=ref(false)
const sorter=ListSort.create(Object.fromEntries(columns.filter(c=>!c[3]).map(([key,label,time])=>[key,{label,time,value:r=>value(r,key)}])),()=>{sortRevision.value++;page.value=1})
const periods={all:'全部日期',today:'今天',yesterday:'昨天',week:'本周',lastWeek:'上周',month:'本月',lastMonth:'上月',custom:'指定日期'}
const units=computed(()=>{
  const result=new Map(rows.value.map(r=>[r.unit_id,r.unit]).filter(([id])=>id))
  if(filters.value.unit&&!result.has(filters.value.unit))result.set(filters.value.unit,filters.value.unit)
  return result
})
const choices=key=>new Map(rows.value.map(r=>[r[key],key==='owner_account'?r.owner_name:key==='company_id'?r.collection_entity:r[key]]).filter(([key])=>key))
function dateInRange(value){
  const f=filters.value,range=f.mode==='custom'?f:props.presetRange(f.mode),date=String(value||'').slice(0,10)
  return (!range.start||date>=range.start)&&(!range.end||date<=range.end)
}
const matches=computed(()=>{
  void sortRevision.value
  const f=filters.value,range=f.mode==='custom'?f:props.presetRange(f.mode),q=f.q.trim().toLowerCase()
  return sorter.sort(rows.value.filter(r=>(!f.unit||r.unit_id===f.unit)&&(!f.status||r.status===f.status)
    &&(!f.invoice||r.invoice_status===f.invoice)&&(!f.owner||r.owner_account===f.owner)&&(!f.company||r.company_id===f.company)&&(!f.method||r.payment_method===f.method)
    &&(offline?offlineInPeriod(r,dateInRange):dateInRange(r.created_at))
    &&columns.map(([k])=>value(r,k)).join(' ').toLowerCase().includes(q)))
})
const totals=computed(()=>{
  const list=matches.value
  if(!offline)return repair?[['订单数',list.length],['维修成本',formatMoney(list.reduce((n,r)=>n+Math.round(Number(r.cost||0)*100),0)/100)],['客户收费',formatMoney(list.reduce((n,r)=>n+Math.round(Number(r.charge||0)*100),0)/100)]]:[['订单数',list.length]]
  const refund=list.reduce((c,r)=>c+(r.record_mode!=='erp'&&r.refunded_at&&dateInRange(r.refunded_at)?Math.round(Number(r.refund_amount||0)*100):0),0)/100
  const net=offlineNet(list,dateInRange)
  return [['订单数',list.length],['期间收款',formatMoney(Math.round((net+refund)*100)/100)],['期间退款',formatMoney(refund)],['净收款',formatMoney(net)]]
})
const widths=computed(()=>{
  const result={created_at:145,tracking:220,tracking_no:190,cod:115,recipient:200,product:220,original:220,money:repair?150:170,unit:150,proof:150,archive:120,order_date:145,local_order_no:190,company_name:210,owner_name:130,collection_entity:170,total_amount:130,status_label:110,invoice_label:130}
  const ctx=document.createElement('canvas').getContext('2d');ctx.font='14px Arial'
  const key=repair?'tracking':'tracking_no'
  for(const r of rows.value)for(const line of value(r,key).split('\n'))result[key]=Math.max(result[key],Math.ceil(ctx.measureText(line).width)+40)
  return result
})
const pages=computed(()=>Math.max(1,Math.ceil(matches.value.length/100)))
const visible=computed(()=>matches.value.slice((page.value-1)*100,page.value*100))
watch(pages,n=>page.value=Math.min(n,page.value))
function filterChanged(){selected.value='';page.value=1}
const storageKey=()=>`${props.role||'finance'}OrderFilters:v1:${props.account()}:${props.kind}`
function readPresets(){
  try{const data=JSON.parse(localStorage.getItem(storageKey())||'[]');presets.value=Array.isArray(data)?data.filter(x=>x&&x.id&&x.name&&x.filters):[]}
  catch{presets.value=[]}
}
function persist(){localStorage.setItem(storageKey(),JSON.stringify(presets.value))}
function savePreset(){
  const snapshot={...filters.value},user=props.account()
  props.modal('保存筛选条件',props.input('name','名称','','text',true),async form=>{
    if(user!==props.account())return
    const name=String(form.get('name')).trim()
    if(!name||name.length>40)throw Error('名称需为1至40字')
    readPresets()
    if(presets.value.some(x=>x.name===name))throw Error('已有同名筛选')
    selected.value=requestId()
    presets.value.push({id:selected.value,name,filters:snapshot});persist()
  })
}
function applyPreset(item){filters.value={...defaults(),...item.filters};selected.value=item.id;page.value=1}
function removePreset(id){presets.value=presets.value.filter(x=>x.id!==id);persist()}
function selectPeriod(event){
  if(event.target.value==='custom'){event.target.value=filters.value.mode;dateDialog();return}
  filters.value.mode=event.target.value;filterChanged()
}
function dateDialog(){
  props.modal(offline?'订单／退款日期：指定范围':'建单时间：指定日期范围',[props.input('start','开始日期',filters.value.start,'date',true),props.input('end','结束日期',filters.value.end,'date',true)],async form=>{
    if(form.get('start')>form.get('end'))throw Error('结束日期不能早于开始日期')
    Object.assign(filters.value,{mode:'custom',start:form.get('start'),end:form.get('end')});filterChanged()
  })
}
let generation=0,owner='',flight=null,closeArchive=null,actionTicket=0
async function openDetail(row,archive=false){
  const ticket=++actionTicket,user=props.account()
  pending.value=row.id;error.value=''
  try{
    const endpoint=offline?'offline-archive':repair?(archive?'repair-archive':'repair-proofs'):'return-archive'
    const result=await props.client.get('/api/finance-orders/'+endpoint+'?id='+encodeURIComponent(row.id))
    if(ticket!==actionTicket||user!==props.account()||!props.host.getClientRects().length)return
    if(offline){detail.value=result}
    else if(repair&&archive){closeArchive?.();closeArchive=ReturnOrdersUI.openRepairArchive(result)}
    else if(repair){if(!result.items.length)throw Error('暂无收费凭证');AttachmentFiles.openGallery(result.items)}
    else{closeArchive?.();closeArchive=ReturnOrdersUI.openArchive(result)}
  }catch(e){if(ticket===actionTicket)error.value=e.message}
  finally{if(ticket===actionTicket)pending.value=''}
}
async function exportOrders(){
  if(exporting.value)return
  const ticket=generation
  exporting.value=true;error.value=''
  try{
    const result=await props.client.post('/api/finance-orders/'+props.kind+'/export',{ids:matches.value.map(r=>r.id)})
    if(ticket!==generation)return
    const bytes=Uint8Array.from(atob(result.content),c=>c.charCodeAt(0))
    const url=URL.createObjectURL(new Blob([bytes],{type:result.mimeType}))
    const link=document.createElement('a');link.href=url;link.download=result.filename;link.click()
    setTimeout(()=>URL.revokeObjectURL(url),60000)
  }catch(e){if(ticket===generation)error.value=e.message}
  finally{if(ticket===generation)exporting.value=false}
}
function reset(){
  detail.value=null;closeArchive?.();closeArchive=null;actionTicket++;generation++;flight=null;rows.value=[];owner=''
  pending.value='';exporting.value=false;filters.value=defaults();selected.value='';page.value=1;sorter.reset();sortRevision.value++
}
function load(){
  if(owner!==props.account()){reset();owner=props.account();readPresets()}
  if(flight)return flight
  const ticket=generation
  flight=(async()=>{
    try{const data=await props.client.get('/api/finance-orders/'+props.kind);if(ticket===generation){if(JSON.stringify(rows.value)!==JSON.stringify(data.items))rows.value=data.items;error.value=''}}
    catch(e){if(ticket===generation){rows.value=[];error.value=e.message}}
    finally{if(ticket===generation)flight=null}
  })()
  return flight
}
Object.assign(props.bridge,{load,reset,async refresh(){await load();if(error.value)throw Error(error.value)}})
onBeforeUnmount(reset)
</script>
<template>
<FinanceOfflineArchive v-if="detail" :order="detail" @close="detail=null"/>
<div class="panel" data-vue-module="finance-orders">
  <div class="fo-offline-summary" :style="{gridTemplateColumns:`repeat(${totals.length},minmax(0,1fr))`}"><div v-for="[label,total] in totals" :key="label"><b>{{total}}</b><span>{{label}}</span></div></div>
  <div class="fo-filters">
    <input data-filter="q" class="fo-search" aria-label="搜索订单" :placeholder="offline?'搜索订单号、客户、产品、客服':repair?'搜索单号、收件人、产品与问题':'搜索单号、原订单信息、型号'" v-model="filters.q" @input="filterChanged">
    <select v-if="!offline" data-filter="unit" :aria-label="repair?'维修单位':'供应商'" v-model="filters.unit" @change="filterChanged"><option value="">全部{{repair?'维修单位':'供应商'}}</option><option v-for="[id,name] in units" :key="id" :value="id">{{name}}</option></select>
    <select v-if="!repair&&!offline" data-filter="status" aria-label="订单状态" v-model="filters.status" @change="filterChanged"><option value="">全部状态</option><option value="waiting">待收件</option><option value="negotiating">协商中</option><option value="completed">已完结</option></select>
    <template v-if="offline">
      <select data-filter="owner" aria-label="归属客服" v-model="filters.owner" @change="filterChanged"><option value="">全部客服</option><option v-for="[id,name] in choices('owner_account')" :key="id" :value="id">{{name}}</option></select>
      <select data-filter="company" aria-label="收款主体" v-model="filters.company" @change="filterChanged"><option value="">全部主体</option><option v-for="[id,name] in choices('company_id')" :key="id" :value="id">{{name}}</option></select>
      <select data-filter="status" aria-label="订单状态" v-model="filters.status" @change="filterChanged"><option value="">全部状态</option><option value="normal">正常</option><option value="refunded">已退款</option></select>
      <select data-filter="method" aria-label="收款方式" v-model="filters.method" @change="filterChanged"><option value="">全部方式</option><option v-for="[id,name] in choices('payment_method')" :key="id" :value="id">{{name}}</option></select>
    </template>
    <select v-if="repair||offline" data-filter="invoice" aria-label="开票情况" v-model="filters.invoice" @change="filterChanged"><option value="">全部开票情况</option><option value="none">无需开票</option><option value="pending">未开票</option><option value="issued">已开票</option></select>
    <select data-filter="mode" :aria-label="offline?'订单／退款日期':'建单时间'" :value="filters.mode" @change="selectPeriod"><option v-for="(label,key) in periods" :key="key" :value="key">{{label}}</option></select>
    <button data-action="range" :hidden="filters.mode!=='custom'" @click="dateDialog">{{filters.start}} 至 {{filters.end}}</button>
    <button data-action="save" @click="savePreset">保存</button><button data-action="clear" @click="filters=defaults();filterChanged()">清除</button>
    <button data-action="export" class="fo-export" :disabled="exporting||!matches.length" @click="exportOrders">导出订单表</button>
  </div>
  <div class="saved-filters" data-saved :hidden="!presets.length"><span v-for="item in presets" :key="item.id" class="saved-filter" :class="{'is-selected':selected===item.id}">
    <button :data-use="item.id" @click="applyPreset(item)">{{item.name}}</button><button class="saved-filter-delete" :data-delete="item.id" :aria-label="'删除筛选：'+item.name" @click="removePreset(item.id)">×</button></span></div>
  <p class="error" data-error>{{error}}</p>
  <OrderTable><table data-pagination="server" data-vue-owned :style="{minWidth:columns.reduce((n,[k])=>n+widths[k],0)+'px'}">
    <colgroup><col v-for="[k] in columns" :key="k" :style="{width:widths[k]+'px'}"></colgroup>
    <thead><tr><th v-for="[k,label,time,plain] in columns" :key="k"><template v-if="plain">{{label}}</template><button v-else type="button" class="list-sort-button" :class="{'is-sorted': sorter.rules[0]?.key===k && sortRevision}" :data-list-sort="k" :aria-pressed="sorter.rules[0]?.key===k" @click="sorter.toggle(k)">{{label}} <span aria-hidden="true"><template v-if="time"><span :class="{'active-direction':sorter.rules[0]?.key===k&&sorter.rules[0].direction==='asc'}">↑</span><span :class="{'active-direction':sorter.rules[0]?.key===k&&sorter.rules[0].direction==='desc'}">↓</span></template><template v-else>↓</template></span></button></th></tr></thead>
    <tbody><tr v-for="r in visible" :key="r.id"><template v-for="[k] in columns" :key="k">
      <td v-if="k==='archive'"><button class="fo-proof" :data-archive="r.id" :disabled="pending===r.id" @click="openDetail(r)">完整档案</button></td>
      <td v-else-if="k==='proof'"><div class="fo-archive-actions"><button class="fo-proof" :data-archive="r.id" :disabled="pending===r.id" @click="openDetail(r,true)">完整档案</button><button class="fo-proof" :data-proof="r.id" :disabled="!r.proof_count||pending===r.id" :title="r.proof_count?'查看客户收费凭证':'暂无收费凭证'" @click="openDetail(r)">查看收费凭证</button></div></td>
      <td v-else-if="offline&&k==='product'" data-field="product"><div class="fo-product-line" tabindex="0" :data-cell-full-text="r.product_summary">{{r.product_summary||'—'}}</div><div v-if="r.product_notes" class="fo-product-line fo-product-notes" tabindex="0" :data-cell-full-text="r.product_notes">备注：{{r.product_notes}}</div></td>
      <td v-else data-full-display :data-field="k" :class="{'fo-money':k==='cod'||k==='money'&&repair}"><div class="fo-cell" tabindex="0" :data-cell-full-text="value(r,k)" :class="{'order-key-text':['local_order_no','tracking_no','status_label'].includes(k),'order-main-amount':k==='total_amount'}"><template v-if="k==='tracking'">退回：<span class="order-key-text">{{r.tracking_no||'-'}}</span>{{'\n'}}寄回：<span class="order-key-text">{{r.out_tracking||'-'}}</span></template><template v-else-if="k==='money'">{{repair?money(r.cost)+'/':'扣费：'+money(r.deduction)+'\n收客户：'}}<span class="order-main-amount">{{money(r.charge)}}</span></template><span v-else-if="k==='status_label'" class="order-status-chip">{{value(r,k)}}</span><template v-else>{{value(r,k)}}</template></div></td>
    </template></tr><tr v-if="!visible.length"><td :colspan="columns.length" class="empty">暂无订单</td></tr></tbody>
  </table>
  <template #pager><div class="pager"><span data-count>共 {{matches.length}} 条 · 第 {{page}} / {{pages}} 页</span><button data-action="prev" :disabled="page===1" @click="page--">上一页</button><button data-action="next" :disabled="page===pages" @click="page++">下一页</button></div></template></OrderTable>
</div>
</template>

<style scoped>
.fo-offline-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:16px 16px 0}.fo-offline-summary>div{padding:16px;background:#f5f8ff;border-radius:10px}.fo-offline-summary b,.fo-offline-summary span{display:block}.fo-offline-summary b{font-size:22px}.fo-offline-summary span{margin-top:6px;color:#78879d}
.fo-archive-actions{display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.fo-product-line{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.5}.fo-product-notes{color:#78879d}
@media(max-width:640px){.fo-offline-summary{margin:12px 12px 0}.fo-offline-summary>div{padding:10px}.fo-offline-summary b{font-size:17px}}
</style>
