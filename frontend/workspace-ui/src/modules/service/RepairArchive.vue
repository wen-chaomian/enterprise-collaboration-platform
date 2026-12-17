<script setup>
import FaultGallery from '../../components/FaultGallery.vue'
import VideoGallery from '../../components/VideoGallery.vue'
import AttachmentGallery from '../../components/AttachmentGallery.vue'
import {ref,nextTick} from 'vue'
import ArchiveOperations from './ArchiveOperations.vue'
import {archiveGroups} from './archive-model.js'
import BillingEditor from './BillingEditor.vue'
import {closeArchiveDialog} from './archive-dialog.js'
const props=defineProps(['order','user','actions','initialTab','bridge','readOnly','videoKind','billingOnly'])
const x=props.order,a=props.actions,groups=archiveGroups(x),fees=ref(!!props.billingOnly),billingBridge={}
const bill=a.billingOptions(x)
const date=window.BeijingTime.display
const editing=ref(null),noteText=ref(''),saving=ref(false),noteFeedback=ref('')
const notes=(x.servicePrivateNotes||[]).map((note,index)=>({note,index})).reverse()
const own=note=>props.user.role==='service'&&(note.authorId!=null?String(note.authorId)===String(props.user.id):note.operator===props.user.account)
function closeFees(){if(props.billingOnly)closeArchiveDialog();else fees.value=false}
function openFees(){
  if(bill)fees.value=true
}
props.bridge.selectTab=key=>key==='billing'?openFees():a.scroll()
props.bridge.openFees=openFees
props.bridge.refreshShop=order=>billingBridge.refreshShop?.(order)
props.bridge.refreshCatalog=()=>billingBridge.refreshCatalog?.()
async function startNote(index,note){
  editing.value=index;noteText.value=note.text||'';noteFeedback.value='';await nextTick()
  document.querySelector('[aria-label="修改内部备注"]')?.focus()
}
async function saveNote(){
  const text=noteText.value.trim();if(!text){noteFeedback.value='请输入内部备注内容';return}
  saving.value=true;noteFeedback.value='正在保存…'
  try{await a.editNote(editing.value,text)}catch(e){noteFeedback.value=e.message||'修改失败，请重试'}finally{saving.value=false}
}
</script>
<template>
  <section v-if="!billingOnly" class="repair-archive-content">
    <p v-if="x.pendingTracking"><span class="pending-tracking">待补单号</span> <button v-if="!readOnly" class="link" @click="a.draft(x.id)">补填单号</button></p>
    <section class="archive-group" data-group="customer">
      <header><h3>客户与订单</h3><button v-if="a.manage(x)&&x.status!==4" class="link" data-edit-order @click="a.edit(x.id)">编辑</button></header>
      <dl class="archive-fields"><div v-for="[label,value] in groups.customer" :key="label"><dt>{{label}}</dt><dd>{{value}}</dd></div></dl>
      <dl class="archive-long"><div><dt>寄回信息</dt><dd>{{x.address||'—'}}</dd></div></dl>
    </section>
    <section class="archive-group" data-group="repair">
      <header><h3>产品与维修</h3><button v-if="a.manage(x)&&x.status!==4" class="link" data-edit-product @click="a.edit(x.id)">编辑产品信息</button></header>
      <dl class="archive-long"><div v-for="[label,value] in groups.repair" :key="label"><dt>{{label}}</dt><dd>{{value}}</dd></div></dl>
    </section>
    <section class="archive-group" data-group="tracking"><header><h3>物流信息</h3></header><dl class="archive-long"><div v-for="[label,value] in groups.tracking" :key="label"><dt>{{label}}</dt><dd>{{value}}</dd></div></dl></section>
    <section class="archive-group" data-group="billing">
      <header><h3>收费与发票</h3><button v-if="bill" class="link" data-edit-billing @click="openFees">编辑</button></header>
      <dl class="archive-fields archive-amounts"><div v-for="[label,value] in groups.amounts" :key="label"><dt>{{label}}</dt><dd>{{value}}</dd></div></dl>
      <dl class="archive-fields archive-billing"><div v-for="[label,value] in groups.billing" :key="label"><dt>{{label}}</dt><dd>{{value}}</dd></div></dl>
      <AttachmentGallery :items="x.chargeProofImages" label="客户收费凭证"/>
      
    </section>
    <section class="archive-group" data-group="attachments"><header><h3>附件与记录</h3></header>
    <FaultGallery :order="x" :video-kind="videoKind"/><AttachmentGallery :items="x.images" label="损坏与检测图片"/><VideoGallery :kind="videoKind" :order-id="x.id" :items="x.videos"/>
    <div v-if="Object.hasOwn(x,'servicePrivateNote')" class="history-section"><h3>内部备注 <span class="small">客服之间共享</span></h3>
      <div v-for="{index,note} in notes" :key="index" class="history-log" :data-note-index="index">
        <template v-if="editing===index"><textarea class="history-note" maxlength="5000" aria-label="修改内部备注" v-model="noteText" :disabled="saving"/><div style="display:flex;gap:10px;margin-top:8px"><button type="button" class="primary" data-save-note :disabled="saving" @click="saveNote">保存</button><button type="button" class="link" data-cancel-note :disabled="saving" @click="editing=null">取消</button></div><small data-note-feedback role="status">{{noteFeedback}}</small></template>
        <template v-else><b style="white-space:pre-wrap">{{note.text}}</b><small>{{date(note.time)||'-'}} · {{note.operator||'-'}}{{note.editedAt?' · 已修改 '+date(note.editedAt):''}}</small><button v-if="own(note)" type="button" class="link" data-edit-note @click="startNote(index,note)">修改</button></template>
      </div><span v-if="!notes.length" class="small">{{x.servicePrivateNote||'暂无内部备注'}}</span>
      <textarea v-if="!readOnly" id="historyPrivateNote" class="history-note" placeholder="新增一条内部备注"/><button v-if="!readOnly" class="primary" style="margin-top:10px" @click="a.addNote(x.id)">新增内部备注</button>
    </div>
    <div class="history-section"><h3>与维修方沟通</h3><div v-for="(m,i) in x.serviceMessages" :key="i" class="history-log"><b>{{m.text}}</b><small>{{date(m.time)}} · {{m.operator}}</small></div><span v-if="!x.serviceMessages?.length" class="small">暂无沟通内容</span>
      <template v-if="!x.pendingTracking&&x.status!==4&&a.manage(x)"><textarea id="serviceMessageInput" class="history-note" placeholder="回复维修方"/><button class="primary" style="margin-top:10px" @click="a.message(x.id)">发送沟通内容</button></template></div>
    <div class="history-section"><h3>全部处理记录</h3><div v-for="(log,i) in [...(x.logs||[])].reverse()" :key="i" class="history-log"><b>{{log.text}}</b><small>{{date(log.time)}} · {{log.operator}}</small></div><span v-if="!x.logs?.length" class="small">暂无日志</span></div>
    <ArchiveOperations :order="x" :actions="a" :read-only="readOnly" :video-kind="videoKind"/>
    <div v-if="x.linkedDrafts?.length" class="history-section"><h3>关联预登记记录</h3><p v-for="record in x.linkedDrafts" :key="record.id">{{record.time}} · {{record.operator}} <button class="link" @click="a.draftArchive(record.id)">查看原预登记</button></p></div>
    </section>
  </section>
  <div v-if="fees&&bill" class="overlay archive-edit-overlay" id="archiveBillingOverlay" role="dialog" aria-modal="true" aria-label="编辑收费与发票" @keydown.esc.stop="closeFees">
    <div class="modal archive-edit-modal">
      <div class="mh"><h2>编辑收费与发票</h2><button class="link" aria-label="关闭收费编辑" @click="closeFees">×</button></div>
      <div class="archive-edit-body"><BillingEditor v-bind="bill" :bridge="billingBridge" :overlay="true" @cancel="closeFees"/></div>
    </div>
  </div>
