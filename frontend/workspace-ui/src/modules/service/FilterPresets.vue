<script setup>
import {requestId} from '../../core/request-id.js'
import {computed,ref,nextTick} from 'vue'
const props=defineProps({options:Object,actions:HTMLElement,tags:HTMLElement})
const opened=ref(false),dialog=ref(null),name=ref(''),error=ref(''),selected=ref(''),revision=ref(0)
let snapshot='',pending
const key=()=>`serviceSavedFilters:v1:${props.options.account()}:${props.options.module}`
function read(){try{const rows=JSON.parse(localStorage.getItem(key())||'[]');return Array.isArray(rows)?rows.filter(x=>x&&typeof x.id==='string'&&typeof x.name==='string'&&x.values):[]}catch{return []}}
const items=computed(()=>{void revision.value;return read()})
function paint(){if(snapshot!==JSON.stringify(props.options.get()))selected.value='';revision.value++;props.tags.hidden=!read().length}
function use(item){props.options.apply(structuredClone(item.values));selected.value=item.id;snapshot=JSON.stringify(props.options.get());paint()}
function clear(){selected.value='';props.options.clear();paint()}
async function start(){opened.value=true;pending=structuredClone(props.options.get());name.value='';error.value='';await nextTick();dialog.value.showModal();dialog.value.querySelector('input').focus()}
function save(){const text=name.value.trim(),list=read();if(!text||list.some(x=>x.name===text)){error.value=text?'已有同名筛选，请换个名称':'请填写名称';return}
try{list.push({id:requestId(),name:text,values:pending});localStorage.setItem(key(),JSON.stringify(list));dialog.value.close();paint()}catch{error.value='未能保存，请检查浏览器存储权限'}}
function remove(item){try{localStorage.setItem(key(),JSON.stringify(read().filter(x=>x.id!==item.id)));paint()}catch{window.PlatformUI.error('未能保存删除结果，请重试')}}
defineExpose({paint})
</script>
<template>
<Teleport :to="actions"><button type="button" data-save @click="start">保存</button><button type="button" data-clear @click="clear">清除</button></Teleport>
<Teleport :to="tags"><span class="preset-tags"><span v-for="item in items" :key="item.id" class="preset-tag" :class="{'is-selected':selected===item.id}"><button type="button" :title="item.name" :aria-pressed="selected===item.id" @click="use(item)">{{item.name}}</button><button type="button" :aria-label="'删除筛选：'+item.name" @click="remove(item)">×</button></span></span></Teleport>
<Teleport to="body"><dialog v-if="opened" ref="dialog" @close="opened=false" class="preset-name-dialog"><form @submit.prevent="save"><h3>保存筛选条件</h3><label>名称<input v-model="name" name="name" required maxlength="40" autocomplete="off"></label><p role="alert">{{error}}</p><footer><button type="button" @click="dialog.close()">取消</button><button type="submit">保存</button></footer></form></dialog></Teleport>
</template>
