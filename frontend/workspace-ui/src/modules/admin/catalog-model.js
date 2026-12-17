export const SERVICE_MODULES={repair:'维修管理',offline:'线下客户与订单',returns:'退货订单管理',billing:'开票与收款',statistics:'数据统计',knowledge:'知识库',contracts:'合同管理'}
export const REPAIR_MODULES={repair:'维修工作台',returns:'退货订单管理',history:'历史订单',production:'生产问题记录与改进',knowledge:'知识库'};
export const RESEARCH_MODULES={projects:'项目进度管控',production:'生产问题记录与改进',knowledge:'知识库'};
export const FINANCE_MODULES={payments:'付款管理',units:'单位管理',repair_orders:'维修订单',return_orders:'退货订单',offline_orders:'线下订单',tasks:'工作事项清单',weekly:'工作周报与计划'};
export const UNIT_KINDS={internal:'我司维修部',supplier:'外部维修单位',other:'其他供应商'};
export const ROLES={boss:'Boss',research:'研发人员',admin:'管理员',service:'售后客服',purchase:'采购人员',tax:'财税人员',finance:'财务审核',cashier:'出纳人员',repair:'我司维修人员',supplier:'外部维修人员'};
export const PAGES={dashboard:'数据概览',users:'用户管理',sources:'客户来源',units:'维修单位',companies:'公司主体',brands:'产品品牌',ai:'合同AI管理',audit:'修改记录',updates:'更新日志管理',backups:'数据库备份'};
export function permissionSummary(items,ids=[],all=false){
 if(all)return '全启用';
 const available=items.filter(x=>x.enabled!==false&&x.enabled!==0),selected=new Set(ids);
 if(available.length&&available.every(x=>selected.has(x.id)))return '全启用';
 return available.filter(x=>selected.has(x.id)).map(x=>x.short_name||x.name).join('、')||'未分配';
}
export function auditRecords(catalog){const labels={action:'操作',local_order_no:'线下订单号',owner_name:'归属客服',owner_account:'客服账号',company_name:'客户公司名/客户名',tracking_no:'退回快递单号',order_no:'线上订单号',name:'姓名／名称',account:'登录账号',role:'角色',supplier_id:'维修单位',enabled:'启用状态',approved:'审核状态',after_sales_enabled:'售后启用',kind:'维修单位类型',sort_order:'排序',short_name:'简称',source_mode:'来源范围',source_ids:'指定来源',default_source_id:'默认来源',company_mode:'公司主体范围',company_ids:'指定公司主体',brand_ids:'指定品牌',knowledge_enabled:'知识库权限',research_modules:'可用研发栏目',repair_modules:'可用维修端栏目',tax_modules:'可用财税订单栏目',finance_modules:'可用财务栏目',service_modules:'可用客服栏目',allowed_units:'可分配维修单位',password_reset:'重置密码',password_changed:'自助修改密码'};
 const records=catalog.audit.map(x=>{
  const prefix=[BeijingTime.display(x.created_at),x.operator_name];
  if(x.display){
    const d=x.display;
    return {id:x.id,heading:[...prefix,d.module,d.action,d.title].join(' · '),changes:d.changes,empty:!d.changes.length};
  }
  const before=JSON.parse(x.before_json),after=JSON.parse(x.after_json);
  const action=after.action||(after.password_changed?'自助修改密码':PAGES[x.category])||x.category;
  const title=after.local_order_no||after.tracking_no||after.name||after.account||x.target_id;
  const changes=Object.entries(after).filter(([k,v])=>labels[k]&&JSON.stringify(v)!==JSON.stringify(before[k]))
    .map(([k,v])=>({label:labels[k],before:displayAudit(catalog,k,before[k]),after:displayAudit(catalog,k,v)}));
  return {id:x.id,heading:[...prefix,action,title].join(' · '),changes};
 });
 return records;
}
function displayAudit(catalog,key,value){if(key==='knowledge_enabled')return value?'已分配':'未分配';if(key==='research_modules'){try{return JSON.parse(value).map(id=>RESEARCH_MODULES[id]||id).join('、')||'无'}catch{return '全部启用'}}if(key==='kind')return UNIT_KINDS[value]||'未设置';if(key==='repair_modules'){try{return JSON.parse(value).map(id=>REPAIR_MODULES[id]||id).join('、')||'无'}catch{return '全部启用'}}if(key==='finance_modules'||key==='tax_modules'){try{return JSON.parse(value).map(id=>FINANCE_MODULES[id]||id).join('、')||'无'}catch{return '全部启用'}}if(key==='service_modules'){try{return JSON.parse(value).map(id=>SERVICE_MODULES[id]||(id==='payments'?'申请付款':id)).join('、')||'无'}catch{return '未设置'}}if(key==='password_changed')return value?'修改成功':'—';if(value===undefined)return '未设置';if(['source_ids','allowed_units','company_ids','brand_ids'].includes(key)){try{const list=JSON.parse(value);return list.map(id=>[...catalog.sources,...catalog.units,...catalog.companies,...(catalog.brands||[])].find(x=>x.id===id)?.name||id).join('、')||'无';}catch{}}if(key==='company_mode')return value==='all'?'全部启用公司主体':'指定公司主体';if(key==='source_mode')return value==='all'?'全部来源':'指定来源';if(key==='supplier_id')return catalog.units.find(x=>x.id===value)?.name||'无';if(key==='default_source_id')return catalog.sources.find(x=>x.id===value)?.name||'无';if(key==='role')return ROLES[value]||value;return String(value);}

export function catalogPayload(form,target){
 const payload=Object.fromEntries(new FormData(form));payload.enabled=form.elements.enabled.checked;payload.expectedRevision=target.revision;if(target.recordVersion)payload.expectedRecordVersion=target.recordVersion;
 if(target.category==='users'){if(form.elements.knowledgeEnabled)payload.knowledgeEnabled=form.elements.knowledgeEnabled.checked;payload.approved=form.elements.approved.checked;payload.jobGuideEnabled=form.elements.jobGuideEnabled.checked;payload.jobGuideEdit=payload.jobGuideEnabled&&form.elements.jobGuideEdit.checked;payload.sourceIds=[...form.querySelectorAll('[name="sourceId"]:checked')].map(x=>x.value);payload.allowedRepairUnits=[...form.querySelectorAll('[name="allowedUnit"]:checked')].map(x=>x.value);payload.companyIds=[...form.querySelectorAll('[name="companyId"]:checked')].map(x=>x.value);payload.repairModules=[...form.querySelectorAll('[name="repairModule"]:checked:not(:disabled)')].map(x=>x.value);delete payload.repairModule;payload.researchModules=[...form.querySelectorAll('[name="researchModule"]:checked')].map(x=>x.value);delete payload.researchModule;payload.taxModules=[...form.querySelectorAll('[name="taxModule"]:checked')].map(x=>x.value);delete payload.taxModule;payload.financeModules=[...form.querySelectorAll('[name="financeModule"]:checked')].map(x=>x.value);delete payload.financeModule;payload.serviceModules=[...form.querySelectorAll('[name="serviceModule"]:checked')].map(x=>x.value);delete payload.serviceModule;payload.brandIds=[...form.querySelectorAll('[name="brandId"]:checked')].map(x=>x.value);delete payload.brandId;delete payload.companyId;delete payload.sourceId;delete payload.allowedUnit;}
 else payload.sortOrder=Number(payload.sortOrder);
 return payload;
}
