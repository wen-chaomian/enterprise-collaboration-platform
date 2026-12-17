<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {useContract} from './context.js'
const props=defineProps({url:String,image:Boolean});const {raw}=useContract();const source=ref(''),error=ref('');let ticket=0
watch(()=>props.url,async url=>{const id=++ticket;if(source.value)URL.revokeObjectURL(source.value);source.value='';if(!url)return;try{const r=await raw(url);const b=await r.blob();if(id!==ticket)return;source.value=URL.createObjectURL(b)}catch(e){error.value=e.message}},{immediate:true})
onBeforeUnmount(()=>{ticket++;if(source.value)URL.revokeObjectURL(source.value)})
</script>
<template><img v-if="image&&source" :src="source" alt="合同专用章"><iframe v-else-if="source" class="contract-frame" :src="source" title="合同预览"/><div v-else-if="error" class="hint">{{error}}</div></template>
