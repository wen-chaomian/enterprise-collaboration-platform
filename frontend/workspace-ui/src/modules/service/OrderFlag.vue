<script setup>
import {ref} from 'vue'
import {labels,icon} from './order-flag.js'
const props=defineProps({business:Function})
const dialog=ref(),order=ref(null),busy=ref(false),status=ref('')
let opener
function open(id,button){
 const state=props.business().orders, selected=state.records.find(x=>x.id===id)
 if(!state.canManage(selected)||selected.deleted||selected.status===4||busy.value)return
 order.value=selected;opener=button;status.value='';dialog.value.showModal()
}
async function save(flag){
 if(busy.value||!order.value)return
 busy.value=true;status.value='正在保存…'
 try{
 const api=props.business()
 await api.api('/api/orders/'+encodeURIComponent(order.value.id)+'/flag',{method:'POST',body:JSON.stringify({flag})})
 dialog.value.close();await api.refreshOrders();PlatformUI.success(flag?'已设置'+labels[flag]:'已取消标记')
 }catch(e){status.value=e.message||'保存失败，请重试';if(!dialog.value.open)PlatformUI.message(status.value)}
 finally{busy.value=false}
}
function restore(){if(opener?.isConnected)opener.focus()}
defineExpose({open})
</script>
<template><Teleport to="body"><dialog ref="dialog" class="order-flag-dialog" aria-label="订单标记" @cancel="busy && $event.preventDefault()" @close="restore"><header><b>订单标记</b><button type="button" class="link" :disabled="busy" aria-label="关闭标记" @click="dialog.close()">关闭</button></header>
<div class="order-flag-choices"><button v-for="[key,label] in [...Object.entries(labels),['','取消标记']]" :key="key" type="button" :data-flag="key" :disabled="busy" :aria-pressed="(order?.serviceFlag||'')===key" @click="save(key)"><span v-if="key" v-html="icon(key)"/>{{label}}</button></div><p role="status">{{status}}</p></dialog></Teleport></template>
<style>#rows .service-repair-top-actions,#rows .service-repair-mark-actions{display:grid!important;grid-template-columns:60px 30px;align-items:center;gap:12px;white-space:nowrap}#rows .platform-action-cell button.link{padding-left:0!important;padding-right:0!important;text-align:left}#rows .tracking-number:has(.order-flag){display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap!important;word-break:normal!important}.order-flag{display:inline-block;vertical-align:-2px;margin-right:5px;flex-shrink:0}.order-flag-dialog{border:1px solid #dce2ea;border-radius:10px;padding:18px;color:#172033;max-width:90vw}.order-flag-dialog::backdrop{background:#09121f55}.order-flag-choices{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}.order-flag-choices button{display:inline-flex;align-items:center;padding:8px 12px;border:1px solid #dce2ea;border-radius:6px;background:white;cursor:pointer}.order-flag-choices button[aria-pressed=true]{border-color:#1769e0;background:#edf4ff}.order-flag-dialog header{margin:0;gap:35px;font-size:15px}.order-flag-dialog [role=status]{margin-top:10px;font-size:13px}</style>
