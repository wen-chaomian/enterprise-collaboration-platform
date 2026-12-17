<script setup>
import {nextTick,ref,shallowRef} from 'vue'
import OfflineTable from './OfflineTable.vue'
import ContractPreview from './ContractPreview.vue'
import OfflineForms from './OfflineForms.vue'
import OfflineProducts from './OfflineProducts.vue'
import {onMounted,onBeforeUnmount} from 'vue'
import css from './offline.css?inline'
let style
onMounted(()=>{style=document.createElement('style');style.textContent=css;document.head.append(style)})
onBeforeUnmount(()=>style?.remove())
const controls=shallowRef(null)
function bindControls(value){controls.value=value}
const contract=shallowRef(null)
function showContract(order){contract.value=order}
const companies=shallowRef([]),hideCompanies=ref(false),customerSummary=shallowRef(null)
function setCompanies(names,hidden){companies.value=names;hideCompanies.value=hidden}
function setCustomerSummary(summary){customerSummary.value=summary}
const notes=shallowRef([])
function setNotes(entries){notes.value=[...entries].reverse()}
const table=shallowRef(null),actions=shallowRef(null),products=shallowRef(null),productsKey=ref(0)
function showTable(state){table.value=state}
async function showForms(value){actions.value=value;await nextTick()}
async function showProducts(items,money){
  const bridge={}
  productsKey.value++
  products.value={items,money,bridge}
  await nextTick()
  return bridge
}
function hideProducts(){products.value=null}
defineExpose({bindControls,setCompanies,setCustomerSummary,showContract,setNotes,showTable,showForms,showProducts,hideProducts})
</script>
<template>
<section id="offlinePage" class="subpage" @click="controls?.click($event)">
<div class="offline-hero"><div><h1>线下客户与订单</h1></div><div class="offline-hero-actions"><button class="cancel" id="offlineExport" @click="controls?.export()" title="导出当前筛选的全部订单，不限当前页，不含金额及附件">导出订单表</button><button class="primary" id="offlineNewOrder" @click="controls?.create()">＋ 新建订单</button></div></div>
    <div class="offline-summary" id="offlineSummary"></div>
    <div class="panel"><div class="offline-tabs"><button class="on" data-off-tab="orders">线下订单</button><button data-off-tab="customers">客户档案</button></div>
    <div class="offline-tools"><input id="offlineSearch" :value="controls?.state.q" @input="controls.state.q=$event.target.value; controls.search()" aria-label="搜索线下订单/客户" placeholder="搜索客户公司名/客户名、产品/订单号"><select id="offlineStatusFilter" :value="controls?.state.status" @change="controls.state.status=$event.target.value; controls.filter()" aria-label="订单状态"><option value="all">全部订单状态</option><option value="normal">正常</option><option value="refunded">已退款</option></select><select id="offlineInvoiceFilter" :value="controls?.state.invoice" @change="controls.state.invoice=$event.target.value; controls.filter()"><option value="all">全部开票状态</option><option value="none">无需开票</option><option value="pending">未开票</option><option value="issued">已开票</option></select><select id="offlineCompanyFilter" :value="controls?.state.company" @change="controls.state.company=$event.target.value; controls.filter()" aria-label="收款公司筛选" :hidden="hideCompanies"><option value="">全部收款公司</option><option v-for="name in companies" :key="name.value" :value="name.value">{{name.label}}</option></select><div class="offline-date-tools" id="offlineDateTools"><select id="offlineDatePreset" :value="controls?.state.mode" @change="controls.state.mode=$event.target.value; controls.selectDate()" aria-label="订单日期筛选"><option value="all">全部日期</option><option value="today">今日</option><option value="yesterday">昨日</option><option value="lastWeek">上周</option><option value="week">本周</option><option value="month">本月</option><option value="lastMonth">上个月</option><option value="custom">手动指定范围</option></select><button type="button" id="offlineDateEdit" @click="controls?.openDate()" class="offline-date-edit" hidden>修改</button></div></div>
    <dialog id="offlineDateDialog" class="offline-date-dialog" aria-labelledby="offlineDateTitle"><form id="offlineDateForm" @submit.prevent="controls?.saveDate($event)"><h3 id="offlineDateTitle">指定日期范围</h3><label>开始日期 *<input type="date" id="offlineDateStart" :value="controls?.state.start" @change="controls.state.start=$event.target.value; controls.filter()" aria-label="开始日期" max="9999-12-31" required></label><label>结束日期 *<input type="date" id="offlineDateEnd" :value="controls?.state.end" @change="controls.state.end=$event.target.value; controls.filter()" aria-label="结束日期" max="9999-12-31" required></label><p id="offlineDateError" class="offline-date-error" role="status"></p><div class="date-actions"><button type="button" class="cancel" id="offlineDateCancel" @click="controls?.cancelDate()">取消</button><button type="submit" class="primary">确定</button></div></form></dialog>

    <dialog id="offlineRefundDialog" class="offline-refund-dialog" aria-labelledby="offlineRefundTitle"><button type="button" id="offlineRefundCancel" @click="controls?.cancelRefund()" class="link" aria-label="关闭退款确认" style="float:right">×</button><h3 id="offlineRefundTitle">确认已退款</h3><p id="offlineRefundDescription"></p><p>请确认已完成该订单的全额退款。确定后将标记“已退款”，并按退款日期从对应期间的收款总额中扣除。</p><p id="offlineRefundError" class="offline-date-error" role="status"></p><div class="offline-actions"><button type="button" id="offlineRefundConfirm" @click="controls?.refund()" class="primary">确定已退款</button></div></dialog>
    <div id="offlineCompanySummary" hidden class="offline-sticky"><template v-if="customerSummary"><div class="company-title">{{customerSummary.customer.company_name}}<small>客户编号：{{customerSummary.customer.customer_no||''}}</small><small>{{customerSummary.channel}} {{customerSummary.contact||''}}</small></div><div><small>消费总金额</small><b>{{customerSummary.total}}</b></div><button :data-off-invoices="customerSummary.customer.id"><small>发票总记录 · 点击查看</small><b>{{customerSummary.invoices}} 条</b></button><button class="link" :data-off-new="customerSummary.customer.id">新建订单</button><button class="link" id="offlineBackCompanies">返回客户列表</button></template></div><div id="offlineTableHost" class="offline-table"><OfflineTable v-if="table" :model="{state:table}"/></div></div>
</section>
<section id="returnOrdersPage" hidden></section>
<ContractPreview v-if="contract" :order="contract" @close="contract=null"/>
<OfflineForms v-if="actions" :actions="actions" :notes="notes"/>
<Teleport v-if="products" to="#offlineProducts"><OfflineProducts :key="productsKey" v-bind="products"/></Teleport>
</template>
