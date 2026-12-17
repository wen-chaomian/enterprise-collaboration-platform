<script setup>
import {computed,ref,watch,onMounted} from 'vue'
import {ElMessage} from 'element-plus'
import {useContract,fmtTime,riskLabels} from './context.js'
import Table from './Table.vue'
import Tag from './Tag.vue'
import ReviewReport from './ReviewReport.vue'
import RepeatReview from './RepeatReview.vue'
const props=defineProps({rulesOnly:Boolean})
const {api,act,go,refreshBadges}=useContract(),tab=ref(props.rulesOnly?'rules':'rec'),list=ref([]),sel=ref(null),d=ref(null),uploading=ref(false),bossOpen=ref(false),bossNote=ref(''),rules=ref([]),edit=ref(null),testing=ref(false),hits=ref(null)
const scope={all:'全部合同',ours:'我方模板',customer:'客户模板'};let ticket=0
async function loadList(pick){list.value=(await api('/api/contracts/review')).items;sel.value=pick||sel.value||list.value[0]?.id||null}
async function detail(){const n=++ticket;if(!sel.value){d.value=null;return}const r=await api('/api/contracts/review/'+sel.value);if(n===ticket)d.value=r}
async function loadRules(){rules.value=(await api('/api/contracts/rules')).items}
onMounted(()=>act(props.rulesOnly?loadRules:loadList));watch(sel,()=>act(detail));watch(tab,t=>{if(t==='rules')act(loadRules)})
async function upload(e){const file=e.target.files[0];if(!file)return;uploading.value=true;await act(async()=>{const form=new FormData();form.append('file',file);const r=await api('/api/contracts/review/upload',{form});await loadList(r.recordId);if(r.aiError || r.ruleResults?.some(rule=>rule.status==='unconfirmed'))ElMessage.warning('部分规则未取得结论，请查看审核明细');else ElMessage.success('审核完成');refreshBadges()});uploading.value=false;e.target.value=''}
async function repeatReview(){
  const current=d.value
  const path=current.contractId?`/api/contracts/${current.contractId}/review`:`/api/contracts/review/${current.id}/repeat`
  await act(async()=>{const result=await api(path,{method:'POST',body:{referenceId:current.id}});await loadList(result.recordId);refreshBadges()})
}
async function decide(body,ok){await act(async()=>{await api(`/api/contracts/review/${sel.value}/decision`,{body});ElMessage.success(ok);bossOpen.value=false;bossNote.value='';await detail();await loadList();refreshBadges()})}
const decText=x=>x?`${x.decidedByName} ${{pass:'确认通过',revise:'退回修改',continue_original:'按原条款继续'}[x.decision]}${x.bossConfirmed?',已和BOSS确认':''}${x.bossConfirmNote?'('+x.bossConfirmNote+')':''}`:''
async function toggle(r,enabled){await act(async()=>{await api('/api/contracts/rules/'+r.id,{method:'PATCH',body:{enabled}});await loadRules()})}
async function save(){if(!edit.value.name?.trim()||!edit.value.description?.trim())return ElMessage.error('请填写规则名称和检查内容');await act(async()=>{const {id,name,description,level,scope}=edit.value;await api('/api/contracts/rules'+(id?'/'+id:''),{method:id?'PUT':'POST',body:{name,description,level,scope}});edit.value=null;ElMessage.success('规则已保存');await loadRules()})}
const testInput=ref(null),dragDepth=ref(0),testName=ref(''),testError=ref('')
const reportRules=computed(()=>hits.value?.ruleResults || [])
const matchedCount=computed(()=>reportRules.value.filter(r=>r.status==='hit').length)
const unconfirmed=computed(()=>reportRules.value.filter(r=>r.status==='unconfirmed'))
const testTypes=['.docx','.pdf','.png','.jpg','.jpeg']
function dragEnter(event){
 if(!testing.value && event.dataTransfer.types.includes('Files'))dragDepth.value++
}
function dropTest(event){
 dragDepth.value=0
 return testFiles(event.dataTransfer.files)
}
function chooseTest(event){
 const files=Array.from(event.target.files)
 event.target.value=''
 return testFiles(files)
}
async function testFiles(files){
 if(testing.value || !files.length)return
 const previous=hits.value
 hits.value=null
 testError.value=''
 testName.value=files.length===1?files[0].name:''
 if(files.length!==1){testError.value='每次请选择一份测试合同';return}
 const file=files[0]
 if(!testTypes.some(ext=>file.name.toLowerCase().endsWith(ext))){testError.value='支持 DOCX、PDF、PNG 和 JPG 文件';return}
 testing.value=true
 dragDepth.value=0
 try{
  const form=new FormData()
  form.append('file',file)
  if(previous?.reviewKey)form.append('previousTest',JSON.stringify({reviewKey:previous.reviewKey,ruleResults:previous.ruleResults.map(({id,status,basis})=>({id,status,basis}))}))
  const result=await api('/api/contracts/rules/test',{form})
  if(!Array.isArray(result?.issues)||!Array.isArray(result?.passed))throw Error('未收到完整的测试结果，请重新选择文件测试')
  if(!Array.isArray(result.ruleResults))throw Error('未收到逐条规则结果，请联系管理员更新服务后重试')
  hits.value=result
 }catch(error){
  testError.value=error instanceof SyntaxError?'服务器未返回测试结果，请稍后重试':(error.message||'请求失败，请重新选择文件测试')
 }finally{testing.value=false}
}
defineExpose({refresh:()=>uploading.value||bossOpen.value?false:loadList(),refreshRules:()=>edit.value||testing.value?false:loadRules()})
</script>
<template><div v-if="!rulesOnly" class="original-tabs"><button :class="{on:tab==='rec'}" @click="tab='rec'">合同审核</button><span class="spacer"/><el-button type="primary" @click="go('new',null,'review')">创建合同</el-button></div><div v-if="tab==='rec'" class="row2"><div class="page-card" style="width:340px;flex:none"><h3>审核记录</h3><div class="hint">最近 {{list.length}} 份</div><div v-if="!list.length" class="hint">还没有审核记录</div><div v-for="r in list" :key="r.id" class="q" :class="{on:sel===r.id}" @click="sel=r.id"><span class="n">{{r.title}}<small>{{fmtTime(r.createdAt)}}{{r.decided?' · 已处理':''}}</small></span><Tag :value="r.status==='failed'?'mid':r.maxLevel">{{r.status==='failed'?'未完成':r.maxLevel==='none'?'通过':riskLabels[r.maxLevel]+'风险'}}</Tag></div><label class="upload-button" style="display:inline-block;text-align:center;margin-top:12px">{{uploading?'审核中…':'上传合同审核'}}<input type="file" data-custom-upload hidden :disabled="uploading" accept=".doc,.docx,.pdf,.png,.jpg,.jpeg" @change="upload"></label></div><div class="col"><div v-if="!d" class="page-card"><div class="hint">选择左侧记录查看审核结果</div></div><div v-else class="page-card"><div class="original-flex"><h3 style="margin:0">{{d.title}}</h3><Tag :value="d.status==='failed'?'mid':d.maxLevel">{{d.status==='failed'?'未完成':d.maxLevel==='none'?'通过':riskLabels[d.maxLevel]+'风险'}}</Tag><span class="spacer"/><el-button v-if="d.contractId" size="small" @click="go('detail',d.contractId)">查看合同</el-button></div><div class="hint" style="margin-top:6px">AI 给出建议,是否通过由你决定{{d.decisions?.[0]?' · '+decText(d.decisions[0]):''}}</div><RepeatReview v-if="d.canRepeat" :run="repeatReview"/><ReviewReport :summary="d.summary || {}" :issues="d.issues"/><div class="original-actions"><el-button @click="decide({decision:'revise'},'已退回修改')">退回修改</el-button><el-button @click="bossOpen=true">已和BOSS确认</el-button><el-button type="primary" style="background:#16a34a;border-color:#16a34a" @click="decide({decision:'pass'},'已确认通过')">我确认通过</el-button></div></div></div></div><div v-else class="row2"><div class="page-card col" style="flex:1.7"><div class="original-flex"><div><h3>规则列表</h3><div class="hint">已启用 {{rules.filter(r=>r.enabled).length}} 条 · 共 {{rules.length}} 条</div></div><span class="spacer"/><el-button type="primary" @click="edit={level:'mid',scope:'all'}">新增规则</el-button></div><Table :rows="rules" :columns="[{key:'name',label:'规则名称'},{key:'description',label:'检查内容'},{key:'level',label:'风险等级'},{key:'scope',label:'适用'},{key:'enabled',label:'状态'},{key:'kind',label:''},{key:'edit',label:''}]"><template #name="{row}"><b>{{row.name}}</b></template><template #description="{row}"><span style="color:#6b768c">{{row.description}}</span></template><template #level="{row}"><Tag :value="row.level">{{riskLabels[row.level]}}</Tag></template><template #scope="{row}">{{scope[row.scope]}}</template><template #enabled="{row}"><el-switch :model-value="row.enabled" @change="x=>toggle(row,x)"/></template><template #kind="{row}"><span><Tag v-if="row.kind==='builtin'">代码检查</Tag></span></template><template #edit="{row}"><el-button link type="primary" @click="edit={...row}">编辑</el-button></template></Table></div><div class="page-card col" style="flex:1;align-self:flex-start"><h3>规则测试</h3><div class="hint">放一份合同进去,看规则是否生效</div>
<div class="drop rule-test-drop" :class="{'drag-active':dragDepth>0}" :aria-busy="testing"
 @dragenter.prevent.stop="dragEnter" @dragover.prevent.stop
 @dragleave.prevent.stop="dragDepth=Math.max(0,dragDepth-1)" @drop.prevent.stop="dropTest">
 <b>{{dragDepth?'松开文件开始测试':'拖入测试合同'}}</b>
 <p class="rule-test-status" role="status" aria-live="polite">
  <template v-if="testing">正在测试《{{testName}}》，请稍候…</template>
  <template v-else-if="testError">测试失败<span v-if="testName"> · {{testName}}</span></template>
  <template v-else-if="hits">{{(hits.aiError || unconfirmed.length)?'部分检查未完成':'测试完成'}} · {{testName}}<br>命中 {{matchedCount}} 条规则 · 通过 {{hits.passed.length}} 条规则 · 未确认 {{unconfirmed.length}} 条<br>发现 {{hits.issues.length}} 项问题</template>
  <template v-else>不会保存到合同库</template>
 </p>
 <p v-if="testError" role="alert" class="rule-test-error">{{testError}}</p>
 <button class="upload-button" type="button" :disabled="testing" @click="testInput.click()">{{testing?'测试中…':'开始测试'}}</button>
 <input ref="testInput" hidden type="file" data-custom-upload :disabled="testing" :accept="testTypes.join(',')" @change="chooseTest">
