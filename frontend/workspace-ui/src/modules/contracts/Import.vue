<script setup>
import {ref,computed,watch,onMounted,onBeforeUnmount} from 'vue'
import {ElMessage} from 'element-plus'
import {useContract} from './context.js'
import Tag from './Tag.vue'
import FileView from './FileView.vue'
const {api,act,go,refreshBadges}=useContract(),list=ref([]),sel=ref(null),d=ref(null),v=ref({}),cust=ref('new'),preview=ref(false)
const status={recognizing:'识别中',recognized:'已识别',to_confirm:'待核对',failed:'失败',archived:'已归档',skipped:'已跳过'},fields=[['partyA','甲方'],['partyB','乙方'],['amount','合同金额'],['signDate','签署日期'],['endDate','有效期至']]
const uploading=ref(false),fileInput=ref(null)
let timer, detailTicket=0, listTicket=0, disposed=false

async function loadList(){
 const ticket=++listTicket
 const {items}=await api('/api/contracts/import')
 if(disposed||ticket!==listTicket)return
 list.value=items
 if(!sel.value)sel.value=items.find(t=>['to_confirm','recognized','failed'].includes(t.status))?.id||items[0]?.id||null
}
async function detail(){
 const id=sel.value, ticket=++detailTicket
 if(!id)return
 const task=await api('/api/contracts/import/'+id)
 if(disposed||ticket!==detailTicket||id!==sel.value)return
 const e=task.extracted||{}
 d.value=task
 v.value={partyA:e.partyA||'',partyB:e.partyB||'',amount:e.amount??null,signDate:e.signDate||'',endDate:e.endDate||''}
 cust.value=task.matchedCustomer?'match':'new'
}
watch(sel,()=>{
 d.value=null
 preview.value=false
 act(detail)
},{flush:'sync'})
watch([sel,()=>list.value.find(t=>t.id===sel.value)?.status],([id,status],[previousId,previous])=>{
 if(id===previousId&&previous==='recognizing'&&status&&status!==previous&&(!d.value||d.value.status!==status))act(detail)
})
function schedulePoll(){
 clearTimeout(timer)
 if(disposed||!list.value.some(t=>t.status==='recognizing'))return
 timer=setTimeout(async()=>{
  if(!document.hidden)await act(async()=>{
   const ids=list.value.filter(t=>t.status==='recognizing').map(t=>t.id)
   if(!ids.length)return
   let changed=false
   for(let i=0;i<ids.length&&!disposed;i+=100){
    const batch=ids.slice(i,i+100)
    const status=await api('/api/contracts/import/status?ids='+batch.join(','))
    if(status.items.length!==batch.length||status.items.some(t=>t.status!=='recognizing')){changed=true;break}
   }
   if(!disposed && changed){
    await loadList()
    await refreshBadges()
   }
  })
  if(!disposed)schedulePoll()
 },3000)
}
defineExpose({refresh:()=>uploading.value?false:loadList()})
watch(list,schedulePoll)
onMounted(()=>act(loadList))
onBeforeUnmount(()=>{disposed=true;clearTimeout(timer)})
async function upload(e){
 if(uploading.value)return
 const fs=Array.from(e.target?.files||e.dataTransfer?.files||[]);if(!fs.length)return
 uploading.value=true
 try{await act(async()=>{const form=new FormData();fs.forEach(f=>form.append('file',f));const r=await api('/api/contracts/import',{form});const errors=r.items.filter(x=>x.error),added=r.items.filter(x=>x.id&&!x.reused).length,reused=r.items.filter(x=>x.reused).length;if(errors.length)ElMessage.error(errors[0].fileName+':'+errors[0].error);if(added)ElMessage.success(`已加入 ${added} 个文件`);if(reused)ElMessage.info(`${reused} 个文件已在队列中`);await loadList();sel.value=r.items.find(x=>x.id)?.id||list.value[0]?.id;refreshBadges()})}
 finally{if(e.target?.value)e.target.value='';uploading.value=false}
}
const canAct=computed(()=>d.value&&d.value.id===sel.value&&['to_confirm','recognized','failed'].includes(d.value.status)),cnt=computed(()=>({ok:list.value.filter(t=>['archived','recognized'].includes(t.status)).length,todo:list.value.filter(t=>t.status==='to_confirm').length,run:list.value.filter(t=>t.status==='recognizing').length}))
function low(k){return d.value?.confidences&&k in d.value.confidences&&(d.value.extracted?.[k]==null||d.value.confidences[k]<d.value.threshold)}
const marked=computed(()=>{const text=d.value?.extracted?.text||'',marks=[v.value.partyA,v.value.partyB,...['amount','signDate','endDate'].map(k=>d.value?.extracted?.sources?.[k])].filter(x=>x&&String(x).length>1).map(String);if(!marks.length)return [{text,mark:false}];const re=new RegExp('('+[...new Set(marks)].map(s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|')+')','g');return text.split(re).map(text=>({text,mark:marks.includes(text)}))})
async function confirm(){if(!canAct.value)return;const id=sel.value;if(!v.value.partyA?.trim())return ElMessage.error('请填写甲方');if(v.value.amount==null)return ElMessage.error('请填写合同金额');if(!v.value.signDate)return ElMessage.error('请填写签署日期');await act(async()=>{const r=await api(`/api/contracts/import/${id}/confirm`,{body:{...v.value,partyB:v.value.partyB||null,endDate:v.value.endDate||null,customerId:cust.value==='match'?d.value.matchedCustomer?.id||null:null,newCustomer:cust.value==='new'}});ElMessage.success('已归档:'+r.contractNo);await loadList();if(sel.value===id)sel.value=list.value.find(t=>['to_confirm','recognized','failed'].includes(t.status))?.id||null;refreshBadges()})}
async function change(action){if(!canAct.value)return;const id=sel.value;await act(async()=>{await api(`/api/contracts/import/${id}/${action}`,{body:{}});await loadList();if(sel.value===id)await detail();refreshBadges()})}
</script>
<template><div class="contract-import-upload" :aria-busy="uploading" @dragover.prevent.stop @drop.prevent.stop="upload"><div class="import-file-icon" aria-hidden="true">↥</div><div class="import-upload-copy"><h3>拖入合同文件，自动识别</h3><p>PDF、Word、图片 · 支持批量导入</p></div><button type="button" class="import-pick" :class="{busy:uploading}" :disabled="uploading" @click="fileInput?.click()">{{uploading?'正在上传…':'选择文件'}}</button><input ref="fileInput" type="file" data-custom-upload multiple accept=".pdf,.doc,.docx,.png,.jpg,.jpeg" hidden :disabled="uploading" @change.stop="upload"></div><div class="row2 mt contract-import-layout"><div class="page-card import-queue"><h3>导入队列</h3><div class="hint">已识别 {{cnt.ok}} · 待确认 {{cnt.todo}} · 识别中 {{cnt.run}}</div><div v-if="!list.length" class="hint">还没有导入的文件</div><div v-for="t in list" :key="t.id" class="q" :class="{on:sel===t.id}" @click="sel=t.id"><span class="n">{{t.fileName}}<small>{{t.status==='failed'?t.errorMsg:t.duplicateContractId&&t.status!=='archived'?'可能重复':status[t.status]}}</small></span><Tag :value="t.status">{{status[t.status]}}</Tag></div></div><div class="page-card col"><div v-if="!d" class="hint">选择左侧文件核对识别结果</div><template v-else><div class="original-flex"><div><h3>核对识别结果</h3><div class="hint">{{d.fileName}} · 颜色标出的字段把握不高,请重点看</div></div><span class="spacer"/><Tag v-if="d.duplicate&&d.status!=='archived'" value="mid">发现可能重复:{{d.duplicate.contractNo}}</Tag><el-button size="small" @click="preview=true">在线预览原件</el-button></div><div v-if="d.status==='recognizing'" class="hint">AI 正在识别中,稍候自动刷新…</div><div v-if="d.status==='failed'" class="risk h"><b>识别失败</b><p>{{d.errorMsg}}。可重试,或在右侧直接手动录入。</p><el-button size="small" @click="change('retry')">重试识别</el-button></div><div v-if="d.status==='archived'" class="risk g"><b>{{d.contractId?'已归档':'已归档，合同已删除'}}</b></div><div v-if="d.status==='skipped'" class="risk l"><b>已跳过</b></div><div v-if="d.status!=='recognizing'" class="row2"><div class="col"><div class="doc" style="min-height:300px;white-space:pre-wrap;max-height:420px;overflow:auto"><template v-if="d.extracted?.text"><template v-for="(part,i) in marked" :key="i"><mark v-if="part.mark">{{part.text}}</mark><template v-else>{{part.text}}</template></template></template><template v-else>无可预览的文字,请点“查看原件”核对。</template></div></div><div class="col"><div v-for="[k,label] in fields" :key="k" class="fld original-flex" :class="{lowc:low(k)}" style="margin-bottom:12px"><label style="width:76px;flex:none;margin:0;white-space:nowrap">{{label}}</label><el-input-number v-if="k==='amount'" v-model="v[k]" :min="0" :precision="2" :controls="false" :disabled="!canAct" style="flex:1"/><el-date-picker v-else-if="k==='signDate'||k==='endDate'" v-model="v[k]" value-format="YYYY-MM-DD" :disabled="!canAct" style="flex:1"/><el-input v-else v-model="v[k]" :disabled="!canAct" style="flex:1"/><em :style="{fontStyle:'normal',fontSize:'12px',width:'46px',textAlign:'right',color:low(k)?'#d97706':'#16a34a'}">{{d.confidences?.[k]!=null?Math.round(d.confidences[k]*100)+'%':''}}</em></div><div class="original-flex"><label style="width:76px;flex:none;color:#6b768c;font-size:13px">关联客户</label><el-select v-model="cust" :disabled="!canAct" style="flex:1"><el-option v-if="d.matchedCustomer" value="match" :label="'已匹配:'+d.matchedCustomer.name+'(客户库)'"/><el-option value="new" label="新建客户"/></el-select></div></div></div><div v-if="canAct" class="original-actions"><el-button @click="change('skip')">跳过</el-button><el-button type="primary" @click="confirm">确认并归档</el-button></div><el-button v-if="d.status==='archived'&&d.contractId&&!d.duplicate" link type="primary" @click="go('contracts')">去合同列表查看</el-button></template></div></div><el-dialog class="contract-original-dialog" v-model="preview" title="原件预览" width="85%" destroy-on-close><FileView v-if="d" :url="'/api/contracts/files/'+d.fileId+(/\.docx$/i.test(d.fileName||'')?'?view=html':'')"/></el-dialog></template>

<style scoped>
.contract-import-upload{display:flex;align-items:center;gap:16px;padding:22px 24px;border:1px dashed #b8cdf0;border-radius:12px;background:#fff;margin-bottom:18px}
.import-file-icon{display:grid;place-items:center;flex:none;width:44px;height:44px;border-radius:12px;background:#edf4ff;color:#2563eb;font-size:28px}
.import-upload-copy{flex:1}.import-upload-copy h3{margin:0;font-size:15px}.import-upload-copy p{margin:5px 0 0;color:#74829b;font-size:13px}
.import-pick{border:0;font-family:inherit;display:inline-flex;align-items:center;justify-content:center;padding:10px 20px;border-radius:8px;background:#2563eb;color:#fff;cursor:pointer;white-space:nowrap;font-size:14px}.import-pick.busy{opacity:.65;cursor:wait}.import-pick:focus-within{outline:2px solid #93b4ff;outline-offset:3px}
.contract-import-layout{align-items:stretch;gap:18px}.import-queue{width:280px;flex:none}.import-queue .q{margin-top:10px;padding:12px;border-radius:8px}.import-queue .n{overflow-wrap:anywhere}.contract-import-layout>.col{min-width:0}.contract-import-layout .original-actions{border-top:1px solid #e5eaf3;padding-top:16px;margin-top:20px}
@media(max-width:850px){.contract-import-layout{flex-direction:column}.import-queue{width:auto}.contract-import-upload{flex-wrap:wrap;padding:18px}}
</style>
