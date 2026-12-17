<script setup>
import {closeChoice} from '../../components/choice-menu.js'
import {ref,reactive,computed,onBeforeUnmount} from 'vue'
import ElDialog from 'element-plus/es/components/dialog/index.mjs'
import ElButton from 'element-plus/es/components/button/index.mjs'
import ManagedChoice from '../../components/ManagedChoice.vue'
const props=defineProps(['client','bridge','config'])
const {fields,url,kind,title}=props.config
const items=ref([]),options=ref([]),suppliers=ref([]),page=ref(1),sort=ref(null),error=ref(''),editing=ref(false),saving=ref(false)
const filters=reactive({}),query=ref(''),preset=ref('all'),from=ref(''),to=ref(''),original=ref([]),draft=ref([]),deleted=ref([])
const editor=ref(null),editorInitial=ref(''),dialogError=ref(''),optionEditor=ref(null),optionError=ref(''),optionSaving=ref(false)
let alive=true,epoch=0,flight=null
const clone=v=>JSON.parse(JSON.stringify(v)),day=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())
const choices=f=>f.options||(f.source==='suppliers'?suppliers.value:options.value)
const display=(r,f)=>f.choice?(choices(f).find(o=>o.id===r[f.key])?.name||r[f.key+'_name']||''):(r[f.key]??'')
const filterChoices=f=>f.choice?choices(f):[...new Set(items.value.map(r=>r[f.key]).filter(Boolean))].map(name=>({id:name,name}))
const collator=new Intl.Collator('zh-CN',{numeric:true,sensitivity:'base'})
const filtered=computed(()=>items.value.filter(r=>Object.entries(filters).every(([k,v])=>!v||r[k]===v)&&(!from.value||r.date>=from.value)&&(!to.value||r.date<=to.value)&&(!query.value.trim()||fields.some(f=>String(display(r,f)).toLowerCase().includes(query.value.trim().toLowerCase())))).sort((a,b)=>{if(sort.value){const f=fields.find(f=>f.key===sort.value.key),n=collator.compare(String(display(a,f)),String(display(b,f)));if(n)return n*sort.value.dir}return window.ListSort.recent(a,b)}))
const pages=computed(()=>Math.max(1,Math.ceil(filtered.value.length/100))),visible=computed(()=>filtered.value.slice((page.value-1)*100,page.value*100)),rows=computed(()=>editing.value?draft.value.filter(r=>!deleted.value.includes(r.id)):visible.value)
const editable=fields.filter(f=>!f.readonly)
const edits=computed(()=>original.value.flatMap(r=>{if(deleted.value.includes(r.id))return [{id:r.id,delete:true}];const d=draft.value.find(x=>x.id===r.id);return editable.some(f=>String(d[f.key]??'')!==String(r[f.key]??''))?[{id:r.id,...Object.fromEntries(editable.map(f=>[f.key,d[f.key]??'']))}]:[]}))
const dirty=computed(()=>edits.value.length>0||(editor.value&&JSON.stringify(editor.value)!==editorInitial.value)||!!optionEditor.value)
async function load(){if(!alive||editing.value||saving.value)return;if(flight)return flight;const ticket=epoch;flight=(async()=>{try{const d=await props.client.get(url+'?kind='+kind);if(!alive||ticket!==epoch)return;items.value=d.items;options.value=d.options||[];suppliers.value=d.suppliers||[];page.value=Math.min(page.value,pages.value);error.value=''}catch(e){if(ticket===epoch)error.value=e.message}finally{if(ticket===epoch)flight=null}})();return flight}
function resetEdit(){editing.value=false;original.value=[];draft.value=[];deleted.value=[];closeChoice()}
function beforeLeave(){if(saving.value||optionSaving.value)return false;if(dirty.value&&!confirm('有未保存的修改。确定放弃修改并离开？'))return false;resetEdit();editor.value=null;optionEditor.value=null;return true}
function reset(){alive=false;epoch++;flight=null;resetEdit();editor.value=null;optionEditor.value=null}
Object.assign(props.bridge,{async refresh(){await load();if(error.value)throw Error(error.value)},isDirty:()=>editing.value||saving.value||!!editor.value||!!optionEditor.value,load,beforeLeave,reset})
function editTable(){if(!visible.value.length){error.value='暂无可编辑数据，请先新增';return}original.value=clone(visible.value);draft.value=clone(visible.value);editing.value=true;error.value=''}
async function saveTable(){saving.value=true;error.value='';try{await props.client.post(url,{kind,changes:edits.value});resetEdit();saving.value=false;await load()}catch(e){error.value=e.message}finally{saving.value=false}}
function recalculate(r){if(props.config.calculate)Object.assign(r,props.config.calculate(r))}
function changeFilter(key,e){const old=key==='search'?query.value:filters[key]||'';if(!beforeLeave()){e.target.value=old;return}if(key==='search')query.value=e.target.value;else filters[key]=e.target.value;page.value=1}
function changeDate(e){if(!beforeLeave()){e.target.value=preset.value;return}preset.value=e.target.value;from.value=to.value='';if(!['all','custom'].includes(preset.value)){to.value=day();const d=new Date(to.value+'T12:00:00Z');if(preset.value==='month')from.value=to.value.slice(0,8)+'01';else{d.setUTCDate(d.getUTCDate()-Number(preset.value)+1);from.value=d.toISOString().slice(0,10)}}page.value=1}
function dateBoundary(key,e){const state=key==='from'?from:to;if(!beforeLeave()){e.target.value=state.value;return}state.value=e.target.value;error.value=from.value&&to.value&&from.value>to.value?'开始日期不能晚于结束日期':'';page.value=1}
function sortBy(f){if(!beforeLeave())return;if(sort.value?.key!==f.key)sort.value={key:f.key,dir:f.type==='date'?-1:1};else if(f.type==='date'&&sort.value.dir===-1)sort.value={key:f.key,dir:1};else sort.value=null;page.value=1}
function go(n){if(beforeLeave())page.value=Math.max(1,Math.min(n,pages.value))}
function openEditor(){if(!beforeLeave())return;editor.value=Object.fromEntries(fields.map(f=>[f.key,f.default??(f.key==='date'?day():'')]));editorInitial.value=JSON.stringify(editor.value);dialogError.value=''}
function closeEditor(done){if(saving.value)return;if(editor.value&&JSON.stringify(editor.value)!==editorInitial.value&&!confirm('放弃未保存的记录？'))return;editor.value=null;done?.()}
async function saveEditor(){saving.value=true;try{await props.client.post(url,{kind,...Object.fromEntries(editable.map(f=>[f.key,editor.value[f.key]]))});editor.value=null;saving.value=false;await load()}catch(e){dialogError.value=e.message}finally{saving.value=false}}
async function refreshOptions(){const ticket=epoch,d=await props.client.get(url+'?kind='+kind);if(ticket!==epoch)return;options.value=d.options||[];if(!editing.value)items.value=d.items}
async function manage(key,opt,done,remove){closeChoice();if(remove){if(!confirm('删除此选项？已有记录保留。'))return;optionSaving.value=true;try{await props.client.post(props.config.optionUrl,{kind,id:opt.id,delete:true});await refreshOptions();done?.()}catch(e){error.value=e.message}finally{optionSaving.value=false}return}optionEditor.value={key,name:opt?.name||'',...(opt?{id:opt.id}:{})};optionError.value=''}
async function saveOption(){optionSaving.value=true;try{const {key,...data}=optionEditor.value;await props.client.post(props.config.optionUrl,{kind,...data});await refreshOptions();optionEditor.value=null}catch(e){optionError.value=e.message}finally{optionSaving.value=false}}
function unload(e){if(dirty.value){e.preventDefault();e.returnValue=''}}
function guard(e){if(dirty.value&&e.target.closest?.('aside nav button,aside nav a,#nav [data-section],#logout')&&!beforeLeave()){e.preventDefault();e.stopImmediatePropagation()}}
window.addEventListener('beforeunload',unload);document.addEventListener('click',guard,true)
onBeforeUnmount(()=>{reset();window.removeEventListener('beforeunload',unload);document.removeEventListener('click',guard,true)})
</script>
<template>
 <div class="vue-tasks vue-records record-table" :class="{'finance-grid-editing':editing}" :data-vue-module="kind">
  <div class="title task-toolbar"><div class="task-filters">
   <select v-for="f in fields.filter(f=>f.filter)" :key="f.key" :data-filter="f.key" :aria-label="f.label+'筛选'" :value="filters[f.key]||''" :disabled="saving" @change="changeFilter(f.key,$event)"><option value="">全部{{f.label}}</option><option v-for="o in filterChoices(f)" :key="o.id" :value="o.id">{{o.name}}</option></select>
   <select data-date aria-label="日期筛选" :value="preset" :disabled="saving" @change="changeDate"><option value="all">全部日期</option><option value="7">最近7天</option><option value="30">最近一个月</option><option value="90">最近三个月</option><option value="month">本月</option><option value="custom">自定义日期</option></select>
   <label v-if="preset==='custom'" data-custom><input type="date" data-from aria-label="开始日期" :value="from" @change="dateBoundary('from',$event)">至<input type="date" data-to aria-label="结束日期" :value="to" @change="dateBoundary('to',$event)"></label>
   <input type="search" data-search placeholder="搜索记录任意字段" aria-label="搜索记录" :value="query" :disabled="saving" @input="!$event.isComposing&&changeFilter('search',$event)" @compositionend="changeFilter('search',$event)">
  </div><div class="finance-grid-toolbar"><button v-if="!editing" data-grid-edit @click="editTable">编辑表格</button><template v-else><button data-grid-save class="primary" :disabled="saving" @click="saveTable">保存修改</button><button data-grid-cancel :disabled="saving" @click="beforeLeave()">取消</button></template><button class="primary" data-new :disabled="saving" @click="openEditor">新增记录</button></div></div>
  <p v-if="error" class="error" data-error role="alert">{{error}}</p>
  <div class="panel vue-table-panel"><div class="vue-table-scroll" tabindex="0" role="region" :aria-label="title"><table data-vue-owned="true" data-pagination="server" :style="{minWidth:fields.length>8?'1560px':'1150px'}">
   <colgroup><col v-for="f in fields" :key="f.key" :style="{width:(f.multi?280:f.type==='date'?130:f.type==='number'?140:180)+'px'}"></colgroup>
   <thead><tr><th v-for="f in fields" :key="f.key"><button v-if="f.sort" class="column-sort" :class="{'is-sorted':sort?.key===f.key}" :data-task-sort="f.key" :aria-pressed="sort?.key===f.key" @click="sortBy(f)">{{f.label}} <span>{{f.type==='date'?'↑↓':'↓'}}</span></button><template v-else>{{f.label}}</template></th></tr></thead>
   <tbody><tr v-for="row in rows" :key="row.id" :data-grid-id="editing?row.id:undefined"><td v-for="(f,i) in fields" :key="f.key" :class="{'record-long':f.multi}" :title="String(display(row,f))">
    <template v-if="editing"><ManagedChoice v-if="f.choice" :field="f" v-model="row[f.key]" :row="row" :options="choices(f)" :disabled="saving||optionSaving" @manage="manage" />
     <textarea v-else-if="f.multi" v-model="row[f.key]" :data-field="f.key" :aria-label="f.label" rows="3" maxlength="5000" :disabled="saving" />
     <input v-else :value="row[f.key]" :data-field="f.key" :aria-label="f.label" :type="f.type||'text'" :data-record-decimal="f.type==='number'?'':undefined" :readonly="f.readonly" :min="f.readonly?undefined:0" :step="f.step||'0.0001'" :disabled="saving" @input="row[f.key]=$event.target.value;recalculate(row)">
     <button v-if="i===fields.length-1" class="grid-delete" :disabled="saving" @click="deleted.push(row.id)">删除</button>
    </template><template v-else>{{display(row,f)===''?'—':display(row,f)}}</template>
   </td></tr><tr v-if="!rows.length"><td :colspan="fields.length" class="empty">暂无符合条件的记录</td></tr></tbody>
  </table></div><div class="pager"><span data-page>共 {{filtered.length}} 条 · 第 {{page}} / {{pages}} 页</span><button data-prev :disabled="page===1||saving" @click="go(page-1)">上一页</button><button data-next :disabled="page===pages||saving" @click="go(page+1)">下一页</button></div></div>
 </div>
 <ElDialog :model-value="!!editor" :title="'新增'+title" class="workspace-vue-dialog vue-record-modal" width="760px" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="closeEditor">
  <form v-if="editor" @submit.prevent="saveEditor"><div class="vue-form-grid" :data-layout="config.formLayout"><label v-for="f in fields" :key="f.key" :class="{wide:f.multi}" :style="f.formSpan?{'--form-span':f.formSpan}:{}">{{f.label}}{{f.required?' *':''}}
   <ManagedChoice v-if="f.choice" :field="f" v-model="editor[f.key]" :options="choices(f)" :disabled="saving||optionSaving" @manage="manage" />
   <textarea v-else-if="f.multi" v-model="editor[f.key]" :name="f.key" :aria-label="f.label" :required="f.required" rows="3" maxlength="5000" :disabled="saving" />
   <input v-else :value="editor[f.key]" :name="f.key" :aria-label="f.label" :required="f.required" :readonly="f.readonly" :type="f.type||'text'" :data-record-decimal="f.type==='number'?'':undefined" :min="f.readonly?undefined:0" :step="f.step||'0.0001'" :disabled="saving" @input="editor[f.key]=$event.target.value;recalculate(editor)">
  </label></div><p class="error" role="alert">{{dialogError}}</p><footer><ElButton @click="closeEditor()" :disabled="saving">取消</ElButton><ElButton native-type="submit" type="primary" :loading="saving">保存</ElButton></footer></form>
 </ElDialog>
 <ElDialog :model-value="!!optionEditor" :title="(optionEditor?.id?'编辑':'新增')+(fields.find(f=>f.key===optionEditor?.key)?.label||'选项')" class="workspace-vue-dialog vue-record-modal workspace-vue-option" width="420px" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="done=>{if(!optionSaving){optionEditor=null;done()}}"><form v-if="optionEditor" @submit.prevent="saveOption"><label>名称<input name="name" v-model="optionEditor.name" required maxlength="100" :disabled="optionSaving"></label><p class="error">{{optionError}}</p><footer><ElButton native-type="submit" type="primary" :loading="optionSaving">保存</ElButton></footer></form></ElDialog>
</template>
