<script setup>
import {sizeLabel} from '../platform/order-videos.js'
defineProps({orderId:[String,Number],items:Array,label:{type:String,default:'检测视频'},kind:{type:String,default:'orders'},empty:String})
</script>
<template>
<div v-if="items?.length" class="order-video-gallery"><h3>{{label}}</h3>
<div v-for="video in items" :key="video.id" class="order-video-card"><div class="video-file">
<span>{{video.name}} · {{sizeLabel(video.size)}}</span><button type="button" :data-video-name="video.name" :data-play-order-video="video.id" :data-order-id="orderId" :data-video-kind="kind">查看视频</button>
</div><div class="video-player"/></div></div><template v-else>{{empty}}</template>
</template>
