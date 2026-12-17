<script setup>
import AttachmentGallery from '../../components/AttachmentGallery.vue'
defineProps(['lines','row'])
const files=window.AttachmentFiles
</script>
<template>
  <dl class="wide"><template v-for="[label,value] in lines" :key="label"><dt>{{label}}</dt><dd>{{value||'—'}}</dd></template></dl>
  <div class="wide"><h3>付款凭证</h3><AttachmentGallery :items="row.attachments" empty="无"/><h3>出纳付款凭证</h3><AttachmentGallery :items="row.payment_proof" empty="无"/>
    <h3>流程记录</h3><p v-for="(log,index) in row.logs" :key="index">{{log.text}}<small>{{log.time}} · {{log.operator}}</small></p>
  </div>
</template>
