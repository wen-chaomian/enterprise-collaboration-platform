<script setup>
import {ref,onMounted,computed} from 'vue'
import {useContract,yuan} from './context.js'
import Table from './Table.vue'
import Tag from './Tag.vue'
const {api,act,go}=useContract(),d=ref(null),max=computed(()=>Math.max(1,...(d.value?.chart||[]).map(x=>x.count)))
const refresh=()=>act(async()=>d.value=await api('/api/contracts/dashboard'))
onMounted(refresh)
defineExpose({refresh})
const cols=[{key:'contractNo',label:'合同编号',width:'22%'},{key:'partyAName',label:'客户名称',width:'26%'},{key:'totalAmount',label:'金额',align:'right',width:'17%'},{key:'endDate',label:'到期日期',width:'18%'},{key:'displayStatus',label:'状态',width:'17%'}]
function todo(t){if(t.type==='high_risk_review')go('review');else if(t.type==='import_pending')go('import');else if(t.type==='draft')go('new',t.contractId,'dash');else go('detail',t.contractId)}
</script>
<template><div v-if="!d" class="hint">加载中…</div><template v-else><div class="dashboard-stats"><div class="page-card stat"><span>合同总数</span><b>{{d.stats.total}}</b><em>较上月 +{{d.stats.monthNew}}</em></div><div class="page-card stat"><span>本月新增</span><b>{{d.stats.monthNew}}</b><em>金额合计 {{yuan(d.stats.monthAmount)}}</em></div><div class="page-card stat alert"><span>30天内到期</span><b>{{d.stats.expiring30}}</b><span>需要跟进续签</span></div><div class="page-card stat alert"><span>待处理事项</span><b>{{d.stats.pending}}</b><span>{{d.stats.pendingReview}} 份待审核 · {{d.stats.pendingImport}} 份待确认</span></div></div><div class="dashboard-columns mt">
<section class="page-card dashboard-card dashboard-contracts"><div class="dashboard-card-heading"><h3>最近合同</h3><el-button link type="primary" @click="go('contracts')">查看全部合同 →</el-button></div>
<Table class="dashboard-recent" :rows="d.recent" :columns="cols" @row="go('detail',$event.id)">
<template #contractNo="{row}"><span :title="row.contractNo">{{row.contractNo}}</span></template>
<template #partyAName="{row}"><span :title="row.partyAName">{{row.partyAName}}</span></template>
<template #totalAmount="{row}">{{yuan(row.totalAmount)}}</template>
<template #displayStatus="{row}"><Tag :value="row.displayStatus"/></template>
</Table></section>
<section class="page-card dashboard-card dashboard-todos"><div class="dashboard-card-heading"><h3>待办提醒</h3><span class="dashboard-count">{{d.todos.length}} 项待处理</span></div>
<div class="dashboard-todo-list" role="region" aria-label="待办提醒列表" tabindex="0"><div v-if="!d.todos.length" class="hint">暂无待办</div><div v-for="(t,i) in d.todos" :key="i" class="todo"><i class="dot" :style="{background:t.type==='high_risk_review'?'#dc2626':t.type==='draft'?'#94a3b8':'#d97706'}"/><span :title="t.text">{{t.text}}</span><el-button link type="primary" @click="todo(t)">{{t.type==='draft'?'继续':t.type==='expiring'?'跟进':'处理'}}</el-button></div></div>
</section></div><section class="page-card mt" style="border-color:#f3c9c9;background:#fffafa"><div class="original-flex"><div><h3>风险合同提醒</h3><div class="hint">客服签署时带有风险的合同,以及客服标记“已和BOSS确认”的记录</div></div><span style="flex:1"/><el-button size="small" @click="go('review')">查看 AI 审核记录</el-button></div><div v-if="!d.riskReminders.length" class="hint">暂无</div><div v-for="r in d.riskReminders" :key="r.contractId" class="todo"><i class="dot" :style="{background:r.level==='high'?'#dc2626':'#d97706'}"/><span><b>{{r.customer}}</b><br><small style="color:#6b768c">{{r.summary}}</small></span><el-button link type="primary" @click="go('detail',r.contractId)">查看</el-button></div></section><section class="page-card mt"><h3>近 6 个月新增合同</h3><div class="hint">单位:份</div><div class="bar"><div v-for="c in d.chart" :key="c.label"><i :style="{height:Math.max(2,c.count/max*120)+'px'}"/>{{c.label}} · {{c.count}}</div></div></section></template></template>

<style scoped>
.dashboard-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px}
.dashboard-columns{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(280px,1fr);gap:16px;align-items:stretch}
.dashboard-card{height:350px;min-width:0;display:flex;flex-direction:column}
.dashboard-card-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:26px;margin-bottom:14px;flex:none}
.dashboard-card-heading h3{margin:0}
.dashboard-count{color:#6b768c;font-size:12px;white-space:nowrap}
.dashboard-todo-list{min-height:0;flex:1;overflow-y:auto;scrollbar-width:thin;padding-right:4px}
.dashboard-todo-list .todo{min-height:58px;gap:10px}
.dashboard-todo-list .todo>span{min-width:0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:13px}
.dashboard-todo-list .todo>.el-button{flex:none}
.dashboard-contracts :deep(.dashboard-recent table){width:100%;min-width:0;table-layout:fixed;font-size:12px}
.dashboard-contracts :deep(.dashboard-recent th),.dashboard-contracts :deep(.dashboard-recent td){padding:14px 6px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12px}
.dashboard-contracts :deep(.dashboard-recent td span[title]){display:block;overflow:hidden;text-overflow:ellipsis}
.dashboard-contracts :deep(.original-tag){max-width:100%;overflow:hidden;text-overflow:ellipsis;vertical-align:middle;font-size:11px;padding:0 5px}
@media(max-width:1150px){.dashboard-columns{grid-template-columns:minmax(0,1fr)}.dashboard-contracts{height:auto;min-height:330px}.dashboard-todos{height:330px}}
@media(max-width:600px){.dashboard-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.dashboard-contracts :deep(.dashboard-recent th),.dashboard-contracts :deep(.dashboard-recent td){white-space:normal;overflow-wrap:anywhere}.dashboard-card{padding:14px}.dashboard-card-heading{gap:6px}}
</style>
