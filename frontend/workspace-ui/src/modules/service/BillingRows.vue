<script setup>
import OrderPreview from '../../components/OrderPreview.vue'
import {computed} from 'vue'
const props=defineProps(['model']),s=computed(()=>props.model.state)
const complete=x=>x.customerFinalFee!==''&&x.customerFinalFee!=null
const charged=x=>(x.customerChargeAmount??x.customerFinalFee)!==''&&(x.customerChargeAmount??x.customerFinalFee)!=null&&x.chargedAt
const issued=x=>['issued','delivered'].includes(x.invoiceStatus)
const money=v=>v!==''&&v!=null?'¥'+Number(v):'-'
</script>
<template>
<Teleport to="#billingSummary"><div v-for="[v,l] in s.summary" :key="l" class="billing-card"><b>{{v}}</b><span>{{l}}</span></div></Teleport>
<Teleport to="#billingStats"><p v-for="[k,v] in s.periods" :key="k"><b>{{k}}</b>：¥{{v}}</p><p v-if="!s.periods.length" class="small">暂无业绩数据</p></Teleport>
<tr v-for="x in s.rows" :key="x.id"><td class="billing-collected-time"><template v-if="charged(x)"><template v-for="(t,i) in s.date(x.chargedAt).split(' ')" :key="i"><br v-if="i">{{t}}</template></template></td>
<td class="billing-tracking" data-full-display><b class="tracking-number order-key-text">{{x.tracking}}</b><small class="billing-product" :title="x.product||'-'">{{x.product||'-'}}</small></td><td class="billing-customer" style="white-space:pre-wrap"><OrderPreview><b>{{x.address||'-'}}</b></OrderPreview></td><td><OrderPreview>{{x.ownerService||'未分配'}}</OrderPreview></td>
<td class="billing-money" data-full-display><div style="white-space:nowrap">向客户收取：<b class="order-main-amount" v-if="complete(x)">{{money(x.customerFinalFee)}}</b><b v-else style="color:#c43b32">待补录</b></div><div style="white-space:nowrap">维修成本：{{money(x.repairCost)}}</div><button v-if="!complete(x)" class="pay" @click="s.supplement(x)">补录收款资料</button></td>
<td>{{x.paymentMethod||'-'}}</td><td><template v-if="complete(x)"><b>{{x.invoiceStatus==='none'?'无需开票':issued(x)?'已开票':'未开票'}}</b><button v-if="x.invoiceStatus!=='none'&&!issued(x)" class="pay" @click="s.invoice(x.id)">标记已开票</button></template><template v-else>-</template></td><td><button v-if="complete(x)" class="link" @click="s.proof(x.id)">查看 {{x.chargeProofCount??x.chargeProofImages?.length??0}} 张</button><template v-else>-</template></td></tr>
<tr v-if="!s.rows.length"><td colspan="8" class="empty">{{s.error||(s.loading?'正在加载收款记录…':'当前范围暂无收款记录')}}<button v-if="s.error" class="link" @click="s.retry">重新加载</button></td></tr>
</template>
