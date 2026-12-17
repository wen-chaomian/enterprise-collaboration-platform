<script setup>
import {ref,watch} from 'vue'
const props=defineProps(['entries','actions'])
const editing=ref(null),draft=ref(''),date=window.BeijingTime.display
function edit(note){editing.value=note.id;draft.value=note.text}
watch(()=>props.entries,()=>{editing.value=null;draft.value=''})
</script>
<template><div id="offlineNoteHistory">
<div v-for="note in entries" :key="note.id" class="offline-audit" :data-note="note.id">
<p style="white-space:pre-wrap">{{note.text}}</p>
<small>{{note.time?date(note.time):'历史备注'}}<template v-if="note.edited_at"> · 已修改 {{date(note.edited_at)}}</template></small>
<button v-if="editing!==note.id" type="button" class="link" :data-edit-note="note.id" @click="edit(note)">修改</button>
<template v-else><textarea v-model="draft" maxlength="4000" aria-label="修改备注"/><button type="button" @click="actions.saveNote(draft,note.id)">保存</button><button type="button" @click="editing=null">取消</button></template>
</div></div></template>
