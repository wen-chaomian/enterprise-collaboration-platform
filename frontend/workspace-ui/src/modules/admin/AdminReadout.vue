<script setup>
defineProps(['model'])
</script>
<template>
<template v-if="model.state.type==='overview'"><div v-for="[n,label] in model.state.stats" :key="label" class="stat"><b>{{n}}</b><span>{{label}}</span></div></template>
<template v-else><details v-for="(x,i) in model.state.records" :key="x.id||i" class="audit-item"><summary>{{x.heading}}</summary><p v-for="(change,n) in x.changes" :key="n" style="white-space:pre-wrap;overflow-wrap:anywhere">{{change.label}}：{{change.before}} → {{change.after}}</p><p v-if="x.empty">未涉及业务字段变更。</p></details><p v-if="!model.state.records.length">暂无配置修改记录</p></template>
</template>
