import {shallowReactive} from 'vue'

export const chargeProof=shallowReactive({id:null,items:[],message:''})
let revision=0
export function closeProof(){
  revision++
  Object.assign(chargeProof,{id:null,items:[],message:''})
}
export async function showProof(id,load){
  const current=++revision
  Object.assign(chargeProof,{id,items:[],message:'正在加载凭证…'})
  try{
    const items=(await load()).filter(window.AttachmentFiles.valid)
    if(current===revision)Object.assign(chargeProof,{items,message:items.length?'':'暂无凭证'})
  }catch(error){
    if(current===revision)chargeProof.message=error.message||'凭证加载失败'
  }
}
