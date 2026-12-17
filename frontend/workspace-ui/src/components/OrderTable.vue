<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
const shell=ref(null)
let disconnect
onMounted(()=>{disconnect=window.PlatformOrderTable.attach(shell.value)})
onBeforeUnmount(()=>disconnect?.())
</script>
<template>
<div ref="shell" class="platform-table-shell">
  <div class="platform-table-scroll" tabindex="0" role="region" aria-label="订单列表"><slot/></div>
  <div class="platform-table-dock">
    <div class="platform-table-bottom-scroll" hidden tabindex="0" role="region" aria-label="列表底部横向滚动条"><div/></div>
    <slot name="pager"/>
  </div>
</div>
</template>
