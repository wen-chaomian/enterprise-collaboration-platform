<script setup>
import {ref,nextTick} from 'vue'
import {range as dateRange} from './date-range.js'
const props=defineProps({changed:Function})
const options={all:'全部日期',today:'今日',yesterday:'昨日',lastWeek:'上周',week:'本周',month:'本月',lastMonth:'上个月',custom:'手动指定范围'}
const mode=ref('all'),custom=ref({start:'',end:''}),draft=ref({}),dialog=ref(),error=ref('')
function get(){return {mode:mode.value,custom:{...custom.value}}}
function set(v){mode.value=v?.mode||'all';custom.value={start:'',end:'',...v?.custom}}
function range(){return dateRange(mode.value,custom.value)}
async function open(){draft.value={start:custom.value.start||BeijingTime.date(),end:custom.value.end||BeijingTime.date()};error.value='';await nextTick();dialog.value.showModal()}
function choose(e){const v=e.target.value;if(v==='custom'){e.target.value=mode.value;open()}else{mode.value=v;props.changed()}}
function save(){if(draft.value.start>draft.value.end){error.value='开始日期不能晚于结束日期';return}custom.value={...draft.value};mode.value='custom';dialog.value.close();props.changed()}
defineExpose({get,set,range})
</script>
<template><select aria-label="退货建单日期筛选" :value="mode" @change="choose"><option v-for="(label,key) in options" :key="key" :value="key">{{label}}</option></select><button v-show="mode==='custom'" type="button" @click="open">修改</button>
<Teleport to="body"><dialog ref="dialog" class="service-filter-dialog"><form @submit.prevent="save"><h3>指定日期范围</h3><label>开始日期<input v-model="draft.start" type="date" name="start" required></label><label>结束日期<input v-model="draft.end" type="date" name="end" required></label><p role="alert">{{error}}</p><footer><button type="button" @click="dialog.close()">取消</button><button>确定</button></footer></form></dialog></Teleport></template>
<style>.service-filter-dialog{border:0;border-radius:14px;padding:24px;width:min(380px,90vw)}.service-filter-dialog::backdrop{background:#14223b66}.service-filter-dialog input{box-sizing:border-box;width:100%;padding:10px;border:1px solid #d5e1f5;border-radius:7px;margin:12px 0}.service-filter-dialog footer{display:flex;justify-content:flex-end;gap:10px}.return-tools{flex-wrap:wrap}.return-tools select{height:42px;border:1px solid #dfe5ee;background:white;border-radius:8px;padding:0 28px 0 10px;max-width:190px}</style>
