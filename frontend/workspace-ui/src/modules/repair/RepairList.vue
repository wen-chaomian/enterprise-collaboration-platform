<script setup>
import {ref,computed,watch} from 'vue'
import OrderPreview from '../../components/OrderPreview.vue'
import OrderTable from '../../components/OrderTable.vue'
import OrderMessage from '../../components/OrderMessage.vue'
import PlanCell from './PlanCell.vue'
const props=defineProps(['model']),state=computed(()=>props.model.state)
const page=ref(1),pages=computed(()=>Math.max(1,Math.ceil(state.value.rows.length/100)))
const visible=computed(()=>state.value.rows.slice((page.value-1)*100,page.value*100))
watch(pages,n=>page.value=Math.min(page.value,n))
watch(()=>state.value.filterKey,()=>page.value=1)
const date=k=>state.value.date(k)||''
const diagnosis=x=>x.diagnosis||x.supplierDiagnosis||x.damageNote||'—'
const cod=x=>x.status!==4&&x.codAmount!==''&&x.codAmount!=null
const columns=computed(()=>[...state.value.times.map(k=>[k,state.value.timeLabels[k],true]),['trackingNo','快递单号'],['product','客户型号 / 问题'],['ownerService','归属客服'],['repairPlanAt','维修方案',true],['','沟通信息'],['','检测说明'],['status','状态 / 待办'],['','操作']])
</script>
<template>
<Teleport to="#stats"><button v-for="g in state.groups" :key="g.key" type="button" class="stat" :class="{selected:g.selected}" :aria-pressed="g.selected" @click="state.select(g.key)"><small>{{g.label}}</small><span class="repair-stat-values"><b>{{g.count}}</b><span v-if="g.unread" class="repair-stat-unread" :aria-label="`${g.label}未读消息 ${g.unread} 条`">未读 {{g.unread}}</span></span></button></Teleport>
<div v-if="!visible.length" class="empty"><b>暂无符合条件的订单</b><p>可调整状态、时间/搜索条件</p></div>
<template v-else>
<OrderTable :key="state.times.join(',')"><table class="order-table" aria-label="维修订单列表" data-vue-owned data-pagination="server"><colgroup><col v-for="k in state.times" :key="k" class="time-col"><col v-for="name in ['number','product','owner','plan','communication','diagnosis','state','action']" :key="name" :class="name+'-col'"></colgroup><thead><tr><th v-for="[key,label,time] in columns" :key="label" :data-column-key="state.times.includes(key)?'repair-'+key:undefined" :aria-sort="key && state.sort?.key===key ? (state.sort.direction===1?'ascending':'descending') : undefined"><button v-if="key" type="button" :class="time?'order-time-sort':'list-sort-button'" :data-plan-sort="key==='repairPlanAt'?'':undefined" :data-repair-time-sort="key==='repairPlanAt'?undefined:key" :aria-pressed="state.sort?.key===key">{{label}} <span v-if="time" :style="{fontWeight:state.sort?.key===key&&state.sort.direction===1?700:400}">↑</span><span :style="{fontWeight:state.sort?.key===key&&state.sort.direction===-1?700:400}">↓</span></button><template v-else>{{label}}</template></th></tr></thead>
<tbody><tr v-for="x in visible" :key="x.id" :class="{'urgent-row':x.urgent}">
<td v-for="(k,i) in state.times" :key="k" class="communication-order-time"><template v-if="i===0&&x.urgent"><b class="urgent-tag">加急</b><br></template><template v-for="(t,n) in date(x[k]).split(' ')" :key="n"><br v-if="n">{{t}}</template></td>
<td class="tracking-cell"><template v-if="!state.times.length&&x.urgent"><b class="urgent-tag">加急</b><br></template><button class="order-link tracking-number order-key-text" :data-open-order="x.id">{{x.trackingNo}}</button><span v-if="cod(x)" class="vue-repair-cod">到付 ¥{{x.codAmount}}</span><span v-if="x.deleted" class="vue-repair-deleted">已删除</span></td>
<td><OrderPreview><b>客户型号：{{x.product||'未填写'}}</b><small>{{x.reason}}</small></OrderPreview></td><td><OrderPreview>{{x.ownerService||'未分配'}}</OrderPreview></td>
<td class="repair-plan-cell"><OrderPreview><PlanCell :order="x" :date="date"/></OrderPreview></td><td class="repair-long-cell"><OrderPreview><div class="repair-long-content"><OrderMessage :order="x" :date="date"/></div></OrderPreview></td>
<td class="repair-long-cell"><OrderPreview><div class="repair-long-content"><div tabindex="0" :data-full-text="diagnosis(x)" class="repair-diagnosis-text">{{state.inspection(x)}}</div></div></OrderPreview></td>
<td><span class="badge order-status-chip" :class="'s'+state.status(x)">{{state.statusLabel(x)}}</span><div v-if="state.notice(x)" class="order-notice">{{state.notice(x)}}</div></td>
<td><div class="platform-action-row"><button class="order-action" :data-open-order="x.id">{{state.actionLabel(x)}}</button></div><div v-if="!x.deleted&&x.status!==4" class="platform-danger-actions"><button class="order-action platform-delete-action" :data-delete-order="x.id">删除</button></div></td></tr></tbody></table>
<template #pager><nav class="platform-pagination"><span>第 {{page}} / {{pages}} 页</span><button data-page-prev :disabled="page===1" @click="page--">上一页</button><button data-page-next :disabled="page===pages" @click="page++">下一页</button></nav></template></OrderTable>
<div class="order-cards"><article v-for="x in visible" :key="x.id" class="order" :class="{'urgent-card':x.urgent}"><b v-if="x.urgent" class="urgent-tag">加急</b>
<div v-for="k in state.times" :key="k" class="card-meta">{{state.timeLabels[k]}}：{{date(x[k])}}</div><div class="card-heading"><span class="badge order-status-chip" :class="'s'+state.status(x)">{{state.statusLabel(x)}}</span></div>
<div class="tracking">{{x.trackingNo}} <span v-if="cod(x)" class="vue-repair-cod">到付 ¥{{x.codAmount}}</span></div><span v-if="x.deleted" class="vue-repair-deleted">已删除</span><div class="card-product">{{x.product||'未填写'}}</div><div class="card-meta">归属客服：{{x.ownerService||'未分配'}}</div><PlanCell :order="x" :date="date"/><OrderMessage :order="x" :date="date"/>
<div class="card-meta repair-diagnosis-text">检测说明：{{diagnosis(x)}}</div><div v-if="state.notice(x)" class="order-notice">{{state.notice(x)}}</div><div class="card-action"><span class="muted">{{x.supplierName}}</span><button :data-open-order="x.id">{{state.actionLabel(x)}}</button><button v-if="!x.deleted&&x.status!==4" :data-delete-order="x.id">删除</button></div></article></div>
</template>
</template>
