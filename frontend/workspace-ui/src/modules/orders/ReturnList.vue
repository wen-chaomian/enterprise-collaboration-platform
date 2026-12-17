<script setup>
import {computed} from 'vue'
import OrderPreview from '../../components/OrderPreview.vue'
import OrderTable from '../../components/OrderTable.vue'
const props=defineProps(['model'])
const state=computed(()=>props.model.state)
const columns=computed(()=>{
  const s=state.value
  return [['created_at','日期'],['tracking_no','退货单号'],
    ...(s.original?[['original_order_info','原订单信息']]:[]),...(s.service?[['supplier_name','供应商']]:[]),
    ['products','型号规格 / 数量'],...(!s.service?[['creator_name','退货申请人']]:[]),
    ...(s.reason?[['reason',s.service?'退货原因 / 内部备注':'退货原因']]:[]),
    ['status','订单状态'],...(s.service?[['fees','收费信息']]:[]),['actions','操作']]
})
</script>
<template><OrderTable :key="columns.map(c=>c[0]).join(',')"><table data-pagination="server" data-vue-owned :data-column-key="'return-orders-'+(state.service?'service':'supplier')"><thead><tr><th v-for="[key,label] in columns" :key="key" :data-column-width="key==='products'?190:undefined" :class="{'return-operation':key==='actions'}" :aria-sort="state.rule?.key===key?(state.rule.direction==='asc'?'ascending':'descending'):'none'">
  <template v-if="['actions','fees'].includes(key)">{{label}}</template><button v-else type="button" class="list-sort-button" :class="{'is-sorted':state.rule?.key===key}" :data-list-sort="key" :aria-pressed="state.rule?.key===key" @click="state.sort(key)">{{label}} {{key==='created_at'?'↑↓':'↓'}}</button>
</th></tr></thead><tbody data-rows>
<tr v-for="x in state.rows" :key="x.id"><td><template v-if="x.urgent"><span class="return-urgent">加急</span><br></template>{{state.date(x.created_at)}}</td>
<td class="tracking-cell"><span class="return-tracking tracking-number order-key-text">{{x.tracking_no}}</span><span v-if="x.deleted_at" style="color:#c43b32;font-weight:600;margin-left:6px;white-space:nowrap">已删除</span><small class="received-date">签收日期：{{x.received_date||'—'}}</small></td>
<td v-if="state.original"><OrderPreview>{{x.original_order_info||'—'}}</OrderPreview></td><td v-if="state.service"><OrderPreview>{{x.supplier_name}}</OrderPreview></td>
<td><OrderPreview><div v-for="(p,i) in x.products" :key="i"><span class="return-product-name">{{p.model}}</span> × {{p.quantity}}件</div></OrderPreview></td>
<td v-if="!state.service"><OrderPreview>{{x.creator_name}}</OrderPreview></td><td v-if="state.reason"><OrderPreview><div class="return-wrap">{{x.reason}}</div><small v-if="state.service" class="return-wrap">{{x.notes}}</small></OrderPreview></td>
<td><span class="return-status order-status-chip" :class="x.status">{{state.names[x.status]}}</span><small v-if="x.status==='negotiating'" class="return-awaiting">{{x.proposal_status==='pending'?'待客服确认':x.proposal_status==='rejected'?'客服已拒绝，待供应商处理':'待供应商提交'}}</small></td>
<td v-if="state.service"><div style="white-space:nowrap">扣费金额：{{x.deduction_amount==null?'—':state.money(x.deduction_amount)}}</div><div style="white-space:nowrap">向客户收取金额：<span class="order-main-amount">{{x.customer_charge_amount==null||x.customer_charge_amount===''?'—':state.money(x.customer_charge_amount)}}</span></div></td>
<td class="return-operation"><div class="return-row-actions">
  <div class="return-row-links" :class="{'return-repair-pair':!state.service}" data-preserve-action-pair>
    <template v-if="state.service&&!state.readOnly&&!x.deleted_at&&x.status!=='completed'"><button :data-urgent="x.id">{{x.urgent?'取消加急':'加急置顶'}}</button><button :data-edit-order="x.id">编辑</button></template>
    <button :data-archive="x.id">完整档案</button>
    <template v-if="!state.readOnly&&!x.deleted_at&&x.status!=='completed'"><button v-if="state.service" class="return-delete" :data-delete-return="x.id">删除</button><button v-else class="return-negotiate" :data-negotiate-order="x.id">协商扣费</button></template>
  </div>
  <template v-if="!state.readOnly&&!x.deleted_at&&x.status!=='completed'"><div v-if="!state.service" class="return-list-receive"><button class="primary return-process-button" :data-refund-order="x.id">确认收货并退款</button></div><button v-else-if="x.proposal_status==='pending'" class="primary return-process-button" :data-process="x.id">确认扣费方案</button></template>
</div></td></tr><tr v-if="!state.rows.length"><td :colspan="columns.length" class="return-empty">{{state.error||'暂无符合条件的退货订单'}}</td></tr>
</tbody></table><template #pager><div class="return-paging"><span data-page role="status">第 {{state.page}} / {{Math.max(1,Math.ceil(state.total/100))}} 页</span><button data-prev :disabled="state.page<=1" @click="state.turn(-1)">上一页</button><button data-next :disabled="state.page*100>=state.total" @click="state.turn(1)">下一页</button></div></template></OrderTable></template>
