<script setup>
import VideoEditor from '../../components/VideoEditor.vue'
import AttachmentThumb from '../../components/AttachmentThumb.vue'
import FaultGallery from '../../components/FaultGallery.vue'
import {ref,shallowRef,computed,onMounted,onBeforeUnmount,nextTick} from 'vue'
const text=ref(''),images=shallowRef([]),editing=ref(false),readonly=ref(false)
const gallery=shallowRef(null),videoDraft=shallowRef({revision:0,items:[]}),host=ref(null)
const AttachmentFiles=window.AttachmentFiles
const entries=computed(()=>images.value.map(item=>item.meta||{name:item.file.name,load:()=>AttachmentFiles.prepare(item.file)}))
let revision=0
function clear(){
  revision++
  for(const item of images.value)if(item.url)URL.revokeObjectURL(item.url)
  images.value=[]
  if(host.value)OrderVideos.release(host.value)
}
function reset(_,order=null){
  clear()
  const ticket=revision
  readonly.value=false;editing.value=!!order;text.value=order?.faultDetail||''
  images.value=(order?.faultImages||[]).map(meta=>({meta}))
  videoDraft.value={revision:ticket,items:order?.faultVideos||[]}
}
function view(_,order){
  clear();readonly.value=true
  gallery.value=order
}
function add(event){
  const files=Array.from(event.target.files);event.target.value=''
  const added=[]
  for(const file of files){
    if(![...images.value.map(i=>i.file),...added].some(f=>f&&f.name===file.name&&f.size===file.size&&f.lastModified===file.lastModified))added.push(file)
  }
  if(images.value.length+added.length>50)return PlatformUI.message('故障图片最多50张')
  if(added.some(f=>!f.size||!AttachmentFiles.supports(f)))return PlatformUI.message('请选择图片/PDF文件')
  images.value=[...images.value,...added.map(file=>({file,url:URL.createObjectURL(file)}))]
}
function remove(item){
  images.value=images.value.filter(i=>i!==item)
  if(item.url)URL.revokeObjectURL(item.url)
}
function capture(){
  return {editing:editing.value,text:text.value.trim(),images:[...images.value],videos:OrderVideos.capture(host.value)}
}
  async function prepare(draft,compress){
    if(draft.images.length>50)throw Error('故障图片最多50张');
    if(draft.text.length>5000)throw Error('故障描述最多5000字');
    const images=[];
    for(const item of draft.images){
      if(!item.meta)item.meta=await compress(item.file);
      images.push({name:String(item.meta.name||'附件').slice(0,255),data:item.meta.data});
    }
    return {faultDetail:draft.text,faultImages:images,faultVideos:await OrderVideos.prepare(draft.videos)||[]};
  }

onMounted(()=>{window.ServiceFaultDetails={reset,view,capture,prepare}})
onBeforeUnmount(()=>{clear();delete window.ServiceFaultDetails})
</script>
<template><section id="serviceFaultDetails" class="wide" ref="host">
<FaultGallery v-if="readonly" :order="gallery" empty="未填写"/>
<template v-else><h3>故障详情</h3><p class="video-play-hint">提交后维修部可查看，图片最多50张，视频最多3个。</p>
<label>故障描述<textarea v-model="text" data-fault-text maxlength="5000" placeholder="描述故障现象"/></label>
<label>故障图片（最多50张）<input type="file" data-fault-images data-managed-preview data-upload-preview="[data-fault-list]" multiple accept="image/*,application/pdf,.jpg,.jpeg,.ipg,.jfif,.png,.gif,.webp,.bmp,.avif,.heic,.heif,.tif,.tiff,.ico,.svg,.pdf,.apng,.jxl,.jp2,.jpf,.jpx,.psd,.tga,.pcx,.pnm,.ppm,.pgm,.pbm,.xbm,.xpm,.cur,.emf,.wmf,.raw,.dng,.cr2,.cr3,.nef,.arw,.raf,.orf,.rw2" @change="add"/></label>
<p data-fault-count class="video-play-hint">已选择 {{images.length}} / 50 张图片</p>
<div data-fault-list class="fault-photo-grid"><div v-for="(item,index) in images" :key="item"><AttachmentThumb :item="entries[index]" :items="entries" :preview-url="item.url&&AttachmentFiles.mime(item.file).startsWith('image/')?item.url:''"/><button type="button" @click="remove(item)">移除</button></div></div>
<VideoEditor :key="videoDraft.revision" :items="videoDraft.items" label="故障视频"/>
</template></section></template>
