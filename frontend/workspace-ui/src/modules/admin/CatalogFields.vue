<script setup>
import {computed,ref,watch} from 'vue'
const props=defineProps(['category','item','catalog','roles','unitKinds','moduleTypes'])
const item=props.item||{}
const name=ref(item.name||''),account=ref(item.account||'')
const role=ref(item.role||'service')
const guideEnabled=ref(props.item?!!item.jobGuideEnabled:role.value!=='service'),guideEdit=ref(!!item.jobGuideEdit)
const sourceMode=ref(item.sourceMode||'assigned'),companyMode=ref(item.companyMode||'assigned')
const sources=ref([...(item.sourceIds||[])]),source=ref(item.defaultSourceId||''),unit=ref(item.supplierId||'')
const repair=computed(()=>['repair','supplier'].includes(role.value))
const guideAllowed=computed(()=>!['admin','designer','boss','supplier'].includes(role.value))
const sourceOptions=computed(()=>props.catalog.sources.filter(s=>s.enabled&&(sourceMode.value==='all'||sources.value.includes(s.id))))
const units=computed(()=>props.catalog.units.filter(u=>(u.enabled||u.id===unit.value)&&u.kind===(role.value==='repair'?'internal':'supplier')))
const retained=computed(()=>props.category==='units'&&['internal','other'].includes(item.kind))
watch(role,()=>{guideEnabled.value=guideAllowed.value&&role.value!=='service';if(!units.value.some(u=>u.id===unit.value))unit.value=''})
watch(guideEnabled,v=>{if(!v)guideEdit.value=false})
watch(sourceOptions,opts=>{if(!opts.some(s=>s.id===source.value))source.value=''},{immediate:true})
function included(field,value,defaultOn=true){return Array.isArray(item[field])?item[field].includes(value):defaultOn}
</script>
<template>
<template v-if="category!=='users'">
  <label>{{category==='companies'?'公司全称':'名称'}} *<input name="name" required maxlength="100" v-model="name"></label>
  <label v-if="category==='companies'">显示简称<input name="shortName" maxlength="100" :value="item.short_name||''"></label>
  <label v-if="category==='units'">维修单位类型 *<select name="kind" required :value="item.kind||'supplier'"><option v-for="(label,key) in unitKinds" :key="key" :value="key">{{label}}</option></select></label>
  <label>排序（越小越靠前）<input name="sortOrder" type="number" min="0" max="99999" step="1" required :value="item.sort_order||0"></label>
  <label class="check"><input name="enabled" type="checkbox" :checked="!props.item||item.enabled" :disabled="retained">{{category==='companies'?'允许售后选择此公司':'启用'}}</label>
  <p class="tip">{{retained?'保留业务入口，保持启用。':'停用后不再用于新登记，旧记录保留。'}}</p>
