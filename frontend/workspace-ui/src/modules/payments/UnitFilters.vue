<script setup>
import {supplierTypes} from './supplier-types.js'
defineProps(['state'])
const emit=defineEmits(['filter','save','clear'])
function search(event){if(!event.isComposing)emit('filter','search',event.target.value)}
</script>
<template>
<div v-if="state" class="unit-filters">
<input id="unitSearch" type="search" placeholder="搜索单位任意字段" aria-label="搜索单位任意字段" :value="state.search" @input="search" @compositionend="search">
<select id="unitFilter" :aria-label="state.companies?'付款方筛选':'供应商筛选'" :value="state.selected" @change="emit('filter','unit',$event.target.value)">
<option value="">{{state.companies?'全部付款方':'全部供应商'}}</option><option v-for="unit in state.units" :key="unit.id" :value="unit.id">{{unit.name}}</option>
</select>
<div id="supplierExtraFilters" :hidden="state.companies">
<select v-for="field in state.fields" :key="field.key" :data-supplier-query="field.key" :aria-label="field.label+'筛选'" :value="field.selected" @change="emit('filter',field.key,$event.target.value)">
<option value="">全部{{field.label}}</option><option v-for="(label,value) in field.entries" :key="value" :value="value">{{label}}</option></select>
<select id="supplierStatus" aria-label="状态筛选" :value="state.status" @change="emit('filter','status',$event.target.value)"><option value="enabled">启用</option><option value="">全部</option><option value="disabled">停用</option></select>
<div class="filter-actions"><button type="button" id="saveUnitFilters" @click="emit('save')">保存</button><button type="button" id="clearUnitFilters" @click="emit('clear')">清除</button><button type="button" @click="state.batch.change('toggle')">{{state.batch.active?'取消分类':'批量分类'}}</button></div></div></div>
<div v-if="state&&!state.companies&&state.batch.active" class="batch-classify"><span>已选 {{state.batch.ids.length}} 家</span><select aria-label="批量供应商类型" :value="state.batch.type" @change="state.batch.change('type',$event.target.value)"><option value="">请选择类型</option><option v-for="type in supplierTypes" :key="type">{{type}}</option></select><button type="button" :disabled="!state.batch.ids.length||!state.batch.type" @click="state.batch.change('save')">保存</button><button type="button" @click="state.batch.change('toggle')">取消</button></div>
</template><style scoped>.batch-classify{display:flex;align-items:center;gap:10px;padding:8px 18px}.batch-classify select{width:160px}.unit-filters{gap:8px}#unitSearch{min-width:140px;flex:1}#supplierExtraFilters{gap:8px}.filter-actions{white-space:nowrap}</style>
