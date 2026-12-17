<script setup>
import {shallowRef} from 'vue'
import ReturnList from './ReturnList.vue'
const props=defineProps(['service','statNames','controls','actions'])
const list=shallowRef(null),counts=shallowRef(null),active=shallowRef('')
function update(state){list.value=state}
function stats(next,filter){counts.value=next;active.value=filter}
defineExpose({update,stats})
</script>
<template>
<div class="return-heading" :class="{'service-return-heading':service}"><h2>退货订单管理</h2><div v-if="service" class="service-return-actions"><button type="button" data-export-returns @click="actions.export($event.currentTarget)" title="导出当前筛选的全部退货订单，不限当前页，不含图片视频">导出退货单</button><button type="button" class="primary" data-new @click="actions.create">＋ 新建订单</button></div><button v-else type="button" data-export-returns @click="actions.export($event.currentTarget)" title="导出当前筛选的全部退货订单，不限当前页，不含图片视频">导出退货单</button></div>
<div class="return-stats" role="group" aria-label="退货订单统计"><button v-for="(label,key) in statNames" :key="key" type="button" class="return-stat" :data-stat="key" @click="actions.status(key)" :aria-pressed="active===key"><span>{{label}}</span><b :data-stat-count="key">{{counts?(counts[key]??0):'—'}}</b></button></div>
<div class="return-panel"><div class="return-tools"><input v-model="controls.q" @input="actions.search" data-search aria-label="搜索退货订单" :placeholder="service?'搜索退货单号、产品、供应商':'搜索退货单号、产品、申请人'"/><select v-if="service" data-return-supplier v-model="controls.supplier" @change="actions.filter" aria-label="退货供应商筛选"><option value="">全部供应商</option><option v-for="unit in controls.units" :key="unit.id" :value="unit.id">{{unit.name}}</option></select>
<div v-else class="return-date-filter" @change="actions.filter"><span>建单时间</span><select v-model="controls.period" aria-label="退货建单时间"><option value="all">全部时间</option><option value="7">最近7天</option><option value="30">最近一个月</option><option value="90">最近3个月</option><option value="month">指定月份</option></select><input v-model="controls.month" type="month" aria-label="退货建单月份" :hidden="controls.period!=='month'"></div>
<span data-count role="status"></span><details v-if="!service" class="return-column-choices"><summary>显示字段</summary><div><label v-for="[key,label] in [['originalOrderInfo','原订单信息'],['reason','退货原因']]" :key="key"><input type="checkbox" :data-return-column="key" @change="actions.column($event)" :disabled="controls.columnsBusy" :checked="controls.columns[key]">{{label}}</label></div></details></div>
<div class="return-table" data-return-table @click="actions.click"><ReturnList v-if="list" :model="{state:list}"/></div></div>
</template>

<style scoped>
.service-return-actions{display:flex;align-items:center;justify-content:flex-end;gap:10px;margin-left:auto;flex-wrap:wrap}
.service-return-heading .service-return-actions>button{box-sizing:border-box;height:46px;padding:0 18px;border-radius:10px;font-family:inherit;font-size:14px;font-weight:600;line-height:1.4;white-space:nowrap}
.service-return-actions>[data-export-returns]{border:1px solid #d5e0f2;background:#fff;color:#53627c}
.service-return-actions>[data-export-returns]:hover{background:#f3f7ff;border-color:#a9c4ef;color:#1769e0}
</style>
