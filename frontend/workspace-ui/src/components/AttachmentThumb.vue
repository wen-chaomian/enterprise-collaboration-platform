<script setup>
defineProps(['item','items','label','previewUrl'])
const attachments=window.AttachmentFiles
</script>
<template>
<button class="attachment-thumb" :aria-label="label||item.name||'附件'" type="button" :data-attachment-data="item.data" :data-attachment-name="item.name" @click.stop="attachments.preview(item,label||item.name,items)">
<img v-if="previewUrl" :src="previewUrl" :alt="item.name" loading="lazy">
<!-- The lazy loader tracks DOM nodes. A different attachment needs a fresh placeholder. -->
<span :key="item.data" v-else-if="item.data?.startsWith('/api/attachment?')&&!attachments.pdf(item)" :data-attachment-load="item.data" :data-attachment-name="item.name" class="attachment-file-icon">加载预览…</span>
<img v-else-if="/^data:image\/(jpeg|jpg|png|gif|webp|avif|bmp|svg\+xml|x-icon);/.test(item.data)" :src="item.data" :alt="item.name" loading="lazy">
<span v-else class="attachment-file-icon">{{attachments.pdf(item)?'PDF':'图片'}}</span>
<span class="attachment-name">{{item.name||'附件'}}</span></button>
</template>
