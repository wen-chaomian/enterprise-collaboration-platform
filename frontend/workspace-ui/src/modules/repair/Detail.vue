<script setup>
import FaultGallery from '../../components/FaultGallery.vue'
import VideoGallery from '../../components/VideoGallery.vue'
import AttachmentGallery from '../../components/AttachmentGallery.vue'
import {computed,ref} from 'vue'
import Inspection from './Inspection.vue'
import DetailLine from './DetailLine.vue'
const props=defineProps(['order','user','actions'])
const x=props.order, a=props.actions
const freight=ref(props.order.codAmount??''),freightInput=ref(null),returnTracking=ref(''),message=ref('')
function receive(){if(freightInput.value?.reportValidity())a.receive(x,freight.value)}
function saveFreight(){if(freightInput.value?.reportValidity())a.saveCod(x.id,freight.value)}
async function sendMessage(){const sent=message.value;if(await a.message(x.id,sent)&&message.value===sent)message.value=''}
const external=props.user.role==='supplier'
const shipping=external && (x.status===10 || (x.status===9 && !!x.supplierResult))
const logistics=external && [11,4].includes(x.status) && x.supplierResolution!=='unrepaired_no_return' && !!x.supplierReturnTracking
const special=x.status===10 && x.chargeCancelled && x.chargeRequired===false && !x.feeReconfirm
const quote=computed(()=>{
  if(x.chargeRequired===false)return '不收费'
  const value=x.repairMode==='internal'?x.damageFee:x.supplierQuote
  return value==null || value===''?'尚未报价':'¥ '+value
})
const date=window.BeijingTime.display
const messages=computed(()=>(x.serviceMessages||[]).slice().reverse())
const logs=computed(()=>(x.logs||[]).slice().reverse())

