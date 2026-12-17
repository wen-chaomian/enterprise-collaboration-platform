const amount=value=>value!=null&&value!==''?'¥'+Number(value):'—'
export function archiveGroups(x){
  const date=value=>window.BeijingTime.display(value)||'—'
  const judgment=typeof x.chargeRequired==='boolean'?(x.chargeRequired?'收费':'不收费'):x.humanDamage===true?'人为损坏':x.humanDamage===false?'非人为损坏':'未判定'
  const invoice=x.invoiceStatus==='none'?'无需开票':['issued','delivered'].includes(x.invoiceStatus)?'已开票':'未开票'
  return {
    customer:[['客户渠道',x.customerChannel||'—'],['客户ID',x.customerId||'—'],['归属客服',x.ownerService||(x.ownerServiceAccount?'姓名未设置':'未分配')],['建单时间',date(x.createdAt)],['收货日期',date(x.supplierReceivedAt)],['购买日期',x.purchaseDate||'—'],['更新时间',date(x.updatedAt)],['维修单位',x.supplierName||'—']],
    repair:[['产品名称',x.product||'—'],['问题描述',x.reason||'—'],['收费判断',judgment],['检测说明',x.diagnosis||x.damageNote||x.supplierDiagnosis||'—'],['维修方案',x.repairPlan||'—'],['确认报价时间',x.repairPlanAt?date(x.repairPlanAt):'尚未确认'],['维修结果',window.OrderCommunication.repairResultText(x)]],
    tracking:[['退回快递',x.pendingTracking?'待补单号':x.trackingNo||x.tracking||'—'],...[
      ['寄往维修方',x.supplierOutTracking],['维修方寄回',x.supplierReturnTracking],['旺店通订单',x.erpOrderNo],['寄给客户',x.returnTrackingNo]
    ].filter(([,value])=>value)],
    amounts:[['到付运费',amount(x.codAmount)],['维修成本',amount(x.repairCost)],['客户收费',amount(x.customerChargeAmount??x.customerFinalFee)]],
    billing:[['维修方报价',amount(x.repairQuote)],['收款方式',x.paymentMethod||'—'],...(x.billingRecord?.method==='线上支付'?[['店铺名称',x.billingRecord.shopName||'未记录']]:[]),['收款主体',x.collectionEntity||x.chargeCompany||'—'],['收款时间',date(x.chargedAt)],['开票情况',invoice],['客户抬头',x.customerInvoiceCompany||x.invoiceDetails||'—'],['我司开票方',x.invoiceEntity||'—']]
  }
}
