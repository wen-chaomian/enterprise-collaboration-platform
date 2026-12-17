<script setup>
import {ref} from 'vue'
import {supplierTypes} from './supplier-types.js'
import AccountFields from './AccountFields.vue'
const props=defineProps(['kind','row','fields','accountFields'])
const values=ref(Object.fromEntries(props.fields.map(([key,,column])=>[key,props.row?.[column]??''])))
const drafts=ref([])
let newKey=0
</script>
<template>
  <AccountFields v-if="kind==='account'" :fields="accountFields" :row="row"/>
  <template v-else><label v-for="[key,label,column,required] in fields" :key="key">{{label}}{{required?' *':''}}<select v-if="key==='supplierType'" :name="key" v-model="values[key]"><option value="">请选择</option><option v-for="type in supplierTypes" :key="type">{{type}}</option></select><input v-else :name="key" v-model="values[key]" :required="required"></label></template>
  <label v-if="row">状态<select name="enabled"><option value="1" :selected="!!row.enabled">启用</option><option value="0" :selected="!row.enabled">停用</option></select></label>
  <section v-if="kind!=='company' && kind!=='account' && !row" class="wide"><h3>收款账户</h3><input type="hidden" name="accounts" :value="JSON.stringify(drafts.map(item=>item.values))"><div id="draftAccounts">
    <section v-for="draft in drafts" :key="draft.key" class="draft-account formGrid"><AccountFields :fields="accountFields" :draft="true" :values="draft.values"/>
      <button type="button" class="danger" @click="drafts=drafts.filter(item=>item!==draft)">移除</button></section>
  </div><button type="button" id="addDraftAccount" @click="drafts.push({key:++newKey,values:{companyType:'小规模'}})">＋1</button></section>
</template>
