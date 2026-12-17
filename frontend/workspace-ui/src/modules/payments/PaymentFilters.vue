<script setup>
defineProps(['model'])
const emit=defineEmits(['filter','date','edit-date','save','clear'])
function chooseDate(key,event){
 const mode=event.target.value
 if(mode==='custom')event.target.value=event.target.dataset.committed
 emit('date',key,mode)
}
</script>
<template>
<div v-if="model" class="filters">
<input id="search" :value="model.values.search" placeholder="搜索单号、供应商、用途、申请人" @input="emit('filter','search',$event.target.value)">
<select v-for="field in model.selects" :id="field.id" :key="field.id" :value="model.values[field.id]" :aria-label="field.label" @change="emit('filter',field.id,$event.target.value)">
<option v-for="(label,key) in field.options" :key="key" :value="key">{{label}}</option>
</select>
<div v-for="[key,label] in [['application',model.applicationDateLabel],['paid','付款日期']]" :key="key" class="payment-date-filter">
<label :for="key+'DatePreset'">{{label}}</label>
<select :id="key+'DatePreset'" :value="model.dates[key].mode" :data-committed="model.dates[key].mode" :title="model.dates[key].mode==='custom'?model.dates[key].start+' 至 '+model.dates[key].end:''" :aria-label="label+'筛选'" @change="chooseDate(key,$event)">
<option v-for="(name,mode) in model.presets" :key="mode" :value="mode">{{name}}</option></select>
<button type="button" :id="key+'DateEdit'" :hidden="model.dates[key].mode!=='custom'" @click="emit('edit-date',key)">修改</button></div>
<div class="filter-actions"><button type="button" id="saveFilters" @click="emit('save')">保存</button><button type="button" id="clearFilters" @click="emit('clear')">清除</button></div>
</div>
</template>

<style scoped>.filters{gap:8px;justify-content:flex-start}.filters #search{flex:1;min-width:160px;width:210px}.filters>select{width:120px;min-width:100px}.payment-date-filter{gap:4px}.payment-date-filter select{width:120px}.filter-actions{display:flex;gap:6px;white-space:nowrap}</style>
