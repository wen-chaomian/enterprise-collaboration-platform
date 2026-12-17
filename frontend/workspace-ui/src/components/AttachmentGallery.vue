<script setup>
import {computed} from 'vue'
import AttachmentThumb from './AttachmentThumb.vue'
const props=defineProps(['items','label','empty'])
const photos=computed(()=>(props.items||[]).filter(item=>window.AttachmentFiles.valid(item)))
</script>
<template>
<div :class="{'history-section':label}"><h3 v-if="label">{{label}}</h3><div :class="{'history-images':label}">
<AttachmentThumb v-for="(photo,i) in photos" :key="photo.data+'-'+i" :item="photo" :items="photos"/>
<span v-if="!photos.length&&(label||empty)" class="small">{{empty||'暂无附件'}}</span></div></div>
</template>
