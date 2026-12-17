<script setup>
import {chargeProof,closeProof} from './charge-proof.js'
import AttachmentThumb from '../../components/AttachmentThumb.vue'
defineProps(['invoke'])
import RepairArchive from './RepairArchive.vue'
import {archiveDialog,closeArchiveDialog} from './archive-dialog.js'
</script>
<template>
<div class="overlay" id="proofOverlay" :style="{display:chargeProof.id?'grid':'none'}">
<div class="modal">
<div class="mh">
<h2 style="margin:0">收费凭证</h2>
<button class="link" @click="closeProof()">✕</button></div>
<div class="proof-grid" id="proofGrid">
<p v-if="chargeProof.message">{{chargeProof.message}}</p>
<AttachmentThumb v-for="(item,index) in chargeProof.items" :key="index" :item="item" :items="chargeProof.items"/></div></div></div>
<div class="overlay" id="historyOverlay" :style="{display:archiveDialog.entry&&!archiveDialog.entry.billingOnly?'grid':'none'}">
<div class="modal history-modal">
<div class="mh">
<div>
<h2 style="margin:0 0 5px">售后工单完整档案</h2><p id="historyHint">{{archiveDialog.hint}}</p></div>
<button class="link" @click="closeArchiveDialog()">✕</button></div>
<div class="history-body" id="historyBody"><RepairArchive v-if="archiveDialog.entry&&!archiveDialog.entry.billingOnly" :key="archiveDialog.version" v-bind="archiveDialog.entry"/></div></div></div>
<RepairArchive v-if="archiveDialog.entry?.billingOnly" :key="archiveDialog.version" v-bind="archiveDialog.entry"/>
<div class="overlay" id="dispatchPrompt" :style="{display:archiveDialog.dispatchId?'grid':'none'}"><div class="modal"><div class="mh"><h2>是否填写发货单号？</h2><button type="button" class="link" id="dispatchCancel" aria-label="关闭发货确认" @click="invoke('cancelDispatch')">×</button></div><div class="dispatch-actions"><button class="primary" id="dispatchYes" @click="invoke('fillDispatch')">填写单号</button><button id="dispatchSkip" @click="invoke('skipDispatch')">直接发货</button></div><p id="dispatchError" role="status" style="padding:0 22px"></p></div></div>
</template>
