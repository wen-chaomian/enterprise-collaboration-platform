<script setup>
defineProps(['order','date'])
</script>
<template><div v-if="order.repairPlanAt" class="communication-cell repair-plan"><span v-if="order.repairPlanUnread" class="communication-unread">待处理</span><span v-if="order.repairPlan" class="communication-text" tabindex="0" :data-full-text="order.repairPlan">{{order.repairPlan}}</span><small>{{date(order.repairPlanAt)}}</small></div></template>
