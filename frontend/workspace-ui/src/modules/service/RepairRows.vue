<script setup>
import {computed} from 'vue'
import OrderMessage from '../../components/OrderMessage.vue'
const props=defineProps(['model']),s=computed(()=>props.model.state)
const note=x=>x.servicePrivateNotes?.at(-1)
const noteText=x=>note(x)?.text||x.servicePrivateNote||''
const charge=x=>x.customerChargeAmount!==''&&x.customerChargeAmount!=null?x.customerChargeAmount:x.customerFinalFee
const badge=x=>x.status!==4&&x.codAmount!==''&&x.codAmount!=null
const currency=v=>v!==''&&v!=null?'¥'+Number(v):'-'
</script>
<template>
<Teleport to="#stats"><button v-for="g in s.groups" class="stat" :key="g.key" :class="{active:s.filter===g.key}" :aria-pressed="s.filter===g.key" @click="s.choose(g.key)"><div class="service-stat-count"><b>{{g.count}}</b><span v-if="g.unread" class="service-communication-unread" :aria-label="`${g.name}未读沟通${g.unread}条`">未读 {{g.unread}}</span></div><span class="small">{{g.name}}</span></button></Teleport>
<tr v-for="x in s.rows" :key="x.id">
<td><template v-if="x.urgent"><b class="urgent-tag">加急</b><br></template>{{s.date(x.createdAt)}}</td>
<td class="tracking-cell" :data-full-display="x.serviceFlag?'':undefined"><span class="tracking-number order-key-text" :class="{'pending-tracking order-status-chip':x.pendingTracking}" :title="x.pendingTracking?'待补单号':x.tracking"><span v-if="x.serviceFlag" v-html="s.flag(x.serviceFlag)"/>{{x.pendingTracking?'待补单号':x.tracking}}</span><span v-if="badge(x)" style="color:#b45309;background:#fff3df;padding:2px 5px;border-radius:4px;white-space:nowrap">到付 ¥{{x.codAmount}}</span><span v-if="x.deleted" style="color:#c43b32;font-weight:600;margin-left:6px">已删除</span><small class="received-date">收货日期：{{s.date(x.supplierReceivedAt)?.slice(5,10)||'—'}}</small></td>
<td><div class="service-cell-preview" tabindex="0" :data-cell-full-text="[x.customerChannel,x.customerId,x.address].filter(Boolean).join(' · ')"><b v-if="x.customerChannel||x.customerId">{{x.customerChannel||'未填渠道'}}{{x.customerId?' · '+x.customerId:''}}</b><small style="white-space:pre-line">{{x.address||'-'}}</small></div></td>
<td><div class="service-cell-preview" tabindex="0" :data-cell-full-text="'产品：'+(x.product||'-')+'\n购买日期：'+(x.purchaseDate||'未填写')+'\n问题：'+(x.reason||'未填写')"><b>产品：{{x.product||'-'}}</b><small>购买日期：{{x.purchaseDate||'未填写'}}</small><small>问题：{{x.reason||'未填写'}}</small></div></td>
<td class="platform-nowrap-cell" data-full-display><b style="white-space:nowrap">{{currency(x.repairCost)}}/<span class="order-main-amount">{{currency(charge(x))}}</span></b></td>
<td>{{x.ownerService||(x.ownerServiceAccount?'姓名未设置':'未分配')}}</td><td><OrderMessage :order="x" :date="s.date"/></td>
<td><div v-if="noteText(x)" class="communication-cell private-note-cell"><span class="communication-text" :title="noteText(x)">{{noteText(x)}}</span><small v-if="note(x)">{{note(x).operator}} · {{s.date(note(x).time)}}</small></div></td>
<td>{{s.unit(x)}}</td><td><span class="badge order-status-chip" :class="'s'+s.status(x)">{{s.statusLabel(x)}}</span></td>
<td><span class="small" v-if="x.deleted">已删除，只读</span><template v-else-if="!s.canManage(x)"><button class="link" @click="s.history(x.id)">完整档案</button><span class="small">当前账号无权处理工单</span></template>
<template v-else>
<div v-if="x.status!==4" class="repair-row-tools">
 <button v-if="!x.pendingTracking" class="link" @click="s.urgent(x.id)">{{x.urgent?'取消置顶':'置顶'}}</button>
 <button class="link" @click="s.edit(x.tracking)">编辑</button>
 <button class="link" @click="s.mark(x.id,$event.currentTarget)">标记</button>
</div>
<div class="repair-row-tools">
 <button class="link" @click="s.history(x.id)">完整档案</button>
 <button v-if="x.status!==4" class="link" style="color:#c43b32" @click="s.remove(x.id)">删除</button>
</div>
<button v-if="x.pendingTracking" class="link" @click="s.draft(x.id)">补填单号</button><small v-if="x.feeReconfirm" class="repair-update">费用变更待确认</small><span v-if="x.status===4" class="small">已完结，只读</span>
<button v-if="s.other(x)&&[0,2].includes(x.status)" class="pay" @click="s.advance(x.id,x.status===0?'receive':'ready')">{{x.status===0?'确认收件，开始处理':'处理完成，待发货'}}</button>
<button v-if="x.status===6" class="pay" @click="s.pay(x.tracking)">登记收费并转维修</button><template v-if="x.status===9"><button v-if="x.supplierResult&&!x.feeReconfirm" class="pay" @click="s.edit(x.tracking)">补录客户地址</button><button v-else class="pay" @click="s.approve(x.tracking)">登记收费并授权维修</button></template>
<button v-if="x.status===11" class="pay" @click="s.complete(x.tracking)">确认完结</button><button v-if="x.status===3" class="pay" @click="s.ship(x.tracking)">确认发货并完结</button>
</template></td></tr>
</template>

<style scoped>
.repair-row-tools{display:flex;align-items:center;gap:6px;white-space:nowrap}
.repair-row-tools>.link{flex:none;margin:0}
.service-stat-count{display:flex;align-items:center;justify-content:space-between;gap:8px}.service-communication-unread{white-space:nowrap;border-radius:12px;padding:3px 8px;background:#fff0ef;color:#c43b32;font-size:12px;font-weight:600;line-height:1.5}
</style>
