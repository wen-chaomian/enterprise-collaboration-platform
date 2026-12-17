<script setup>
import {shallowRef,ref,onMounted,onBeforeUnmount} from 'vue'
import {sizeLabel,bindVideoDraft,validateNewVideos} from '../platform/order-videos.js'
const props=defineProps({items:Array,label:{type:String,default:'检测视频'}})
const host=ref(null),input=ref(null),drag=ref(false)
const entries=shallowRef((props.items||[]).map(meta=>({meta})))
let unbind
onMounted(()=>{unbind=bindVideoDraft(host.value,()=>entries.value)})
onBeforeUnmount(()=>unbind?.())
function busy(){return input.value.disabled||host.value.closest('form,.sheet,.modal')?.querySelector('button[aria-busy="true"],button[type="submit"]:disabled')}
function notify(){host.value.dispatchEvent(new Event('input',{bubbles:true}))}
function add(files){
 if(busy())return window.PlatformUI.message('正在处理，请稍候再添加视频')
 const {added,error}=validateNewVideos(entries.value,files)
 if(error)return window.PlatformUI.message(error)
 if(added.length){entries.value=[...entries.value,...added.map(file=>({file}))];notify()}
}
function choose(event){const files=[...event.target.files];event.target.value='';add(files)}
function remove(index){entries.value=entries.value.filter((_,i)=>i!==index);notify()}
function transfer(event){
 if(![...(event.dataTransfer?.types||[])].includes('Files'))return
 event.preventDefault();event.stopPropagation()
 if(event.type==='drop'){drag.value=false;add([...event.dataTransfer.files]);return}
 event.dataTransfer.dropEffect=busy()?'none':'copy';drag.value=!busy()
}
</script>
<template>
<div ref="host" class="order-video-editor" data-vue-video @dragover="transfer" @drop="transfer" @dragleave="event=>{if(!host.contains(event.relatedTarget))drag=false}">
<label>{{label}}（最多3个，每个150MB）<input ref="input" type="file" accept="video/mp4,video/quicktime,.mp4,.mov" multiple data-video-input hidden @change="choose"></label>
<button type="button" data-video-pick @click="!busy()&&input.click()">上传视频</button>
<div class="video-upload-zone" :class="{'video-upload-drag':drag}" tabindex="0" role="group" aria-label="视频拖拽上传区">
<div class="video-upload-hint">将视频拖到框内，或点击上传视频（MP4 / MOV）</div><div data-video-list><div v-for="(entry,i) in entries" :key="i" class="video-file"><span>{{(entry.meta||entry.file).name}} · {{sizeLabel((entry.meta||entry.file).size)}}</span><button type="button" @click="remove(i)">移除</button></div></div></div><p class="video-status" role="status"/>
</div>
</template>
