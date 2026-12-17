<script setup>
import {computed,ref,watch} from 'vue'
import OrderTable from '../../components/OrderTable.vue'
const props=defineProps(['model'])
const cfg=computed(()=>props.model.state)
const category=computed(()=>cfg.value.category)
const headers={users:['姓名','登录账号','角色 / 单位','可用栏目','客户来源','公司主体权限','产品品牌','状态','操作'],sources:['客户来源','排序','状态','操作'],units:['维修单位','类型','排序','状态','操作'],companies:['公司全称','显示简称','排序','售后状态','操作'],brands:['品牌名称','排序','状态','操作']}
const rowIds={users:'userRows',sources:'sourceRows',units:'unitRows',companies:'companyRows',brands:'brandRows'}
const sortKeys={users:['name','account','role','','','','','enabled'],sources:['name','','enabled'],units:['name','kind','','enabled'],companies:['name','short_name','','enabled'],brands:['name','','enabled']}
const selectedRole=ref('all'),page=ref(1),sortRevision=ref(0)
const sorter=ListSort.create(Object.fromEntries(sortKeys[category.value].map((key,i)=>[key,{label:headers[category.value][i],value:row=>key==='kind'?cfg.value.unitKinds[row.kind]:key==='role'?(cfg.value.roles[row.role]||'')+' '+unitName(row.supplierId):row[key]}]).filter(([key])=>key)),()=>{sortRevision.value++;page.value=1})
function unitName(id){return cfg.value.catalog.units.find(u=>u.id===id)?.name||''}
function summary(items,ids,all){return cfg.value.permissionSummary(items,ids,all)}
function modules(user){
  const role=user.role==='supplier'?'repair':user.role
  const options=cfg.value.moduleTypes[role]
  if(!options)return '—'
  const ids=user[role+'Modules']
  return summary(Object.entries(options).map(([id,name])=>({id,name})),ids,!Array.isArray(ids))
}
const rows=computed(()=>{
  void sortRevision.value
  const rows=cfg.value.catalog[category.value]||[]
  if(category.value==='users')return sorter.sort(rows.filter(x=>selectedRole.value==='all'||x.role===selectedRole.value),()=>0)
  return sorter.sort(rows,(a,b)=>a.sort_order-b.sort_order)
})
const pages=computed(()=>Math.max(1,Math.ceil(rows.value.length/100))),visible=computed(()=>rows.value.slice((page.value-1)*100,page.value*100))
watch(selectedRole,()=>page.value=1);watch(pages,n=>page.value=Math.min(n,page.value))
</script>
<template>
<div v-if="category==='users'" class="toolbar"><select id="userRoleFilter" v-model="selectedRole"><option value="all">全部用户</option><option v-for="(name,id) in cfg.roles" :key="id" :value="id">{{name}}</option></select></div>
<div class="panel"><OrderTable><table data-pagination="server" data-vue-owned><thead><tr><th v-for="(h,i) in headers[category]" :key="h"><button v-if="sortKeys[category][i]" class="list-sort-button" :class="{'is-sorted':sortRevision&&sorter.rules[0]?.key===sortKeys[category][i]}" :data-list-sort="sortKeys[category][i]" :aria-pressed="sorter.rules[0]?.key===sortKeys[category][i]" @click="sorter.toggle(sortKeys[category][i])">{{h}} ↓</button><template v-else>{{h}}</template></th></tr></thead>
<tbody :id="rowIds[category]"><tr v-for="x in visible" :key="x.id"><td>{{x.name}}</td>
  <template v-if="category==='users'"><td>{{x.account}}</td><td>{{cfg.roles[x.role]||(x.role==='designer'?'美工人员（角色已删除）':'角色已删除')}}<small>{{unitName(x.supplierId)||'-'}}</small></td>
    <td>{{modules(x)}}</td><td>{{x.role==='service'?summary(cfg.catalog.sources,x.sourceIds,x.sourceMode==='all'):'-'}}</td>
    <td>{{x.role==='service'?summary(cfg.catalog.companies,x.companyIds,x.companyMode==='all'):'-'}}</td><td>{{x.role==='service'?summary(cfg.catalog.brands||[],x.brandIds):'-'}}</td>
  </template>
  <template v-else><td v-if="category==='units'">{{cfg.unitKinds[x.kind]||'—'}}</td><td v-if="category==='companies'">{{x.short_name||x.name}}</td><td>{{x.sort_order}}</td></template>
  <td><template v-if="x.roleRetired">角色已失效</template><span v-else class="tag" :class="{inactive:!x.enabled}">{{x.enabled?'启用':'停用'}}</span><small v-if="category==='users'">{{x.approved?'已审核':'未审核'}}</small></td>
  <td><button class="mini" v-if="x.roleRetired" :data-delete-retired="x.id">删除账号</button><button class="mini" v-else :data-edit="category" :data-id="x.id">{{category==='users'?'编辑资料 / 权限':'编辑'}}</button></td>
</tr></tbody></table><template #pager><div class="pager platform-pagination"><span>第 {{page}} / {{pages}} 页</span><button :disabled="page===1" @click="page--">上一页</button><button :disabled="page===pages" @click="page++">下一页</button></div></template></OrderTable></div>
</template>
