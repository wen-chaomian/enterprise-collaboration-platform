<script setup>
import {closeChoice} from '../../components/choice-menu.js'
import {ref,computed,onBeforeUnmount} from 'vue'
import ElDialog from 'element-plus/es/components/dialog/index.mjs'
import ManagedChoice from '../../components/ManagedChoice.vue'
const props=defineProps(['client','bridge','role'])
const data=ref({items:[],categories:[],sources:{},readOnly:props.role==='boss'}),search=ref(''),query=ref(''),category=ref(''),source=ref(props.role==='boss'?'all':'internal'),page=ref(1),error=ref(''),saving=ref(false),editor=ref(null),original=ref(''),view=ref(null),targetsOpen=ref(false),targetsDraft=ref([]),dialogError=ref('')
let epoch=0
const dirty=computed(()=>editor.value&&JSON.stringify(editor.value)!==original.value)
const matches=computed(()=>data.value.items.filter(x=>!query.value||[x.title,x.body,x.category_name,(data.value.sources[x.scope]||'')+'知识'].join(' ').toLowerCase().includes(query.value.toLowerCase())))
const scoped=computed(()=>matches.value.filter(x=>source.value==='all'||x.scope===(source.value==='internal'?data.value.scope:source.value)))
const counts=computed(()=>{const out={};scoped.value.filter(x=>x.scope===data.value.scope).forEach(x=>out[x.category]=(out[x.category]||0)+1);return out})
const categories=computed(()=>data.value.categories.filter(x=>!x.deleted||counts.value[x.id]))
const filtered=computed(()=>scoped.value.filter(x=>!category.value||x.category===category.value))
const pages=computed(()=>Math.max(1,Math.ceil(filtered.value.length/20)))
const rows=computed(()=>filtered.value.slice((page.value-1)*20,page.value*20))
const sources=computed(()=>(data.value.readOnly?[]:[['internal','内部']]).concat([['all','全部']],Object.entries(data.value.sources).filter(([k])=>k!==data.value.scope).map(([k,v])=>[k,v+'知识'])))
const editable=x=>!data.value.readOnly&&x.scope===data.value.scope&&String(x.author_id)===String(data.value.userId)
async function load(){const n=++epoch;try{const result=await props.client.get('/api/knowledge-library');if(n!==epoch)return;data.value=result;page.value=Math.min(page.value,pages.value);error.value=''}catch(e){if(n===epoch)error.value=e.message}}
function closeEditor(done){if(saving.value)return false;if(dirty.value&&!confirm('有未保存内容，确定关闭？'))return false;editor.value=null;targetsOpen.value=false;view.value=null;closeChoice();if(typeof done==='function')done();return true}
function edit(row){if(!closeEditor())return;editor.value={id:row?.id,title:row?.title||'',body:row?.body||'',category:row?.category||'',visibility:row?.visibility||'internal',targets:[...(row?.targets||[])]};original.value=JSON.stringify(editor.value);dialogError.value=''}
function searchNow(){query.value=search.value.trim();if(query.value){source.value='all';category.value=''}page.value=1}
function selectCategory(id){if(category.value===id){category.value='';source.value='all'}else{category.value=id;source.value='internal'}page.value=1}
function chooseTargets(){targetsDraft.value=[...editor.value.targets];targetsOpen.value=true}
async function save(){if(!editor.value.category){dialogError.value='请选择分类';return}saving.value=true;try{await props.client.post('/api/knowledge-library',editor.value);editor.value=null;targetsOpen.value=false;await load();window.PlatformUI?.success('知识已保存')}catch(e){dialogError.value=e.message}finally{saving.value=false}}
async function remove(row){if(saving.value||!confirm('确认删除这条知识？'))return;saving.value=true;try{await props.client.post('/api/knowledge-library',{id:row.id,delete:true});await load()}catch(e){error.value=e.message}finally{saving.value=false}}
async function manage(_,opt,done,remove){let name=opt?.name||'';if(remove){if(!confirm('删除该分类？已有知识保留原分类。'))return}else{name=prompt(opt?'修改分类':'新增分类',name);if(name===null)return}try{await props.client.post('/api/knowledge-library/categories',{id:opt?.id,name,delete:remove});await load();done()}catch(e){dialogError.value=e.message}}
function reset(){epoch++;data.value={items:[],categories:[],sources:{},readOnly:props.role==='boss'};editor.value=null;view.value=null;targetsOpen.value=false;search.value='';query.value='';category.value='';page.value=1;source.value=props.role==='boss'?'all':'internal'}
Object.assign(props.bridge,{async refresh(){await load();if(error.value)throw Error(error.value)},load,beforeLeave:closeEditor,reset,isDirty:()=>!!dirty.value})
onBeforeUnmount(reset)
</script>
<template>
<section class="vue-knowledge" data-vue-module="knowledge" :data-loaded="!!data.scope">
 <div class="knowledge-tools"><input v-model="search" placeholder="搜索标题、正文或类型" aria-label="搜索知识" @keydown.enter="searchNow"><button data-search @click="searchNow">搜索</button><button v-if="!data.readOnly" class="primary" data-new @click="edit()">＋ 新增知识</button></div>
 <p v-if="error" role="alert" class="error">{{error}}</p>
 <div class="knowledge-categories"><select v-model="source" data-source aria-label="知识来源" @change="category='';page=1"><option v-for="[k,label] in sources" :key="k" :value="k">{{label}}</option></select><button v-for="c in categories" :key="c.id" :data-category="c.id" :class="{primary:source==='internal'&&category===c.id}" @click="selectCategory(c.id)">{{c.name}} {{counts[c.id]||0}}</button></div>
 <div class="knowledge-list"><article v-for="x in rows" :key="x.id" class="knowledge-card"><div class="knowledge-card-heading"><span class="knowledge-category">{{x.scope===data.scope?(x.category_name||'历史分类'):(data.sources[x.scope]+'知识')}}</span><h3><button class="link" :data-view="x.id" @click="view=x">{{x.title}}</button></h3></div><p :title="x.body">{{x.body.slice(0,70)}}{{x.body.length>70?'…':''}}</p><div class="knowledge-meta"><span>{{x.author||'历史作者'}}</span><span>{{x.updated_at.slice(0,10)}}</span><template v-if="editable(x)"><button :data-edit="x.id" @click="edit(x)">编辑</button><button :data-delete="x.id" :disabled="saving" @click="remove(x)">删除</button></template></div></article><p v-if="!filtered.length">暂无知识记录</p></div>
 <div class="pager"><span>共 {{filtered.length}} 条 · 第 {{page}} / {{pages}} 页</span><button data-prev :disabled="page===1" @click="page--">上一页</button><button data-next :disabled="page===pages" @click="page++">下一页</button></div>
 <ElDialog :model-value="!!editor" :title="editor?.id?'编辑知识':'新增知识'" class="workspace-vue-dialog knowledge-vue-dialog" width="700px" append-to-body destroy-on-close :close-on-click-modal="false" :before-close="closeEditor"><form v-if="editor" @submit.prevent="save"><div class="vue-form-grid"><label class="wide">标题 *<input name="title" v-model="editor.title" required maxlength="200" :disabled="saving"></label><label class="wide">正文 *<textarea name="body" v-model="editor.body" required maxlength="1000" rows="4" :disabled="saving"/><small data-counter>{{editor.body.length}}/1000</small></label><label class="wide">分类 *<ManagedChoice data-choice :field="{key:'category',label:'分类',manage:true}" v-model="editor.category" :options="data.categories" :disabled="saving" @manage="manage"/></label><label class="wide">查看范围<select name="visibility" v-model="editor.visibility" :disabled="saving" @change="editor.visibility==='specified'&&chooseTargets()"><option value="internal">内部</option><option value="all">全部</option><option value="specified">指定</option></select></label><button v-if="editor.visibility==='specified'" type="button" data-targets @click="chooseTargets">{{editor.targets.length?editor.targets.map(k=>data.sources[k]+'端').join('、'):'选择查看端'}}</button><p class="error wide" role="status">{{dialogError}}</p></div><footer><button type="button" data-cancel :disabled="saving" @click="closeEditor()">取消</button><button class="primary" type="submit" :disabled="saving">保存知识</button></footer></form></ElDialog>
 <ElDialog v-model="targetsOpen" title="选择查看端" class="workspace-vue-dialog knowledge-vue-targets" width="500px" append-to-body><div class="vue-form-grid"><label v-for="[k,v] in Object.entries(data.sources).filter(([k])=>k!==data.scope)" :key="k"><input type="checkbox" v-model="targetsDraft" :value="k">{{v}}端</label></div><template #footer><button data-no @click="targetsOpen=false">取消</button><button data-yes class="primary" @click="editor.targets=[...targetsDraft];targetsOpen=false">确定</button></template></ElDialog>
 <ElDialog :model-value="!!view" :title="view?.title" class="workspace-vue-dialog knowledge-vue-view" width="700px" append-to-body @close="view=null"><div class="knowledge-body">{{view?.body}}</div><small>{{view?.author}} · {{view?.updated_at}}</small></ElDialog>
</section>
</template>
