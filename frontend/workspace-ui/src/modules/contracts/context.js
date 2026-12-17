import {inject} from 'vue'
export const useContract=()=>inject('contract')
export const yuan=n=>'¥'+Number(n||0).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})
export const fmtTime=v=>v?new Date(v).toLocaleString('sv-SE').slice(0,16):''
export const statusLabels={draft:'草稿',reviewing:'审核中',sent:'已发送(待回传)',active:'已生效',expiring:'即将到期',expired:'已到期',voided:'已作废'}
export const sourceLabels={ours:'我方模板',customer:'客户模板',history:'历史导入'}
export const riskLabels={none:'无',low:'低',mid:'中',high:'高'}
export const query=x=>new URLSearchParams(Object.entries(x).filter(([,v])=>v!==''&&v!==undefined&&v!==null)).toString()
