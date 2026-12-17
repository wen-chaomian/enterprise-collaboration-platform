<script setup>
import {computed,onMounted,onBeforeUnmount} from 'vue'
import AttachmentThumb from '../../components/AttachmentThumb.vue'
const props=defineProps(['order']),emit=defineEmits(['close'])
const labels={local_order_no:'订单号',order_date:'订单日期',created_at:'建单时间',updated_at:'更新时间',company_name:'客户公司名/客户名',contact_name:'客户联系人',contact_channel:'联系渠道',wechat_id:'微信号',platform_customer_id:'客户 ID',contact_phone:'联系电话',contact_snapshot:'客户收件信息',owner_name:'归属客服',total_amount:'订单金额（元）',refunded_at:'退款时间',refund_amount:'退款金额（元）',invoice_type:'发票类型',invoice_title:'发票抬头',invoice_no:'发票号码',erp_order_no:'原关联单号',payment_date:'客户打款日期',delivery_date:'发货日期',contract_start_date:'合同开始日期',contract_end_date:'合同结束日期'}
const billing=computed(()=>props.order.billing_record||{})
const billingLabels={method:'收款方式',company:'收款主体',payer:'付款方',reference:'收款单号',shopName:'店铺名称',scanPayment:'是否扫码支付',invoiceEntity:'我司开票方',invoiceDetails:'客户开票资料'}
const invoice=computed(()=>({none:'无需开票',pending:'未开票',issued:'已开票'}[props.order.invoice_status]||'未开票'))
const groups=computed(()=>[['收款凭证',billing.value.proofs||[]],['发票凭证',[...(props.order.invoice_images||[]),...(billing.value.invoiceImages||[])]],['合同附件',props.order.contract_images||[]]])
function escape(e){if(e.key==='Escape'&&!document.querySelector('.media-gallery-content'))emit('close')}
onMounted(()=>document.addEventListener('keydown',escape));onBeforeUnmount(()=>document.removeEventListener('keydown',escape))
</script>
<template>
<Teleport to="body"><div class="fo-offline-overlay" @click.self="emit('close')"><section class="fo-offline-archive" role="dialog" aria-modal="true" aria-label="线下订单完整档案">
<header><h2>线下订单完整档案</h2><button class="link" aria-label="关闭完整档案" @click="emit('close')">✕</button></header>
<div class="fo-offline-body"><p>订单状态：{{order.refunded?'已退款':'正常'}}　开票情况：{{invoice}}</p>
<dl><template v-for="(label,key) in labels" :key="key"><template v-if="order[key]!==''&&order[key]!=null"><dt>{{label}}</dt><dd>{{order[key]}}</dd></template></template></dl>
<h3>产品明细</h3><div v-for="(p,i) in order.products" :key="i" class="fo-product"><p>{{p.info??[p.brand,p.product,p.model,p.quantity!=null?'× '+p.quantity+'件':''].filter(Boolean).join(' ')}}</p><p v-if="p.unitPrice!=null">单价：{{p.unitPrice}}</p><p>金额：{{p.amount??'—'}}</p><p v-if="p.notes">备注：{{p.notes}}</p></div>
<h3>收款与发票</h3><dl><template v-for="(label,key) in billingLabels" :key="key"><dt>{{label}}</dt><dd>{{billing[key]||'—'}}</dd></template></dl>
<template v-for="[label,items] in groups" :key="label"><h3>{{label}}</h3><div class="fo-files"><AttachmentThumb v-for="(item,i) in items" :key="i" :item="item" :items="items" :label="label+' '+(i+1)"/><span v-if="!items.length">暂无附件</span></div></template>
<h3>订单备注</h3><div v-for="note in order.note_entries||[]" :key="note.id"><p>{{note.text}}</p><small>{{note.time}} {{note.operator}}</small></div><p v-if="!order.note_entries?.length">{{order.notes||'暂无备注'}}</p>
<h3>操作记录</h3><details v-for="(entry,i) in order.timeline||[]" :key="i"><summary>{{entry.date}} {{entry.text}} {{entry.account}}</summary><p v-for="(change,key) in entry.changes||{}" :key="key" v-show="labels[key]">{{labels[key]}}：{{change.before||'—'}} → {{change.after||'—'}}</p></details>
</div></section></div></Teleport>
</template>
<style scoped>
.fo-offline-overlay{position:fixed;inset:0;background:#0006;z-index:1100;display:grid;place-items:center;padding:20px}.fo-offline-archive{background:white;border-radius:16px;width:min(1000px,95vw);max-height:90vh;display:flex;flex-direction:column;color:#172033}.fo-offline-archive header{display:flex;align-items:center;justify-content:space-between;padding:20px 26px;border-bottom:1px solid #e5eaf1}.fo-offline-archive h2{margin:0}.fo-offline-body{padding:24px;overflow:auto;white-space:pre-wrap}.fo-offline-body dl{display:grid;grid-template-columns:150px 1fr;gap:10px 20px}.fo-offline-body dt{color:#78879d}.fo-offline-body dd{margin:0;overflow-wrap:anywhere}.fo-files{display:flex;gap:12px;flex-wrap:wrap}.fo-files :deep(img){max-width:150px;max-height:120px;object-fit:contain}.fo-product{padding:10px 14px;background:#f5f8ff;border-radius:8px;margin-bottom:8px}.fo-product p{margin:5px 0}
@media(max-width:600px){.fo-offline-body dl{grid-template-columns:110px 1fr;gap:8px}.fo-offline-body{padding:16px}.fo-offline-archive header{padding:16px}}
</style>
