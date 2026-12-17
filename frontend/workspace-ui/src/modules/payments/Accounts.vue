<script setup>
import {ref,shallowRef} from 'vue'
import AccountFields from './AccountFields.vue'
const props=defineProps(['supplier','fields','save','remove','close'])
const supplier=shallowRef(props.supplier), editing=shallowRef(null), saving=ref(false), managerError=ref(''), editorError=ref('')
function open(row){editing.value={row};editorError.value=''}
async function submit(event){
  if(saving.value)return
  saving.value=true;editorError.value=''
  try {
    supplier.value=await props.save(editing.value.row,Object.fromEntries(new FormData(event.currentTarget)))
    editing.value=null
  }catch(error){editorError.value=error.message}finally{saving.value=false}
}
async function remove(row){
  if(saving.value||!window.confirm('确认删除收款账户“'+row.account_name+'”（'+row.account_no+'）？历史付款记录将保留。'))return
  saving.value=true;managerError.value=''
  try{supplier.value=await props.remove(row)}catch(error){managerError.value=error.message}finally{saving.value=false}
}
</script>
<template>
  <Teleport to="body">
    <div class="modal account-manager"><div class="dialog"><header><h2>编辑收款账户 · {{supplier.name}}</h2><div><button type="button" data-add :disabled="saving" @click="open(null)">添加收款账户</button> <button type="button" data-close aria-label="关闭账户管理" :disabled="saving" @click="close">×</button></div></header>
      <div class="account-manager-body">
        <section v-for="(account,i) in supplier.accounts" :key="account.id" class="managed-account">
          <div class="unitTitle"><h3>账户 {{i+1}}</h3><div><button type="button" :data-edit="account.id" :disabled="saving" @click="open(account)">编辑</button> <button type="button" class="danger" :data-delete="account.id" :disabled="saving" @click="remove(account)">删除</button></div></div>
          <dl><template v-for="[,label,column] in fields" :key="column"><dt>{{label}}</dt><dd>{{account[column]||'—'}}</dd></template></dl><small v-if="!account.enabled">已停用</small>
        </section><p v-if="!supplier.accounts.length">暂无收款账户</p><p class="error" data-error>{{managerError}}</p>
      </div>
    </div></div>
    <div v-if="editing" class="modal account-editor"><div class="dialog"><header><h2>{{editing.row?'编辑':'新增'}}收款账户</h2><button type="button" data-close aria-label="关闭收款账户表单" :disabled="saving" @click="editing=null">×</button></header>
      <form @submit.prevent="submit"><div class="formGrid"><AccountFields :fields="fields" :row="editing.row"/></div><p class="error">{{editorError}}</p><footer><button class="primary" :disabled="saving">确认保存</button></footer></form>
    </div></div>
  </Teleport>
</template>
