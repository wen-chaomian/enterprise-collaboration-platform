<script setup>
import {ref,reactive,onMounted} from 'vue'
import {useContract,yuan,query,sourceLabels} from './context.js'
import {ElMessage,ElMessageBox} from 'element-plus'
import Table from './Table.vue'
import Tag from './Tag.vue'
const deleting=ref(null)
const {api,act,go,download,refreshBadges}=useContract(),f=reactive({page:1}),search=ref(''),amount=ref(''),dates=ref(null),data=ref({items:[],total:0,pageSize:20}),loading=ref(false)
const cols=[{key:'contractNo',label:'合同编号'},{key:'partyAName',label:'客户名称'},{key:'totalAmount',label:'金额',align:'right'},{key:'signDate',label:'签署日期'},{key:'endDate',label:'到期日期'},{key:'displayStatus',label:'状态'},{key:'source',label:'来源'},{key:'createdByName',label:'经办人'},{key:'maxRiskLevel',label:'AI风险'},{key:'actions',label:'操作',width:'70px'}]
let requestVersion=0
async function load(reset=true){
 if(reset)f.page=1
 const version=++requestVersion
 loading.value=true
 await act(async()=>{
  try {
   const result=await api('/api/contracts?'+query(f))
   if(version!==requestVersion)return
   const lastPage=Math.max(1,Math.ceil(result.total/result.pageSize))
   if(f.page>lastPage){
    f.page=lastPage
    return load(false)
   }
   data.value=result
  } catch(error){
   if(version===requestVersion)throw error
  } finally {
   if(version===requestVersion)loading.value=false
  }
 })
}
async function removeContract(row){
 if(deleting.value!==null)return
 deleting.value=row.id
 try {
  const confirmed=await ElMessageBox.confirm(
   `删除合同「${row.contractNo}」及其关联的审核记录和附件？删除后无法撤销。`,
   '确认删除合同',{confirmButtonText:'确认删除',cancelButtonText:'取消',type:'warning',autofocus:false}
  ).then(()=>true,()=>false)
  if(!confirmed)return
  await act(async()=>{
   await api('/api/contracts/'+row.id,{method:'DELETE'})
   ElMessage.success('合同已删除')
   await Promise.all([load(false),refreshBadges()])
  })
 } finally {
  deleting.value=null
 }
}
function changeAmount(v){f.amount=v==='custom'?'':v;f.amountMin=f.amountMax=undefined;load()}
function dateChanged(v){f.signFrom=v?.[0];f.signTo=v?.[1];load()}
const shortcuts=[{text:'本月',value:()=>{const n=new Date();return [new Date(n.getFullYear(),n.getMonth(),1),new Date(n.getFullYear(),n.getMonth()+1,0)]}}]
onMounted(()=>load())
defineExpose({refresh:()=>load(false)})
</script>
<template><div class="original-flex" style="flex-wrap:wrap;margin-bottom:16px;gap:8px"><el-input v-model="search" clearable placeholder="搜索客户名称、合同编号" style="width:260px" @keyup.enter="f.keyword=search;load()" @clear="f.keyword='';load()"><template #append><button aria-label="搜索" style="border:0;background:none;cursor:pointer" @click="f.keyword=search;load()">⌕</button></template></el-input><el-select v-model="f.status" clearable placeholder="全部状态" style="width:130px" @change="load()"><el-option v-for="(label,key) in {active:'已生效',reviewing:'审核中',draft:'草稿',sent:'已发送',expiring:'即将到期',expired:'已到期',voided:'已作废'}" :key="key" :value="key" :label="label"/></el-select><el-select v-model="f.source" clearable placeholder="全部来源" style="width:130px" @change="load()"><el-option v-for="(label,key) in sourceLabels" :key="key" :value="key" :label="label"/></el-select><el-select v-model="amount" clearable placeholder="金额不限" style="width:140px" @change="changeAmount"><el-option v-for="(label,key) in {lt1000:'1000 元以下',mid:'1000–5000 元',gt5000:'5000 元以上',custom:'自定义'}" :key="key" :value="key" :label="label"/></el-select><template v-if="amount==='custom'"><el-input-number v-model="f.amountMin" :min="0" placeholder="最小" :controls="false" style="width:90px" @change="load()"/><el-input-number v-model="f.amountMax" :min="0" placeholder="最大" :controls="false" style="width:90px" @change="load()"/></template><el-date-picker v-model="dates" type="daterange" start-placeholder="签署日期起" end-placeholder="签署日期止" value-format="YYYY-MM-DD" :shortcuts="shortcuts" style="width:260px;flex:none" @change="dateChanged"/><el-select v-model="f.risk" clearable placeholder="风险:全部" style="width:130px" @change="load()"><el-option label="曾有风险" value="any"/><el-option label="无风险" value="none"/></el-select><el-button @click="act(()=>download('/api/contracts/export?'+query({...f,page:undefined})))">导出</el-button><el-button type="primary" @click="go('new',null,'list')">创建合同</el-button></div><section v-loading="loading" class="page-card" style="padding:6px 8px"><Table :rows="data.items" :columns="cols" @row="go('detail',$event.id)"><template #totalAmount="{row}">{{yuan(row.totalAmount)}}</template><template #displayStatus="{row}"><Tag :value="row.displayStatus"/><span v-if="row.archiveType==='not_returned'" style="color:#d97706;font-size:12px;margin-left:8px">未回传</span></template><template #source="{row}">{{sourceLabels[row.source]}}</template><template #maxRiskLevel="{row}"><span v-if="row.maxRiskLevel==='none'" style="color:#6b768c">无</span><span v-else :title="row.bossConfirmed?'客服已标记与BOSS确认':''"><Tag risk :value="row.maxRiskLevel"/></span></template><template #actions="{row}"><el-button link type="danger" :disabled="deleting!==null" @click.stop="removeContract(row)">删除</el-button></template></Table><div class="original-pagination"><span>共 {{data.total}} 份合同</span><el-pagination v-model:current-page="f.page" :page-size="20" :total="data.total" layout="prev,pager,next" @current-change="load(false)"/></div></section></template>
