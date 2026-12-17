<script setup>
import {ref} from 'vue'
const emit=defineEmits(['apply'])
const mode=ref('30'), committed=ref('30'), choosing=ref(false)
const dates=ref({start:'',end:''}), draft=ref({})
function open(){draft.value={...dates.value};choosing.value=true}
function select(event){
  mode.value=event.target.value
  if(mode.value==='custom')return open()
  committed.value=mode.value
  emit('apply',dates.value,mode.value)
}
function cancel(){mode.value=committed.value;choosing.value=false}
function save(){
  dates.value={...draft.value};committed.value='custom';choosing.value=false
  emit('apply',dates.value,mode.value)
}
</script>
<template>
<select id="billingRange" aria-label="收款时间范围" :value="mode" @change="select"><option v-for="([key,label]) in [['all','全部日期'],['30','最近一个月'],['today','今日'],['yesterday','昨日'],['lastWeek','上周'],['week','本周'],['month','本月'],['lastMonth','上个月'],['custom','手动指定范围']]" :key="key" :value="key">{{label}}</option></select>
<button id="billingDateEdit" type="button" :hidden="committed!=='custom'" :title="dates.start+' 至 '+dates.end" @click="open">修改日期</button>
<Teleport to="body"><div v-if="choosing" class="billing-date-overlay" @keydown.esc="cancel">
<form role="dialog" aria-label="选择时间范围" @submit.prevent="save">
<header><b>选择时间范围</b><button type="button" aria-label="关闭" @click="cancel">×</button></header>
<label>开始日期<input v-model="draft.start" name="start" type="date" required></label>
<label>结束日期<input v-model="draft.end" name="end" type="date" :min="draft.start" required></label>
<button type="submit" class="primary">确定</button>
</form></div></Teleport>
</template>
<style scoped>
.billing-date-overlay{position:fixed;inset:0;background:#0006;z-index:10000;display:grid;place-items:center}
form{background:white;border-radius:14px;padding:24px;width:min(420px,90vw);box-sizing:border-box}
header{display:flex;justify-content:space-between;align-items:center;margin-bottom:20px}
input{display:block;width:100%;box-sizing:border-box;margin:8px 0 16px}
</style>
