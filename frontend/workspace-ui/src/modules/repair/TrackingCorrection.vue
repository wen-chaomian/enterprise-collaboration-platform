<script setup>
import {onMounted,ref} from 'vue'
const props=defineProps(['order','update','saved','dispose'])
const dialog=ref(null), input=ref(null), tracking=ref(props.order.supplierReturnTracking)
const busy=ref(false), error=ref('')
onMounted(()=>{
  dialog.value.showModal()
  input.value.focus()
  input.value.select()
})
async function submit() {
  if(busy.value)return
  const value=tracking.value.trim()
  if(!value || /\s/.test(value)){error.value='请填写有效的快递单号，不含空格或换行';return}
  if(value===props.order.supplierReturnTracking){dialog.value.close();return}
  busy.value=true
  error.value=''
  try {
    await props.update(value)
    dialog.value.close()
    await props.saved()
  } catch(e) {
    error.value=e.message
  } finally {
    busy.value=false
  }
}
</script>
<template>
  <Teleport to="body">
    <dialog ref="dialog" id="returnTrackingCorrection" @close="dispose" @cancel="busy && $event.preventDefault()">
      <form @submit.prevent="submit">
        <h2>修改寄回单号</h2>
        <label>原单号<div class="original-tracking">{{order.supplierReturnTracking}}</div></label>
        <label>新单号 *<input ref="input" v-model="tracking" name="tracking" required maxlength="100" autocomplete="off"></label>
        <p class="hint">保存后同步更新客服端，不改变订单状态。</p>
        <p role="alert" :hidden="!error">{{error}}</p>
        <div class="tracking-actions">
          <button type="button" class="secondary" data-cancel :disabled="busy" @click="dialog.close()">取消</button>
          <button type="submit" :disabled="busy">保存修改</button>
        </div>
      </form>
    </dialog>
  </Teleport>
</template>