</template>

<style scoped>
.archive-edit-overlay{z-index:1100!important;display:grid;padding:24px}
.archive-edit-modal{width:min(800px,100%);max-height:calc(100dvh - 48px);display:flex;flex-direction:column;overflow:hidden}
.archive-edit-modal .mh{flex-shrink:0;padding:18px 22px}
.archive-edit-modal h2{margin:0;font-size:18px}
.archive-edit-body{overflow-y:auto;min-height:0;padding:18px 22px}
.repair-archive-content{color:#172033;font-size:14px;line-height:1.6}
.archive-group{padding:0 0 22px;margin:0 0 22px;border-bottom:1px solid #e5eaf2}
.archive-group:last-child{margin-bottom:0;padding-bottom:0;border-bottom:0}
.archive-group>header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}
.archive-group>header h3{font-size:16px;margin:0;line-height:1.5;border-left:3px solid #2563eb;padding-left:10px;color:#20314d}
.archive-group>header .link{padding:0;font-size:14px;background:none;border:0;color:#1769e0;cursor:pointer}
.archive-group>header .link:hover{text-decoration:underline}
.archive-fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px 24px;margin:0}
.archive-fields>div{min-width:0}
.archive-fields dt{color:#77849a;font-size:12px;margin-bottom:3px}
.archive-fields dd,.archive-long dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;color:#172033}
.archive-long{display:block;grid-template-columns:none;margin:12px 0 0}
.archive-long>div{display:grid;grid-template-columns:104px minmax(0,1fr);gap:14px;padding:8px 0}
.archive-long dt{color:#77849a;font-size:13px}
.archive-amounts{background:#f5f8fe;border-radius:8px;padding:14px 18px;margin-bottom:18px}
.archive-amounts dd{font-size:18px;font-weight:600}
.archive-billing{grid-template-columns:repeat(2,minmax(0,1fr))}
.archive-group :deep(.history-section h3){font-size:15px}
@media(max-width:600px){.archive-fields{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.archive-amounts{grid-template-columns:repeat(3,minmax(0,1fr));padding:12px}.archive-amounts dd{font-size:16px}.archive-long>div{grid-template-columns:1fr;gap:3px}.archive-group{padding-bottom:18px;margin-bottom:18px}}
</style>
