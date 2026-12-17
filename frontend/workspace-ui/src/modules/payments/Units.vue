<script setup>
import {computed,ref,watch} from 'vue'
import OrderTable from '../../components/OrderTable.vue'
const props=defineProps(['model'])
const state=computed(()=>props.model.state),page=ref(1)
const pages=computed(()=>Math.max(1,Math.ceil(state.value.rows.length/100)))
const visible=computed(()=>state.value.rows.slice((page.value-1)*100,page.value*100))
watch(pages,n=>page.value=Math.min(page.value,n))
watch(()=>state.value.scope,()=>page.value=1)
const headers=computed(()=>state.value.companies?[['编号','unit_code'],['付款方单位','name'],['开户银行','bank_name'],['付款账号','bank_account'],['税号','tax_no'],['备注'],['操作']]:[['类型','supplier_type'],['编号','unit_code'],['供应商','name'],['联系人','contact'],['联系电话','phone'],['账户名称','account_name'],['收款账号','account_no'],['开户银行','bank_name'],['开户支行','bank_branch'],['公司类型','company_type'],['备注'],['状态','enabled'],['操作']])
function direction(key){return state.value.sort.find(x=>x.key===key)?.direction}
</script>
<template>
<OrderTable :key="state.scope"><table :style="{minWidth:state.companies?'940px':'1280px'}" data-pagination="server" data-vue-owned data-fixed-scroll="true" data-unbounded-rows="true" :aria-label="state.companies?'付款方单位列表':'供应商列表'">
  <thead><tr><th v-if="!state.companies&&state.batch.active" style="width:40px"><input class="supplier-batch-checkbox" type="checkbox" aria-label="选择本页供应商" :checked="visible.length>0&&visible.every(x=>state.batch.ids.includes(x.id))" @change="state.batch.change('select',$event.target.checked?[...new Set([...state.batch.ids,...visible.map(x=>x.id)])]:state.batch.ids.filter(id=>!visible.some(x=>x.id===id)))"></th><th v-for="([label,key],i) in headers" :key="label" :data-column-key="label+':'+i" :aria-sort="key?(direction(key)==='asc'?'ascending':direction(key)==='desc'?'descending':'none'):undefined"><button v-if="key" type="button" class="column-sort" :class="{'is-sorted':direction(key)}" :data-sort-scope="state.scope" :data-sort-key="key" :aria-pressed="!!direction(key)">{{label}} {{key==='unit_code'?'↑↓':'↓'}}</button><template v-else>{{label}}</template></th></tr></thead>
  <tbody><tr v-for="x in visible" :key="x.id">
    <td v-if="!state.companies&&state.batch.active"><input class="supplier-batch-checkbox" type="checkbox" :aria-label="'选择'+x.name" :checked="state.batch.ids.includes(x.id)" @change="state.batch.change('select',$event.target.checked?[...state.batch.ids,x.id]:state.batch.ids.filter(id=>id!==x.id))"></td><td v-if="!state.companies">{{x.supplier_type||'—'}}</td><td>{{x.unit_code}}</td><td><b>{{x.name}}</b><small v-if="state.companies&&!x.enabled" class="unit-disabled">已停用</small></td>
    <template v-if="state.companies"><td>{{x.bank_name}}</td><td>{{x.bank_account}}</td><td>{{x.tax_no}}</td></template>
    <template v-else><td>{{x.contact}}</td><td>{{x.phone}}</td><td v-for="k in ['account_name','account_no','bank_name','bank_branch','company_type']" :key="k"><div class="unit-account-field" v-for="(a,i) in (x.accounts.length?x.accounts:[{}])" :key="a.id||i">{{a[k]||'—'}}</div></td></template>
    <td>{{x.notes}}</td><td v-if="!state.companies">{{x.enabled?'启用':'已停用'}}</td>
    <td class="actions platform-action-cell"><button :data-action="state.companies?'editCompany':'editSupplier'" :data-id="x.id">编辑</button><button v-if="!state.companies" data-action="manageAccounts" :data-id="x.id">编辑收款账户</button><button v-if="!state.companies" class="danger" data-action="deleteSupplier" :data-id="x.id">删除</button></td>
  </tr><tr v-if="!visible.length"><td :colspan="headers.length+(!state.companies&&state.batch.active?1:0)" class="empty">暂无单位</td></tr></tbody>
</table><template #pager><div class="pager platform-pagination"><span>第 {{page}} / {{pages}} 页</span><button :disabled="page===1" @click="page--">上一页</button><button :disabled="page===pages" @click="page++">下一页</button></div></template></OrderTable>
</template>

<style scoped>
input.supplier-batch-checkbox {
  width: 16px !important;
  height: 16px !important;
  min-width: 16px !important;
  min-height: 16px !important;
  padding: 0 !important;
  margin: 0;
  vertical-align: middle;
  cursor: pointer;
}
</style>
