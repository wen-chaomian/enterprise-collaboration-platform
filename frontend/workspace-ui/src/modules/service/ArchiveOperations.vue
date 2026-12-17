<script setup>
import AttachmentGallery from '../../components/AttachmentGallery.vue'
import VideoGallery from '../../components/VideoGallery.vue'
const props=defineProps(['order','actions','readOnly','videoKind'])
const x=props.order, a=props.actions
const labels={charge_required:'是否收费',diagnosis:'检测说明',damage_fee:'维修报价',supplier_quote:'供应商报价',supplier_diagnosis:'供应商检测说明',result:'维修结果',supplier_result:'维修结果',tracking_no:'订单号',product:'客户型号',supplier_model:'供应商型号',repair_note:'与客服沟通',status:'订单状态'}
const format=(key,value)=>key==='charge_required'?(value===1?'收费':value===0?'不收费':'未记录'):String(value??'未填写')
const date=window.BeijingTime.display
function attachments(value){if(Array.isArray(value))return value;try{return JSON.parse(value||'[]')}catch{return []}}
const audit=(x.repairAudit||[]).slice().reverse().map(row=>({...row,changes:Object.entries(row.after||{}).filter(([key,v])=>(row.before||{})[key]!==v)}))
</script>
<template>
  <section class="history-section">
    <template v-if="!readOnly&&(x.feeReconfirm)"><div class="history-item"><b>维修收费判断/报价已更改，请重新确认</b><p>实际收款记录保持原值；确认最新维修安排不代表补收/退款。</p><button class="primary" @click="a.confirmChange(x,$event.currentTarget)">确认最新收费判断与报价</button></div></template>
    <template v-if="!readOnly&&(a.unitKind(x)==='other'&&[0,2].includes(x.status))"><h3>客服独立处理进度</h3><p>待收件 → 处理中 → 待发货 → 已完结</p><p class="small">由客服跟进其他供应商业务；发货时可填写/跳过快递单号。</p><button class="primary" @click="a.advance(x.id,x.status===0?'receive':'ready')">{{x.status===0?'确认收件，开始处理':'处理完成，待发货'}}</button></template>
    <template v-if="!readOnly&&(x.status===3)"><h3>发货信息</h3><button class="primary" @click="a.askDispatch(x.id)">确认发货并完结</button><label>寄给客户的快递单号<input id="dispatchTracking" :value="x.returnTrackingNo||x.supplierReturnTracking||''" maxlength="100"></label><button class="primary" id="dispatchSubmit" @click="a.dispatch(x.id)">保存单号并确认发货</button><p id="dispatchMessage" role="status"/></template>
    <template v-if="!readOnly&&(x.status===11)"><h3>外修处理结果</h3><p>{{x.statusLabel||'外修已寄出'}}</p><p>{{x.supplierResolution==='unrepaired_no_return'?'客户不维修，无需寄回。':'寄回快递单号：'+(x.supplierReturnTracking||'—')}}</p><button class="primary" @click="a.complete(x.id)">确认完结</button></template>
    <details><summary>维修修改记录（{{audit.length}}次）</summary>
      <div v-for="(row,i) in audit" :key="i" class="repair-revision"><b>{{date(row.time)}} · {{row.operator}}（{{row.account}}）</b>
        <template v-for="[key,value] in row.changes" :key="key">
          <template v-if="key==='videos'"><h4>更正前视频</h4><VideoGallery :kind="videoKind" :order-id="x.id" :items="attachments(row.before?.videos)" empty="无"/><h4>更正后视频</h4><VideoGallery :kind="videoKind" :order-id="x.id" :items="attachments(value)" empty="无"/></template>
          <template v-else-if="key==='images'"><AttachmentGallery :items="attachments(row.before?.images)" label="更正前照片"/><AttachmentGallery :items="attachments(value)" label="更正后照片"/></template>
          <p v-else-if="labels[key]">{{labels[key]}}：{{format(key,row.before?.[key])}} → {{format(key,value)}}</p>
        </template>
      </div>
    </details>
  </section>
</template>
