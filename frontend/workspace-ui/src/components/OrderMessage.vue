<script setup>
defineProps(['order','date'])
</script>
<template><div v-if="order.latestCommunication" class="communication-cell"><span v-if="order.unreadMessageCount" class="communication-unread">新沟通 {{order.unreadMessageCount}}</span><span class="communication-text" tabindex="0" :data-full-text="order.latestCommunication.text">{{order.latestCommunication.text}}</span><small>{{order.latestCommunication.operator}} · {{date(order.latestCommunication.time)||order.latestCommunication.time}}</small></div></template>
