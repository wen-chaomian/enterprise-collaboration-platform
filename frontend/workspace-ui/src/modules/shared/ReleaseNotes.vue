<script setup>
import {orderSync} from '../../core/order-sync.js'
import {watch,ref,computed,nextTick,onBeforeUnmount,onMounted} from 'vue'
const props=defineProps(['context','bridge','admin'])
const {user,enabled=()=>true,request}=props.context
const audience={all:'全部业务端',service:'仅客服端',repair:'仅我司维修人员',finance:'仅财务端',cashier:'仅出纳端',purchase:'仅采购端',research:'仅研发端',boss:'仅Boss端',tax:'仅财税端'}
const items=ref([]),unread=ref(0),allowed=ref(false),mode=ref(''),draft=ref(null),modal=ref(),error=ref(''),loading=ref(false),saving=ref(false)
const title=computed(()=>({new:'新建更新日志',edit:'编辑更新日志',delete:'删除更新日志',read:'更新日志'}[mode.value]))
let identity='',sequence=0,dialogTicket=0,flight=null,timer,readFailure=null
const who=()=>{const u=user?.();return enabled()&&u?.token?u.id+':'+u.token:''}
const date=v=>window.BeijingTime?BeijingTime.display(v):String(v||'').slice(0,16)
function close(){dialogTicket++;modal.value?.close();mode.value='';error.value='';loading.value=false}
async function refresh(){
  if(props.admin){
    const ticket=++sequence
    try{const result=await request('/api/admin/update-logs');if(ticket===sequence){items.value=result;error.value=''}}
    catch(e){if(ticket===sequence)error.value=e.message||'读取失败'}
    return
  }
  const current=who()
  allowed.value=enabled()
  if(identity!==current){identity=current;sequence++;flight=null;unread.value=0;items.value=[];close()}
  if(!current||document.hidden)return
  if(flight)return flight
  const ticket=++sequence
  readFailure=null
  flight=(async()=>{
    try{const result=await request('/api/update-logs');if(ticket===sequence&&current===who())unread.value=result.unread}
    catch(e){readFailure=e}
    finally{if(ticket===sequence)flight=null}
  })()
  return flight
}
async function open(action,item){
  const current=props.admin?null:who()
  if(!props.admin&&!current)return
  const ticket=++dialogTicket
  mode.value=action;error.value=''
  draft.value=item?{...item}:{id:Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join(''),revision:0,title:'',content:'',audience:'all',status:'draft'}
  loading.value=action==='read'
  await nextTick()
  if(ticket!==dialogTicket)return
  modal.value.showModal()
  if(action!=='read')return
  sequence++;flight=null
  try{
    const result=await request('/api/update-logs')
    if(ticket!==dialogTicket||current!==who())return
    items.value=result.items;loading.value=false
    const pending=result.items.filter(x=>x.unread).map(({id,revision})=>({id,revision}))
    for(let i=0;i<pending.length;i+=1000){
      if(current!==who()||ticket!==dialogTicket)return
      await request('/api/update-logs/read',{method:'POST',feedback:false,body:JSON.stringify({items:pending.slice(i,i+1000)})})
    }
    if(current===who()){unread.value=0;await refresh()}
  }catch(e){if(ticket===dialogTicket)error.value=e.message||'读取失败，请关闭后重试'}
  finally{if(ticket===dialogTicket)loading.value=false}
}
async function submit(status){
  if(saving.value)return
  const deleting=mode.value==='delete',d=draft.value
  if(!deleting&&status==='published'&&!d.content.trim()){error.value='发布前请填写更新内容';return}
  const payload=deleting?{id:d.id,revision:d.revision,action:'delete'}:{id:d.id,revision:d.revision,title:d.title,content:d.content.trim(),audience:d.audience,status}
  saving.value=true;error.value=''
  try{
    await request('/api/admin/update-logs',{method:'POST',body:JSON.stringify(payload)})
    close();window.PlatformUI.success(deleting?'更新日志已删除':status==='published'?'更新日志已发布':'草稿已保存');await refresh()
  }catch(e){error.value=e.message||'保存失败，内容已保留'}
  finally{saving.value=false}
}
Object.assign(props.bridge,{refresh,load:refresh})
watch(()=>[user?.()?.token,enabled()],()=>{timer?.dispose();if(props.admin||!who())return;timer=orderSync.scoped({request,scope:'logs',token:()=>enabled()?user?.()?.token:'',realtime:false,interval:60000,refresh:async()=>{await refresh();if(readFailure)throw readFailure}});timer.start()},{immediate:true})
onBeforeUnmount(()=>{sequence++;close();timer?.dispose();window.removeEventListener('focus',refresh);document.removeEventListener('visibilitychange',refresh)})
</script>
<template>
<template v-if="admin"><div class="update-log-toolbar"><span>管理各端展示的更新日志</span><button type="button" class="primary" data-new-log @click="open('new')">＋ 新建更新</button></div><div class="update-log-list"><p v-if="error&&!mode">{{error}}</p><article v-for="x in items" :key="x.id" class="update-log-item"><h3>{{x.title}}</h3><div class="update-log-meta">{{x.status==='published'?'已发布':'草稿'}} · {{audience[x.audience]}} · {{date(x.published_at||x.updated_at)}}</div><div class="update-log-content">{{x.content}}</div><div class="update-log-actions"><button :data-log-edit="x.id" @click="open('edit',x)">编辑</button><button class="danger" :data-log-delete="x.id" @click="open('delete',x)">删除</button></div></article><div v-if="!items.length&&!error" class="update-log-empty">暂无更新日志，点击“新建更新”开始填写</div></div></template>
<button v-else :hidden="!allowed" type="button" title="更新日志" :aria-label="unread?'更新日志，有 '+unread+' 条未读':'更新日志'" @click="open('read')"><span class="update-log-icon" aria-hidden="true">▤</span><span class="update-log-label">更新日志</span><span class="update-log-dot" :hidden="!unread"/></button>
<Teleport to="body"><dialog v-if="mode" ref="modal" class="update-log-dialog" :aria-label="title" @cancel.prevent><header><h2>{{title}}</h2><button type="button" class="update-log-close" aria-label="关闭" :disabled="saving" @click="close">×</button></header><div class="update-log-body">
  <template v-if="mode==='read'"><p v-if="loading" class="update-log-empty">正在读取…</p><p v-else-if="error" class="update-log-error">{{error}}</p><template v-else><article v-for="x in items" :key="x.id" class="update-log-item"><h3>{{x.title}}</h3><div class="update-log-content">{{x.content}}</div></article><p v-if="!items.length" class="update-log-empty">暂无更新日志</p></template></template>
  <template v-else-if="mode==='delete'"><p>确定删除“{{draft.title}}”？删除后各端不再展示。</p><p class="update-log-error" role="alert">{{error}}</p><div class="update-log-actions"><button type="button" class="danger" data-confirm :disabled="saving" @click="submit()">确定删除</button></div></template>
  <form v-else class="update-log-form" @submit.prevent="submit($event.submitter?.value||'draft')"><label>标题 *<input name="title" maxlength="120" required v-model="draft.title"></label><label>展示范围<select name="audience" v-model="draft.audience"><option v-for="(name,key) in audience" :key="key" :value="key">{{name}}</option></select></label><label>更新内容<textarea name="content" maxlength="20000" v-model="draft.content"/></label><p class="update-log-error" role="alert">{{error}}</p><div class="update-log-actions"><button type="submit" value="draft" :disabled="saving">保存草稿</button><button type="submit" class="primary" value="published" :disabled="saving">{{draft.status==='published'?'保存并发布':'发布更新'}}</button></div></form>
</div></dialog></Teleport>
</template>
