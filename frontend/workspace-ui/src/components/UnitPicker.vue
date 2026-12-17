<script setup>
import {ref,computed} from 'vue'
const props=defineProps(['modelValue','name','units','label','required','dropdown','placeholder','itemLabel'])
const emit=defineEmits(['update:modelValue'])
const query=ref(props.units.find(u=>u.id===props.modelValue)?.name||'')
const open=ref(false),active=ref(-1),field=ref(),menu=ref()
const showAll=ref(false)
const matches=computed(()=>showAll.value?props.units:props.units.filter(u=>u.name.toLowerCase().includes(query.value.trim().toLowerCase())))
function choose(unit){
  query.value=unit.name
  field.value.setCustomValidity('')
  emit('update:modelValue',unit.id)
  open.value=false
}
function openInput(){
  if(open.value)return
  showAll.value=!!(props.dropdown&&props.modelValue)
  open.value=true
  active.value=-1
}
function toggleList(){
  if(open.value&&(showAll.value||!query.value.trim())){
    open.value=false
    return
  }
  field.value.focus()
  showAll.value=true
  open.value=true
  active.value=-1
}
function input(e){
  query.value=e.target.value
  showAll.value=false
  emit('update:modelValue','')
  e.target.setCustomValidity(query.value?'请从匹配列表中选择'+(props.itemLabel||'单位'):'')
  open.value=true;active.value=-1
}
function keydown(e){
  if(e.isComposing||e.keyCode===229)return
  if(e.key==='Escape'){if(open.value)e.stopPropagation();open.value=false;return}
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
    e.preventDefault();openInput()
    active.value=Math.max(0,Math.min(matches.value.length-1,active.value+(e.key==='ArrowDown'?1:-1)))
    menu.value.children[active.value]?.scrollIntoView({block:'nearest'})
  }else if(e.key==='Enter'&&open.value){e.preventDefault();const match=matches.value[Math.max(0,active.value)];if(match)choose(match)}
}
</script>
<template>
<select :name="name" hidden :value="modelValue"><option value="">请选择</option><option v-for="unit in units" :key="unit.id" :value="unit.id">{{unit.name}}</option></select>
<div class="unit-combobox" :class="{'with-dropdown':dropdown}">
  <input ref="field" type="text" autocomplete="off" :placeholder="placeholder||'输入名称检索'" :required="required" role="combobox" aria-autocomplete="list" :aria-expanded="String(open)" :aria-label="label" :aria-controls="'unit-options-'+name" :value="query" @focus="openInput" @click="openInput" @input="input" @blur="open=false" @keydown="keydown">
  <button v-if="dropdown" type="button" tabindex="-1" class="picker-arrow" :aria-label="itemLabel+'下拉列表'" :aria-expanded="open" :aria-controls="'unit-options-'+name" @mousedown.prevent @click="toggleList"><span aria-hidden="true"></span></button>
  <div ref="menu" class="unit-combobox-menu" :id="'unit-options-'+name" role="listbox" :hidden="!open">
    <button v-for="(unit,i) in matches" type="button" role="option" :key="unit.id" :aria-selected="unit.id===modelValue" :class="{active:i===active}" @mousedown.prevent @click="choose(unit)">{{unit.name}}</button>
    <template v-if="!matches.length">无匹配{{itemLabel||'单位'}}</template>
  </div>
</div>
</template>
<style scoped>
.with-dropdown input { padding-right: 38px; }
.unit-combobox .picker-arrow {
  position: absolute;
  top: 1px;
  bottom: 1px;
  right: 1px;
  width: 36px;
  padding: 0;
  display: grid;
  place-items: center;
  background: transparent;
  color: inherit;
  border: 0;
  cursor: pointer;
}
.picker-arrow span {
  width: 7px;
  height: 7px;
  border: solid currentColor;
  border-width: 0 1.5px 1.5px 0;
  transform: translateY(-2px) rotate(45deg);
}
</style>
