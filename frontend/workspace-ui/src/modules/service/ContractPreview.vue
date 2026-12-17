<script setup>
import {ref,onMounted} from 'vue'
import AttachmentThumb from '../../components/AttachmentThumb.vue'
defineProps(['order'])
defineEmits(['close'])
const dialog=ref(null)
onMounted(()=>dialog.value.showModal())
</script>
<template>
<Teleport to="body"><dialog ref="dialog" class="offline-contract-dialog" aria-label="查看合同" @keydown.esc.stop @close="$emit('close')">
<h2>合同 · {{order.local_order_no}}</h2><button type="button" aria-label="关闭合同" @click="dialog.close()">关闭</button>
<p>合同有效期：{{order.contract_start_date||order.contract_end_date?(order.contract_start_date||'开始日期未填写')+' 至 '+(order.contract_end_date||'结束日期未填写'):'未填写'}}</p>
<div class="offline-proofs"><AttachmentThumb v-for="(image,i) in order.contract_images" :key="i" :label="'查看合同附件 '+(i+1)" :item="image" :items="order.contract_images"/><template v-if="!order.contract_images?.length">暂无合同图片</template></div>
</dialog></Teleport>
</template>
