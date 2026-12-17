<script setup>
import {closeChoice} from '../../components/choice-menu.js'
import {ref, reactive, computed, onBeforeUnmount} from 'vue'
import ElDialog from 'element-plus/es/components/dialog/index.mjs'
import ElButton from 'element-plus/es/components/button/index.mjs'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/button/style/css'
import ManagedChoice from '../../components/ManagedChoice.vue'
import {fields, value, selectRows, changes} from './task-model.js'
const props=defineProps(['client','bridge'])
const items=ref([]),options=ref([]),page=ref(1),sortKey=ref(''),error=ref(''),editing=ref(false),saving=ref(false),active=ref('')
const filters=reactive({category:'',frequency:'',reviewer:'',search:''})
const original=ref([]),draft=ref([]),deleted=ref([]),editor=ref(null),editorOriginal=ref(''),dialogError=ref(''),optionEditor=ref(null),optionError=ref(''),optionSaving=ref(false)
let epoch=0,flight=null,alive=true
const kinds=fields.filter(f=>f.choice),order=['category','name','frequency','time_requirement','contact','reviewer','work_requirement']
const formFields=order.map(k=>fields.find(f=>f.key===k))
const filtered=computed(()=>selectRows(items.value,filters,sortKey.value,window.ListSort.recent))
const pages=computed(()=>Math.max(1,Math.ceil(filtered.value.length/100)))
const visible=computed(()=>filtered.value.slice((page.value-1)*100,page.value*100))
const rows=computed(()=>editing.value?draft.value.filter(r=>!deleted.value.includes(r.id)):visible.value)
const edits=computed(()=>changes(original.value,draft.value,deleted.value))
const dirty=computed(()=>edits.value.length>0 || (editor.value && JSON.stringify(editor.value)!==editorOriginal.value) || !!optionEditor.value)
const choices=kind=>options.value.filter(o=>o.kind===kind)
const filterOptions=kind=>choices(kind).filter(o=>!o.deleted || items.value.some(r=>r[kind]===o.id))
async function load(){
 if(!alive||editing.value||saving.value)return
 if(flight)return flight
 const ticket=epoch
 flight=(async()=>{try{const data=await props.client.get('/api/finance-tasks');if(ticket!==epoch||!alive)return
  items.value=data.items;options.value=data.options;page.value=Math.min(page.value,pages.value);error.value=''
 }catch(e){if(ticket===epoch)error.value=e.message}finally{if(ticket===epoch)flight=null}})()
 return flight
}
function resetEdit(){editing.value=false;original.value=[];draft.value=[];deleted.value=[];closeChoice()}
function beforeLeave(){
 if(saving.value||optionSaving.value)return false
 if(dirty.value&&!confirm('有未保存的表格修改。确定放弃修改并离开？\n如需保存，请取消后点击“保存修改”。'))return false
 resetEdit();editor.value=null;optionEditor.value=null;return true
}
function reset(){epoch++;alive=false;flight=null;resetEdit();editor.value=null;optionEditor.value=null;items.value=[];options.value=[]}
Object.assign(props.bridge,{async refresh(){await load();if(error.value)throw Error(error.value)},isDirty:()=>editing.value||saving.value||!!editor.value||!!optionEditor.value,load,beforeLeave,reset})
function editTable(){if(!visible.value.length){error.value='暂无可编辑数据，请先新增';return}
 original.value=structuredClone(JSON.parse(JSON.stringify(visible.value)));draft.value=JSON.parse(JSON.stringify(original.value));deleted.value=[];editing.value=true;error.value=''
}
async function saveTable(){saving.value=true;error.value='';try{await props.client.post('/api/finance-tasks',{changes:edits.value});resetEdit();saving.value=false;await load()}catch(e){error.value=e.message}finally{saving.value=false}}
function changeFilter(key,event){const previous=filters[key];if(!beforeLeave()){event.target.value=previous;return}filters[key]=event.target.value;if(key==='search'&&filters.search.trim())filters.category=filters.frequency=filters.reviewer='';page.value=1}
function sort(key){if(!beforeLeave())return;sortKey.value=sortKey.value===key?'':key;page.value=1}
function go(next){if(!beforeLeave())return;page.value=Math.max(1,Math.min(next,pages.value))}
function openEditor(row){if(!beforeLeave())return;editor.value={...Object.fromEntries(fields.map(f=>[f.key,row?.[f.key]||''])),...(row?{id:row.id}:{})};editorOriginal.value=JSON.stringify(editor.value);dialogError.value=''}
function closeEditor(done){if(saving.value)return;if(JSON.stringify(editor.value)!==editorOriginal.value&&!confirm('放弃未保存的事项修改？'))return;editor.value=null;done?.()}
async function saveEditor(){if(!editor.value.name.trim()){dialogError.value='请填写事项名称';return}saving.value=true;try{await props.client.post('/api/finance-tasks',editor.value);editor.value=null;saving.value=false;await load()}catch(e){dialogError.value=e.message}finally{saving.value=false}}
async function deleteRow(row){if(!confirm('确定删除事项“'+row.name+'”？'))return;saving.value=true;try{await props.client.post('/api/finance-tasks',{id:row.id,delete:true});saving.value=false;await load()}catch(e){error.value=e.message}finally{saving.value=false}}
async function refreshOptions(){const ticket=epoch;const data=await props.client.get('/api/finance-tasks');if(ticket!==epoch)return;options.value=data.options;if(!editing.value)items.value=data.items}
async function manage(kind,option,done,remove){
 if(remove){if(!confirm('删除“'+option.name+'”？已有事项保留原值。'))return
  optionSaving.value=true;try{await props.client.post('/api/finance-tasks/options',{...option,delete:true});await refreshOptions();done?.()}catch(e){error.value=e.message}finally{optionSaving.value=false}return}
 optionEditor.value={kind,name:option?.name||'',...(option?{id:option.id}:{})};optionError.value=''
}
async function saveOption(){optionSaving.value=true;try{await props.client.post('/api/finance-tasks/options',optionEditor.value);await refreshOptions();optionEditor.value=null}catch(e){optionError.value=e.message}finally{optionSaving.value=false}}
function navigationGuard(e){
 const target=e.target.closest?.('aside nav button,aside nav a,#logout');if(!target||target.dataset.section==='tasks')return
 if(!beforeLeave()){e.preventDefault();e.stopImmediatePropagation()}
}
function unload(e){if(dirty.value){e.preventDefault();e.returnValue=''}}
document.addEventListener('click',navigationGuard,true);window.addEventListener('beforeunload',unload)
onBeforeUnmount(()=>{reset();document.removeEventListener('click',navigationGuard,true);window.removeEventListener('beforeunload',unload)})
</script>
<template>
 <div class="vue-tasks" :class="{'finance-grid-editing':editing}" data-vue-module="finance-tasks">
  <div class="title task-toolbar">
   <div class="task-filters">
    <select v-for="f in kinds" :key="f.key" :data-filter="f.key" :aria-label="f.label+'筛选'" :value="filters[f.key]" :disabled="saving" @change="changeFilter(f.key,$event)">
     <option value="">{{{category:'全部分类',frequency:'全部频次',reviewer:'全部审核人'}[f.key]}}</option>
     <option v-for="o in filterOptions(f.key)" :key="o.id" :value="o.id">{{o.name}}</option>
    </select>
    <input type="search" data-search aria-label="搜索工作事项" placeholder="搜索工作事项任意字段" :value="filters.search" :disabled="saving" @input="!$event.isComposing&&changeFilter('search',$event)" @compositionend="changeFilter('search',$event)">
   </div>
   <div class="finance-grid-toolbar">
    <button v-if="!editing" data-grid-edit @click="editTable">编辑表格</button>
    <template v-else><button data-grid-save class="primary" :disabled="saving" @click="saveTable">{{saving?'保存中…':'保存修改'}}</button><button data-grid-cancel :disabled="saving" @click="beforeLeave()">取消</button></template>
    <button class="primary" data-new :disabled="saving" @click="openEditor()">新增事项</button>
   </div>
  </div>
  <p v-if="error" data-error class="error" role="alert">{{error}}</p>
  <div class="panel vue-table-panel">
   <div class="vue-table-scroll" tabindex="0" role="region" aria-label="工作事项表格">
    <table data-vue-owned="true" data-pagination="server">
     <colgroup><col v-for="f in fields" :key="f.key" :style="{width:f.width+'px'}"></colgroup>
     <thead><tr><th v-for="f in fields" :key="f.key" :aria-sort="sortKey===f.key?'ascending':'none'">
      <button v-if="f.sort" class="column-sort" :class="{'is-sorted':sortKey===f.key}" :data-task-sort="f.key" :aria-pressed="sortKey===f.key" title="相同及相近内容集中排列，再次点击取消" @click="sort(f.key)">{{f.label}} ↓</button><template v-else>{{f.label}}</template>
     </th></tr></thead>
     <tbody>
      <tr v-for="row in rows" :key="row.id" class="task-row" :class="{'is-active':active===row.id}" :data-grid-id="editing?row.id:undefined" tabindex="0" @click="active=row.id" @keydown.enter.self="active=row.id">
       <td v-for="(f,i) in fields" :key="f.key">
        <template v-if="editing">
         <ManagedChoice v-if="f.choice" :field="f" v-model="row[f.key]" :row="row" :options="choices(f.key)" :disabled="saving||optionSaving" @manage="manage" />
         <textarea v-else v-model="row[f.key]" :data-field="f.key" :aria-label="f.label" rows="2" maxlength="5000" :disabled="saving" />
         <button v-if="i===fields.length-1" class="grid-delete" :disabled="saving" @click="deleted.push(row.id)">删除</button>
        </template>
        <template v-else>{{value(row,f)}}<div v-if="i===fields.length-1" class="task-row-actions"><button :data-edit="row.id" @click.stop="openEditor(row)">编辑</button><button :data-delete="row.id" :disabled="saving" @click.stop="deleteRow(row)">删除</button></div></template>
       </td>
      </tr>
      <tr v-if="!rows.length"><td colspan="7" class="empty">{{items.length?'暂无符合条件的工作事项':'暂无工作事项'}}</td></tr>
     </tbody>
    </table>
   </div>
   <div class="pager"><span data-page role="status">共 {{filtered.length}} 条 · 第 {{page}} / {{pages}} 页</span><button data-prev :disabled="page===1||saving" @click="go(page-1)">上一页</button><button data-next :disabled="page===pages||saving" @click="go(page+1)">下一页</button></div>
  </div>
 </div>
 <ElDialog :model-value="!!editor" :title="editor?.id?'编辑事项':'新增事项'" class="workspace-vue-dialog" width="760px" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="closeEditor">
  <form v-if="editor" class="vue-task-form" @submit.prevent="saveEditor">
   <div class="vue-form-grid"><label v-for="f in formFields" :key="f.key" :class="{wide:f.key==='work_requirement'}">{{f.label}}{{f.key==='name'?' *':''}}
    <ManagedChoice v-if="f.choice" :field="f" v-model="editor[f.key]" :options="choices(f.key)" :disabled="saving||optionSaving" @manage="manage" />
    <textarea v-else-if="f.key==='work_requirement'" v-model="editor[f.key]" :name="f.key" rows="3" maxlength="5000" :disabled="saving" />
    <input v-else v-model="editor[f.key]" :name="f.key" :required="f.key==='name'" maxlength="5000" :disabled="saving">
   </label></div><p class="error" role="alert">{{dialogError}}</p>
   <footer><ElButton :disabled="saving" @click="closeEditor()">取消</ElButton><ElButton native-type="submit" type="primary" :loading="saving">保存</ElButton></footer>
  </form>
 </ElDialog>
 <ElDialog :model-value="!!optionEditor" :title="(optionEditor?.id?'编辑':'新增')+(fields.find(f=>f.key===optionEditor?.kind)?.label||'选项')" class="workspace-vue-dialog workspace-vue-option" width="420px" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="done=>{if(!optionSaving){optionEditor=null;done()}}">
  <form v-if="optionEditor" @submit.prevent="saveOption"><label>名称<input name="name" v-model="optionEditor.name" maxlength="100" required :disabled="optionSaving"></label><p class="error" role="alert">{{optionError}}</p><footer><ElButton native-type="submit" type="primary" :loading="optionSaving">保存</ElButton></footer></form>
 </ElDialog>
</template>
