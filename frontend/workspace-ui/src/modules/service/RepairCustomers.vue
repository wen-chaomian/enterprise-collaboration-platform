<script setup>
import {ref,onBeforeUnmount} from 'vue'
import OrderTable from '../../components/OrderTable.vue'
const props=defineProps(['client','bridge','openOrder','switchTab'])
const query=ref(''),page=ref(1),total=ref(0),rows=ref([]),busy=ref(false),error=ref('')
const modal=ref(),customer=ref(''),historyPage=ref(1),historyTotal=ref(0),historyRows=ref([]),historyBusy=ref(false),historyError=ref('')
let serial=0,historySerial=0,timer
const endpoint=params=>'/api/repair-customers?'+new URLSearchParams(params)
async function load(){
  clearTimeout(timer)
  const ticket=++serial
  busy.value=true;error.value=''
  try{
    const result=await props.client.get(endpoint({q:query.value.trim(),page:page.value}))
    if(ticket!==serial)return
    page.value=result.page;rows.value=result.items;total.value=result.total
  }catch(e){if(ticket===serial){rows.value=[];error.value=e.message}}
  finally{if(ticket===serial)busy.value=false}
}
function search(){page.value=1;serial++;clearTimeout(timer);timer=setTimeout(load,200)}
function turn(delta){page.value+=delta;load()}
async function openHistory(id,p=1){
  const ticket=++historySerial
  customer.value=id;historyPage.value=p;historyError.value='';historyBusy.value=true
  if(!modal.value.open)modal.value.showModal()
  try{
    const result=await props.client.get(endpoint({mode:'history',customerId:id,page:p}))
    if(ticket===historySerial){historyRows.value=result.items;historyTotal.value=result.total;historyPage.value=result.page}
  }catch(e){if(ticket===historySerial){historyError.value=e.message;historyRows.value=[]}}
  finally{if(ticket===historySerial)historyBusy.value=false}
}
async function archive(id){
  const ticket=++historySerial
  try{
    const order=await props.client.get('/api/orders/'+encodeURIComponent(id))
    if(ticket!==historySerial||!modal.value?.open)return
    if(!order||order.deleted||order.mergedInto)throw Error('订单已移除，请刷新列表')
    modal.value.close();props.openOrder(order)
  }catch(e){if(ticket===historySerial)window.PlatformUI.error(e.message)}
}
function hide(){serial++;historySerial++;clearTimeout(timer);busy.value=false;if(modal.value?.open)modal.value.close()}
onBeforeUnmount(hide)
Object.assign(props.bridge,{load,hide})
</script>
<template>
<section data-vue-module="repair-customers">
  <div class="repair-customer-tabs"><button type="button" data-repair-tab="orders" @click="switchTab(false)">维修订单</button><button type="button" class="on" data-repair-tab="customers" @click="switchTab(true)">客户档案</button></div>
  <div class="repair-customer-tools"><input id="repairCustomerSearch" v-model="query" @input="search" placeholder="搜索客户ID、寄回信息" aria-label="搜索维修客户档案"></div>
  <OrderTable><table data-pagination="server" data-vue-owned><colgroup><col style="width:23%"><col><col style="width:90px"><col style="width:145px"></colgroup><thead><tr><th>客户ID</th><th>寄回信息</th><th>订单数</th><th>操作</th></tr></thead>
    <tbody><tr v-for="r in rows" :key="r.customerId"><td><span class="repair-customer-clip" :title="r.customerId">{{r.customerId}}</span></td><td><span class="repair-customer-clip" :title="r.recipientInfo">{{r.recipientInfo||'—'}}</span></td><td>{{r.orderCount}}</td><td><button class="link" :data-customer="r.customerId" @click="openHistory(r.customerId)">查看历史订单</button></td></tr><tr v-if="!rows.length&&!busy"><td colspan="4" class="repair-customer-empty">{{error||'暂无客户档案'}}</td></tr></tbody></table>
    <template #pager><nav class="platform-pagination"><span role="status">共 {{total}} 条 · 第 {{page}} / {{Math.max(1,Math.ceil(total/100))}} 页</span><button data-prev :disabled="busy||page<=1" @click="turn(-1)">上一页</button><button data-next :disabled="busy||page*100>=total" @click="turn(1)">下一页</button></nav></template>
  </OrderTable>
  <Teleport to="body"><dialog ref="modal" class="repair-customer-history" @close="historySerial++"><header><h2>{{customer}} · 历史维修订单</h2><button data-close aria-label="关闭" @click="modal.close()">×</button></header><div class="repair-customer-history-body"><table data-pagination="server" data-vue-owned><thead><tr><th>建单时间</th><th>退回快递单号</th><th>产品名称</th><th>操作</th></tr></thead><tbody><tr v-if="historyBusy"><td colspan="4">正在加载…</td></tr><template v-else><tr v-for="r in historyRows" :key="r.id"><td>{{r.created_at}}</td><td>{{r.tracking_no.startsWith('_draft:')?'待补单号':r.tracking_no}}</td><td><span class="repair-customer-clip" :title="r.product">{{r.product||'—'}}</span></td><td><button class="link" :data-order="r.id" @click="archive(r.id)">完整档案</button></td></tr><tr v-if="!historyRows.length"><td colspan="4">{{historyError||'暂无订单'}}</td></tr></template></tbody></table></div><nav class="platform-pagination"><span>共 {{historyTotal}} 条 · 第 {{historyPage}} / {{Math.max(1,Math.ceil(historyTotal/100))}} 页</span><button data-prev :disabled="historyBusy||historyPage<=1" @click="openHistory(customer,historyPage-1)">上一页</button><button data-next :disabled="historyBusy||historyPage*100>=historyTotal" @click="openHistory(customer,historyPage+1)">下一页</button></nav></dialog></Teleport>
</section>
</template>
