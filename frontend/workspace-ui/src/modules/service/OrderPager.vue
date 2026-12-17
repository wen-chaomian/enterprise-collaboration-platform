<script setup>
defineProps({pager:Object,move:Function})
</script>
<template>
<span class="platform-page-count" role="status">第 {{pager.page}} / {{pager.pages}} 页</span>
<button type="button" data-page-prev :disabled="pager.busy||pager.page<=1" @click="move(-1)">上一页</button>
<button type="button" data-page-next :disabled="pager.busy||pager.page>=pager.pages" @click="move(1)">下一页</button>
</template>
