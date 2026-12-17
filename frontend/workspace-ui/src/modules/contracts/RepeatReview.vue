<script setup>
import {ref} from 'vue'
const props=defineProps({run:{type:Function,required:true}})
const running=ref(false)
async function repeat(){
 if(running.value)return
 running.value=true
 try{await props.run()}finally{running.value=false}
}
</script>
<template>
 <div class="repeat-actions">
  <el-button size="small" :disabled="running" @click="repeat()">{{running?'审核中…':'重新审核'}}</el-button>
 </div>
</template>
<style scoped>.repeat-actions { display:flex; flex-wrap:wrap; gap:8px; margin:10px 0; }.repeat-actions .el-button { margin:0; }</style>
