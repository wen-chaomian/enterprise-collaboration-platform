/* One field schema drives record display and editing. */

 const f=(key,label,extra={})=>({key,label,...extra}),date=f('date','日期',{type:'date',required:true,sort:true});
 const supplier=f('supplier','供应商名称',{choice:true,manage:true,filter:true,sort:true});
 const material=f('material','物料名称',{required:true,sort:true});
 const decimal=(key,label,readonly=false)=>f(key,label,{type:'number',required:!readonly,readonly});
 function calculate(v){try{const n=t=>{if(!/^\d+(\.\d{1,4})?$/.test(t))throw Error();const [a,b='']=t.split('.');return BigInt(a)*10000n+BigInt(b.padEnd(4,'0'))};const delta=n(v.new_price)-n(v.old_price),raw=delta*n(v.quantity);const format=(x,scale,digits)=>{const abs=x<0n?-x:x;return (x<0n?'-':'')+(abs/scale)+'.'+String(abs%scale).padStart(digits,'0')};const cents=(raw<0n?-1n:1n)*(((raw<0n?-raw:raw)+500000n)/1000000n);return {price_change:format(delta,10000n,4),difference:format(cents,100n,2)}}catch{return {price_change:'',difference:''}}}

 const legacy={url:'/api/purchase-records',optionUrl:'/api/purchase-records/suppliers'};
 export const recordConfigs={
 issues:{...legacy,kind:'issues',title:'物料问题记录',fields:[date,supplier,material,f('model','规格型号',{sort:true}),f('problem','问题描述',{multi:true}),f('solution','解决方案',{multi:true})]},
 changes:{...legacy,kind:'changes',title:'采购变动记录',calculate,fields:[date,supplier,material,decimal('old_price','之前单价'),decimal('new_price','降价／涨价后单价'),decimal('price_change','降价／涨价金额',true),decimal('quantity','单次采购数量'),decimal('difference','差额',true),f('solution','涨价的原因和解决方案',{multi:true})]},
 supplier_changes:{url:'/api/work-records',optionUrl:'/api/work-records/options',kind:'supplier_changes',title:'供应商变动记录',formLayout:'supplier-prices',fields:[{...date,formSpan:3},f('category','产品类型',{choice:true,manage:true,filter:true,sort:true,formSpan:4}),{...material,formSpan:5},f('old_supplier','原供应商',{required:true,filter:true,sort:true,formSpan:7}),f('old_supplier_price','原供应商价',{type:'number',step:'0.01',formSpan:5}),f('new_supplier','新供应商',{required:true,filter:true,sort:true,formSpan:7}),f('new_supplier_price','新供应商价',{type:'number',step:'0.01',formSpan:5}),f('reason','变动原因',{multi:true}),f('evaluation','新供应商评价',{multi:true}),f('notes','备注',{multi:true})]},
 production:{url:'/api/work-records',optionUrl:'/api/work-records/options',kind:'production',title:'生产问题记录与改进',fields:[f('name','问题名称',{required:true,sort:true}),f('product','所属产品',{filter:true,sort:true}),{...date,label:'发生时间'},f('problem','问题描述',{multi:true}),f('analysis','原因分析',{multi:true}),f('improvement','改进措施',{multi:true}),f('owner','负责人',{choice:true,manage:true,filter:true,sort:true}),f('status','状态',{choice:true,filter:true,sort:true,default:'pending',options:[{id:'pending',name:'待处理'},{id:'processing',name:'处理中'},{id:'completed',name:'已完成'}]}),f('completed_date','完成时间',{type:'date',sort:true})]}
 };
