<script setup>
defineProps(['label','value'])
</script>
<template><div class="detail-line"><span>{{label}}</span><span>{{value || '未填写'}}</span></div></template>
