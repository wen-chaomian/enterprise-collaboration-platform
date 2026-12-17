<script setup>
import {ref,computed,nextTick,onBeforeUnmount,watch} from 'vue'
import {openChoice,closeChoice,releaseChoice} from './choice-menu.js'
defineOptions({inheritAttrs:false})
const props=defineProps(['field','modelValue','options','row','disabled'])
const emit=defineEmits(['update:modelValue','manage'])
const button=ref(null),menu=ref(null),opened=ref(false),query=ref(''),position=ref({})
const label=computed(()=>props.modelValue?(props.options.find(item=>item.id===props.modelValue)?.name||props.row?.[props.field.key+'_name']||''):'')
const choices=computed(()=>props.options.filter(item=>
  ((!item.deleted && item.enabled!==false && item.enabled!==0)||item.id===props.modelValue) &&
  (!props.field.search||item.name.toLowerCase().includes(query.value.trim().toLowerCase()))))
let listeners
function place(){
  if(!button.value?.isConnected){close();return}
  const box=button.value.getBoundingClientRect()
  const width=Math.min(innerWidth-16,Math.max(210,box.width))
  position.value={width:width+'px',left:Math.max(8,Math.min(innerWidth-width-8,box.left))+'px',top:Math.max(8,Math.min(box.bottom+4,innerHeight-260))+'px'}
}
function close(){listeners?.abort();opened.value=false;releaseChoice(close)}
function open(){
  if(props.disabled||opened.value)return
  openChoice(close);opened.value=true;place()
  listeners=new AbortController()
  const options={signal:listeners.signal,capture:true}
  document.addEventListener('pointerdown',event=>{if(!menu.value?.contains(event.target)&&event.target!==button.value&&!button.value?.contains(event.target))close()},options)
  document.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();close();button.value?.focus()}},options)
  window.addEventListener('resize',close,options)
  window.addEventListener('scroll',event=>{if(!menu.value?.contains(event.target instanceof Node?event.target:null))place()},options)
}
function toggle(){if(!props.field.search&&opened.value)close();else{if(props.field.search){query.value=label.value;button.value.select()}open()}}
function search(event){query.value=event.target.value;emit('update:modelValue','');open()}
async function focusOption(){open();await nextTick();menu.value?.querySelector('[data-pick]')?.focus()}
function pick(value){emit('update:modelValue',value);query.value='';close()}
function manage(option,remove=false){
  closeChoice()
  emit('manage',props.field.key,option,()=>{if(remove&&props.modelValue===option.id)emit('update:modelValue','')},remove)
}
watch(()=>props.disabled,value=>{if(value)close()})
onBeforeUnmount(close)
</script>
<template><div class="vue-managed-choice" v-bind="$attrs"><div class="record-input-choice" :data-field="field.key">
<input v-if="field.search" ref="button" type="text" :value="opened?query:label" placeholder="输入检索并选择" autocomplete="off" :aria-label="field.label" aria-haspopup="listbox" :aria-expanded="opened" :disabled="disabled" @click="toggle" @input="search" @keydown.down.prevent="focusOption">
<button v-else type="button" ref="button" :aria-label="field.label" aria-haspopup="listbox" :aria-expanded="opened" :disabled="disabled" @click="toggle" @keydown.down.prevent="focusOption"><span>{{label||'请选择'}}</span><span class="task-chevron"/></button>
</div></div>
<Teleport to="body"><div v-if="opened" ref="menu" class="record-choice-menu" role="listbox" :style="position">
<button v-if="field.manage" type="button" data-add @click="manage(null)">＋ 新增</button>
<button type="button" data-clear @click="pick('')">清空选择</button>
<div v-for="option in choices" :key="option.id" class="task-option">
<button type="button" role="option" :data-pick="option.id" :aria-selected="option.id===modelValue" @click="pick(option.id)">{{option.name}}{{option.deleted?'（已删除）':''}}</button>
<span v-if="field.manage && field.canEdit!==false && !option.deleted"><button type="button" :data-edit="option.id" :aria-label="'编辑'+field.label" @click="manage(option)">✎</button><button type="button" :data-delete="option.id" :aria-label="'删除'+field.label" @click="manage(option,true)">×</button></span></div>
<p v-if="!choices.length">暂无匹配选项</p>
</div></Teleport></template>
