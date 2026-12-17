<script setup>
import {ref} from 'vue'
const props=defineProps(['tracking','transfer','save','confirm','cancel'])
const number=ref(props.tracking||''),product=ref(''),message=ref(''),freight=ref(''),freightInput=ref(null)
function submit(){
 if(!freightInput.value.reportValidity())return
 return props.save({tracking:number.value.trim(),product:product.value.trim(),serviceMessage:message.value.trim(),codAmount:freight.value})
}
</script>
<template>
  <template v-if="transfer">
    <h2>确认维修单位</h2>
    <p>此订单的维修单位与当前账号不一致，是否改为当前账号所属维修单位并登记收货？</p>
    <p class="hint">确认后，由当前维修单位处理，客服端同步更新，无需客服审批。</p>
    <div class="intake-confirm-actions">
      <button type="button" class="secondary" @click="cancel">取消</button>
      <button type="button" @click="confirm">确认修改并收货</button>
    </div>
  </template>
  <template v-else>
    <h2>登记售后件</h2>
    <label>订单号（退回快递单号）*<input id="fTracking" v-model="number"></label>
    <div class="repair-model-fields"><label>客户型号<input id="fProduct" v-model="product"></label></div>
    <label>到付运费（选填）<input id="fCod" ref="freightInput" :value="freight" @input="freight=$event.target.value" type="number" min="0" step="1" placeholder="未到付留空"></label>
    <label>与客服沟通<textarea id="fMessage" v-model="message"></textarea></label>
    <button type="button" class="submit" @click="submit">查询并登记</button>
  </template>
</template>
