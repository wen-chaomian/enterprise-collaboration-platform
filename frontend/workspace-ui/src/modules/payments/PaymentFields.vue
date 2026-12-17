<script setup>
import {ref,computed,reactive} from 'vue'
import UnitPicker from '../../components/UnitPicker.vue'
const props=defineProps(['action','row','role','master','invoices','today','money'])
const r=props.row||{}
const form=reactive({
  requestType:r.request_type||'采购付款', amount:r.amount??'', purpose:props.row?r.purpose:'货款',
  orderDate:props.row?(r.order_date||r.created_at?.slice(0,10)):props.today,
  expectedDate:props.row?(r.expected_date||''):props.today, invoiceStatus:r.invoice_status||'pending',
  applicationNote:r.application_note||'', invoiceNo:r.invoice_no||'', note:''
})
const supplier=ref(r.supplier_id||''),company=ref(r.company_entity_id||''),account=ref(r.supplier_account_id||''),decision=ref('approved')
const isPaid=!!(r.status==='paid'||r.paid_at)
const accounts=computed(()=>{const list=props.master.suppliers.find(s=>s.id===supplier.value)?.accounts.filter(a=>a.enabled)||[];return isPaid&&supplier.value===r.supplier_id&&!list.some(a=>a.id===r.supplier_account_id)?[...list,{id:r.supplier_account_id,account_name:r.payee_account_info}]:list})
const accountChoices=computed(()=>accounts.value.map(a=>({
  id:a.id,
  name:[a.account_name,a.bank_name,a.bank_branch,a.account_no].filter(Boolean).join(' / ')
})))
const enabledSuppliers=computed(()=>{const list=props.master.suppliers.filter(s=>s.enabled);return isPaid&&!list.some(s=>s.id===r.supplier_id)?[...list,{id:r.supplier_id,name:r.payee_name}]:list}),enabledCompanies=computed(()=>{const list=props.master.companies.filter(c=>c.enabled);return isPaid&&r.company_entity_id&&!list.some(c=>c.id===r.company_entity_id)?[...list,{id:r.company_entity_id,name:r.payer_snapshot||'原付款单位'}]:list})
function selectSupplier(id){supplier.value=id;account.value=accounts.value.some(a=>a.id===r.supplier_account_id)?r.supplier_account_id:''}
</script>
<template>
<template v-if="action==='application'">
<label v-if="role==='finance'">订单日期 *<input name="orderDate" type="date" required v-model="form.orderDate"></label>
<label>申请类型<select name="requestType" v-model="form.requestType"><option v-for="name in ['采购付款','供应商货款','物流付款','其他付款']" :key="name">{{name}}</option></select></label>
<label>供应商 *<UnitPicker name="supplierId" label="供应商检索" :required="true" :units="enabledSuppliers" :model-value="supplier" @update:model-value="selectSupplier"/></label>
<label>收款账户 *<UnitPicker v-if="role==='finance'" :key="supplier" name="supplierAccountId" label="收款账户检索" item-label="账户" placeholder="输入关键词或下拉选择" :dropdown="true" :required="true" :units="accountChoices" v-model="account"/><select v-else name="supplierAccountId" v-model="account" required><option value="">请选择</option><option v-for="a in accounts" :key="a.id" :value="a.id">{{[a.account_name,a.bank_name,a.account_no].join(' / ')}}</option></select></label>
<template v-for="field in (role==='finance' ? ['purpose','amount'] : ['amount','purpose'])" :key="field">
  <label v-if="field==='purpose'" class="wide">付款用途 *<textarea name="purpose" required v-model="form.purpose"/></label>
  <label v-else>付款金额（元） *<input name="amount" type="number" min="0.01" step="0.01" data-payment-decimal required v-model="form.amount"></label>
</template>
<label>付款单位<UnitPicker name="companyEntityId" label="付款单位检索" :units="enabledCompanies" v-model="company"/></label>
<label>{{role==='finance'?'付款日期':'申请付款日期'}}<input name="expectedDate" type="date" v-model="form.expectedDate"></label>
<label>开票状态<select name="invoiceStatus" v-model="form.invoiceStatus"><option v-for="(label,key) in invoices" :key="key" :value="key">{{label}}</option></select></label>
<label class="wide">备注<textarea name="applicationNote" v-model="form.applicationNote"/></label>
<label v-if="!isPaid" class="wide">付款凭证{{(row?r.applicant_role:role)==='finance'?'':' *'}}<input name="files" type="file" accept="image/*,application/pdf" multiple><small>图片/PDF，最多50个，每个20MB</small></label>
<p v-if="isPaid" class="wide">保存后保留原付款状态、付款时间及凭证，记录本次修改。</p><p v-if="!isPaid&&r.attachments?.length" class="wide">不选择新附件时保留原附件。</p>
</template>
<template v-else>
<p class="wide">{{r.request_no}} · {{r.payee_name}} · {{money(r.amount)}}</p>
<p v-if="action==='delete'" class="wide">删除后移入财务回收站，可由财务恢复。</p>
<p v-if="action==='restore'" class="wide">恢复后回到删除前的处理状态。</p>
<template v-if="action==='review'">
<label>审核结果<select name="decision" v-model="decision"><option value="approved">通过</option><option value="rejected">退回</option></select></label>
<label>审核意见/退回原因<input name="note" v-model="form.note"></label>
<div class="wide formGrid" data-review-payment :hidden="decision!=='approved'"><label>付款方单位 *<select name="companyEntityId" v-model="company" :disabled="decision!=='approved'" :required="decision==='approved'"><option value="">请选择</option><option v-for="c in enabledCompanies" :key="c.id" :value="c.id">{{c.name}} / {{c.bank_account||'未填账户'}}</option></select></label></div>
</template>
<template v-if="action==='pay'"><dl class="wide"><dt>收款账户</dt><dd>{{r.payee_account_info}}</dd><dt>付款单位/账户</dt><dd>{{r.payer_snapshot||master.companies.find(c=>c.id===r.company_entity_id)?.name||'—'}}</dd></dl><label class="wide">付款凭证<input name="files" type="file" accept="image/*,application/pdf" multiple><small>图片/PDF，最多50个，每个20MB</small></label><label class="wide">付款备注<input name="note" v-model="form.note"></label></template>
<label v-if="action==='return'">退回原因 *<input name="note" v-model="form.note" required></label>
<template v-if="action==='invoice'"><label>开票状态<select name="invoiceStatus" v-model="form.invoiceStatus"><option v-for="(label,key) in invoices" :key="key" :value="key">{{label}}</option></select></label><label>发票号码<input name="invoiceNo" v-model="form.invoiceNo"></label></template>
</template>
</template>
