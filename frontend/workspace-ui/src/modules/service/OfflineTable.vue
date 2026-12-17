<script setup>
import {ref,computed,watch} from 'vue'
import OrderPreview from '../../components/OrderPreview.vue'
import OrderTable from '../../components/OrderTable.vue'
const props=defineProps(['model'])
const state=computed(()=>props.model.state),page=ref(1)
const pages=computed(()=>Math.max(1,Math.ceil(state.value.rows.length/100)))
const visible=computed(()=>state.value.rows.slice((page.value-1)*100,page.value*100))
watch(()=>state.value.filterKey,()=>page.value=1);watch(pages,n=>page.value=Math.min(page.value,n))
const customers=computed(()=>state.value.kind==='customers')
const columns=computed(()=>customers.value?[['customer_no','客户编号'],['company_name','客户公司名/客户名'],['contact_channel','联系渠道 / 收件信息'],['','订单数'],['','消费总金额'],['','操作']]:[['date','订单日期 / 单号'],['customer','客户资料'],['product','产品记录'],['receiver','收款方'],['invoice','发票'],['status','订单状态'],['','操作']])
const refunded=x=>!!(x.refunded||x.refunded_at)
</script>
<template>
<Teleport to="#offlineSummary"><template v-for="[key,label,count] in state.stats" :key="key"><button v-if="key==='pending'||key==='refunded'" type="button" class="card" :class="{on:state.summaryFilter===key}" :data-off-summary="key" :aria-pressed="state.summaryFilter===key"><b>{{count}}</b><span>{{label}}</span></button><div v-else class="card"><b>{{count}}</b><span>{{label}}</span></div></template></Teleport>
<OrderTable :key="state.kind"><table data-vue-owned data-pagination="server"><thead id="offlineHead"><tr><th v-for="([key,label],i) in columns" :key="label" :data-column-id="customers?undefined:key||'actions'" :aria-sort="key?(state.sort===key?(state.direction===1?'ascending':'descending'):'none'):undefined">
  <button v-if="key&&key!=='status'" type="button" :class="customers?'list-sort-button':'offline-sort'" :data-off-sort="customers?undefined:key" :data-list-sort="customers?key:undefined" :aria-pressed="state.sort===key" @click="customers&&state.sortCustomer(key)">{{label}} <span aria-hidden="true">{{key==='date'?'↑↓':'↓'}}</span></button><template v-else>{{label}}</template>
</th></tr></thead><tbody id="offlineRows">
<tr v-for="x in visible" :key="x.id">
  <template v-if="customers"><td>{{x.customer_no}}</td><td><button class="offline-row-company offline-single-line" :data-off-company="x.id">{{x.company_name}}</button></td><td>{{state.channel(x)||'-'}}<small>{{x.contact_channel==='微信'?x.wechat_id:x.platform_customer_id}}</small><small>{{x.contact_info||'-'}}</small></td><td>{{x.count}}</td><td>{{state.money(x.paidTotal)}}</td><td><button class="link" :data-off-company="x.id">查看历史订单</button></td></template>
  <template v-else>
    <td>{{state.date(x.order_date||x.created_at)}}<small class="order-key-text">{{x.local_order_no}}</small></td>
    <td><OrderPreview><b class="offline-single-line">{{x.company_name||x.contact_name||'未填写公司'}}</b><small>{{state.channel(x)}} {{x.contact_channel==='微信'?x.wechat_id:x.platform_customer_id}}</small><small>{{x.contact_snapshot}}</small></OrderPreview></td>
    <td><OrderPreview><template v-for="(p,i) in x.products||[]" :key="i"><br v-if="i">{{p.info!==undefined?p.info:[p.brand,p.product,p.model].filter(Boolean).join(' ')+' × '+p.quantity+'件'}}</template><template v-if="!x.products?.length">未填写产品信息</template><small v-else>合计 <span class="order-main-amount">{{state.money(x.total_amount)}}</span></small></OrderPreview></td>
    <td><OrderPreview><b class="offline-single-line">{{x.billing_record?.company||'未填写收款主体'}}</b></OrderPreview></td>
    <td><OrderPreview><span class="invoice-pill offline-single-line" :class="state.invoiceState(x.invoice_status)">{{state.invoiceNames[state.invoiceState(x.invoice_status)]}}</span><span v-if="state.hasInvoice(x)" style="margin-left:8px;white-space:nowrap" title="开票时间">{{state.invoiceDate(x)}}</span><small v-if="state.hasInvoice(x)&&x.invoice_type">{{x.invoice_type}}</small><small>{{x.invoice_no}}</small><small style="white-space:pre-wrap">{{state.invoiceDetails(x)}}</small></OrderPreview></td>
    <td><span class="order-status-chip" :class="{'offline-refunded':refunded(x)}">{{refunded(x)?'已退款':'正常'}}</span><small v-if="x.refunded_at" :title="'退款：'+state.date(x.refunded_at)">退款：{{state.date(x.refunded_at)}}</small></td>
    <td><div class="offline-actions offline-list-actions">
      <div class="platform-action-row"><button class="link" :class="{'offline-contract-empty':!x.contract_images?.length}" :data-off-contract="x.id" :title="x.contract_images?.length?'查看合同':'暂无合同图片'">查看合同</button><button class="link" :data-off-copy="x.id">复制</button></div>
      <div class="platform-action-row"><button class="link" :data-off-edit="x.id">完整档案／编辑</button></div>
      <div class="platform-action-row platform-final-action-pair"><button class="link" :data-off-bill="x.id">收款与发票</button><button v-if="!refunded(x)" class="link offline-refund-button" :data-off-refund="x.id">退款</button></div>
    </div></td>
  </template>
</tr><tr v-if="!visible.length"><td colspan="6" class="empty">{{state.message||(customers?'暂无客户档案':'暂无订单')}}</td></tr>
</tbody></table><template #pager><nav class="platform-pagination"><span role="status">第 {{page}} / {{pages}} 页</span><button data-page-prev :disabled="page===1" @click="page--">上一页</button><button data-page-next :disabled="page===pages" @click="page++">下一页</button></nav></template></OrderTable>
</template>
