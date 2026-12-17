export const isRefunded=order=>!!(order.refunded_at||order.refunded)
export const orderDate=order=>order.order_date||order.created_at||order.date||''
export function offlineNet(list,inPeriod=()=>true){
  return list.reduce((cents,order)=>{
    if(order.record_mode==='erp')return cents
    const receipt=order.receipt_amount??(isRefunded(order)&&order.refund_amount!==''&&order.refund_amount!=null?order.refund_amount:order.total_amount??order.total??0)
    if(inPeriod(orderDate(order)))cents+=Math.round(Number(receipt||0)*100)
    if(order.refunded_at&&inPeriod(order.refunded_at))cents-=Math.round(Number(order.refund_amount!==''&&order.refund_amount!=null?order.refund_amount:receipt)*100)
    return cents
  },0)/100
}
export const offlineInPeriod=(order,inPeriod)=>inPeriod(orderDate(order))||!!(order.refunded_at&&inPeriod(order.refunded_at))
