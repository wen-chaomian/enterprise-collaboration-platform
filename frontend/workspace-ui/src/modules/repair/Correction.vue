<script setup>
import {reactive} from 'vue'
import Inspection from './Inspection.vue'
const props=defineProps(['order','actions'])
const fields=reactive({trackingNo:props.order.trackingNo||'',product:props.order.product||'',serviceMessage:props.order.repairNote||''})
</script>
<template>
  <h2>修改已填信息</h2>
  <p class="muted">更正将留痕并通知客服。报价变化需重新确认；已发货、已完结不退回维修。</p>
  <label v-if="!order.deleted && order.status!==4">快递单号 *<input id="correctTracking" maxlength="100" v-model="fields.trackingNo"></label>
  <div class="repair-model-fields"><label>客户型号<input id="correctProduct" v-model="fields.product" :readonly="order.source!=='repair'"></label></div>
  <Inspection v-if="order.diagnosis||order.supplierDiagnosis" :editing="true" :order="order" :actions="actions"/>
  <label>与客服沟通<textarea id="correctMessage" v-model="fields.serviceMessage"/></label>
  <button class="submit" @click="actions.saveCorrection(fields)">保存更正并通知客服</button>
</template>
