<script setup>
import {onMounted,onBeforeUnmount,watch,shallowReactive} from 'vue'
import PaymentFilters from './PaymentFilters.vue'
import PaymentTable from './PaymentTable.vue'
import UnitFilters from './UnitFilters.vue'
import Units from './Units.vue'
import PaymentFields from './PaymentFields.vue'
import MasterFields from './MasterFields.vue'
import PaymentDetail from './PaymentDetail.vue'
const view=shallowReactive({dialog:null,busy:false,error:'',payment:null,units:null,cards:[],filters:[],selected:'',unitFilters:[],unitSelected:''})
const props=defineProps(['start','role','user','section','unitTab','routeUnit','expired','permissions'])
const emit=defineEmits(['ready'])
let controller
onMounted(()=>{
  controller=props.start({view,role:props.role,user:props.user,section:props.section,unitTab:props.unitTab,
    routeUnit:props.routeUnit,expired:props.expired,permissions:props.permissions})
  emit('ready',controller)
})
watch(()=>[props.section,props.unitTab],()=>controller?.select(props.section,props.unitTab))
onBeforeUnmount(()=>{controller?.destroy();emit('ready',null)})
</script>
<template>
<section id="paymentSection" :hidden="section!=='payments'" @click="controller?.sortClick($event)" @dragstart.capture="controller?.dragSort()" @dragend.capture="controller?.dragSort()"><div class="title"><span id="count">{{view.count}}</span><div class="filter-actions"><button id="exportPayments" @click="controller.exportWorkspace('payments',$event.currentTarget)" type="button">导出订单表</button><button id="newRequest" :hidden="role==='cashier'||view.showTrash" @click="controller.newRequest()" class="primary">＋ 新建申请</button></div></div><div id="summary" @click="controller.summaryClick($event)"><button v-for="card in view.cards" :key="card.key" class="card" :class="{active:card.active}" :data-state="card.trash?undefined:card.key" :data-trash="card.trash?'':undefined"><b>{{card.count}}</b>{{card.label}}</button></div><div class="panel"><PaymentFilters :model="view.paymentFilters" @filter="(key,value)=>controller.setFilter(key,value)" @date="(key,mode)=>controller.chooseDate(key,mode)" @edit-date="key=>controller.editDateRange(key)" @save="controller.saveFilters()" @clear="controller.clearFilters()"/><div id="savedFilters" @click="controller.savedFilterClick($event)" class="saved-filters" :hidden="!view.filters.length"><span v-for="item in view.filters" :key="item.id" class="saved-filter" :class="{'is-selected':item.id===view.selected}"><button type="button" :aria-pressed="item.id===view.selected" :data-use-filter="item.id">{{item.name}}</button><button type="button" class="saved-filter-delete" :data-delete-filter="item.id" :aria-label="'删除筛选：'+item.name">×</button></span></div><div id="paymentTableHost" @click="controller.actionClick($event)"><PaymentTable v-if="view.payment" :model="{state:view.payment}"/></div></div></section>
<section id="unitSection" :hidden="section!=='units'" @click="controller?.sortClick($event)" @dragstart.capture="controller?.dragSort()" @dragend.capture="controller?.dragSort()"><div class="title"><div id="unitTabs" :hidden="role!=='finance'"><button data-tab="suppliers" :class="{active:!view.companyMode}" :aria-pressed="!view.companyMode" @click="routeUnit('suppliers')">供应商单位</button><button data-tab="companies" :class="{active:view.companyMode}" :aria-pressed="!!view.companyMode" @click="routeUnit('companies')">付款方单位</button></div><div class="filter-actions"><button id="exportSuppliers" :hidden="view.companyMode" @click="controller.exportWorkspace('suppliers',$event.currentTarget)" type="button">导出供应商</button><button id="unitNew" class="primary" @click="controller.newUnit()">{{view.companyMode?'新增付款方单位':'新增供应商'}}</button></div></div><div class="panel unit-panel"><UnitFilters :state="view.unitControls" @filter="(key,value)=>controller.filterUnit(key,value)" @save="controller.saveUnitFilters()" @clear="controller.clearUnitFilters()"/><div id="savedUnitFilters" @click="controller.savedUnitFilterClick($event)" class="saved-filters" :hidden="!view.unitFilters.length"><span v-for="item in view.unitFilters" :key="item.id" class="saved-filter" :class="{'is-selected':item.id===view.unitSelected}"><button type="button" :aria-pressed="item.id===view.unitSelected" :data-use-unit-filter="item.id">{{item.name}}</button><button type="button" class="saved-filter-delete" :data-delete-unit-filter="item.id" :aria-label="'删除筛选：'+item.name">×</button></span></div><div id="unitList" @click="controller.actionClick($event)"><Units v-if="view.units" :model="{state:view.units}"/></div></div></section>
<Teleport to="body"><div id="modal" class="modal payment-modal" :hidden="!view.dialog"><div class="dialog" :class="{'payment-message-dialog':!!view.dialog?.message}"><header><h2 id="dialogTitle">{{view.dialog?.title}}</h2><button id="closeDialog" aria-label="关闭" @click="controller?.close()">×</button></header>
<form id="dialogForm" @submit.prevent="controller?.submitDialog($event)"><div id="dialogBody" class="formGrid" :key="view.dialog?.id">
<template v-if="view.dialog"><PaymentFields v-if="view.dialog.mode==='payment'" v-bind="view.dialog.props"/>
<MasterFields v-else-if="view.dialog.mode==='master'" v-bind="view.dialog.props"/>
<PaymentDetail v-else-if="view.dialog.mode==='detail'" v-bind="view.dialog.props"/>
<p v-else-if="view.dialog.message" class="wide">{{view.dialog.message}}</p>
<label v-else v-for="field in view.dialog.fields" :key="field.name">{{field.label}}{{field.required?' *':''}}<input :name="field.name" :type="field.type" v-model="field.value" :required="field.required" :maxlength="field.type==='text'?40:undefined"></label></template></div>
<p id="dialogError" class="error">{{view.error}}</p><footer><button id="saveDialog" class="primary" :disabled="view.busy" :hidden="!view.dialog?.submit">确认保存</button></footer></form></div></div></Teleport>
</template>
