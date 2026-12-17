<script setup>
import {catalogView} from './catalog-state.js'
import {draft} from './order-draft.js'
import FaultDetails from './FaultDetails.vue'
import {ref,onMounted,onBeforeUnmount} from 'vue'
defineProps(['user','invoke'])
const today=()=>window.BeijingTime.date()
const lookupHint=ref('')
let timer,lookupRevision=0
function reset(){
  clearTimeout(timer)
  lookupRevision++
  lookupHint.value=''
}
function lookup(event){
  reset()
  const business=window.serviceBusiness
  if(!business||business.orders.editing)return
  const input=event.target
  const id=input.value.trim()
  if(!id)return
  const revision=lookupRevision,formVersion=business.orders.formVersion
  const fields=['customerChannel','recipientInfo','product','repairUnitId'].map(key=>{
    const field=document.getElementById(key)
    return {key,field,original:draft[key]}
  })
  const current=()=>revision===lookupRevision && formVersion===business.orders.formVersion &&
    input.value.trim()===id && !business.orders.editing && draft.visible
  timer=setTimeout(async()=>{
    try{
      const result=await business.api('/api/repair-customers?'+new URLSearchParams({mode:'lookup',customerId:id}))
      if(!current())return
      if(!result){lookupHint.value='未找到历史客户资料，请手动填写';return}
      let unavailable=false
      for(const {key,field,original} of fields){
        if(draft[key]!==original)continue
        const value=result[key]||''
        if(field.options && value && !Array.from(field.options).some(option=>option.value===value)){
          unavailable=true
          continue
        }
        draft[key]=value
      }
      lookupHint.value=(result.orderCount===1?'已从首次维修订单补齐资料':'已从客户档案补齐资料')+
        (unavailable?'，部分选项不可用，请重新选择':'，可继续修改')
    }catch{if(current())lookupHint.value='客户资料读取失败，可手动填写'}
  },250)
}
onMounted(()=>{window.ServiceCustomerLookup={reset}})
onBeforeUnmount(()=>{reset();delete window.ServiceCustomerLookup})
</script>
<template>
<div class="overlay" id="overlay" :style="{display:draft.visible?'grid':'none',zIndex:1100}">
  <div class="modal"><div class="mh"><div><h2 style="margin:0 0 5px">新建售后单</h2><p/></div><button class="link" @click="invoke('closeForm')">✕</button></div>
    <p id="serviceLookupHint" style="padding:14px 26px 0;color:#c43b32;font-weight:600">{{draft.hint}}</p>
    <div class="form" :class="{'lookup-only':!draft.details}">
      <div class="wide service-tracking-row" style="grid-template-columns:1fr"><label style="width:100%">退回快递单号 *<input id="tracking" :readonly="draft.trackingLocked" v-model="draft.tracking" placeholder="重复单号将更新原工单"></label></div>
      <label>到付运费（选填）<input id="serviceCodAmount" :value="draft.serviceCodAmount" @input="draft.serviceCodAmount=$event.target.value" type="number" min="0" step="1" placeholder="未到付留空"></label>
      <input type="hidden" id="ownerDisplay" :value="user?.name||user?.account||''">
      <p v-if="catalogView.notice" class="catalog-notice wide" style="color:#925a00">后台配置已更新，已保留当前填写内容；提交时会核对来源及维修单位是否可用。</p><div class="form-section wide"><b>客户信息</b></div><label>客户渠道<select id="customerChannel" v-model="draft.customerChannel"><option value="">请选择客户来源</option><option v-for="item in catalogView.channels" :key="item.value" :value="item.value">{{item.label}}</option></select></label>
      <label>客户ID<input id="customerId" v-model="draft.customerId" @input="lookup" placeholder="平台昵称、会员ID/客户编号"><small id="repairCustomerLookupHint">{{lookupHint}}</small></label>
      <label class="wide">寄回信息<textarea id="recipientInfo" v-model="draft.recipientInfo"/></label>
      <label style="display:none">原订单号<input id="orderNo"></label><label style="display:none">客户姓名<input id="customer"></label><label style="display:none">手机号<input id="phone"></label>
      <label class="wide">产品名称<input id="product" v-model="draft.product"></label>
      <label>购买日期<input id="purchaseDate" :max="today()" v-model="draft.purchaseDate" type="date"></label>
      <label>向客户收取金额（元）<input id="serviceCustomerAmount" :value="draft.serviceCustomerAmount" @input="draft.serviceCustomerAmount=$event.target.value" type="number" min="0" step="1" inputmode="numeric"></label>
      <label class="wide">分配维修单位 *<select id="repairUnitId" v-model="draft.repairUnitId"><option value="">请选择维修单位</option><option v-for="item in catalogView.repairUnits" :key="item.value" :value="item.value">{{item.label}}</option></select></label>
      <label class="wide">售后原因<textarea id="reason" v-model="draft.reason"/></label>
      <FaultDetails/>
      <label class="wide">新增内部备注<textarea id="formInternalNote" v-model="draft.formInternalNote" placeholder="客服之间共享；每次保存形成一条带时间的备注"/></label>
      <div class="form-section wide legacy-invoice-field"><b>开票管理</b><span>仅售后客服可见，不向维修单位显示</span></div>
      <label class="legacy-invoice-field">开票状态<select id="invoiceStatus" v-model="draft.invoiceStatus"><option value="none">无需开票</option><option value="pending">未开票</option><option value="issued">已开票</option></select></label>
      <label class="legacy-invoice-field">我司开票主体<input id="invoiceEntity" v-model="draft.invoiceEntity" placeholder="填写实际开票公司名称"></label>
      <label class="wide legacy-invoice-field">客户开票资料<textarea id="invoiceDetails" v-model="draft.invoiceDetails" placeholder="发票抬头、税号、地址电话、开户行及账号等"/></label>
    </div>
    <div class="mf"><button id="serviceDraftStart" :hidden="!draft.showDraft" @click="invoke('startPendingOrder')" type="button" class="link">暂无快递单号，先登记</button><button class="primary" @click="invoke('save')">{{draft.button}}</button></div>
  </div>
</div>
</template>

<style scoped>
.lookup-only > :not(.service-tracking-row){display:none!important}
</style>
