<script setup>
import {computed} from 'vue'
const props=defineProps(['model']),s=computed(()=>props.model.state)
</script>
<template><div v-for="[tone,icon,n,label] in s.metrics" :key="label" class="metric" :style="{'--tone':tone}"><div class="metric-icon">{{icon}}</div><b>{{n}}</b><span>{{label}}</span></div>
<Teleport to="#unitStats"><div v-for="u in s.units" :key="u.id" class="unit-row"><b>{{u.label}}</b><div class="unit-track"><div class="unit-bar" :style="{width:u.percent+'%'}"/></div><span class="unit-value">{{u.count}} 单</span></div></Teleport></template>
