<script setup>
import AttachmentGallery from '../../components/AttachmentGallery.vue'
import {computed, reactive, ref, onBeforeUnmount} from 'vue'
const props=defineProps(['order','initial','needs','submit','prepare','bridge','overlay'])
const emit=defineEmits(['cancel'])
const fields=reactive({...props.initial,shopName:''}), b=props.order.billingRecord||{}
const plan=ref(b.repairPlanDraft??props.order.repairPlan??'')
const proofs=ref((b.proofs||props.order.chargeProofImages||[]).map(item=>({...item})))
const busy=ref(false), files=ref(null), form=ref(null), companies=ref([])
const online=computed(()=>fields.method==='线上支付'), corporate=computed(()=>fields.method==='对公支付')
let alive=true, shopEdited=false, invoiceEdited=Boolean(fields.invoiceEntity && fields.invoiceEntity!==fields.company)
function namesFor(value){return value&&!companies.value.includes(value)?[...companies.value,value]:companies.value}
function refreshCatalog(){companies.value=(window.serviceCatalog?.companies||[]).map(x=>x.short_name||x.name)}
function refreshShop(order=props.order){
 if(online.value&&!shopEdited){
   const record=order.billingRecord||{}
   fields.shopName=record.method==='线上支付'&&Object.hasOwn(record,'shopName')?record.shopName:order.customerChannel||''
 }
}
refreshCatalog();refreshShop()
Object.assign(props.bridge,{refreshCatalog,refreshShop})
onBeforeUnmount(()=>{alive=false})
function companyChanged(){if(!invoiceEdited&&fields.company)fields.invoiceEntity=fields.company}
function proofChanged(){form.value?.dispatchEvent(new Event('input',{bubbles:true}))}
async function addFiles(event){
 const input=event.target, added=[...input.files];input.value=''
 if(busy.value||!added.length)return
 if(added.some(file=>!window.AttachmentFiles.supports(file)))return window.PlatformUI.message('请选择图片/PDF文件')
 if(proofs.value.length+added.length>50)return window.PlatformUI.message('最多50张凭证')
 busy.value=true
 try{const images=await Promise.all(added.map(props.prepare));if(alive){proofs.value.push(...images);proofChanged()}}
 catch(e){if(alive)window.PlatformUI.error(e.message)}
 finally{busy.value=false}
}
function removeProof(i){if(!busy.value){proofs.value.splice(i,1);proofChanged()}}
function thumbnail(el,image){
 if(el&&!el.childNodes.length)el.append(window.AttachmentFiles.thumbnail(image,'预览收款凭证',proofs.value))
}
async function save(event){
 if(busy.value)return
 const payload=Object.fromEntries(new FormData(form.value))
 if(!corporate.value)payload.company=''
 Object.assign(payload,{payer:'',proofs:proofs.value,revision:props.order.repairRevision,authorize:event.submitter?.name==='authorize'})
 if(fields.method==='微信／支付宝支付'&&!proofs.value.length)return window.PlatformUI.message('请上传收款凭证')
 if(online.value&&!String(payload.reference||'').trim()&&!proofs.value.length)return window.PlatformUI.message('单号和凭证至少填写一项')
 busy.value=true
 try{await props.submit(payload)}finally{busy.value=false}
}
const labels={repairQuote:'维修报价',customerAmount:'客户收取金额',supplierAmount:'维修成本',method:'收款方式',shopName:'店铺名称',reference:'单号',company:'我司收款主体',scanPayment:'是否扫码支付',payer:'付款公司',invoiceStatus:'开票状态',invoiceType:'发票类型',invoiceEntity:'开票主体',invoiceDetails:'开票资料'}
function auditValue(key,v){return key==='invoiceStatus'?(v==='none'?'无需开票':['issued','delivered'].includes(v)?'已开票':'未开票'):v??'未填写'}
const date=window.BeijingTime.display
const windowAccept=window.AttachmentFiles.accept
</script>
<template>
  <summary v-if="!overlay">{{needs?'请完善收费与发票':'费用与发票 · 查看／补录／修改'}}</summary>
  <div class="history-item"><b>维修反馈</b><span>{{order.chargeRequired===true?'收费':order.chargeRequired===false?'不收费':'原检测记录'}}{{'\n'+(order.diagnosis||order.supplierDiagnosis||'-')+'\n维修报价：'+(order.repairQuote!=null&&order.repairQuote!==''?'¥'+Number(order.repairQuote):'-')}}</span></div>
  <label v-if="needs" class="repair-plan-label">维修方案<textarea v-model="plan" name="repairPlan" form="feeForm" maxlength="5000" style="display:block;width:100%;min-height:90px;margin-top:8px"/></label>
  <AttachmentGallery v-if="order.images?.length" :items="order.images" label="检测照片"/>
  <form ref="form" id="feeForm" class="form" style="padding:16px 0" :data-order-id="order.id" @submit.prevent="save">
    <label>客户收费（元）<input v-model="fields.customerAmount" name="customerAmount" type="number" min="0" max="999999999" step="1"></label>
    <label>维修成本（元）<input v-model="fields.supplierAmount" name="supplierAmount" type="number" min="0" max="999999999" step="1"></label>
    <label>收款方式<select v-model="fields.method" name="method" @change="refreshShop()"><option value="">请选择</option><option v-for="method in ['线上支付','微信／支付宝支付','对公支付']" :key="method">{{method}}</option></select></label>
    <label id="feeShopLabel" :hidden="!online">店铺名称<input v-model="fields.shopName" name="shopName" :disabled="!online" @input="shopEdited=true"></label>
    <label id="feeReferenceLabel" :hidden="corporate||fields.method==='微信／支付宝支付'"><span id="feeReferenceTitle">{{online?'订单号':'收款单号'}}</span><input v-model="fields.reference" name="reference" :disabled="corporate||fields.method==='微信／支付宝支付'"></label>
    <label class="fee-entity" :hidden="!corporate">我司收款主体 *<select v-model="fields.company" name="company" :disabled="!corporate" :required="corporate" @change="companyChanged"><option value="">请选择</option><option v-for="name in namesFor(fields.company)" :key="name">{{name}}</option></select></label>
    <label class="fee-corporate" :hidden="!corporate">是否扫码支付<select v-model="fields.scanPayment" name="scanPayment" :disabled="!corporate"><option>否</option><option>是</option></select></label>
    <div class="wide fee-proof-box"><span id="feeProofTitle">{{online?'订单凭证（与单号至少提供一项）':'收款凭证'}}</span>
      <div class="fee-proof-actions"><button type="button" id="feeUploadButton" :disabled="busy" @click="files.click()"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/></svg>上传图片</button></div>
      <input ref="files" id="feeFiles" type="file" :accept="windowAccept" multiple hidden @change="addFiles">
      <span id="feeProofCount" class="fee-proof-count" role="status">已添加 {{proofs.length}}/50 份</span>
      <div id="feeProofList" class="fee-proof-grid"><div v-for="(image,i) in proofs" :key="image" class="fee-proof-card"><span :ref="el=>thumbnail(el,image)"/><button type="button" class="fee-proof-remove" :disabled="busy" :aria-label="'删除收款凭证 '+(i+1)" @click="removeProof(i)">×</button></div></div>
    </div>
    <label>开票状态<select v-model="fields.invoiceStatus" name="invoiceStatus"><option value="none">无需开票</option><option value="pending">未开票</option><option value="issued">已开票</option></select></label>
    <label>发票类型<select v-model="fields.invoiceType" name="invoiceType"><option value="">请选择</option><option>普票</option><option>专票</option></select></label>
    <label>我司开票主体<select v-model="fields.invoiceEntity" name="invoiceEntity" @change="invoiceEdited=true"><option value="">请选择</option><option v-for="name in namesFor(fields.invoiceEntity)" :key="name">{{name}}</option></select></label>
    <label class="wide">客户开票资料<textarea v-model="fields.invoiceDetails" name="invoiceDetails" placeholder="发票抬头、税号、地址电话、开户行及账号等"/></label>
    <AttachmentGallery v-if="b.invoiceImages?.length" :items="b.invoiceImages" label="历史发票凭证"/>
    <div class="wide billing-submit"><button v-if="overlay" type="button" :disabled="busy" @click="emit('cancel')">取消</button><button class="primary" type="submit" :disabled="busy">保存费用与发票</button>
      <button v-if="needs&&[6,9].includes(order.status)" class="primary" type="submit" name="authorize" value="yes" :disabled="busy">确认报价并进行维修</button><p id="feeMessage" role="status"/></div>
  </form>
  <details><summary>修改记录（{{order.billingAudit?.length||0}}次）</summary><div id="feeAudit">
    <div v-for="(entry,i) in [...(order.billingAudit||[])].reverse()" :key="i" class="history-log"><p>{{date(entry.time)}} · {{entry.operator}}（{{entry.account}}）</p>
      <template v-for="(label,key) in labels" :key="key"><p v-if="entry.before?.[key]!==entry.after?.[key]">{{label}}：{{auditValue(key,entry.before?.[key])}} → {{auditValue(key,entry.after?.[key])}}</p></template>
      <AttachmentGallery :items="entry.before?.proofs" label="修改前凭证"/><AttachmentGallery :items="entry.after?.proofs" label="修改后凭证"/><AttachmentGallery :items="entry.before?.invoiceImages" label="修改前发票凭证"/><AttachmentGallery :items="entry.after?.invoiceImages" label="修改后发票凭证"/>
    </div></div></details>
</template>

<style scoped>
.billing-submit{display:flex;align-items:center;justify-content:flex-end;gap:10px;flex-wrap:wrap}.billing-submit>button{min-height:42px;padding:0 18px;border:1px solid #d6e1f2;border-radius:10px;font:inherit;font-size:14px;line-height:1.4;cursor:pointer;box-sizing:border-box}.billing-submit>button:not(.primary){background:#fff;color:#53657f}.billing-submit>button:not(.primary):hover{background:#f3f7ff;border-color:#a9c5f5;color:#2166d9}.billing-submit>button:disabled{opacity:.6;cursor:not-allowed}.billing-submit #feeMessage:empty{display:none}
</style>
