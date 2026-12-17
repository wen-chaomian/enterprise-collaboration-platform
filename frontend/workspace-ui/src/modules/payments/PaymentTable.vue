<script setup>
import {computed} from 'vue'
import OrderPreview from '../../components/OrderPreview.vue'
import OrderTable from '../../components/OrderTable.vue'
const props=defineProps(['model'])
const state=computed(()=>props.model.state)
const baseColumns=[
 ['申请时间/单号','created_at'],['申请人','applicant_name'],['供应商/用途','payee_name'],['付款单位','payer'],['金额',''],['付款时间','paid_at'],['状态','status'],['开票状态','invoice_status'],['备注',''],['操作','']
]
const columns=computed(()=>state.value.role==='finance'
  ? [...baseColumns.slice(0,3),['收款账户',''],...baseColumns.slice(3)]
  : baseColumns)
function columnKey(label){
  if(label==='收款账户')return 'payee_account_info'
  if(label==='付款时间')return '付款日期:5'
  if(label==='操作')return '操作:8'
  return label+':'+baseColumns.findIndex(([name])=>name===label)
}
function actions(row){
  const s=state.value,role=s.role
  const list=[['detail','查看详情'],['receipt','查看凭证']]
  if(s.trash)list.push(['restore','恢复订单'])
  else{
    if(role==='finance'&&['pending','returned'].includes(row.status))list.push(['review','审核'])
    if(role==='cashier'&&row.status==='approved')list.push(['pay','确认付款'],['return','退回','danger'])
    if(row.status==='rejected'&&row.applicant_account===s.account)list.push(['resubmit','修改重提'])
    if(role!=='cashier')list.push(['invoice','开票信息'])
    if(role==='finance'&&(row.status==='paid'||row.paid_at))list.push(['edit','修改'])
    if(row.status!=='paid'&&!row.paid_at){
      list.push(['edit','修改'])
      if(role!=='cashier')list.push(['delete','删除','danger'])
    }
  }
  const danger=list.find(button=>button[2]==='danger')
  let tail=[]
  if(danger){
    const partner=list.find(button=>button[0]===(danger[0]==='return'?'pay':'invoice'))
    tail=partner?[partner,danger]:[danger]
    for(const button of tail)list.splice(list.indexOf(button),1)
  }
  const lines=[]
  while(list.length){
    const first=list.shift(),line=[first]
    const i=first[1].length>=4?list.findIndex(b=>b[1].length<4):0
    if(i>=0&&list.length)line.push(list.splice(i,1)[0])
    lines.push(line)
  }
  if(tail.length)lines.push(tail)
  return lines
}
function sortFor(key){return state.value.sort.find(x=>x.key===key)}
</script>
<template>
<OrderTable><table data-payment-table="true" data-pagination="server" data-vue-owned style="min-width:1250px"><thead><tr>
  <th v-for="([label,key],i) in columns" :key="label" :data-column-key="columnKey(label)" :aria-sort="sortFor(key)?.direction==='asc'?'ascending':sortFor(key)?'descending':'none'">
    <button v-if="key" type="button" class="column-sort" :class="{'is-sorted':sortFor(key)}" data-sort-scope="payments" :data-sort-key="key" :aria-pressed="!!sortFor(key)">{{i===0&&state.role==='finance'?'订单日期/单号':label}} <span aria-hidden="true"><template v-if="['created_at','paid_at'].includes(key)"><span :class="{'active-direction':sortFor(key)?.direction==='asc'}">↑</span><span :class="{'active-direction':sortFor(key)?.direction==='desc'}">↓</span></template><template v-else>↓</template></span></button><template v-else>{{label}}</template>
  </th>
</tr></thead>
<tbody id="rows"><tr v-for="row in state.rows" :key="row.id">
  <td>{{state.applicationDate(row)}}<small>{{row.request_no}}<span v-if="state.needsAction(row)" class="payment-action-badge">待处理</span></small></td>
  <td><OrderPreview>{{row.applicant_name}}</OrderPreview></td><td><OrderPreview><b>{{row.payee_name}}</b><small>{{row.purpose}}</small></OrderPreview></td>
  <td v-if="state.role==='finance'"><OrderPreview>{{row.payee_account_info||'—'}}</OrderPreview></td>
  <td><OrderPreview>{{state.payer(row)}}</OrderPreview></td><td><b>{{state.money(row.amount)}}</b></td>
  <td class="payment-time"><div class="platform-cell-preview"><template v-for="(part,i) in state.paidTime(row).split(' ')" :key="i"><br v-if="i">{{part}}</template></div></td>
  <td><span class="pill order-status-chip" :class="row.status">{{state.states[row.status]||row.status}}</span></td>
  <td>{{state.invoices[row.invoice_status]}}</td><td class="payment-text"><OrderPreview>{{row.application_note}}</OrderPreview></td>
  <td class="actions platform-action-cell"><div v-for="line in actions(row)" class="payment-action-row" :class="{'platform-danger-actions':line.some(button=>button[2]==='danger')}" :key="line[0][0]"><button v-for="[key,label,css] in line" :key="key" :class="css" :data-action="key" :data-id="row.id">{{label}}</button></div></td>
</tr><tr v-if="!state.rows.length"><td :colspan="columns.length" class="empty">暂无付款申请</td></tr></tbody></table>
<template #pager><div class="pager payment-pager"><span id="pageInfo">第 {{state.page}} / {{state.pages}} 页</span><button id="prev" :disabled="state.page===1" @click="state.turn(-1)">上一页</button><button id="next" :disabled="state.page===state.pages" @click="state.turn(1)">下一页</button></div></template>
</OrderTable>
</template>
