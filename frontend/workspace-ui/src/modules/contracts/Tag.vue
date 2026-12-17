<script setup>
import {statusLabels,riskLabels} from './context.js'
defineProps({value:String,risk:Boolean,suffix:{type:String,default:'风险'}})
</script>
<template><span class="original-tag" :class="value"><slot>{{risk?(riskLabels[value]+(value==='none'?'':suffix)):(statusLabels[value]||value)}}</slot></span></template>
