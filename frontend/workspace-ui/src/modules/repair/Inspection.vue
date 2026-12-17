<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import VideoEditor from '../../components/VideoEditor.vue'
import AttachmentThumb from '../../components/AttachmentThumb.vue'
const props=defineProps(['order','editing','actions'])
const x=props.order
let nextId=0
const items=ref((props.editing?(x.inspectionItems?.length?x.inspectionItems:[x.diagnosis||x.supplierDiagnosis||'']):['']).map(text=>({id:++nextId,text})))
const charge=ref(props.editing?(typeof x.chargeRequired==='boolean'?x.chargeRequired:[6,9].includes(x.status)||x.humanDamage===true||x.warrantyStatus==='out'):null)
const quote=ref(String(props.editing?(x.supplierQuote??x.damageFee??''):''))
const quoteInput=ref(null)
const accept=window.AttachmentFiles?.accept || 'image/*,application/pdf'

const selected=ref([])
const retained=ref(props.editing?(x.images||[]).slice():[])
function choosePhotos(event){
  const input=event.target
  const files=Array.from(input.files)
  input.value=''
  const valid=files.filter(window.AttachmentFiles.supports)
  if(valid.length!==files.length)window.PlatformUI.message('请选择图片/PDF文件')
  if(selected.value.length+valid.length+retained.value.length>50)return window.PlatformUI.message('最多上传 50 张图片，请先删除不需要的照片')
  selected.value.push(...valid.map(file=>({file,url:URL.createObjectURL(file)})))
}
function removeSelected(index){
  URL.revokeObjectURL(selected.value[index].url)
  selected.value.splice(index,1)
}
function add(){
  if(items.value.length>=50)return window.PlatformUI.message('最多添加50项检测说明')
  items.value.push({id:++nextId,text:''})
}
function payload(){
  if(typeof charge.value!=='boolean')throw Error('请选择收费/不收费')
  const inspectionItems=items.value.map(item=>item.text.trim())
  if(inspectionItems.some(text=>!text))throw Error('请填写每项检测说明')
  if(charge.value && (quote.value===''||!quoteInput.value.checkValidity()))throw Error('请填写有效维修报价，允许填0')
  const diagnosis=inspectionItems.length===1?inspectionItems[0]:inspectionItems.map((text,i)=>(i+1)+'. '+text).join('\n\n')
  return {chargeRequired:charge.value,diagnosis,inspectionItems,quote:charge.value?String(quote.value):''}
}
onMounted(()=>props.actions.registerInspection(()=>({fields:payload(),files:selected.value.map(item=>item.file),retained:retained.value.slice()})))
onBeforeUnmount(()=>{selected.value.forEach(item=>URL.revokeObjectURL(item.url));props.actions.registerInspection(null)})
</script>
<template>
  <h2>{{editing?'更正检测信息':'收件检测'}}</h2>
  <div id="inspectionItems"><div v-for="(item,i) in items" :key="item.id" class="inspection-item">
    <label>检测说明 {{i+1}} *<textarea :id="i===0?'diagnosis':undefined" v-model="item.text" data-inspection-text maxlength="5000"/></label>
    <button v-if="i" type="button" data-draft-change class="inspection-remove" @click="items.splice(i,1)">删除</button>
  </div></div>
  <button type="button" data-draft-change class="inspection-add" aria-label="添加检测说明" title="添加检测说明" @click="add">＋</button>
  <div class="actions"><button type="button" data-draft-change id="chargeNo" :aria-pressed="charge===false" @click="charge=false">不收费</button><button type="button" data-draft-change id="chargeYes" :aria-pressed="charge===true" @click="charge=true">收费</button></div>
  <label>检测照片（最多50张）<input id="damageImages" type="file" :accept="accept" multiple @change="choosePhotos">
    <div id="damageImagesCount" class="photo-count">已选 {{selected.length}}/50 张，可继续选择、粘贴/拖拽图片</div>
    <div id="damageImagesPreview" class="damage-gallery"><div v-for="(item,index) in selected" :key="item.url" class="photo-preview">
      <img v-if="item.file.type.startsWith('image/')||!item.file.name.toLowerCase().endsWith('.pdf')" :src="item.url" :alt="item.file.name">
      <span v-else>{{item.file.name}}</span><button type="button" data-draft-change :aria-label="'删除第 '+(index+1)+' 张照片'" @click.prevent="removeSelected(index)">删除</button>
    </div></div></label>
  <div v-if="editing" id="storedPhotoList" class="damage-gallery"><div v-for="(item,index) in retained" :key="index" class="photo-preview"><AttachmentThumb :item="item" :items="retained" label="查看检测附件"/><button type="button" data-draft-change @click="retained.splice(index,1)">移除</button></div></div>
  <VideoEditor :items="x.videos"/>
  <div id="inspectionCharge" :hidden="charge!==true"><label>维修总报价（元）*<input ref="quoteInput" id="inspectionQuote" v-model="quote" type="number" min="0" max="999999999" step="1"></label></div>
  <button v-if="!editing" class="submit" id="inspectionSubmit" @click="actions.submitInspection(x.id)">{{charge===null?'提交检测':charge?'提交报价，等待客服确认':'提交检测，进入维修'}}</button>
</template>
