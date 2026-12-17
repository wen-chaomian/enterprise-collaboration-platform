<script setup>
import {ref,onMounted,onUpdated} from 'vue'
const box=ref(null),full=ref('')
function update(){const text=box.value?.innerText||'';if(full.value!==text)full.value=text}
onMounted(update);onUpdated(update)
</script>
<template><div ref="box" class="vue-order-preview" tabindex="0" :data-cell-full-text="full"><slot/></div></template>
<style>
.vue-order-preview{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:var(--order-preview-lines,3);max-height:var(--order-preview-height,66px);overflow:hidden;overflow-wrap:anywhere;white-space:normal}
.vue-order-preview .repair-long-content{position:static;max-height:100%;overflow:hidden}
.platform-action-cell .platform-action-row.platform-final-action-pair{flex-wrap:nowrap}
</style>
