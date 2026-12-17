<script setup>
import {ref} from 'vue'
const props=defineProps(['title','mode','item','cancel','confirm','message'])
const tracking=ref(props.item?.tracking_no||'')
</script>
<template>
<div class="return-dialog-heading"><h2>{{title}}</h2><button type="button" data-close :data-dismiss-completion="mode==='completion'?'':undefined" :aria-label="mode==='completion'?'关闭完结确认':'关闭退货订单'" @click="cancel">×</button>
<p v-if="mode!=='completion'" class="return-dialog-feedback" data-feedback role="status" aria-live="polite" aria-atomic="true" hidden/></div>
<div class="return-dialog-body">
<form v-if="mode==='tracking'" data-tracking-form @submit.prevent="confirm(tracking.trim())"><label>退货快递单号 *<input name="tracking_no" maxlength="100" required v-model="tracking"></label><button type="submit" class="primary">保存单号</button></form>
<template v-else-if="mode==='delete'"><p>退货快递单号：<b>{{item.tracking_no}}</b></p><p>确认删除此退货订单？删除后订单将不再显示，也不再计入统计。</p><div class="return-footer"><button type="button" class="return-delete" data-confirm-delete @click="confirm">确认删除</button></div></template>
<template v-else-if="mode==='completion'"><p>退货单号：<b>{{item.tracking_no}}</b></p><p>{{message}}</p><div class="return-footer"><button type="button" class="primary" data-confirm-completion @click="confirm">{{title}}</button></div></template>
</div>
</template>
