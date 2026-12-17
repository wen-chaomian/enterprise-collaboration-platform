import {reactive} from 'vue'

const defaults=()=>({
  tracking:'',product:'',reason:'',customerChannel:'',customerId:'',recipientInfo:'',
  purchaseDate:'',serviceCodAmount:'',serviceCustomerAmount:'',repairUnitId:'',
  formInternalNote:'',invoiceStatus:'pending',invoiceDetails:'',invoiceEntity:'',
  trackingLocked:false,details:false,showDraft:true,visible:false,
  hint:'第一步：请输入退回快递单号，系统会先查询是否已有售后单。',button:'查询快递单号'
})
export const draft=reactive(defaults())
export function resetDraft(unit){Object.assign(draft,defaults(),{visible:true,repairUnitId:unit})}