const videos=window.OrderVideos
const result=window.OrderCommunication.repairResultText(x)
</script>
<template>
  <template v-if="x.deleted">
    <h2>已删除订单</h2>
    <DetailLine label="快递单号" :value="x.trackingNo"/><DetailLine label="客户型号" :value="x.product"/><DetailLine label="问题" :value="x.reason"/>
    <DetailLine label="删除时间" :value="x.deleted_at"/><DetailLine label="删除人" :value="x.deleted_by"/><p class="hint">已删除，仅供查看</p>
  </template>
  <template v-else>
    <header class="detail-heading"><div class="eyebrow">REPAIR ORDER</div><h2>{{x.product||'售后订单'}}</h2>
      <div class="detail-tags"><span id="detailUrgent" class="urgent-label" :hidden="!x.urgent">加急 · 客服优先处理要求</span><span class="badge" :class="'s'+(a.isShipping(x)?3:x.status)">{{a.statusName(x)}}</span></div>
      <p class="muted">退回快递：{{x.trackingNo}}</p>
    </header>
    <section v-if="logistics" class="detail-block return-logistics"><h3>寄回客户物流</h3>
      <div class="return-logistics-row"><div class="return-logistics-number"><span>寄回快递单号</span><strong>{{x.supplierReturnTracking}}</strong></div>
        <button v-if="a.canCorrect(x)" type="button" class="return-tracking-edit" @click="a.correctTracking">修改单号</button></div>
      <div class="return-logistics-status">{{x.status===4?'客服已确认完结':x.supplierResolution==='unrepaired_returned'?'未维修，已退回，待客服确认完结':'已寄出，待客服确认完结'}}</div>
    </section>
    <section v-if="shipping" class="detail-block shipping-recipient">
      <div class="shipping-recipient-heading"><h3>发货收件人信息</h3><button v-if="x.address" type="button" @click="a.copyRecipient">复制收件信息</button></div>
      <div id="shippingRecipient" class="recipient-text">{{x.address||'收件信息尚未填写，请联系归属客服补充后发货。'}}</div>
    </section>
    <FaultGallery :order="x"/>
    <section v-if="!logistics||x.feeReconfirm" class="detail-block current-action">
      <div class="action-caption">当前待办</div>
      <p v-if="x.feeReconfirm" class="hint">报价/收费判断已变更，等待客服重新确认；原收款记录保留。</p>
      <button v-else-if="x.status===0||x.status===7" class="submit" @click="receive">确认收到货物</button>
      <Inspection v-else-if="[1,8].includes(x.status)" :order="x" :actions="a"/>
      <template v-else-if="x.status===2"><h2>完成维修</h2><button class="submit" @click="a.finish(x.id)">维修完成，通知客服发货</button></template>
      <template v-else-if="special">
        <h2>维修与发货</h2><p class="hint">已由收费改为不收费，可直接处理，无需客服确认报价。</p>
        <template v-if="x.address"><label>寄回客户单号<input id="returnTracking" v-model="returnTracking" placeholder="寄出时必填，无需寄回可不填"></label><button class="submit" @click="a.complete(x.id,returnTracking)">确认寄出并完成</button></template>
        <p v-else class="hint">寄出前需由客服补齐寄回地址；无需寄回可直接确认。</p>
        <div class="actions"><button :disabled="!x.address" @click="a.noRepair(x.id,'unrepaired_returned',returnTracking)">不修退回</button><button @click="a.noRepair(x.id,'unrepaired_no_return',returnTracking)">不修无需寄回</button></div>
      </template>
      <template v-else-if="x.status===10"><h2>{{x.address?'维修与发货':'维修完成'}}</h2>
        <template v-if="x.address"><label>寄回客户单号 *<input id="returnTracking" v-model="returnTracking" placeholder="请输入寄回客户的快递单号"></label><button class="submit" @click="a.complete(x.id,returnTracking)">确认寄出并完成</button></template>
        <template v-else><p class="hint">客户寄回地址尚未填写。可先确认维修完成并通知客服，补齐地址后再填写寄回单号。</p><button class="submit" @click="a.ready(x.id)">维修已完成，通知客服补地址</button></template>
      </template>
      <p v-else class="hint">{{a.notice(x)||(x.status===11?'维修端已处理，待客服确认完结。':x.status===4?'本单已完结，可查看档案/更正记录。':'请查看工单记录，等待客服处理。')}}</p>
    </section>
    <section class="detail-block"><h3>客服沟通</h3>
      <template v-if="![4,11].includes(x.status)"><label>新增沟通内容 *<textarea id="serviceMessage" v-model="message" placeholder="填写需要客服查看的内容"/></label><button class="submit secondary" data-send-message @click="sendMessage">发送给客服</button></template>
      <div class="timeline" id="serviceTimeline"><div v-for="(m,i) in messages" :key="i" class="log"><b>{{m.text}}</b><div class="muted">{{date(m.time)}} · {{m.operator}}{{m.role==='service'?' · 客服':''}}</div></div><p v-if="!messages.length" class="muted">暂无沟通记录</p></div>
    </section>
    <section class="detail-block"><h3>基本资料与物流</h3>
      <DetailLine label="客户型号" :value="x.product"/><DetailLine label="维修单位" :value="x.supplierName||user.name"/><DetailLine label="归属客服" :value="x.ownerService||'未分配'"/><DetailLine label="退回快递单号" :value="x.trackingNo"/>
      <DetailLine v-if="x.status===4" label="到付运费" :value="x.codAmount!==''&&x.codAmount!=null?'¥'+x.codAmount:'—'"/>
      <div v-else class="repair-cod-editor"><label for="codAmount">到付运费</label><div class="repair-cod-row"><input id="codAmount" ref="freightInput" v-model="freight" type="number" min="0" step="1" placeholder="未到付留空"><button type="button" class="repair-cod-save" @click="saveFreight">保存</button></div></div>
      <DetailLine label="签收日期" :value="x.receivedDate"/><DetailLine v-if="!external" label="订单号" :value="x.orderNo"/><DetailLine v-if="!shipping" label="收件人信息" :value="x.address"/><DetailLine v-if="user.role==='repair'" label="购买日期" :value="x.purchaseDate"/>
      <DetailLine label="售后原因" :value="x.reason"/><DetailLine v-if="x.supplierOutTracking" label="寄往维修方单号" :value="x.supplierOutTracking"/>
      <div v-if="!logistics && (x.supplierReturnTracking||x.returnTrackingNo)" class="detail-line"><span>寄回客户单号</span><span>{{x.supplierReturnTracking||x.returnTrackingNo}} <button v-if="a.canCorrect(x)" type="button" @click="a.correctTracking">修改单号</button></span></div>
      <DetailLine label="创建时间" :value="date(x.createdAt)"/><DetailLine label="更新时间" :value="date(x.updatedAt)"/>
    </section>
    <section class="detail-block"><h3>维修方案</h3><DetailLine label="方案" :value="x.repairPlan"/><DetailLine label="确认报价时间" :value="date(x.repairPlanAt)"/></section>
    <section class="detail-block"><h3>检测、报价与维修结果</h3>
      <DetailLine label="收费判断" :value="x.chargeRequired===true?'收费':x.chargeRequired===false?'不收费':'尚未判定'"/>
      <div class="detail-line"><span>维修报价</span><b>{{quote}}</b></div><DetailLine label="检测说明" :value="x.diagnosis||x.supplierDiagnosis||x.damageNote"/>
      <AttachmentGallery v-if="x.images?.length" class="damage-gallery" :items="x.images"/>
      <VideoGallery :order-id="x.id" :items="x.videos"/>
      <DetailLine label="维修结果" :value="result"/><button class="submit secondary" @click="a.correct(x.id)">修改已填信息</button>
    </section>
    <details class="detail-block"><summary>全部处理记录 · 北京时间</summary><div class="timeline"><div v-for="(log,i) in logs" :key="i" class="log"><b>{{log.text}}</b><div class="muted">{{date(log.time)}} · {{log.operator}}</div></div><p v-if="!logs.length" class="muted">暂无处理记录</p></div></details>
  </template>
</template>
