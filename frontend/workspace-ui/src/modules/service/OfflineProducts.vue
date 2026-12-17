<script setup>
import {ref,computed} from 'vue'
const props=defineProps(['items','bridge','money'])
let sequence=0
function row(source){
  const fields={info:source.info??[source.brand,source.product,source.model,source.quantity?'× '+source.quantity+'件':''].filter(Boolean).join(' '),amount:String(source.amount??''),notes:source.notes||''}
  return {key:++sequence,source,initial:{...fields},fields}
}
const rows=ref(props.items.map(row))
function clean(fields){return Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,String(v??'').trim()]))}
const active=fields=>Object.values(clean(fields)).some(Boolean)
function read(){
  return rows.value.map(r=>{
    const fields=clean(r.fields)
    if(Object.keys(r.source).length && JSON.stringify(fields)===JSON.stringify(clean(r.initial)))return r.source
    return fields
  }).filter(active)
}
const total=computed(()=>props.money(read().reduce((n,p)=>n+(Number(p.amount)||0),0)))
props.bridge.read=read
props.bridge.add=()=>{
  if(rows.value.length>=30)return window.PlatformUI.message('最多30条产品明细')
  rows.value.push(row({}))
}
</script>
<template>
  <div v-for="(r,index) in rows" :key="r.key" class="product-line">
    <label>产品信息<span data-product-required>{{active(r.fields)?' *':''}}</span><textarea v-model="r.fields.info" data-p="info" maxlength="2000" rows="2" :required="active(r.fields)"/></label>
    <label>金额<span data-product-required>{{active(r.fields)?' *':''}}</span><input v-model="r.fields.amount" data-p="amount" type="number" min="0" max="999999999" step="1" :required="active(r.fields)"></label>
    <label>备注<textarea v-model="r.fields.notes" data-p="notes" maxlength="1000" rows="2"/></label>
    <button type="button" class="cancel" aria-label="删除产品行" @click="rows.splice(index,1)">删除</button>
  </div>
  <Teleport to="#offlineProductTotal">{{total}}</Teleport>
</template>