</div>
<div v-if="hits" class="mt">
 <ReviewReport :summary="hits" :issues="hits.issues" test-mode/>
</div></div></div><el-dialog class="contract-original-dialog" v-model="bossOpen" title="已和BOSS确认" width="520px"><div class="hint">仅作记录,不是线上审批。可以事后查看。</div><el-input v-model="bossNote" type="textarea" :rows="3" placeholder="确认说明(选填)"/><template #footer><el-button @click="bossOpen=false">取消</el-button><el-button type="primary" @click="decide({decision:'continue_original',bossConfirmed:true,bossConfirmNote:bossNote||undefined},'已记录:已和BOSS确认')">记录</el-button></template></el-dialog><el-dialog class="contract-original-dialog" :model-value="!!edit" :title="edit?.id?'编辑规则':'新增规则'" width="520px" @close="edit=null"><template v-if="edit"><div class="fld"><label>规则名称</label><el-input v-model="edit.name"/></div><div class="fld" style="margin-top:12px"><label>检查内容(用日常语言描述即可)</label><el-input v-model="edit.description" type="textarea" :rows="3" placeholder="例如:违约金超过合同金额 30% 时提示"/></div><div class="grid2" style="margin-top:12px"><div class="fld"><label>风险等级</label><el-select v-model="edit.level" style="width:100%"><el-option v-for="k in ['high','mid','low']" :key="k" :value="k" :label="riskLabels[k]"/></el-select></div><div class="fld"><label>适用合同</label><el-select v-model="edit.scope" style="width:100%"><el-option v-for="(label,k) in scope" :key="k" :value="k" :label="label"/></el-select></div></div><div v-if="edit.kind==='builtin'" class="hint" style="margin-top:10px">这条规则由程序精确判断,只能调整等级和启停,检查内容文字仅作说明。</div></template><template #footer><el-button @click="edit=null">取消</el-button><el-button type="primary" @click="save">保存规则</el-button></template></el-dialog></template>

<style scoped>
.contract-original .rule-test-drop { position: relative; padding: 22px; }
.rule-test-drop .upload-button::after { content: ''; position: absolute; inset: 0; }
.rule-test-status, .rule-test-error { overflow-wrap: anywhere; }
.contract-original .rule-test-drop .rule-test-error { color: #ad3434; }
.contract-original .rule-test-drop.drag-active { border-color: #2563eb; background: #edf4ff; }
</style>