</template>
<template v-else>
  <div class="editor-grid">
    <label>姓名 *<input name="name" maxlength="100" required v-model="name"></label>
    <label>登录账号 *<input name="account" minlength="3" maxlength="64" required v-model="account"></label>
    <label>{{props.item?'重置密码（不改请留空）':'初始密码 *'}}<input name="password" type="password" minlength="6" :required="!props.item" autocomplete="new-password"></label>
    <label>角色<select name="role" id="editRole" v-model="role"><option v-for="(label,key) in roles" :key="key" :value="key">{{label}}</option></select></label>
    <label id="unitLabel" class="wide" :hidden="!repair">绑定维修单位 *<select name="repairUnitId" id="editUnit" v-model="unit" :required="repair"><option value="">请选择</option><option v-for="u in units" :key="u.id" :value="u.id">{{u.name}}{{u.enabled?'':'（已停用）'}}</option></select></label>
    <label class="check"><input name="enabled" type="checkbox" :checked="!props.item||item.enabled">启用账号</label>
    <label class="check"><input name="approved" type="checkbox" :checked="!props.item||item.approved">已审核</label>
  </div>
  <fieldset id="jobGuidePermissions" :hidden="!guideAllowed"><legend>岗位工作指引权限</legend>
    <label class="check"><input type="checkbox" name="jobGuideEnabled" v-model="guideEnabled">开启模块（可查看、新增）</label>
    <label class="check"><input type="checkbox" name="jobGuideEdit" v-model="guideEdit" :disabled="!guideEnabled">允许编辑、删除及调整顺序</label>
  </fieldset>
  <fieldset v-if="['finance','cashier','purchase','tax','boss'].includes(role)" :key="role"><legend>知识库权限</legend>
    <label class="check"><input type="checkbox" name="knowledgeEnabled" :checked="role===item.role && !!item.knowledgeEnabled">知识库</label>
  </fieldset>
  <fieldset id="researchPermissions" :hidden="role!=='research'"><legend>研发模块权限</legend><div class="choices">
    <label v-for="(label,id) in moduleTypes.research" :key="id" class="check"><input type="checkbox" name="researchModule" :value="id" :checked="included('researchModules',id,id!=='knowledge')">{{label}}</label>
  </div></fieldset>
  <fieldset id="servicePermissions" :hidden="role!=='service'"><legend>客服模块与业务权限</legend>
    <label>可用栏目</label><div class="choices" id="serviceModuleChecks"><label v-for="(label,id) in moduleTypes.service" :key="id" class="check"><input type="checkbox" name="serviceModule" :value="id" :checked="included('serviceModules',id,!['statistics','knowledge'].includes(id))">{{label}}</label></div>
    <label>可用产品品牌（不勾选即未分配）</label><div class="choices" id="brandChecks"><label v-for="b in catalog.brands" :key="b.id" class="check"><input type="checkbox" name="brandId" :value="b.id" :checked="included('brandIds',b.id,false)">{{b.name}}{{b.enabled?'':'（已停用）'}}</label><p v-if="!catalog.brands?.length">请先在产品品牌中新增品牌</p></div>
    <label>可用公司主体<select name="companyMode" id="companyMode" v-model="companyMode"><option value="assigned">指定公司主体（未勾选即未分配）</option><option value="all">全部启用公司主体</option></select></label>
    <div class="choices" id="companyChecks" :hidden="companyMode==='all'"><label v-for="c in catalog.companies" :key="c.id" class="check"><input type="checkbox" name="companyId" :value="c.id" :checked="included('companyIds',c.id,false)">{{c.short_name||c.name}}{{c.enabled?'':'（已停用）'}}</label></div>
    <p class="tip">收款与开票共用此范围；指定主体可勾选多家。历史订单原主体保留。</p>
    <label>客户来源范围<select name="sourceMode" id="sourceMode" v-model="sourceMode"><option value="assigned">指定来源（未勾选即未分配）</option><option value="all">全部启用来源</option></select></label>
    <div class="choices" id="sourceChecks" :hidden="sourceMode==='all'"><label v-for="s in catalog.sources" :key="s.id" class="check"><input type="checkbox" name="sourceId" :value="s.id" v-model="sources">{{s.name}}{{s.enabled?'':'（已停用）'}}</label></div>
    <label>默认客户来源<select name="defaultSourceId" id="defaultSource" v-model="source"><option value="">不设置默认来源</option><option v-for="s in sourceOptions" :key="s.id" :value="s.id">{{s.name}}</option></select></label>
    <p class="tip">未分配来源时不能新建订单，但仍能代办已有订单。</p>
    <label>可分配维修单位（不勾选代表全部启用单位）</label><div class="choices"><label v-for="u in catalog.units" :key="u.id" class="check"><input type="checkbox" name="allowedUnit" :value="u.id" :checked="included('allowedRepairUnits',u.id,false)">{{u.name}}{{u.enabled?'':'（已停用）'}}</label></div>
  </fieldset>
  <fieldset id="repairPermissions" :hidden="!repair"><legend>维修端模块权限</legend><div class="choices">
    <label v-for="(label,id) in moduleTypes.repair" :key="id" class="check" :hidden="id==='knowledge'&&role!=='repair'"><input type="checkbox" name="repairModule" :value="id" :checked="included('repairModules',id,!['production','knowledge'].includes(id))" :disabled="id==='knowledge'&&role!=='repair'">{{label}}</label>
  </div><p class="tip">历史订单优先显示维修单；未启用维修工作台时显示退货单。</p></fieldset>
  <fieldset id="taxPermissions" :hidden="role!=='tax'"><legend>财税订单模块权限</legend><div class="choices"><label v-for="(label,id) in {repair_orders:'维修订单',offline_orders:'线下订单'}" :key="id" class="check"><input type="checkbox" name="taxModule" :value="id" :checked="included('taxModules',id)">{{label}}</label></div></fieldset>
  <fieldset id="financePermissions" :hidden="role!=='finance'"><legend>财务模块权限</legend><div class="choices"><label v-for="(label,id) in moduleTypes.finance" :key="id" class="check"><input type="checkbox" name="financeModule" :value="id" :checked="included('financeModules',id)">{{label}}</label></div></fieldset>
  <p class="tip">修改姓名会同步订单负责人；修改账号保留归属。更换角色、绑定单位/重置密码后，需要重新登录。</p>
</template>
</template>
