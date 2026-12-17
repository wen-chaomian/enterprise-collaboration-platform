import {archiveDialog,closeArchiveDialog} from './archive-dialog.js'
import {apiRequest} from './api.js'
export function startServiceBilling(){
const billingStyle=document.createElement('style');
billingStyle.textContent='#feeForm>label:first-child{grid-column:auto}#feeForm>.fee-entity{grid-column:1}#feeForm [hidden]{display:none!important}.fee-proof-box{border:1px solid #e1e7ef;border-radius:12px;padding:16px;background:#f9fbff}.fee-proof-actions{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}.fee-proof-actions button{display:inline-flex;align-items:center;gap:7px;border:1px solid #cdddf5;background:#fff;color:#1769e0;border-radius:9px;padding:9px 13px;cursor:pointer}.fee-proof-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin-top:12px}.fee-proof-card{position:relative;max-width:160px}.fee-proof-card img{display:block;width:100%;aspect-ratio:1;object-fit:cover;border-radius:9px}.fee-proof-preview{display:block;width:100%;border:0;padding:0;background:none;cursor:zoom-in}.fee-proof-remove{position:absolute;right:4px;top:4px;width:25px;height:25px;border:0;border-radius:50%;background:#172033cc;color:white;cursor:pointer}.fee-proof-count{font-size:12px;color:#7b8799}';document.head.appendChild(billingStyle);
window.editInvoiceInfo=function(id){openChargeForm(data.find(x=>x.id===id))};
function billingOptions(order){
 if(order.pendingTracking||order.mergedInto)return null;
 const b=order.billingRecord||{},needs=!!order.feeReconfirm||([6,9].includes(order.status)&&!order.supplierResult);
 const initial={customerAmount:order.customerChargeAmount??b.customerAmount??order.customerFinalFee??'',supplierAmount:order.repairCost??'',method:b.method||({'支付宝':'支付宝支付','对公收款':'对公支付'}[order.paymentMethod]||order.paymentMethod)||'',reference:b.reference||'',company:b.company||order.collectionEntity||'',scanPayment:b.scanPayment||'否',invoiceStatus:(b.invoiceStatus||order.invoiceStatus)==='none'?'none':['issued','delivered'].includes(b.invoiceStatus||order.invoiceStatus)?'issued':'pending',invoiceType:b.invoiceType||'',invoiceEntity:b.invoiceEntity||order.invoiceEntity||'',invoiceDetails:b.invoiceDetails??order.invoiceDetails??order.customerInvoiceCompany??''};
 initial.method=({'微信支付':'微信／支付宝支付','支付宝支付':'微信／支付宝支付','支付宝':'微信／支付宝支付'}[initial.method]||initial.method);
 if(initial.customerAmount==='')initial.customerAmount=order.customerChargeAmount||'';
 return {order,initial,needs,prepare:compressChargeImage,
     async submit(payload){
       const version=historyViewVersion, billingOnly=!!archiveDialog.entry?.billingOnly;
       try{
         await apiRequest('/api/orders/'+encodeURIComponent(order.id)+'/billing',{method:'POST',body:JSON.stringify(payload)});
         try{await refreshCloudOrders()}catch{PlatformUI.error('收款与发票已保存，但列表刷新失败，请刷新页面核对');return}
         if(version===historyViewVersion&&!!archiveDialog.entry){if(billingOnly)closeArchiveDialog();else viewOrderHistory(order.id);}
         PlatformUI.success(payload.authorize?'费用与发票已保存，已确认继续维修':'收款与发票已保存');
       }catch(e){PlatformUI.error(e.message||'保存失败，请重试')}
     }
   };
}
window.syncBillingShop=order=>{
 const form=document.getElementById('feeForm');
 if(form?.dataset.orderId===order?.id)serviceArchive?.refreshShop(order);
};
window.refreshBillingCompanies=()=>serviceArchive?.refreshCatalog();

// Match the repair list: data is neutral, blue is reserved for actions.
const billingListStyle=document.createElement('style');
billingListStyle.textContent=`#billingPage.on{background:transparent!important;color:#172033!important;font-weight:400}#billingPage .billing-card b{font-size:25px;font-weight:700;color:#000}#billingPage .billing-card span{display:block;font-size:12px;font-weight:400;color:#8a94a6;margin-top:5px}#billingPage .billing-table .tracking-number{font-weight:400}#billingPage .billing-table td{color:#172033;font-size:15px;font-weight:400;line-height:1.5}#billingPage .billing-table td b{color:inherit;font-weight:700}#billingPage .billing-table td small{color:#7a89a3;font-size:12px;font-weight:400}#billingPage .billing-table th{color:#7a89a3;font-size:12px;font-weight:600}#billingPage .billing-table .link{color:#1769e0;font-size:15px;font-weight:400}#billingPage .billing-table .pay{font-size:15px}#billingPage .billing-collected-time{white-space:nowrap;min-width:100px}`;
document.head.appendChild(billingListStyle);

const billingSortStyle=document.createElement('style');
billingSortStyle.textContent=`#billingPage .billing-tools{margin:0 0 16px;display:flex;gap:10px;flex-wrap:wrap}#billingPage .billing-sort{border:0;background:transparent;padding:0;font:inherit;color:inherit;cursor:pointer;white-space:nowrap}#billingPage .billing-sort.is-sorted{color:#1769e0}#billingPage .billing-sort[data-key="chargedAt"] span{color:#7a89a3}#billingPage .billing-sort[data-key="chargedAt"] .active-direction{color:#1769e0;font-weight:700}`;
document.head.appendChild(billingSortStyle);

const billingCompleteStyle=document.createElement('style');
billingCompleteStyle.textContent=`#billingPage .billing-table table{table-layout:auto;min-width:1250px}#billingRows .billing-tracking{min-width:250px;white-space:nowrap!important}#billingRows .billing-tracking .tracking-number{display:block;white-space:nowrap!important;word-break:normal!important;overflow:visible}#billingRows .billing-product{display:block;max-width:250px;white-space:nowrap!important;overflow:hidden;text-overflow:ellipsis}#billingRows .billing-money{min-width:215px;white-space:nowrap!important}#billingRows .billing-money div,#billingRows .billing-money b{display:inline;white-space:nowrap!important;word-break:normal!important}#billingRows .billing-money div{display:block}#billingRows .billing-money b{font-weight:700}#billingRows td:last-child{min-width:110px}#billingRows button{white-space:nowrap}`;
document.head.appendChild(billingCompleteStyle);

window.billingOptions=billingOptions
}
