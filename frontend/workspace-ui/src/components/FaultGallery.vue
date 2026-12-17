<script setup>
import {computed} from 'vue'
import AttachmentGallery from './AttachmentGallery.vue'
import VideoGallery from './VideoGallery.vue'
const props=defineProps(['order','empty','videoKind'])
const photos=computed(()=>(props.order?.faultImages||[]).filter(item=>window.AttachmentFiles.valid(item)))
</script>
<template>
<section v-if="order&&(order.faultDetail||photos.length||order.faultVideos?.length)" class="fault-details"><h3>故障详情</h3><p class="video-play-hint">客服提供</p><p v-if="order.faultDetail" class="fault-description">{{order.faultDetail}}</p><AttachmentGallery class="fault-photo-grid" :items="photos"/><VideoGallery :kind="videoKind" :order-id="order.id" :items="order.faultVideos" label="故障视频"/></section>
<template v-else-if="empty"><h3>故障详情</h3><p class="video-play-hint">未填写</p></template>
</template>
