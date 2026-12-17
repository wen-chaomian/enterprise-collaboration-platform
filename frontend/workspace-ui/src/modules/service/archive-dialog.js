import {nextTick,shallowReactive} from 'vue'

export const archiveDialog=shallowReactive({entry:null,hint:'',version:0,dispatchId:null})
export function closeArchiveDialog(){
 archiveDialog.entry=null
 archiveDialog.hint=''
}
export function showArchiveDialog(props){
 const scrollTop=props.scrollTop||0
 const bridge={}
 const entry={...props,bridge}
 archiveDialog.version++
 archiveDialog.entry=entry
 nextTick(()=>{const body=document.getElementById('historyBody');if(body&&archiveDialog.entry===entry)body.scrollTop=scrollTop})
 const invoke=(key,...args)=>{
   if(archiveDialog.entry!==entry)return
   if(bridge[key])return bridge[key](...args)
   return nextTick(()=>{if(archiveDialog.entry===entry)bridge[key]?.(...args)})
 }
 return {
   selectTab:key=>invoke('selectTab',key),
   openFees:()=>invoke('openFees'),
   refreshShop:order=>invoke('refreshShop',order),
   refreshCatalog:()=>invoke('refreshCatalog'),
   destroy:()=>{if(archiveDialog.entry===entry)closeArchiveDialog()}
 }
}
