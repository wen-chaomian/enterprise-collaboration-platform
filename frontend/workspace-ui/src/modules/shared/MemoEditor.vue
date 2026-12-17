<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {mountMemoEditor} from './memo-editor.js'
const props=defineProps(['note'])
const emit=defineEmits(['change','preview'])
const host=ref(null)
let editor
watch([host,()=>props.note],([node,note])=>{
  editor?.dispose()
  if(node)editor=mountMemoEditor(node,note,()=>emit('change'),src=>emit('preview',src))
},{flush:'post'})
onBeforeUnmount(()=>editor?.dispose())
defineExpose({bookmark:()=>editor?.bookmark(),atPoint:(x,y)=>editor?.atPoint(x,y),insertImages:items=>editor?.insertImages(items)})
</script>
<template><div ref="host" data-content class="memo-document" aria-label="备忘录内容"/></template>
