<script setup>
import {computed} from 'vue'
import RiskBox from './RiskBox.vue'
import {riskLabels} from './context.js'

const props=defineProps({summary:{type:Object,required:true},issues:{type:Array,required:true},testMode:Boolean})
const hasSnapshot=computed(()=>Array.isArray(props.summary.ruleResults))
const rules=computed(()=>props.summary.ruleResults || [])
const passed=computed(()=>props.summary.passed || [])
const matched=computed(()=>rules.value.filter(r=>r.status==='hit').length)
const unconfirmed=computed(()=>rules.value.filter(r=>r.status==='unconfirmed'))
const skipped=computed(()=>rules.value.filter(r=>['disabled','out_of_scope'].includes(r.status)))
const verdict={hit:'命中',passed:'通过',unconfirmed:'待确认'}
const scope={ours:'我方模板',customer:'客户模板'}
function issueTitle(issue){
 const rule=rules.value.find(r=>r.id===issue.ruleId)
 const name=rule?.name || (issue.ruleId!=null?'规则 #'+issue.ruleId:'未关联到具体规则')
 return (riskLabels[issue.level] || '未知')+'风险 · '+name
}
</script>
<template>
 <div v-if="!testMode" class="review-counts">
  <template v-if="hasSnapshot">命中 {{matched}} 条规则 · 通过 {{passed.length}} 条规则 · 未确认 {{unconfirmed.length}} 条</template>
  <template v-else>历史记录 · 当时记录通过 {{passed.length}} 条，未保存逐条规则结论</template>
  <div>发现 {{issues.length}} 项问题</div>
 </div>
 <details v-if="summary.changes?.length" class="rule-skipped" open>
  <summary>与上次判断有差异 · {{summary.changes.length}} 条</summary>
  <div v-for="r in summary.changes" :key="r.id">
   <strong>{{r.name}} · 最终{{verdict[r.final]}}</strong>
   <div>上次{{verdict[r.previous]}} · {{r.previousBasis || '未记录依据'}}</div>
   <div>本次初审{{verdict[r.first]}} · {{r.firstBasis}}</div>
   <div>复核{{verdict[r.verification]}} · {{r.verificationBasis}}</div>
  </div>
 </details>
 <RiskBox v-if="summary.aiError" level="m" title="AI 检查未完成">{{summary.aiError}}</RiskBox>
 <RiskBox v-else-if="hasSnapshot && !issues.length && !passed.length && !unconfirmed.length" level="m" :title="testMode?'没有适用于本次测试的已启用规则':'没有适用于本次审核的已启用规则'"/>
 <RiskBox v-for="(issue,n) in issues" :key="n" :level="issue.level" :title="issueTitle(issue)">
  <slot name="select" :issue="issue" :index="n"/>
  <dl class="rule-finding">
   <dt>条款位置</dt><dd>{{issue.clauseRef || '未定位'}}</dd>
   <dt>合同原文</dt><dd>{{issue.originalText || '无原文摘录'}}</dd>
   <dt>发现问题</dt><dd>{{issue.problem}}</dd>
   <dt>修改建议</dt><dd><slot name="suggestion" :issue="issue">{{issue.suggestion || '未提供建议'}}</slot></dd>
  </dl>
 </RiskBox>
 <RiskBox v-if="passed.length" level="g" title="通过的规则">{{passed.join('、')}}</RiskBox>
 <RiskBox v-if="unconfirmed.length" level="m" title="未取得检查结论">{{unconfirmed.map(r=>r.name).join('、')}}</RiskBox>
 <details v-if="skipped.length" class="rule-skipped">
  <summary>{{testMode?'未参与本次测试':'未参与本次审核'}} · {{skipped.length}} 条</summary>
  <div v-for="r in skipped" :key="r.id">{{r.name}} · {{r.status==='disabled'?'已停用':'仅适用于'+scope[r.scope]}}</div>
 </details>
</template>
<style scoped>
.review-counts { margin: 8px 0 12px; color: #344764; }
.rule-finding { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 6px 12px; margin: 8px 0 0; }
.rule-finding dt { color: #56647a; }
.rule-finding dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; color: #243247; }
.rule-skipped { margin-top: 12px; overflow-wrap: anywhere; }
.rule-skipped summary { cursor: pointer; }
.rule-skipped > div { margin-top: 6px; }
</style>
