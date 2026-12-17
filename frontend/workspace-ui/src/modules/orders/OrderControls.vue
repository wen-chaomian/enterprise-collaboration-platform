<script setup>
import {ref,onMounted} from 'vue'
import {presetRange} from './date-range.js'
const emit=defineEmits(['ready']),dialog=ref(null),busy=ref(false),error=ref('')
function input(name,label,value='',type='text',required=false){return {name,label,value,type,required}}
function modal(title,fields,submit){error.value='';dialog.value={title,fields:Array.isArray(fields)?fields:[fields],submit}}
async function save(event){if(busy.value)return;busy.value=true;try{await dialog.value.submit(new FormData(event.target));dialog.value=null}catch(e){error.value=e.message}finally{busy.value=false}}
onMounted(()=>emit('ready',{input,modal,presetRange}))
</script>
<template><Teleport to="body"><div v-if="dialog" class="modal payment-modal"><div class="dialog"><header><h2>{{dialog.title}}</h2><button :disabled="busy" aria-label="关闭" @click="dialog=null">×</button></header><form id="orderFilterDialogForm" @submit.prevent="save"><div class="formGrid"><label v-for="field in dialog.fields" :key="field.name">{{field.label}}{{field.required?' *':''}}<input :name="field.name" :type="field.type" v-model="field.value" :required="field.required" :maxlength="field.type==='text'?40:undefined"></label></div><p class="error">{{error}}</p><footer><button class="primary" :disabled="busy">确认保存</button></footer></form></div></div></Teleport></template>
