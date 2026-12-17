<script setup>
import VideoGallery from '../../components/VideoGallery.vue'
import AttachmentGallery from '../../components/AttachmentGallery.vue'
import VideoEditor from '../../components/VideoEditor.vue'
import AttachmentThumb from '../../components/AttachmentThumb.vue'
import {computed,reactive,ref} from 'vue'
const props=defineProps({actions:Object,item:Object, service:{type:Boolean,default:true}, processing:Boolean, deductionPhotos:Array, videoKind:{type:String,default:'return-orders'}})
const form=reactive({deduction_amount:props.item.deduction_amount??'',deduction_reason:props.item.deduction_reason||'',customer_charge_amount:props.item.customer_charge_amount??'',rejection_reason:''})
const rejecting=ref(false),rejectInput=ref(null),chargeInput=ref(null)
async function upload(event){const files=[...event.target.files];event.target.value='';await props.actions?.upload(files)}
function complete(){if(chargeInput.value&&!chargeInput.value.reportValidity())return;props.actions?.complete(form.customer_charge_amount)}
const date=value=>String(value||'').slice(0,16)
const money=value=>value==null?'待确认':'¥'+value
const statuses={waiting:'待供应商收货',negotiating:'协商沟通',completed:'已完结'}
const details=computed(()=>{
  const x=props.item
  const rows=[['退货单号',x.tracking_no],['签收日期',x.received_date||'—'],['订单状态',x.deleted_at?'已删除':statuses[x.status]],['供应商',x.supplier_name],['原订单信息',x.original_order_info||'—'],['建立时间',date(x.created_at)],['提交人员',x.creator_name]]
  if(x.completed_at)rows.push(['完结时间',date(x.completed_at)])
  return rows
})
const attachments=window.AttachmentFiles, videos=window.OrderVideos
const events=computed(()=>(props.item.timeline||[]).slice().reverse())
</script>
<template>
  <p data-update hidden class="return-warning">订单已有更新，请关闭后重新打开核对。</p>
  <p v-if="item.urgent"><span class="return-urgent">加急</span></p>
  <div class="return-detail-grid"><div v-for="[label,value] in details" :key="label">{{label}}<b>{{value}}</b></div></div>
  <h3>退货信息</h3><p class="return-wrap">{{item.reason}}</p>
  <p v-if="item.notes" class="return-wrap">{{service?'内部备注':'备注'}}：{{item.notes}}</p>
  <h3>产品明细</h3>
  <div class="return-table"><table><thead><tr><th>型号规格</th><th>数量</th></tr></thead><tbody><tr v-for="(product,index) in item.products" :key="index"><td>{{product.model}}</td><td>{{product.quantity}}件</td></tr></tbody></table></div>
  <p v-if="service && item.customer_charge_amount!=='' && item.customer_charge_amount!=null">向客户收取金额：{{money(item.customer_charge_amount)}}</p>
  <template v-if="item.deduction_mode==='deduct' && item.deduction_amount!=null">
    <h3>扣费方案</h3><p>扣费金额：{{money(item.deduction_amount)}}</p><p class="return-wrap">扣费原因：{{item.deduction_reason}}</p>
    <label v-if="service && processing && item.proposal_status==='pending'">向客户收取金额（元）<input ref="chargeInput" v-model="form.customer_charge_amount" data-customer-charge inputmode="numeric" pattern="(0|[1-9][0-9]{0,8})"></label>
  </template>
  <AttachmentGallery v-if="item.deduction_images?.length" :items="item.deduction_images"/>
  <VideoGallery :order-id="item.id" :items="item.deduction_videos" label="扣费视频" :kind="videoKind"/>
  <p v-if="item.rejection_reason" class="return-warning return-wrap">客服拒绝原因：{{item.rejection_reason}}</p>
  <p v-if="item.status==='completed'" class="return-complete">{{item.deduction_mode==='none'?'已收货并退款':'客服已确认扣费方案'}} · 已完结</p>
  <section v-if="processing" data-actions tabindex="-1">
    <form v-if="!service" data-proposal @submit.prevent="actions?.propose({...form})"><fieldset>
      <fieldset data-deduction-fields>
        <label>扣费金额 *<input name="deduction_amount" v-model="form.deduction_amount" inputmode="numeric" pattern="[1-9][0-9]{0,8}" required></label>
        <label>扣费原因 *<input name="deduction_reason" v-model="form.deduction_reason" maxlength="5000" required></label>
        <label>扣费图片（最多50张）<input type="file" :accept="attachments.accept" multiple @change="upload" data-managed-preview data-upload-preview="[data-deduction-photos]" data-deduction-input></label>
        <div data-deduction-photos><div v-for="(photo,index) in deductionPhotos" :key="index" class="return-photo" style="display:inline-block"><AttachmentThumb :item="photo" :items="deductionPhotos"/><button type="button" @click="deductionPhotos.splice(index,1)">移除</button></div></div><VideoEditor :items="item.deduction_videos" label="扣费视频"/>
      </fieldset>
      <button type="submit" class="primary" data-proposal-submit>提交客服确认</button>
    </fieldset></form>
    <template v-else-if="item.proposal_status==='pending'">
      <div class="return-decision"><button type="button" class="primary" data-complete @click="complete">确认完结</button><button type="button" data-show-reject @click="rejecting=true">拒绝并说明原因</button></div>
      <form data-reject :hidden="!rejecting" @submit.prevent="actions?.reject(form.rejection_reason)"><fieldset><label>拒绝原因 *<textarea ref="rejectInput" v-model="form.rejection_reason" name="rejection_reason" rows="2" maxlength="5000" required/></label><button type="submit" class="primary">拒绝并退回协商</button></fieldset></form>
    </template>
    <p v-else>等待供应商提交扣费方案。</p>
  </section>
  <h3>提交与确认记录</h3>
  <article v-for="(event,index) in events" :key="index" class="return-event">
    <b>{{event.actor}}（{{event.account}}）</b><small>{{date(event.time)}}</small><p>{{event.text}}</p>
    <p v-if="event.message" class="return-wrap">{{event.message}}</p>
    <p v-if="event.deduction_amount!=null">扣费金额：{{money(event.deduction_amount)}}</p>
    <p v-if="event.deduction_reason" class="return-wrap">扣费原因：{{event.deduction_reason}}</p>
    <p v-if="event.rejection_reason" class="return-wrap">拒绝原因：{{event.rejection_reason}}</p>
    <AttachmentGallery v-if="event.deduction_images?.length" :items="event.deduction_images"/>
    <VideoGallery :order-id="item.id" :items="event.deduction_videos" label="扣费视频" :kind="videoKind"/>
  </article>
</template>
