<script setup>
import {onBeforeUnmount, ref} from 'vue'
const props = defineProps(['order','units','check','save','error','busy'])
const fields = ref(Object.fromEntries(['tracking_no','received_date','supplier_id','reason','original_order_info','notes'].map(key=>[key,props.order?.[key]??''])))
let nextKey=0, generation=0, timer
const lines=ref((props.order?.products?.length?props.order.products:[{}]).map(line=>({key:++nextKey,model:line.model||'',quantity:line.quantity??1})))
const trackingInput=ref(null), hint=ref('')
function add() {
  if(lines.value.length>=100)return props.error(Error('最多添加100项产品'))
  lines.value.push({key:++nextKey,model:'',quantity:1})
}
function remove(index) {
  if(lines.value.length===1)return props.error(Error('至少保留一项产品'))
  lines.value.splice(index,1)
}
function trackingChanged(){
  clearTimeout(timer)
  generation++
  hint.value=''
  trackingInput.value.setCustomValidity('')
  timer=setTimeout(checkTracking,450)
}
async function checkTracking() {
  clearTimeout(timer)
  const value=fields.value.tracking_no.trim(),ticket=++generation
  if(!value)return true
  try{
    const result=await props.check(value)
    if(ticket!==generation || !trackingInput.value || value!==fields.value.tracking_no.trim())return false
    hint.value=result.exists?(result.deleted?'该快递单号曾建立退货单并已删除，不能重复建单。':'该快递单号已建立退货单，请勿重复录入。'):''
    trackingInput.value.setCustomValidity(hint.value)
    if(hint.value)props.error(Error(hint.value))
    return !result.exists
  }catch(error){if(ticket===generation)props.error(error);return false}
}
async function submit(event){
  const form=event.currentTarget
  if(props.busy() || !await checkTracking() || !form.reportValidity())return
  await props.save({...fields.value, products:lines.value.map(line=>({model:line.model.trim(),quantity:String(line.quantity).trim()}))})
}
onBeforeUnmount(()=>{generation++;clearTimeout(timer)})
</script>
<template>
  <p data-update hidden class="return-warning">订单已有更新，当前输入已保留。请关闭后重新打开最新档案核对。</p>
  <form data-order-form @submit.prevent="submit"><fieldset><div class="return-form">
    <label>退货快递单号 *<input ref="trackingInput" v-model="fields.tracking_no" name="tracking_no" maxlength="100" required @input="trackingChanged" @blur="checkTracking">
      <small data-tracking-check role="alert" :hidden="!hint">{{hint}}</small>
    </label>
    <label>签收日期<input v-model="fields.received_date" name="received_date"></label>
    <label>供应商 *<select v-model="fields.supplier_id" name="supplier_id" required><option value="">请选择</option><option v-for="unit in units" :key="unit.id??unit.name" :value="unit.id??unit.name">{{unit.name}}</option></select></label>
    <label>退货原因<input v-model="fields.reason" name="reason" maxlength="5000"></label>
    <label class="return-original-order">原订单信息<input v-model="fields.original_order_info" name="original_order_info" maxlength="5000" placeholder="输入原订单姓名和日期"></label>
    <section class="return-wide"><h3>产品明细</h3><div data-products>
      <div v-for="(line,index) in lines" :key="line.key" class="return-product">
        <label>型号规格 *<input v-model="line.model" data-product="model" maxlength="500" required></label>
        <label>数量 *<input v-model="line.quantity" data-product="quantity" inputmode="numeric" pattern="[1-9][0-9]{0,5}" required></label>
        <button type="button" data-remove-product @click="remove(index)">移除</button>
      </div>
    </div><button type="button" data-add-product @click="add">＋ 添加产品</button></section>
    <label class="return-wide">内部备注<textarea v-model="fields.notes" name="notes" rows="2" maxlength="5000"/></label>
  </div></fieldset><div class="return-footer"><button type="submit" class="primary">保存订单</button></div></form>
</template>
