<script setup>
import {ref} from 'vue'
import {apiRequest} from './api.js'
import {billingFilters} from './filter-state.js'
import BillingRange from './BillingRange.vue'
import BillingRows from './BillingRows.vue'
import Statistics from './Statistics.vue'
const props=defineProps(['billing','statistics'])
const exporting=ref(false)
async function exportBilling(){
  if(exporting.value||!props.billing||props.billing.loading||props.billing.error)return
  const ids=props.billing.rows.map(row=>row.id)
  exporting.value=true
  let link,url
  try{
    const result=await apiRequest('/api/orders/billing-export',{method:'POST',feedback:false,body:JSON.stringify({ids})})
    const bytes=Uint8Array.from(atob(result.content),char=>char.charCodeAt(0))
    url=URL.createObjectURL(new Blob([bytes],{type:result.mimeType}))
    link=document.createElement('a');link.href=url;link.download=result.filename
    document.body.appendChild(link);link.click()
    PlatformUI.success(`已导出 ${result.orderCount} 条收款记录`)
  }catch(error){PlatformUI.error(error.message||'导出失败，请稍后重试')}
  finally{link?.remove();if(url)setTimeout(()=>URL.revokeObjectURL(url),60000);exporting.value=false}
}
const headers=[['收款时间','chargedAt'],['快递单号 / 产品','tracking'],['客户信息','address'],['负责人','ownerService'],['维修业绩'],['收款方式','paymentMethod'],['开票状态','invoiceStatus'],['凭证']]
function applyRange(dates,mode){window.applyServiceBillingRange?.(dates,mode)}
function changed(){window.renderBilling?.()}
</script>
<template>
<section id="billingPage" class="subpage">
<div id="billingSummary" class="billing-summary"></div>
<div class="billing-tools">
<select id="billingInvoice" v-model="billingFilters.invoice" @change="changed" aria-label="开票状态"><option value="all">全部开票状态</option><option value="none">无需开票</option><option value="pending">未开票</option><option value="issued">已开票</option></select>
<BillingRange @apply="applyRange"/>
<select id="billingPayment" v-model="billingFilters.payment" @change="changed" aria-label="收款方式显示范围"><option value="excludeOnline">隐藏线上支付</option><option value="all">全部显示</option></select>
<select id="billingGroup" v-model="billingFilters.group" @change="changed"><option value="month">按月统计</option><option value="week">按周统计</option></select>
<select id="billingCompany" v-model="billingFilters.company" @change="changed" aria-label="收款公司"><option value="all">全部收款公司</option><option v-for="company in billing?.companies || []" :key="company.value" :value="company.value">{{company.label}}</option></select><button id="billingExport" class="cancel" :disabled="exporting||!billing||billing.loading||!!billing.error" @click="exportBilling">{{exporting?'正在导出…':'导出收款与开票'}}</button></div>
<div class="panel billing-table">
<table data-vue-rows>
<thead>
<tr><th v-for="[label,key] in headers" :key="label">
<button v-if="key" type="button" class="billing-sort" :data-key="key" :aria-pressed="billing?.sort.key===key" :class="{'is-sorted':billing?.sort.key===key}"
 :title="(billing?.sort.key===key?'当前排序；':'')+(key==='chargedAt'?'倒序、正序、取消排序':'相同及相近内容集中排列，再次点击取消')" @click="billing?.changeSort(key)">{{label}}
 <template v-if="key==='chargedAt'"><span v-for="[dir,arrow] in [['asc','↑'],['desc','↓']]" :key="dir" :data-direction="dir" :class="{'active-direction':billing?.sort.key===key&&billing.sort.direction===dir}">{{arrow}}</span></template><template v-else>↓</template>
</button><template v-else>{{label}}</template></th></tr></thead>
<tbody id="billingRows"><BillingRows v-if="billing" :model="{state:billing}"/></tbody></table></div>
<div class="panel" style="margin-top:18px;padding:20px">
<h2>业绩统计</h2>
<div id="billingStats"></div></div></section>
<section id="statisticsPage" class="subpage">
<div class="stats-hero">
<div>
<h2>售后数据统计</h2><p>快速了解工单数量、处理进度和维修费用</p></div><span id="statisticsPeriod" class="stats-period"></span></div>
<div id="metricGrid" class="metric-grid"><Statistics v-if="statistics" :model="{state:statistics}"/></div>
<div class="panel unit-panel">
<h2>维修单位工单分布</h2><p>按当前订单筛选范围统计</p>
<div id="unitStats"></div></div></section>
<section id="refundPage" class="subpage"></section>
</template>
